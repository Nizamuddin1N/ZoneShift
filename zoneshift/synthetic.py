from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd


def create_demo_data(root: Path) -> None:
    """Create aggregate trip rows with a known post-period treatment effect."""
    rng = np.random.default_rng(41)
    dates = pd.date_range("2024-01-01", "2025-06-30", freq="D")
    treated = [4, 12, 13, 45, 48, 50]
    controls = [120, 236, 238, 239, 243, 244]
    out = []
    for zone in treated + controls:
        is_treated = zone in treated
        baseline = 84 if is_treated else 78
        for d in dates:
            post = d >= pd.Timestamp("2025-02-01")
            seasonal = 1 + .12 * np.sin(d.dayofyear * 2 * np.pi / 365) + .04 * (d.dayofweek >= 5)
            effect = .82 if is_treated and post else 1
            n = max(1, int(rng.poisson(baseline * seasonal * effect)))
            for _ in range(n):
                t = pd.Timestamp(d) + pd.Timedelta(hours=int(rng.integers(5, 23)))
                out.append((t, t + pd.Timedelta(minutes=int(rng.integers(5, 50))),
                            zone, int(rng.choice(controls if is_treated else treated)),
                            round(float(rng.uniform(7, 50)), 2), round(float(rng.uniform(0, 12)), 2),
                            round(float(rng.uniform(.5, 9)), 2), float(is_treated and post) * .75))
    df = pd.DataFrame(out, columns=["tpep_pickup_datetime", "tpep_dropoff_datetime", "PULocationID",
                                    "DOLocationID", "fare_amount", "tip_amount", "trip_distance", "cbd_congestion_fee"])
    raw = root / "data" / "demo"; raw.mkdir(parents=True, exist_ok=True)
    df.to_parquet(raw / "yellow_tripdata_demo.parquet", index=False)
    zones = pd.DataFrame({"LocationID": treated + controls,
                          "Borough": ["Manhattan"] * (len(treated) + len(controls)),
                          "Zone": [f"Demo zone {i}" for i in treated + controls],
                          "service_zone": ["Yellow Zone"] * (len(treated) + len(controls))})
    zones.to_csv(root / "data" / "demo_zone_lookup.csv", index=False)
