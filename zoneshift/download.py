from __future__ import annotations

import csv
import hashlib
import urllib.request
from datetime import date
from pathlib import Path
import os

BASE = "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_{year}-{month:02d}.parquet"


def month_iter(start: str, end: str):
    sy, sm = map(int, start.split("-")); ey, em = map(int, end.split("-"))
    if (sy, sm) > (ey, em) or not (1 <= sm <= 12 and 1 <= em <= 12):
        raise ValueError("Date range must be valid YYYY-MM values with start <= end")
    y, m = sy, sm
    while (y, m) <= (ey, em):
        yield y, m
        y, m = (y + (m == 12), 1 if m == 12 else m + 1)


def download_range(start: str, end: str, root: Path) -> None:
    raw = root / "data" / "raw"; raw.mkdir(parents=True, exist_ok=True)
    lookup_path = root / "data" / "taxi_zone_lookup.csv"
    needs_lookup = not lookup_path.exists()
    if lookup_path.exists():
        try:
            with lookup_path.open(newline="", encoding="utf-8-sig") as f:
                needs_lookup = sum(1 for _ in csv.DictReader(f)) < 250
        except (OSError, csv.Error):
            needs_lookup = True
    if needs_lookup:
        url_lookup = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"
        with urllib.request.urlopen(url_lookup, timeout=60) as response, lookup_path.open("wb") as out:
            out.write(response.read())
    manifest_path = root / "data" / "manifest.csv"
    previous = {}
    if manifest_path.exists():
        with manifest_path.open(newline="",encoding="utf-8") as f:
            previous = {r["month"]: r for r in csv.DictReader(f)}
    rows = []
    for year, month in month_iter(start, end):
        url = BASE.format(year=year, month=month)
        target = raw / f"yellow_tripdata_{year}-{month:02d}.parquet"
        if not target.exists():
            print(f"Downloading {target.name}")
            request = urllib.request.Request(url, headers={"User-Agent": "ZoneShift research project"})
            partial = target.with_suffix(target.suffix + ".part")
            try:
                with urllib.request.urlopen(request, timeout=180) as response, partial.open("wb") as out:
                    while chunk := response.read(1024 * 1024): out.write(chunk)
                os.replace(partial, target)
            finally:
                if partial.exists(): partial.unlink()
        digest = hashlib.sha256()
        with target.open("rb") as stream:
            while chunk := stream.read(1024 * 1024): digest.update(chunk)
        sha = digest.hexdigest()
        key = f"{year}-{month:02d}"
        if key in previous:
            if previous[key]["sha256"] != sha:
                raise ValueError(f"Manifest mismatch for {key}. Inspect the changed file before accepting a revision.")
            rows.append(previous[key])
            continue
        rows.append({"month": f"{year}-{month:02d}", "file": target.relative_to(root).as_posix(),
                     "url": url, "bytes": target.stat().st_size, "sha256": sha,
                     "downloaded_at_utc": date.today().isoformat()})
    existing = {}
    if manifest_path.exists():
        with manifest_path.open(newline="", encoding="utf-8") as f:
            existing = {r["month"]: r for r in csv.DictReader(f)}
    existing.update({r["month"]: r for r in rows})
    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["month", "file", "url", "bytes", "sha256", "downloaded_at_utc"])
        writer.writeheader(); writer.writerows(existing[k] for k in sorted(existing))
    print(f"Manifest updated: {manifest_path}")
