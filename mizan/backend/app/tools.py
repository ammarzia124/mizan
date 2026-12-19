"""Agent tools. Python computes every number; each tool returns a small dict with an explanation."""
import statistics

from app import confidence, db
from app.store import Store

WEAK_Z = 1.5
RAIN_MM = 25.0
CROP_EXPLAINS_Z = 1.0
SOIL_WET = 0.27
OFF_TURN_WET = 0.25
MIN_SCALE = 0.015

# Simple agronomic reference curves (expected NDVI by week), used when a crop has < 3 peers.
_WHEAT = [0.30, 0.369, 0.437, 0.506, 0.574, 0.643, 0.711, 0.78, 0.76, 0.74, 0.72, 0.70]
REFERENCE_CURVE = {"wheat": _WHEAT, "gram": [round(v - 0.15, 3) for v in _WHEAT]}


def robust_z(value: float, peers: list[float]) -> float:
    """Positive z = value is BELOW its peers (looks dry)."""
    med = statistics.median(peers)
    mad = statistics.median(abs(p - med) for p in peers)
    return round((med - value) / max(1.4826 * mad, MIN_SCALE), 3)


class Tools:
    def __init__(self, store: Store, run_id: str, current_week: int, ablations: list[str] | None = None):
        self.store = store
        self.run_id = run_id
        self.current_week = current_week
        self.ablations = set(ablations or [])

    def call(self, name: str, args: dict) -> dict:
        if name in self.ablations:
            return {"disabled": True, "explanation": f"Tool {name} is switched off in this run."}
        if name not in TOOL_SCHEMAS_BY_NAME:
            return {"error": f"unknown tool {name}"}
        return getattr(self, name)(**args)

    def _row(self, wc_id: str, week: int) -> dict | None:
        return self.store.row(wc_id, week, self.current_week)

    def _others(self, wc_id: str, week: int) -> list[dict]:
        rows = self.store.week_rows(week, self.current_week)
        return [r for r in rows.to_dict("records") if r["wc_id"] != wc_id and r["ndvi"] == r["ndvi"]]

    def get_week_data(self, wc_id: str, week: int) -> dict:
        r = self._row(wc_id, week)
        if r is None:
            return {"error": "no such watercourse/week"}
        return {**r, "explanation": f"{wc_id} week {week}: NDVI {r['ndvi']}, rain {r['rainfall_mm']} mm."}

    def anomaly_score(self, wc_id: str, week: int) -> dict:
        r = self._row(wc_id, week)
        if r is None or r["ndvi"] is None:
            return {"z": None, "weak": False, "explanation": f"{wc_id} week {week}: cloudy, no NDVI reading."}
        peers = [o["ndvi"] for o in self._others(wc_id, week)]
        z = robust_z(r["ndvi"], peers)
        med = round(statistics.median(peers), 3)
        return {"z": z, "weak": z >= WEAK_Z, "ndvi": r["ndvi"], "peer_median": med,
                "explanation": f"NDVI {r['ndvi']} vs median of all others {med}: z = {z}."}

    def check_rain(self, wc_id: str, week: int) -> dict:
        lookback = [w for w in (week - 1, week - 2) if w >= 1]
        rains = {w: (self._row(wc_id, w) or {}).get("rainfall_mm") or 0.0 for w in lookback}
        heavy = {w: mm for w, mm in rains.items() if mm >= RAIN_MM}
        explains = bool(heavy)
        text = (f"Heavy rain ({max(heavy.values()):.0f} mm) fell 1–2 weeks ago; it can dip NDVI."
                if explains else "No heavy rain in the last 2 weeks.")
        return {"rain_explains": explains, "rain_mm_recent": round(max(rains.values(), default=0.0), 1),
                "explanation": text}

    def check_crop_type(self, wc_id: str, week: int) -> dict:
        r = self._row(wc_id, week)
        if r is None or r["ndvi"] is None:
            return {"crop_explains": False, "adjusted_z": None, "explanation": "No NDVI reading this week."}
        crop, others = r["crop_type"], self._others(wc_id, week)
        same = [o["ndvi"] for o in others if o["crop_type"] == crop]
        if len(same) >= 3:
            peers, method = same, f"{len(same)} same-crop peers"
        else:
            ref = REFERENCE_CURVE.get(crop, _WHEAT)[week - 1]
            peers = [o["ndvi"] + ref - REFERENCE_CURVE.get(o["crop_type"], _WHEAT)[week - 1] for o in others]
            method = f"{crop} reference curve"
        adj = robust_z(r["ndvi"], peers)
        naive = robust_z(r["ndvi"], [o["ndvi"] for o in others])
        explains = naive >= WEAK_Z and adj < CROP_EXPLAINS_Z
        text = (f"{crop} is naturally less green; adjusted z = {adj} ({method})." if explains
                else f"Crop type does not explain it; adjusted z = {adj} ({method}).")
        return {"crop_type": crop, "adjusted_z": adj, "crop_explains": explains, "explanation": text}

    def check_soil_moisture(self, wc_id: str, week: int) -> dict:
        for w in (week, week - 1):
            r = self._row(wc_id, w) if w >= 1 else None
            if r and r["soil_after_turn"] is not None:
                after, off = r["soil_after_turn"], r["soil_off_turn"]
                if after >= SOIL_WET:
                    status, text = "canal_delivered", "Soil was wet after the water turn."
                elif off is not None and off >= OFF_TURN_WET:
                    status, text = "possible_tubewell", "Dry after the turn but wet off-turn: maybe a tubewell."
                else:
                    status, text = "canal_missing", "Soil stayed dry after the water turn."
                return {"soil_status": status, "pass_week": w, "soil_after_turn": after,
                        "soil_off_turn": off, "explanation": f"Week {w} pass: {text}"}
        return {"soil_status": "no_pass", "explanation": "No soil moisture pass this week or last week."}

    def get_history(self, wc_id: str, week: int) -> dict:
        h = db.get_history(self.run_id, wc_id, week)
        h["past_actions"] = h["past_actions"][-4:]
        h["explanation"] = f"Flagged {h['consecutive_flags']} week(s) in a row; last action: {h['last_action']}."
        return h

    def compute_confidence(self, evidence: dict) -> dict:
        out = confidence.compute_confidence(evidence)
        out["explanation"] = f"Confidence {out['confidence']:.2f} → recommend {out['recommended_action']}."
        return out

    def fairness_score(self, week: int) -> dict:
        rows = self.store.week_rows(week, self.current_week).to_dict("records")
        health: dict[str, list[float]] = {"head": [], "tail": []}
        for r in rows:
            if r["zone"] in health and r["ndvi"] == r["ndvi"]:
                health[r["zone"]].append(r["ndvi"] / REFERENCE_CURVE.get(r["crop_type"], _WHEAT)[week - 1])
        if not health["head"] or not health["tail"]:
            return {"fairness_score": None, "explanation": "Not enough clear readings this week."}
        ratio = statistics.mean(health["tail"]) / statistics.mean(health["head"])
        score = round(100 * min(1.0, ratio), 1)
        return {"fairness_score": score, "explanation": f"Tail crops are {score}% as healthy as head crops."}


def _schema(name: str, desc: str, props: dict) -> dict:
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": props, "required": list(props)}}


_WC = {"type": "string", "description": "Watercourse id, e.g. WC09"}
_WK = {"type": "integer", "minimum": 1, "maximum": 12}
TOOL_SCHEMAS = [
    _schema("get_week_data", "Raw observation row for one watercourse and week.", {"wc_id": _WC, "week": _WK}),
    _schema("anomaly_score", "Robust z-score of NDVI vs all other watercourses (higher = drier).",
            {"wc_id": _WC, "week": _WK}),
    _schema("check_rain", "Did heavy rain (>=25 mm) fall 1-2 weeks before?", {"wc_id": _WC, "week": _WK}),
    _schema("check_crop_type", "Compare NDVI with same-crop peers or a crop reference curve.",
            {"wc_id": _WC, "week": _WK}),
    _schema("check_soil_moisture", "Soil moisture after vs off the water turn.", {"wc_id": _WC, "week": _WK}),
    _schema("get_history", "Past actions for this watercourse and weeks flagged in a row.",
            {"wc_id": _WC, "week": _WK}),
    _schema("compute_confidence", "Deterministic confidence from evidence. Call last for each watercourse.",
            {"evidence": {"type": "object", "description": "Keys: z, soil_status, consecutive_flags, "
                          "rain_explains, crop_explains"}}),
    _schema("fairness_score", "Tail vs head crop health for a week, 0-100.", {"week": _WK}),
]
TOOL_SCHEMAS_BY_NAME = {s["name"]: s for s in TOOL_SCHEMAS}
