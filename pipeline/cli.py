"""Command line entry point.

  python -m pipeline backfill            # load every season pinned in seasons.json
  python -m pipeline latest --season 2025-26   # find and load the newest snapshot
  python -m pipeline transform           # run dbt models and tests
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path

from . import extract, load
from .quality import QualityError

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("pipeline")


def _load_all(snaps, db, data_dir):
    con = load.connect(db)
    failed = False
    for snap in snaps:
        try:
            path = extract.download(snap, data_dir)
            result = load.load_snapshot(con, snap.season, path)
            log.info("%(season)s %(file)s: %(status)s (%(rows)s rows)", result)
        except QualityError as e:
            failed = True
            log.error("%s %s failed quality checks, not loaded: %s", snap.season, snap.name, e)
    total = con.execute("SELECT count(*) FROM raw.game_results").fetchone()[0]
    log.info("raw.game_results now has %s rows", total)
    con.close()
    return 1 if failed else 0


def transform(db: Path) -> int:
    """Run dbt models and tests against the warehouse (dbt build = run + test)."""
    env = {**os.environ, "DUCKDB_PATH": str(db.resolve())}
    cmd = ["dbt", "build", "--project-dir", str(ROOT / "ncaa_dbt"), "--profiles-dir", str(ROOT / "ncaa_dbt")]
    return subprocess.call(cmd, env=env)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="pipeline")
    p.add_argument("--db", type=Path, default=ROOT / "warehouse.duckdb")
    p.add_argument("--data-dir", type=Path, default=ROOT / "data")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backfill")
    b.add_argument("--manifest", type=Path, default=ROOT / "seasons.json")
    l = sub.add_parser("latest")
    l.add_argument("--season", required=True)
    l.add_argument("--ref", default="master")
    sub.add_parser("transform")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.cmd == "backfill":
        return _load_all(extract.from_manifest(args.manifest), args.db, args.data_dir)
    if args.cmd == "latest":
        return _load_all([extract.discover(args.season, ref=args.ref)], args.db, args.data_dir)
    return transform(args.db)


if __name__ == "__main__":
    sys.exit(main())
