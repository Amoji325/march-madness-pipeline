"""Load: write snapshots into the raw layer of a DuckDB warehouse.

Two guarantees:
  * Idempotent: loading the same snapshot twice changes nothing (checked by file hash).
  * Upsert: a newer snapshot of the same season replaces that season's rows, so games
    that were rescheduled or corrected in the source don't linger as duplicates.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from .quality import QualityError, check_snapshot

SCHEMA = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.game_results (
    season      VARCHAR NOT NULL,
    year        INTEGER,
    month       INTEGER,
    day         INTEGER,
    team        VARCHAR NOT NULL,
    opponent    VARCHAR NOT NULL,
    location    VARCHAR,
    teamscore   INTEGER,
    oppscore    INTEGER,
    canceled    BOOLEAN,
    postponed   BOOLEAN,
    ot          VARCHAR,
    d1          INTEGER,
    source_file VARCHAR NOT NULL,
    loaded_at   TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS raw.load_log (
    season      VARCHAR NOT NULL,
    source_file VARCHAR NOT NULL,
    sha256      VARCHAR NOT NULL,
    row_count   INTEGER NOT NULL,
    loaded_at   TIMESTAMP NOT NULL
);
"""


def connect(db_path: str | Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(db_path))
    con.execute(SCHEMA)
    return con


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# The source changed its column layout several times between seasons.
# Map every known variant onto one schema.
RENAMES = {"team_score": "teamscore", "opp_score": "oppscore"}
CANONICAL = ["year", "month", "day", "team", "opponent", "location",
             "teamscore", "oppscore", "canceled", "postponed", "OT", "D1"]


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Rename drifted columns, add flags that older seasons lack, drop extras."""
    df = df.rename(columns=RENAMES)
    for flag in ["canceled", "postponed"]:
        if flag not in df.columns:
            df[flag] = False  # seasons before 2020-21 only list games that were played
    missing = [c for c in CANONICAL if c not in df.columns]
    if missing:
        raise QualityError(f"unknown schema, missing columns: {missing}")
    return df[CANONICAL].copy()


def read_snapshot(path: Path) -> pd.DataFrame:
    df = normalize(pd.read_csv(path, na_values=["NA"], keep_default_na=True))
    for col in ["canceled", "postponed"]:
        df[col] = df[col].map({True: True, False: False, "TRUE": True, "FALSE": False}).astype("boolean")
    for col in ["teamscore", "oppscore", "D1"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    df["OT"] = df["OT"].astype("string")
    return df


def load_snapshot(con: duckdb.DuckDBPyConnection, season: str, path: Path,
                  min_rows: int = 1000) -> dict:
    """Validate and load one snapshot. Returns a summary dict."""
    path = Path(path)
    digest = file_sha256(path)
    already = con.execute(
        "SELECT 1 FROM raw.load_log WHERE season = ? AND sha256 = ?", [season, digest]
    ).fetchone()
    if already:
        return {"season": season, "file": path.name, "status": "skipped (already loaded)", "rows": 0}

    df = read_snapshot(path)
    check_snapshot(df, min_rows=min_rows)  # raises QualityError -> nothing is written

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    df = df.rename(columns={"OT": "ot", "D1": "d1"})
    df.insert(0, "season", season)
    df["source_file"] = path.name
    df["loaded_at"] = now

    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DELETE FROM raw.game_results WHERE season = ?", [season])
        con.register("incoming", df)
        con.execute("INSERT INTO raw.game_results BY NAME SELECT * FROM incoming")
        con.unregister("incoming")
        con.execute(
            "INSERT INTO raw.load_log VALUES (?, ?, ?, ?, ?)",
            [season, path.name, digest, len(df), now],
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {"season": season, "file": path.name, "status": "loaded", "rows": len(df)}
