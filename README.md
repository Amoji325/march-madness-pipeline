# March Madness Data Pipeline

An ELT pipeline that turns 11 seasons of raw NCAA men's basketball game results
into tested, analysis-ready tables in a DuckDB warehouse.

```
GitHub (raw CSV snapshots)
   │  extract.py   find newest snapshot per season, download with retries
   ▼
quality checks     schema, row count, nulls, valid codes, no negative scores
   │  load.py      idempotent upsert into raw.game_results + raw.load_log
   ▼
DuckDB  raw ──► dbt staging (clean, typed) ──► dbt marts (fct_games, team_season_summary, dim_teams, home_court_by_season)
                                   ▲
                       15 dbt data tests run on every build
```

Runs on a daily schedule with GitHub Actions (`.github/workflows/pipeline.yml`).
An Airflow DAG that runs the same steps is in `dags/`.

## Data

Source: game results published by [lbenz730/NCAA_Hoops](https://github.com/lbenz730/NCAA_Hoops).
The source posts a full-season snapshot every few days, and each game appears twice
(once from each team's side).

| Layer | Table | Rows (2015-16 to 2025-26) |
|---|---|---|
| raw | `raw.game_results` | 125,474 |
| staging | `stg_game_results` (played games only) | 122,704 |
| mart | `fct_games` (one row per game) | 63,224 |
| mart | `team_season_summary` | 3,918 |
| mart | `dim_teams` | 392 |
| mart | `home_court_by_season` | 11 |

## What the data shows

`home_court_by_season` measures home-court advantage across 52,542 Division I games
played at one team's home arena:

- Home teams won **64.7%** of games, by an average of **5.4 points**.
- The advantage dropped to its lowest level in **2020-21** (61.5%, +4.4), the season when
  most arenas had few or no fans, then returned to about 65% by 2022-23.

## Problems this handles

- **Schema drift.** The source used 4 different column layouts across seasons
  (renamed score columns, extra model columns, cancel/postpone flags added in 2020-21).
  `load.normalize()` maps all of them onto one schema and refuses anything unknown.
- **Duplicate games.** Each game is listed once per team. `fct_games` builds an
  order-independent key from season, date and the two team names, then keeps one row.
- **Reruns.** Every loaded file is recorded with its SHA-256 in `raw.load_log`,
  so running the pipeline twice loads nothing new. A newer snapshot of a season
  replaces that season's rows inside one transaction.
- **Bad data.** Quality checks run before anything is written. If a snapshot fails,
  the warehouse keeps its last good data and the run exits non-zero.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m pipeline backfill                  # load the 11 pinned seasons in seasons.json
python -m pipeline latest --season 2025-26   # find and load the newest snapshot
python -m pipeline transform                 # dbt build: models + tests
pytest -q                                    # unit tests
```

Query the result:

```bash
python -c "import duckdb; print(duckdb.connect('warehouse.duckdb').sql(\"select * from main_marts.team_season_summary where team='North Carolina' order by season\"))"
```

## Layout

```
pipeline/   extract.py, quality.py, load.py, cli.py
ncaa_dbt/   dbt project: staging + marts models, schema tests, custom tests
tests/      pytest unit tests (schema drift, idempotency, upserts, bad data)
dags/       optional Airflow DAG
seasons.json  pinned snapshot per season, for reproducible backfills
```
