"""Scoring. The ONLY module allowed to open ground_truth.json."""
import json
import statistics

from app import config, db


def answer_key(seed: int) -> dict:
    return json.loads((config.seed_dir(seed) / "ground_truth.json").read_text())


def first_escalation(decisions: list[dict], wc_id: str, from_week: int = 1) -> int | None:
    weeks = [d["week"] for d in decisions
             if d["wc_id"] == wc_id and d["action"] == "escalate" and d["week"] >= from_week]
    return min(weeks) if weeks else None


def score_run(run_id: str) -> dict:
    run = db.get_run(run_id)
    key = answer_key(run["seed"])
    decisions = db.get_decisions(run_id)
    shortfall_ids = {s["wc_id"] for s in key["shortfalls"]}
    trap_by_wc = {t["wc_id"]: t["type"] for t in key["traps"]}
    tubewell = next(t for t in key["traps"] if t["type"] == "tubewell")

    delays, caught = [], []
    for s in key["shortfalls"]:
        week = first_escalation(decisions, s["wc_id"], s["start_week"])
        if week is not None:
            caught.append(s["wc_id"])
            delays.append(week - s["start_week"])

    escalated = sorted({d["wc_id"] for d in decisions if d["action"] == "escalate"})
    false_alarms = [{"wc_id": wc, "trap": trap_by_wc.get(wc)} for wc in escalated
                    if wc not in shortfall_ids and wc != tubewell["wc_id"]]
    traps_ignored = [t["type"] for t in key["traps"]
                     if t["type"] != "tubewell" and t["wc_id"] not in escalated]
    rechecked = {d["wc_id"] for d in decisions if d["action"] == "recheck"}
    traps_rechecked = [t["type"] for t in key["traps"] if t["wc_id"] in rechecked]
    return {
        "run_id": run_id, "seed": run["seed"], "mode": run["mode"],
        "caught": len(caught), "of": len(key["shortfalls"]), "caught_wc": caught,
        "avg_weeks_to_detect": round(statistics.mean(delays), 2) if delays else None,
        "false_alarms": len(false_alarms), "false_alarm_details": false_alarms,
        "traps_ignored": traps_ignored, "traps_rechecked": traps_rechecked,
        "tubewell_case": {"wc_id": tubewell["wc_id"],
                          "detected": first_escalation(decisions, tubewell["wc_id"]) is not None,
                          "note": "Known hard case: groundwater hides the canal shortfall."},
    }
