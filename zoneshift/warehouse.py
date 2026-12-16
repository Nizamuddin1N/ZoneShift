from __future__ import annotations

from pathlib import Path
import duckdb
import re
import pyarrow.parquet as pq
import csv
import hashlib
import json
import os
from zoneshift.quality import check_source_columns

SQL = r"""
CREATE OR REPLACE TABLE trips AS
SELECT * FROM read_parquet(?, union_by_name=true, filename=true)
;
CREATE OR REPLACE TABLE stg_trips AS
SELECT
  try_cast(tpep_pickup_datetime AS TIMESTAMP) AS pickup_at,
  try_cast(tpep_dropoff_datetime AS TIMESTAMP) AS dropoff_at,
  try_cast(PULocationID AS INTEGER) AS pickup_zone,
  try_cast(DOLocationID AS INTEGER) AS dropoff_zone,
  try_cast(fare_amount AS DOUBLE) AS fare_amount,
  try_cast(tip_amount AS DOUBLE) AS tip_amount,
  try_cast(trip_distance AS DOUBLE) AS trip_distance,
  try_cast(cbd_congestion_fee AS DOUBLE) AS congestion_fee
FROM trips
;
CREATE OR REPLACE TABLE clean_trips AS
SELECT *, CAST(pickup_at AS DATE) AS trip_date,
       date_diff('minute', pickup_at, dropoff_at) AS duration_min,
       (pickup_zone IN (SELECT unnest(?))) OR (dropoff_zone IN (SELECT unnest(?))) AS touches_crz
FROM stg_trips
WHERE pickup_at IS NOT NULL AND dropoff_at IS NOT NULL
  AND dropoff_at >= pickup_at
  AND pickup_at >= TIMESTAMP '2024-01-01' AND pickup_at < TIMESTAMP '2026-01-01'
  AND trip_distance BETWEEN 0 AND 250
  AND fare_amount BETWEEN 0 AND 1000
  AND pickup_zone BETWEEN 1 AND 263 AND dropoff_zone BETWEEN 1 AND 263
  AND date_diff('minute', pickup_at, dropoff_at) BETWEEN 1 AND 1440
;
CREATE OR REPLACE TABLE mart_zone_day AS
SELECT pickup_zone AS zone_id, trip_date, count(*)::BIGINT AS trips,
       avg(fare_amount) AS avg_fare, avg(tip_amount) AS avg_tip,
       avg(trip_distance) AS avg_distance,
       avg(trip_distance / nullif(duration_min / 60.0, 0)) AS avg_speed_mph
FROM clean_trips
GROUP BY 1, 2
;
CREATE OR REPLACE TABLE mart_daily_quality AS
SELECT trip_date, count(*) AS valid_rows,
       count(*) FILTER (WHERE congestion_fee IS NOT NULL AND congestion_fee > 0) AS fee_positive_rows,
       count(*) FILTER (WHERE touches_crz) AS trips_touching_crz
FROM clean_trips GROUP BY 1
;
"""


def warehouse_signature(root: Path, zone_ids: list[int], source_dir: Path) -> str:
    manifest = root / "data" / "manifest.csv"
    if source_dir == root / "data" / "raw" and manifest.exists():
        with manifest.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        entries = [(r["month"], r["sha256"], int(r["bytes"])) for r in rows]
        actual = sorted(p.name for p in source_dir.glob("yellow_tripdata_*.parquet"))
        expected = sorted(Path(r["file"]).name for r in rows)
        if actual != expected:
            return "source-file-set-mismatch"
    else:
        entries = [(p.name, p.stat().st_size) for p in sorted(source_dir.glob("yellow_tripdata_*.parquet"))]
    implementation = hashlib.sha256(Path(__file__).read_bytes() + Path(__file__).with_name("quality.py").read_bytes()).hexdigest()
    payload = json.dumps({"files": entries, "zone_ids": sorted(zone_ids), "warehouse_code": implementation}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_cached_warehouse(root: Path, zone_ids: list[int], source_dir: Path) -> dict | None:
    state_path = root / "data" / "warehouse_state.json"
    dbpath = root / "data" / "zoneshift.duckdb"
    if not state_path.exists() or not dbpath.exists():
        return None
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state.get("signature") != warehouse_signature(root, zone_ids, source_dir):
        return None
    con = duckdb.connect(str(dbpath))
    try:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        required = {"raw_union", "stg_trips", "clean_trips", "mart_zone_day", "mart_daily_quality", "quality_by_reason"}
        if not required.issubset(tables):
            con.close(); return None
        counts = {name: con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                  for name in ["raw_union", "stg_trips", "clean_trips", "mart_zone_day"]}
        return {"counts": counts,
                "mart": con.execute("SELECT * FROM mart_zone_day ORDER BY trip_date, zone_id").df(),
                "quality": con.execute("SELECT * FROM mart_daily_quality ORDER BY trip_date").df(),
                "reason_counts": con.execute("SELECT * FROM quality_by_reason ORDER BY reason").df(),
                "contract_issues": state.get("contract_issues", []), "connection": con}
    except Exception:
        con.close()
        return None


def build_warehouse(root: Path, zone_ids: list[int], input_dir: Path | None = None) -> dict:
    source_dir = input_dir or (root / "data" / "raw")
    files = sorted(source_dir.glob("yellow_tripdata_*.parquet"))
    if not files:
        raise FileNotFoundError("No TLC Parquet files found in data/raw. Run the download command first.")
    dbpath = root / "data" / "zoneshift.duckdb"; dbpath.parent.mkdir(exist_ok=True)
    con = duckdb.connect(str(dbpath))
    try:
        contract = []
        for path in files:
            if "demo" in path.name:
                continue
            year_match = re.search(r"(20\d{2})-\d{2}", path.name)
            year = int(year_match.group(1)) if year_match else 0
            issues = check_source_columns(set(pq.ParquetFile(path).schema.names), year)
            if issues:
                contract.append({"file": path.name, "issues": issues})
                if any(message.startswith("Missing required") for message in issues):
                    raise ValueError(f"Source contract failed for {path.name}: {'; '.join(issues)}")
        # Project only contract fields; full TLC source tables are wider and much larger.
        con.execute("CREATE OR REPLACE TABLE raw_union AS SELECT "
                    "tpep_pickup_datetime, tpep_dropoff_datetime, PULocationID, DOLocationID, "
                    "fare_amount, tip_amount, trip_distance, cbd_congestion_fee "
                    "FROM read_parquet(?, union_by_name=true)",
                    [[str(p) for p in files]])
        con.execute("CREATE OR REPLACE TABLE stg_trips AS SELECT "
                    "try_cast(tpep_pickup_datetime AS TIMESTAMP) pickup_at, "
                    "try_cast(tpep_dropoff_datetime AS TIMESTAMP) dropoff_at, "
                    "try_cast(PULocationID AS INTEGER) pickup_zone, try_cast(DOLocationID AS INTEGER) dropoff_zone, "
                    "try_cast(fare_amount AS DOUBLE) fare_amount, try_cast(tip_amount AS DOUBLE) tip_amount, "
                    "try_cast(trip_distance AS DOUBLE) trip_distance, try_cast(cbd_congestion_fee AS DOUBLE) congestion_fee "
                    "FROM raw_union")
        con.execute("CREATE OR REPLACE TABLE clean_trips AS SELECT *, CAST(pickup_at AS DATE) trip_date, "
                    "date_diff('minute', pickup_at, dropoff_at) duration_min, "
                    "(pickup_zone IN (SELECT unnest(?)) OR dropoff_zone IN (SELECT unnest(?))) touches_crz "
                    "FROM stg_trips WHERE pickup_at IS NOT NULL AND dropoff_at >= pickup_at "
                    "AND pickup_at >= TIMESTAMP '2024-01-01' AND pickup_at < TIMESTAMP '2026-01-01' "
                    "AND trip_distance BETWEEN 0 AND 250 AND fare_amount BETWEEN 0 AND 1000 "
                    "AND pickup_zone BETWEEN 1 AND 263 AND dropoff_zone BETWEEN 1 AND 263 "
                    "AND date_diff('minute', pickup_at, dropoff_at) BETWEEN 1 AND 1440",
                    [zone_ids, zone_ids])
        con.execute("CREATE OR REPLACE TABLE mart_zone_day AS SELECT pickup_zone zone_id, trip_date, "
                    "count(*)::BIGINT trips, avg(fare_amount) avg_fare, avg(tip_amount) avg_tip, "
                    "avg(trip_distance) avg_distance, avg(trip_distance / nullif(duration_min / 60.0,0)) avg_speed_mph "
                    "FROM clean_trips GROUP BY 1,2")
        con.execute("CREATE OR REPLACE TABLE mart_daily_quality AS SELECT trip_date, count(*) valid_rows, "
                    "count(*) FILTER(WHERE congestion_fee IS NOT NULL AND congestion_fee > 0) fee_positive_rows, "
                    "count(*) FILTER(WHERE touches_crz) trips_touching_crz, "
                    "count(*) FILTER(WHERE touches_crz AND congestion_fee > 0) touching_crz_fee_positive "
                    "FROM clean_trips GROUP BY 1")
        con.execute("""CREATE OR REPLACE TABLE quality_by_reason AS
                    SELECT CASE
                      WHEN pickup_at IS NULL OR dropoff_at IS NULL THEN 'null_timestamp'
                      WHEN dropoff_at < pickup_at THEN 'dropoff_before_pickup'
                      WHEN pickup_at < TIMESTAMP '2024-01-01' OR pickup_at >= TIMESTAMP '2026-01-01' THEN 'outside_date_range'
                      WHEN trip_distance IS NULL OR trip_distance NOT BETWEEN 0 AND 250 THEN 'invalid_distance'
                      WHEN fare_amount IS NULL OR fare_amount NOT BETWEEN 0 AND 1000 THEN 'invalid_fare'
                      WHEN pickup_zone IS NULL OR dropoff_zone IS NULL OR pickup_zone NOT BETWEEN 1 AND 263 OR dropoff_zone NOT BETWEEN 1 AND 263 THEN 'invalid_zone'
                      WHEN date_diff('minute', pickup_at, dropoff_at) NOT BETWEEN 1 AND 1440 THEN 'invalid_duration'
                      ELSE 'retained' END AS reason, count(*)::BIGINT AS rows
                    FROM stg_trips GROUP BY 1""")
        counts = {name: con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                  for name in ["raw_union", "stg_trips", "clean_trips", "mart_zone_day"]}
        mart = con.execute("SELECT * FROM mart_zone_day ORDER BY trip_date, zone_id").df()
        quality = con.execute("SELECT * FROM mart_daily_quality ORDER BY trip_date").df()
        reason_counts = con.execute("SELECT * FROM quality_by_reason ORDER BY reason").df()
        state_path = root / "data" / "warehouse_state.json"
        state_path.write_text(json.dumps({"signature": warehouse_signature(root, zone_ids, source_dir),
                                          "contract_issues": contract}, indent=2), encoding="utf-8")
        return {"counts": counts, "mart": mart, "quality": quality, "reason_counts": reason_counts,
                "contract_issues": contract, "connection": con}
    except Exception:
        con.close(); raise
