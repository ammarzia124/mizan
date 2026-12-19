import pandas as pd

from app import config, simulator


def test_same_seed_same_output():
    a, ta = simulator.simulate(1)
    b, tb = simulator.simulate(1)
    pd.testing.assert_frame_equal(a, b)
    assert ta == tb


def test_files_have_144_rows_and_no_hidden_columns():
    for seed in config.ALL_SEEDS:
        df = pd.read_csv(config.seed_dir(seed) / "observations.csv")
        assert len(df) == 144
        assert list(df.columns) == simulator.COLUMNS


def test_written_file_matches_fresh_simulation(tmp_path):
    df, _ = simulator.simulate(1)
    p = tmp_path / "o.csv"
    df.to_csv(p, index=False, float_format="%.3f")
    assert p.read_text() == (config.seed_dir(1) / "observations.csv").read_text()


def test_roles_are_distinct_and_two_tail_shortfalls():
    for seed in config.ALL_SEEDS:
        _, t = simulator.simulate(seed)
        sf = [s["wc_id"] for s in t["shortfalls"]]
        traps = [x["wc_id"] for x in t["traps"]]
        assert len(set(sf + traps)) == 6
        assert sum(int(w[2:]) >= 9 for w in sf) >= 2


def test_freeze_hash_matches():
    assert config.FROZEN_HASH_PATH.read_text().strip() == simulator.simulator_hash()
