"""The ONLY way agent code reads data: observations.csv, never the future, never the answer key."""
from pathlib import Path

import pandas as pd

from app import config


class FuturePeekError(Exception):
    pass


def safe_read_csv(path: Path) -> pd.DataFrame:
    if "ground_truth" in str(path):
        raise PermissionError("The agent may not read the answer key.")
    return pd.read_csv(path)


class Store:
    def __init__(self, seed: int):
        self.seed = seed
        self._df = safe_read_csv(config.seed_dir(seed) / "observations.csv")

    @staticmethod
    def _check(week: int, up_to_week: int) -> None:
        if week > up_to_week:
            raise FuturePeekError(f"week {week} is after current week {up_to_week}")

    def observations(self, up_to_week: int) -> pd.DataFrame:
        return self._df[self._df.week <= up_to_week].copy()

    def week_rows(self, week: int, up_to_week: int) -> pd.DataFrame:
        self._check(week, up_to_week)
        return self._df[self._df.week == week].copy()

    def row(self, wc_id: str, week: int, up_to_week: int) -> dict | None:
        self._check(week, up_to_week)
        r = self._df[(self._df.week == week) & (self._df.wc_id == wc_id)]
        if r.empty:
            return None
        return {k: (None if pd.isna(v) else v) for k, v in r.iloc[0].to_dict().items()}

    def series(self, wc_id: str, column: str, up_to_week: int) -> list:
        r = self._df[(self._df.wc_id == wc_id) & (self._df.week <= up_to_week)].sort_values("week")
        return [None if pd.isna(v) else float(v) for v in r[column]]

    def watercourses(self) -> list[dict]:
        first = self._df[self._df.week == 1]
        return first[["wc_id", "zone", "crop_type"]].to_dict("records")
