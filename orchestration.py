"""Run with dagster dev -f orchestration.py from the project root."""
import os
import subprocess
from pathlib import Path
from dagster import Definitions, ScheduleDefinition, asset, define_asset_job

ROOT = Path(__file__).resolve().parent
PYTHON = os.environ.get("ZONE_PYTHON","python")


def run(*args):
    subprocess.run([PYTHON,"-m",*args],cwd=ROOT,check=True)


@asset
def monthly_files():
    run("zoneshift.cli","download","--start","2024-01","--end","2025-12")


@asset(deps=[monthly_files])
def verified_sources():
    run("zoneshift.audit")


@asset(deps=[verified_sources])
def trip_warehouse():
    run("zoneshift.refresh","warehouse")


@asset(deps=[trip_warehouse])
def hourly_marts():
    run("zoneshift.refresh","marts")


@asset(deps=[hourly_marts])
def research_brief():
    run("zoneshift.refresh","report")


job = define_asset_job("monthly_study")
defs = Definitions(assets=[monthly_files,verified_sources,trip_warehouse,hourly_marts,research_brief],
                   jobs=[job],schedules=[ScheduleDefinition(job=job,cron_schedule="0 6 15 * *",
                                                           execution_timezone="America/New_York")])
