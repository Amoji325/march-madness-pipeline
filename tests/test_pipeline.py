from pathlib import Path

import pandas as pd
import pytest

from pipeline import extract, load
from pipeline.quality import QualityError, check_snapshot

NEW_HEADER = "year,month,day,team,opponent,location,teamscore,oppscore,canceled,postponed,OT,D1\n"
OLD_HEADER = "date,team,opponent,location,team_score,opp_score,year,month,day,D1,OT,extra_col\n"


def write_csv(tmp_path: Path, name: str, header: str, rows: list[str]) -> Path:
    p = tmp_path / name
    p.write_text(header + "\n".join(rows) + "\n")
    return p


def new_rows(n: int, score: int = 70) -> list[str]:
    return [f"2025,1,{(i % 28) + 1},Team{i},Opp{i},H,{score},60,FALSE,FALSE,NA,2" for i in range(n)]


# ---------- extract ----------

def test_latest_snapshot_picks_newest_date_not_alphabetical():
    names = ["NCAA_Hoops_Results_3_9_2025.csv", "NCAA_Hoops_Results_3_26_2025.csv",
             "NCAA_Hoops_Results_12_31_2024.csv", ".DS_Store"]
    assert extract.latest_snapshot(names) == "NCAA_Hoops_Results_3_26_2025.csv"


def test_final_file_beats_dated_files():
    names = ["NCAA_Hoops_Results_4_8_2019.csv", "2019_Final.csv"]
    assert extract.latest_snapshot(names) == "2019_Final.csv"


def test_manifest_builds_pinned_urls():
    snaps = extract.from_manifest(Path(__file__).parent.parent / "seasons.json")
    assert len(snaps) == 11
    assert all(s.url.startswith("https://raw.githubusercontent.com/") for s in snaps)


# ---------- normalize + quality ----------

def test_old_schema_is_normalized(tmp_path):
    p = write_csv(tmp_path, "old.csv", OLD_HEADER,
                  ["2019-01-05,Duke,UNC,V,80,75,2019,1,5,2,NA,x"])
    df = load.read_snapshot(p)
    assert list(df.columns) == load.CANONICAL
    assert df.loc[0, "teamscore"] == 80
    assert df.loc[0, "canceled"] == False  # noqa: E712 (flag added for old seasons)


def test_unknown_schema_raises(tmp_path):
    p = write_csv(tmp_path, "bad.csv", "year,team\n", ["2025,Duke"])
    with pytest.raises(QualityError):
        load.read_snapshot(p)


def test_quality_rejects_negative_scores():
    df = pd.DataFrame([{"year": 2025, "month": 1, "day": 1, "team": "A", "opponent": "B",
                        "location": "H", "teamscore": -5, "oppscore": 60, "canceled": False,
                        "postponed": False, "OT": None, "D1": 2}])
    with pytest.raises(QualityError, match="negative"):
        check_snapshot(df, min_rows=1)


def test_quality_rejects_too_few_rows():
    df = pd.DataFrame(columns=load.CANONICAL)
    with pytest.raises(QualityError, match="rows"):
        check_snapshot(df, min_rows=10)


# ---------- load ----------

def test_load_is_idempotent(tmp_path):
    con = load.connect(tmp_path / "w.duckdb")
    p = write_csv(tmp_path, "s1.csv", NEW_HEADER, new_rows(20))
    first = load.load_snapshot(con, "2024-25", p, min_rows=1)
    second = load.load_snapshot(con, "2024-25", p, min_rows=1)
    assert first["status"] == "loaded"
    assert second["status"].startswith("skipped")
    assert con.execute("select count(*) from raw.game_results").fetchone()[0] == 20


def test_newer_snapshot_replaces_season(tmp_path):
    con = load.connect(tmp_path / "w.duckdb")
    load.load_snapshot(con, "2024-25", write_csv(tmp_path, "a.csv", NEW_HEADER, new_rows(20)), min_rows=1)
    load.load_snapshot(con, "2024-25", write_csv(tmp_path, "b.csv", NEW_HEADER, new_rows(25, score=71)), min_rows=1)
    rows = con.execute("select count(*), min(teamscore) from raw.game_results").fetchone()
    assert rows == (25, 71)  # no leftovers from the older snapshot


def test_bad_snapshot_leaves_warehouse_untouched(tmp_path):
    con = load.connect(tmp_path / "w.duckdb")
    load.load_snapshot(con, "2024-25", write_csv(tmp_path, "good.csv", NEW_HEADER, new_rows(20)), min_rows=1)
    bad = write_csv(tmp_path, "bad.csv", NEW_HEADER, new_rows(20, score=-1))
    with pytest.raises(QualityError):
        load.load_snapshot(con, "2024-25", bad, min_rows=1)
    assert con.execute("select count(*), min(teamscore) from raw.game_results").fetchone() == (20, 70)
