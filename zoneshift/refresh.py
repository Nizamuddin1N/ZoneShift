import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def warehouse():
    from zoneshift.warehouse import load_cached_warehouse, build_warehouse
    ids=json.loads((ROOT/'config/crz_zone_ids.json').read_text())['zone_ids']
    raw=ROOT/'data/raw'
    result=load_cached_warehouse(ROOT,ids,raw) or build_warehouse(ROOT,ids,raw)
    result['connection'].close()


def marts():
    from zoneshift.segments import export
    dbt=ROOT/'.tools'/('Scripts/dbt.exe' if os.name=='nt' else 'bin/dbt')
    subprocess.run([str(dbt) if dbt.exists() else 'dbt','build','--project-dir','dbt_project',
                    '--profiles-dir','dbt_project'],cwd=ROOT,check=True)
    export(ROOT)


def report():
    from zoneshift.pipeline import run_pipeline
    run_pipeline(ROOT)


def full():
    from zoneshift.audit import audit
    from zoneshift.download import download_range
    download_range('2024-01','2025-12',ROOT)
    audit(ROOT)
    warehouse()
    marts()
    report()


if __name__=='__main__':
    {'warehouse':warehouse,'marts':marts,'report':report,'full':full}[sys.argv[1]]()
