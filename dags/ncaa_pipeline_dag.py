"""Optional: run the same pipeline on Airflow instead of GitHub Actions.

Each task calls the CLI, so the logic stays in one place and the DAG only
handles scheduling, retries and ordering. Set PIPELINE_HOME to the repo path.
"""
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

HOME = os.environ.get("PIPELINE_HOME", "/opt/pipeline")
SEASON = os.environ.get("NCAA_SEASON", "2025-26")

with DAG(
    dag_id="ncaa_results_pipeline",
    start_date=datetime(2026, 1, 1),
    schedule="0 11 * * *",  # daily, 11:00 UTC
    catchup=False,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=10)},
    tags=["ncaa"],
) as dag:
    ingest = BashOperator(task_id="ingest_latest", bash_command=f"cd {HOME} && python -m pipeline latest --season {SEASON}")
    transform = BashOperator(task_id="dbt_build", bash_command=f"cd {HOME} && python -m pipeline transform")
    ingest >> transform
