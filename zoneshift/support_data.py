from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from pathlib import Path

import pandas as pd

WEATHER_URL = (
    "https://archive-api.open-meteo.com/v1/archive?latitude=40.7128&longitude=-74.0060"
    "&start_date=2024-01-01&end_date=2025-12-31"
    "&daily=temperature_2m_mean,precipitation_sum,snowfall_sum&timezone=America%2FNew_York"
)
ZONES_URL = "https://data.cityofnewyork.us/resource/8meu-9t5y.geojson?$limit=500"


def _download(url: str, target: Path, timeout: int = 90) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "ZoneShift research project"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, temp.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
        os.replace(temp, target)
    finally:
        if temp.exists():
            temp.unlink()


def ensure_support_data(root: Path) -> dict:
    data_dir = root / "data"
    weather_csv = data_dir / "weather_daily.csv"
    geojson_path = data_dir / "taxi_zones.geojson"

    if not weather_csv.exists():
        req = urllib.request.Request(WEATHER_URL, headers={"User-Agent": "ZoneShift research project"})
        with urllib.request.urlopen(req, timeout=90) as response:
            payload = json.load(response)
        daily = payload["daily"]
        df = pd.DataFrame({"trip_date": daily["time"],
                           "temperature_2m_mean_c": daily["temperature_2m_mean"],
                           "precipitation_sum_mm": daily["precipitation_sum"],
                           "snowfall_sum_cm": daily["snowfall_sum"]})
        df.to_csv(weather_csv, index=False)
    else:
        df = pd.read_csv(weather_csv)
    if len(df) < 700 or not {"trip_date", "temperature_2m_mean_c", "precipitation_sum_mm", "snowfall_sum_cm"} <= set(df.columns):
        raise ValueError("Weather file is incomplete or does not meet the daily data contract")

    if not geojson_path.exists():
        _download(ZONES_URL, geojson_path)
    geo = json.loads(geojson_path.read_text(encoding="utf-8"))
    if geo.get("type") != "FeatureCollection" or len(geo.get("features", [])) < 250:
        raise ValueError("Taxi-zone GeoJSON contract failed; expected at least 250 zone features")

    result = {}
    for label, path, url in [("weather", weather_csv, WEATHER_URL), ("taxi_zones", geojson_path, ZONES_URL)]:
        result[label] = {"path": str(path.relative_to(root)), "source_url": url,
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
    (data_dir / "support_manifest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
