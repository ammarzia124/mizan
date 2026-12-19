"""Fake satellite data simulator. FROZEN after Prompt 1: never edit to improve scores."""
import hashlib
import json

import numpy as np
import pandas as pd

from app import config

ZONE_FACTOR = {"head": 1.05, "middle": 1.0, "tail": 0.93}
COLUMNS = ["week", "wc_id", "zone", "crop_type", "scheduled_water", "rainfall_mm",
           "cloud_flag", "ndvi", "soil_after_turn", "soil_off_turn"]


def zone_of(i: int) -> str:
    return "head" if i < 4 else ("middle" if i < 8 else "tail")


def wheat_curve(week: int) -> float:
    if week <= 8:
        return 0.30 + (0.78 - 0.30) * (week - 1) / 7
    return 0.78 - (0.78 - 0.70) * (week - 8) / 4


def assign_roles(rng: np.random.Generator) -> dict:
    tail = list(range(8, 12))
    sf = list(rng.choice(tail, size=2, replace=False))
    rest = [i for i in range(12) if i not in sf]
    sf.append(int(rng.choice(rest)))
    rest = [i for i in rest if i not in sf]
    rain, crop, tube = (int(x) for x in rng.choice(rest, size=3, replace=False))
    return {"shortfalls": [int(x) for x in sf], "rain": rain, "crop": crop, "tubewell": tube}


def simulate(seed: int) -> tuple[pd.DataFrame, dict]:
    rng = np.random.default_rng(seed)
    roles = assign_roles(rng)
    area = rng.uniform(80, 150, size=12).round(1)
    starts = {i: int(rng.integers(4, 8)) for i in roles["shortfalls"] + [roles["tubewell"]]}
    cut = {i: float(rng.uniform(0.4, 0.6)) for i in starts}
    rain_week = int(rng.integers(4, 10))
    rain_mm = float(rng.uniform(40, 70))
    rain_drop = float(rng.uniform(0.08, 0.15))
    soil_pass = rng.random(12) < 0.6

    rows, prev_ratio = [], {}
    for week in range(1, 13):
        for i in range(12):
            zone = zone_of(i)
            crop = "gram" if i == roles["crop"] else "wheat"
            sched = float(area[i])
            canal = sched * ZONE_FACTOR[zone] * rng.normal(1, 0.04)
            gw = 0.0
            if i in starts and week >= starts[i]:
                full = canal
                canal = full * cut[i]
                if i == roles["tubewell"]:
                    gw = 0.9 * (full - canal)
            ratio = (canal + gw) / sched
            eff = 0.3 * ratio + 0.7 * prev_ratio.get(i, ratio)
            prev_ratio[i] = ratio
            curve = wheat_curve(week) - (0.15 if crop == "gram" else 0.0)
            ndvi = curve * float(np.clip(0.55 + 0.45 * eff, 0.4, 1.05)) + rng.normal(0, 0.02)
            rain = float(rng.uniform(0, 8)) if rng.random() < 0.2 else 0.0
            if i == roles["rain"] and week == rain_week:
                rain = rain_mm
            if i == roles["rain"] and week == rain_week + 1:
                ndvi -= rain_drop
            cloud = rng.random() < 0.10
            after = off = None
            if soil_pass[week - 1]:
                after = (0.38 if canal >= 0.7 * sched else 0.15) + rng.normal(0, 0.04)
                off = (0.35 if gw > 0 else 0.12) + rng.normal(0, 0.04)
                if rain >= 40:
                    after, off = after + 0.15, off + 0.15
            rows.append({
                "week": week, "wc_id": config.WC_IDS[i], "zone": zone, "crop_type": crop,
                "scheduled_water": round(sched, 3), "rainfall_mm": round(rain, 3),
                "cloud_flag": int(cloud), "ndvi": None if cloud else round(ndvi, 3),
                "soil_after_turn": None if after is None else round(after, 3),
                "soil_off_turn": None if off is None else round(off, 3),
            })

    truth = {
        "shortfalls": [{"wc_id": config.WC_IDS[i], "start_week": starts[i]} for i in roles["shortfalls"]],
        "traps": [
            {"type": "rain", "wc_id": config.WC_IDS[roles["rain"]], "week": rain_week},
            {"type": "crop", "wc_id": config.WC_IDS[roles["crop"]], "week": None},
            {"type": "tubewell", "wc_id": config.WC_IDS[roles["tubewell"]],
             "week": starts[roles["tubewell"]]},
        ],
    }
    return pd.DataFrame(rows, columns=COLUMNS), truth


def write_seed(seed: int) -> None:
    df, truth = simulate(seed)
    out = config.seed_dir(seed)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "observations.csv", index=False, float_format="%.3f")
    (out / "ground_truth.json").write_text(json.dumps(truth, indent=2))


def simulator_hash() -> str:
    return hashlib.sha256(config.SIMULATOR_PATH.read_bytes()).hexdigest()


def main() -> None:
    for seed in config.ALL_SEEDS:
        write_seed(seed)
        print(f"seed {seed:03d}: written")
    config.FROZEN_HASH_PATH.write_text(simulator_hash() + "\n")
    print("freeze hash:", simulator_hash())


if __name__ == "__main__":
    main()
