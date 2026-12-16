from __future__ import annotations

REQUIRED = {"tpep_pickup_datetime", "tpep_dropoff_datetime", "PULocationID", "DOLocationID",
            "fare_amount", "trip_distance"}


def check_source_columns(columns: set[str], year: int) -> list[str]:
    missing = sorted(REQUIRED - columns)
    issues = [f"Missing required columns: {', '.join(missing)}"] if missing else []
    if year >= 2025 and "cbd_congestion_fee" not in columns:
        issues.append("2025+ source lacks cbd_congestion_fee; review current TLC schema")
    return issues
