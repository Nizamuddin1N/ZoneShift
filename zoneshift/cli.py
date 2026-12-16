from __future__ import annotations

import argparse
from pathlib import Path

from zoneshift.pipeline import run_pipeline
from zoneshift.download import download_range
from zoneshift.synthetic import create_demo_data


def main() -> None:
    parser = argparse.ArgumentParser(prog="zoneshift")
    sub = parser.add_subparsers(dest="command", required=True)
    dl = sub.add_parser("download", help="Download TLC yellow taxi monthly Parquet files")
    dl.add_argument("--start", required=True, help="YYYY-MM")
    dl.add_argument("--end", required=True, help="YYYY-MM")
    sub.add_parser("run", help="Build warehouse and analysis from data/raw")
    sub.add_parser("demo", help="Generate synthetic data and run the full pipeline")
    sub.add_parser("clean", help="Remove generated database and output files")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.command == "download":
        download_range(args.start, args.end, root)
    elif args.command == "run":
        from zoneshift.refresh import full
        full()
    elif args.command == "demo":
        import shutil
        demo = root / "tmp" / "synthetic"
        for folder in ("config","data"):
            (demo/folder).mkdir(parents=True,exist_ok=True)
        for name in ("config/crz_zone_ids.json","data/weather_daily.csv","data/taxi_zones.geojson"):
            if (root/name).exists():
                shutil.copyfile(root/name,demo/name)
        root = demo
        create_demo_data(root)
        run_pipeline(root, synthetic=True)
    else:
        import shutil
        for p in (root / "output",):
            if p.exists():
                shutil.rmtree(p)
        (root / "data").mkdir(exist_ok=True)
        db = root / "data" / "zoneshift.duckdb"
        if db.exists(): db.unlink()


if __name__ == "__main__":
    main()
