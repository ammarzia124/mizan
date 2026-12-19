"""Deterministic confidence that a watercourse had a real water shortfall."""
import math

ESCALATE_WITH_HISTORY = 0.70
ESCALATE_ALONE = 0.85
RECHECK = 0.40


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def logit(ev: dict) -> float:
    z = max(0.0, min(ev.get("z") or 0.0, 3.0))
    soil = ev.get("soil_status")
    flags = min(ev.get("consecutive_flags") or 0, 3)
    return (-2.0 + 1.2 * z
            + 1.0 * (soil in ("canal_missing", "possible_tubewell"))
            - 1.0 * (soil == "canal_delivered")
            + 0.6 * flags
            - 2.5 * bool(ev.get("rain_explains"))
            - 2.5 * bool(ev.get("crop_explains")))


def recommend(conf: float, flags: int) -> str:
    if conf >= ESCALATE_ALONE or (conf >= ESCALATE_WITH_HISTORY and flags >= 1):
        return "escalate"
    return "recheck" if conf >= RECHECK else "ignore"


def cause_probabilities(conf: float, ev: dict) -> dict:
    rest = {"rain_effect": 1.0 if ev.get("rain_explains") else 0.1,
            "crop_difference": 1.0 if ev.get("crop_explains") else 0.1,
            "normal": 0.5}
    total = sum(rest.values())
    probs = {"water_shortfall": conf}
    probs.update({k: (1 - conf) * v / total for k, v in rest.items()})
    return {k: round(v, 4) for k, v in probs.items()}


def compute_confidence(ev: dict) -> dict:
    conf = round(sigmoid(logit(ev)), 4)
    probs = cause_probabilities(conf, ev)
    flags = ev.get("consecutive_flags") or 0
    return {
        "confidence": conf,
        "recommended_action": recommend(conf, flags),
        "cause": max(probs, key=probs.get),
        "cause_probabilities": probs,
    }
