"""The autonomous weekly loop (agent / mock) and the rule-based baseline."""
import argparse
import uuid

from app import config, db, llm
from app.store import Store
from app.tools import WEAK_Z, Tools

ACTIONS = ["ignore", "recheck", "escalate"]
CAUSES = {"water_shortfall", "rain_effect", "crop_difference", "normal"}
DISCLAIMER_EN = "Satellite-based estimate, not proof. Simulated data."
DISCLAIMER_UR = "سیٹلائٹ پر مبنی اندازہ، ثبوت نہیں۔ فرضی ڈیٹا۔"
MIN_ESCALATE_CONF = 0.50
SOIL_EN = {"canal_missing": "soil stayed dry after the water turn", "canal_delivered": "soil was wet after the turn",
           "possible_tubewell": "dry after the turn but wet off-turn (maybe a tubewell)", "no_pass": "no soil reading"}
SOIL_UR = {"canal_missing": "باری کے بعد بھی مٹی خشک رہی", "canal_delivered": "باری کے بعد مٹی گیلی تھی",
           "possible_tubewell": "باری کے بعد خشک مگر دوسرے وقت گیلی (شاید ٹیوب ویل)", "no_pass": "مٹی کی نمی کا ڈیٹا نہیں"}


def gather_evidence(tools: Tools, wc: str, week: int) -> tuple[dict, dict]:
    """Fixed tool order used by the baseline (and by the guardrails as the reference)."""
    raw = {name: tools.call(name, {"wc_id": wc, "week": week}) for name in llm.EVIDENCE_TOOLS}
    evidence = llm.evidence_from(raw)
    result = tools.call("compute_confidence", {"evidence": evidence})
    return evidence | {"tool_explanations": {k: v.get("explanation") for k, v in raw.items()}}, result


def baseline_decision(tools: Tools, wc: str, week: int) -> dict:
    evidence, res = gather_evidence(tools, wc, week)
    reasons = "; ".join(v for v in evidence["tool_explanations"].values() if v)
    return {"wc_id": wc, "action": res["recommended_action"], "cause": res["cause"],
            "confidence": res["confidence"], "evidence": evidence | {"cause_probabilities": res["cause_probabilities"]},
            "reasoning": f"Rule: {res['explanation']} {reasons}"[:400], "decided_by": "baseline"}


def template_reports(d: dict, week: int) -> tuple[str, str]:
    ev = d["evidence"]
    z = ev.get("z")
    z_txt = f"{z:.1f}" if isinstance(z, (int, float)) else "n/a"
    pct = round(100 * d["confidence"])
    en = (f"Week {week}, {d['wc_id']}: crops are less green than nearby watercourses (z = {z_txt}). "
          f"Soil check: {SOIL_EN.get(ev.get('soil_status'), 'no soil reading')}. Rain and crop type do not explain it. "
          f"Flagged {ev.get('consecutive_flags', 0)} week(s) in a row before this. "
          f"Confidence {pct}%. Please check the water turn at the outlet. {DISCLAIMER_EN}")
    ur = (f"ہفتہ {week}، {d['wc_id']}: اس کھال کی فصل قریبی کھالوں سے کم ہری ہے۔ "
          f"مٹی کی نمی: {SOIL_UR.get(ev.get('soil_status'), SOIL_UR['no_pass'])}۔ بارش یا فصل کی قسم اس کی وجہ نہیں۔ "
          f"اعتماد {pct} فیصد۔ براہ کرم موگے پر پانی کی باری چیک کریں۔ {DISCLAIMER_UR}")
    return en, ur


def apply_guardrails(proposed: dict | None, ref: dict) -> dict:
    """Code has the final say: fixed confidence, at most one step from the rule, no weak escalations."""
    if not proposed:
        return ref | {"decided_by": "baseline_fallback"}
    out = dict(ref)
    action, rec = proposed.get("action"), ref["action"]
    reasoning = str(proposed.get("reasoning") or "").strip()[:400]
    if action in ACTIONS and action != rec and reasoning and abs(ACTIONS.index(action) - ACTIONS.index(rec)) == 1:
        out["action"] = action
    if out["action"] == "escalate" and ref["confidence"] < MIN_ESCALATE_CONF:
        out["action"] = rec if rec != "escalate" else "recheck"
    cause = proposed.get("cause")
    out["cause"] = cause if cause in CAUSES else ref["cause"]
    out["reasoning"] = reasoning or ref["reasoning"]
    out["report_en"] = str(proposed.get("report_en") or "")[:1200]
    out["report_ur"] = str(proposed.get("report_ur") or "")[:1200]
    out["decided_by"] = "llm"
    out["confidence"] = ref["confidence"]  # always the compute_confidence value
    return out


def llm_decisions(client, tools: Tools, week: int, refs: dict[str, dict], budget: llm.Budget) -> dict:
    text, messages = llm.run_conversation(client, week, list(refs), tools, budget)
    parsed = llm.parse_decisions(text)
    if parsed is None and text is not None:
        parsed = llm.parse_decisions(llm.ask_for_json_again(client, messages, tools, budget))
    by_wc = {p.get("wc_id"): p for p in (parsed or []) if isinstance(p, dict)}
    return {wc: apply_guardrails(by_wc.get(wc), ref) for wc, ref in refs.items()}


def triage(tools: Tools, run_id: str, week: int) -> tuple[list[str], dict[str, dict]]:
    candidates, ignored = [], {}
    for wc in config.WC_IDS:
        a = tools.call("anomaly_score", {"wc_id": wc, "week": week})
        last = db.get_history(run_id, wc, week)["last_action"]
        z = a.get("z")
        if (z is not None and z >= WEAK_Z) or last in ("recheck", "escalate"):
            candidates.append(wc)
        else:
            ignored[wc] = {"wc_id": wc, "action": "ignore", "cause": "normal",
                           "confidence": tools.call("compute_confidence", {"evidence": {"z": z}})["confidence"],
                           "evidence": {"z": z}, "reasoning": a.get("explanation", ""), "decided_by": "triage"}
    return candidates, ignored


def save_week(run_id: str, week: int, decisions: list[dict], fairness: float | None) -> None:
    for d in decisions:
        db.save_decision(run_id, week, d)
        if d["action"] == "escalate":
            en, ur = d.get("report_en") or "", d.get("report_ur") or ""
            if not en or not ur:
                en, ur = template_reports(d, week)
            if "not proof" not in en:
                en = f"{en} {DISCLAIMER_EN}"
            if DISCLAIMER_UR not in ur:
                ur = f"{ur} {DISCLAIMER_UR}"
            db.save_report(run_id, week, d["wc_id"], en, ur)
    db.save_weekly(run_id, week, fairness)


def run_season(seed: int, mode: str, ablations: list[str] | None = None, verbose: bool = True) -> str:
    ablations = list(ablations or [])
    if mode not in ("agent", "baseline", "mock"):
        raise ValueError("mode must be agent, baseline or mock")
    db.init_db()
    run_id = f"{mode}-s{seed}-{uuid.uuid4().hex[:8]}"
    db.create_run(run_id, seed, mode, ablations)
    store, budget = Store(seed), llm.Budget()
    claude = llm.make_client("agent") if mode == "agent" else None
    for week in range(1, config.N_WEEKS + 1):
        tools = Tools(store, run_id, week, ablations)
        budget.new_week()
        candidates, decided = triage(tools, run_id, week)
        refs = {wc: baseline_decision(tools, wc, week) for wc in candidates}
        if mode == "baseline" or not candidates:
            decided |= refs
        else:
            client = claude or llm.make_client("mock")
            decided |= llm_decisions(client, tools, week, refs, budget)
        rows = [decided[wc] for wc in config.WC_IDS]
        fairness = tools.call("fairness_score", {"week": week}).get("fairness_score")
        save_week(run_id, week, rows, fairness)
        if verbose:
            esc = [d["wc_id"] for d in rows if d["action"] == "escalate"]
            rec = [d["wc_id"] for d in rows if d["action"] == "recheck"]
            print(f"Week {week:2d}: new satellite pass | fairness {fairness} | "
                  f"escalated {esc or '-'} | recheck {rec or '-'}")
    db.finish_run(run_id, "done", budget.total)
    return run_id


def main() -> None:
    p = argparse.ArgumentParser(description="Run one Mizan season.")
    p.add_argument("--seed", type=int, default=config.DEMO_SEED)
    p.add_argument("--mode", default="mock", choices=["agent", "baseline", "mock"])
    p.add_argument("--ablate", nargs="*", default=[])
    a = p.parse_args()
    if a.mode == "agent" and not config.ANTHROPIC_API_KEY:
        print("No ANTHROPIC_API_KEY in backend/.env, so running in mock mode instead.")
        a.mode = "mock"
    run_id = run_season(a.seed, a.mode, a.ablate)
    n = len(db.get_decisions(run_id))
    print(f"Run {run_id} finished: {n} decisions, {db.get_run(run_id)['llm_calls']} LLM calls.")


if __name__ == "__main__":
    main()
