"""`make eval`: compare configs on the test seeds and build run.json for the dashboard."""
import json
import math
import shutil
import statistics
from datetime import datetime, timezone

from app import agent, config, db, scoring
from app.store import Store
from app.tools import Tools

STATUS = {"ignore": "fine", "recheck": "recheck", "escalate": "escalated"}
DISCLAIMER = "SIMULATION. Satellite-based estimate, not proof."


def mizan_mode() -> tuple[str, str]:
    if config.LLM_PROVIDER == "anthropic" and config.ANTHROPIC_API_KEY:
        return "agent", "Mizan agent (Claude)"
    return "mock", "Mizan agent (mock LLM)"


def configs() -> list[dict]:
    mode, label = mizan_mode()
    return [{"key": "mizan", "label": label, "mode": mode, "ablations": []},
            {"key": "baseline", "label": "Rule baseline", "mode": "baseline", "ablations": []},
            {"key": "rain_off", "label": "Rain-check OFF", "mode": mode, "ablations": ["check_rain"]}]


def average(results: list[dict]) -> dict:
    delays = [r["avg_weeks_to_detect"] for r in results if r["avg_weeks_to_detect"] is not None]
    return {"caught": round(statistics.mean(r["caught"] for r in results), 2), "of": 3,
            "false_alarms": round(statistics.mean(r["false_alarms"] for r in results), 2),
            "avg_weeks_to_detect": round(statistics.mean(delays), 2) if delays else None,
            "tubewell_detected": sum(r["tubewell_case"]["detected"] for r in results),
            "rain_trap_ignored": sum("rain" in r["traps_ignored"] for r in results),
            "crop_trap_ignored": sum("crop" in r["traps_ignored"] for r in results),
            "rain_trap_rechecked": sum("rain" in r["traps_rechecked"] for r in results),
            "seeds": len(results)}


def evaluate() -> tuple[dict, dict]:
    table, runs = {}, {}
    for c in configs():
        per_seed = []
        for seed in config.TEST_SEEDS:
            run_id = agent.run_season(seed, c["mode"], c["ablations"], verbose=False)
            res = scoring.score_run(run_id)
            db.save_results(run_id, res)
            per_seed.append(res)
            runs[(c["key"], seed)] = run_id
        table[c["key"]] = {"label": c["label"], "mode": c["mode"], "ablations": c["ablations"],
                           "average": average(per_seed), "per_seed": per_seed}
    return table, runs


def honest_findings(t: dict) -> list[str]:
    m, b, r = (t[k]["average"] for k in ("mizan", "baseline", "rain_off"))
    out = [f"{t['mizan']['label']} caught {m['caught']}/3 shortfalls on average over "
           f"{m['seeds']} test seeds, with {m['false_alarms']} false alarms per season."]
    if r["false_alarms"] > m["false_alarms"]:
        out.append(f"With rain-check off, false alarms went up from {m['false_alarms']} to {r['false_alarms']} "
                   f"per season: checking rain matters.")
    else:
        out.append(f"With rain-check off, false alarms did NOT go up ({m['false_alarms']} → {r['false_alarms']}). "
                   f"The rain dip lasts one week, and escalation needs two flagged weeks or very high "
                   f"confidence, so the rain trap reached 're-check' at most "
                   f"({r['rain_trap_rechecked']}/{r['seeds']} seeds vs {m['rain_trap_rechecked']}/{m['seeds']} "
                   f"with rain-check on).")
    if t["mizan"]["mode"] == "mock":
        out.append("In mock mode the 'LLM' follows the rule recommendation, so Mizan and the rule baseline "
                   "score the same. Differences would only come from a real LLM run.")
    out.append(f"The tubewell trap was detected in {m['tubewell_detected']} of {m['seeds']} seeds: "
               "groundwater keeps crops green, so satellite data can miss these shortfalls.")
    if m["avg_weeks_to_detect"] is not None:
        out.append(f"Average detection delay was {m['avg_weeks_to_detect']} weeks after the shortfall began "
                   "(NDVI reacts with about a 1-week delay).")
    return out


def clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, list):
        return [clean(x) for x in v]
    return v


def tiles_for(decisions: list[dict], store: Store, week: int) -> list[dict]:
    tiles = []
    for d in (x for x in decisions if x["week"] == week):
        ev = d["evidence"]
        row = store.row(d["wc_id"], week, week)
        tiles.append({"wc_id": d["wc_id"], "status": STATUS[d["action"]], "confidence": d["confidence"],
                      "ndvi": row["ndvi"], "cause": d["cause"], "reasoning": d["reasoning"],
                      "decided_by": d["decided_by"],
                      "evidence": {k: ev.get(k) for k in ("z", "rain_explains", "crop_explains", "soil_status")}})
    return tiles


def build_weeks(run_id: str, store: Store) -> list[dict]:
    decisions, reports = db.get_decisions(run_id), db.get_reports(run_id)
    fairness = {w["week"]: w["fairness_score"] for w in db.get_weekly(run_id)}
    weeks = []
    for week in range(1, config.N_WEEKS + 1):
        log = [{"wc_id": d["wc_id"], "action": d["action"], "confidence": d["confidence"],
                "reasoning": d["reasoning"], "decided_by": d["decided_by"]}
               for d in decisions if d["week"] == week and d["decided_by"] != "triage"]
        weeks.append({"week": week, "fairness_score": fairness.get(week),
                      "tiles": tiles_for(decisions, store, week), "log": log,
                      "reports": [{"wc_id": r["wc_id"], "report_en": r["report_en"], "report_ur": r["report_ur"]}
                                  for r in reports if r["week"] == week]})
    return weeks


def build_series(run_id: str, store: Store) -> dict:
    tools = Tools(store, run_id, config.N_WEEKS)
    conf = {(d["wc_id"], d["week"]): d["confidence"] for d in db.get_decisions(run_id)}
    series = {}
    for wc in config.WC_IDS:
        peer = [tools.anomaly_score(wc, w).get("peer_median") for w in range(1, 13)]
        series[wc] = {"ndvi": store.series(wc, "ndvi", 12), "peer_expected": peer,
                      "rainfall": store.series(wc, "rainfall_mm", 12),
                      "soil_after_turn": store.series(wc, "soil_after_turn", 12),
                      "confidence": [conf.get((wc, w)) for w in range(1, 13)]}
    return series


def build_run_json(table: dict, runs: dict, findings: list[str]) -> dict:
    seed, store = config.DEMO_SEED, Store(config.DEMO_SEED)
    main_id, off_id = runs[("mizan", seed)], runs[("rain_off", seed)]
    evaluation = {k: {"label": v["label"], "mode": v["mode"], "ablations": v["ablations"], **v["average"]}
                  for k, v in table.items()}
    return clean({
        "meta": {"seed": seed, "mode": table["mizan"]["mode"], "label": table["mizan"]["label"],
                 "run_id": main_id, "created_at": datetime.now(timezone.utc).isoformat(),
                 "disclaimer": DISCLAIMER},
        "watercourses": store.watercourses(),
        "weeks": build_weeks(main_id, store),
        "series": build_series(main_id, store),
        "results": scoring.score_run(main_id),
        "rain_check_off": {"weeks": [{"week": w["week"], "tiles": w["tiles"]} for w in build_weeks(off_id, store)],
                           "results": scoring.score_run(off_id)},
        "evaluation": {"test_seeds": config.TEST_SEEDS, "configs": evaluation, "honest_findings": findings},
        "answer_key": scoring.answer_key(seed),
    })


def print_table(table: dict) -> None:
    print(f"\n{'Config':<26}{'Caught':>8}{'False alarms':>14}{'Weeks to detect':>17}{'Tubewell':>10}")
    for v in table.values():
        a = v["average"]
        print(f"{v['label']:<26}{a['caught']:>6}/3{a['false_alarms']:>14}"
              f"{str(a['avg_weeks_to_detect']):>17}{a['tubewell_detected']:>8}/{a['seeds']}")


def main() -> None:
    print(f"Evaluating on test seeds {config.TEST_SEEDS} ...")
    table, runs = evaluate()
    print_table(table)
    findings = honest_findings(table)
    print("\nHonest findings:")
    for f in findings:
        print(" -", f)
    data = build_run_json(table, runs, findings)
    config.EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.FRONTEND_DATA_DIR.mkdir(parents=True, exist_ok=True)
    out = config.EXPORTS_DIR / "run.json"
    out.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=1))
    shutil.copy(out, config.FRONTEND_DATA_DIR / "run.json")
    print(f"\nWrote {out} and frontend/data/run.json")


if __name__ == "__main__":
    main()
