import json

import pytest

from app import config, db
from app.confidence import compute_confidence
from app.store import FuturePeekError, Store, safe_read_csv
from app.tools import Tools


def truth(seed):
    return json.loads((config.seed_dir(seed) / "ground_truth.json").read_text())


def trap(seed, kind):
    return next(t for t in truth(seed)["traps"] if t["type"] == kind)


def test_store_blocks_future():
    s = Store(1)
    assert s.observations(3).week.max() == 3
    with pytest.raises(FuturePeekError):
        s.row("WC01", 5, up_to_week=4)
    t = Tools(s, "x", current_week=4)
    with pytest.raises(FuturePeekError):
        t.call("anomaly_score", {"wc_id": "WC01", "week": 5})


def test_store_refuses_answer_key():
    with pytest.raises(PermissionError):
        safe_read_csv(config.seed_dir(1) / "ground_truth.json")


def test_rain_trap_explained_seed1():
    t = trap(1, "rain")
    w = t["week"] + 1
    out = Tools(Store(1), "x", w).call("check_rain", {"wc_id": t["wc_id"], "week": w})
    assert out["rain_explains"] is True


def test_crop_trap_explained_seed1():
    t = trap(1, "crop")
    tools = Tools(Store(1), "x", 12)
    outs = [tools.check_crop_type(t["wc_id"], w) for w in range(3, 13)]
    clear = [o["crop_explains"] for o in outs if o["adjusted_z"] is not None]
    assert clear and all(clear)


def test_confidence_rules():
    hi = compute_confidence({"z": 3, "soil_status": "canal_missing", "consecutive_flags": 1})
    assert hi["recommended_action"] == "escalate" and hi["cause"] == "water_shortfall"
    rain = compute_confidence({"z": 3, "rain_explains": True})
    assert rain["recommended_action"] == "ignore"
    assert abs(sum(rain["cause_probabilities"].values()) - 1) < 1e-3


def test_history_counts_consecutive_flags(tmp_db):
    db.create_run("r", 1, "baseline", [])
    for w, a in [(1, "recheck"), (2, "ignore"), (3, "recheck"), (4, "escalate")]:
        db.save_decision("r", w, {"wc_id": "WC09", "action": a, "cause": "normal",
                                  "confidence": 0.5, "decided_by": "test"})
    assert db.get_history("r", "WC09", 5)["consecutive_flags"] == 2
    assert db.get_history("r", "WC09", 3)["consecutive_flags"] == 0
