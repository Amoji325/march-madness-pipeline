"""Data quality checks that run on each snapshot BEFORE it is loaded.

If a check fails, the load is skipped and the warehouse keeps its last good data.
"""
from __future__ import annotations

import pandas as pd

EXPECTED_COLUMNS = [
    "year", "month", "day", "team", "opponent", "location",
    "teamscore", "oppscore", "canceled", "postponed", "OT", "D1",
]
VALID_LOCATIONS = {"H", "V", "N"}


class QualityError(Exception):
    pass


def check_snapshot(df: pd.DataFrame, min_rows: int = 1000) -> None:
    problems: list[str] = []

    missing = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing:
        raise QualityError(f"schema changed, missing columns: {missing}")

    if len(df) < min_rows:
        problems.append(f"only {len(df)} rows (expected at least {min_rows})")

    for col in ["year", "month", "day", "team", "opponent"]:
        n = int(df[col].isna().sum())
        if n:
            problems.append(f"{n} null values in {col}")

    bad_loc = set(df["location"].dropna().unique()) - VALID_LOCATIONS
    if bad_loc:
        problems.append(f"unexpected location codes: {sorted(bad_loc)}")

    played = df.dropna(subset=["teamscore", "oppscore"])
    if ((played["teamscore"] < 0) | (played["oppscore"] < 0)).any():
        problems.append("negative scores found")

    if problems:
        raise QualityError("; ".join(problems))
