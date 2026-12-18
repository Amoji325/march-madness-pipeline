"""Extract: find and download season snapshots of NCAA game results.

The source repo (lbenz730/NCAA_Hoops) publishes a full-season CSV of game results
every few days. Each file is a snapshot of the whole season so far, so the newest
file for a season contains every game played up to that date.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import requests

RAW_BASE = "https://raw.githubusercontent.com/{repo}/{ref}/3.0_Files/Results/{season}/{name}"
API_LIST = "https://api.github.com/repos/{repo}/contents/3.0_Files/Results/{season}"
DATED = re.compile(r"NCAA_Hoops_Results_(\d+)_(\d+)_(\d+)\.csv$")


@dataclass(frozen=True)
class Snapshot:
    season: str  # e.g. "2024-25"
    name: str    # file name in the source repo
    url: str


def snapshot_date_key(name: str) -> tuple[int, int, int]:
    """Sort key for a snapshot file name. 'Final' files sort after every dated file."""
    m = DATED.search(name)
    if m:
        month, day, year = (int(x) for x in m.groups())
        return (year, month, day)
    if "Final" in name:
        return (9999, 12, 31)
    return (0, 0, 0)


def latest_snapshot(names: list[str]) -> str:
    csvs = [n for n in names if n.endswith(".csv")]
    if not csvs:
        raise ValueError("no CSV snapshots found")
    return max(csvs, key=snapshot_date_key)


def discover(season: str, repo: str = "lbenz730/NCAA_Hoops", ref: str = "master",
             session: requests.Session | None = None) -> Snapshot:
    """Ask the GitHub API which snapshots exist for a season and return the newest one."""
    s = session or requests.Session()
    resp = s.get(API_LIST.format(repo=repo, season=season), params={"ref": ref}, timeout=30)
    resp.raise_for_status()
    name = latest_snapshot([item["name"] for item in resp.json()])
    return Snapshot(season, name, RAW_BASE.format(repo=repo, ref=ref, season=season, name=name))


def from_manifest(path: Path) -> list[Snapshot]:
    """Pinned snapshots for a reproducible historical backfill."""
    m = json.loads(Path(path).read_text())
    return [
        Snapshot(season, name, RAW_BASE.format(repo=m["repo"], ref=m["ref"], season=season, name=name))
        for season, name in m["snapshots"].items()
    ]


def download(snap: Snapshot, dest_dir: Path, session: requests.Session | None = None) -> Path:
    """Download a snapshot to dest_dir/<season>/<name>. Skips files already on disk."""
    dest = Path(dest_dir) / snap.season / snap.name
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    s = session or requests.Session()
    for attempt in range(3):  # simple retry for flaky network
        try:
            resp = s.get(snap.url, timeout=60)
            resp.raise_for_status()
            break
        except requests.RequestException:
            if attempt == 2:
                raise
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(resp.content)
    tmp.rename(dest)  # atomic: a half-written file never looks complete
    return dest
