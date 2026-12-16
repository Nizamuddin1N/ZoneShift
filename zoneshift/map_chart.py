from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
from matplotlib.colors import TwoSlopeNorm
import pandas as pd


def save_zone_map(geojson_path: Path, effects_path: Path, destination: Path) -> None:
    geo = json.loads(geojson_path.read_text(encoding="utf-8"))
    effects = pd.read_csv(effects_path)
    by_id = {str(int(r.zone_id)): r for r in effects.itertuples()}
    limit = 50.0
    norm = TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit)
    cmap = plt.get_cmap("RdBu_r")
    fig, ax = plt.subplots(figsize=(10, 8), facecolor="white")
    for feature in geo["features"]:
        props = feature.get("properties", {})
        location = str(props.get("locationid", ""))
        row = by_id.get(location)
        value = float(row.observed_pct_change) if row is not None else None
        if value is None or pd.isna(value):
            face = "#edf0f1"
        else:
            face = cmap(norm(max(-limit, min(limit, value))))
        geom = feature.get("geometry") or {}
        coords = geom.get("coordinates", [])
        polygons = [coords] if geom.get("type") == "Polygon" else coords if geom.get("type") == "MultiPolygon" else []
        for polygon in polygons:
            if not polygon:
                continue
            patch = Polygon(polygon[0], closed=True, facecolor=face,
                            edgecolor="#71818a", linewidth=.32, zorder=2)
            ax.add_patch(patch)
            if row is not None and int(row.treated) == 1:
                patch.set_edgecolor("#6b2635"); patch.set_linewidth(.72)
    ax.set_xlim(-74.06, -73.88); ax.set_ylim(40.67, 40.90)
    ax.set_aspect("equal", adjustable="box")
    ax.set_axis_off()
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap); sm.set_array([])
    cb = fig.colorbar(sm, ax=ax, fraction=.035, pad=.02)
    cb.set_label("Observed pickup change (%)", fontsize=10)
    cb.ax.tick_params(labelsize=8)
    fig.suptitle("Yellow taxi pickups by zone: 2024 vs Feb-Dec 2025", fontsize=15, fontweight="bold", y=.96)
    fig.text(.5, .035, "Descriptive before/after change only, not causal. Colors are clipped at +/-50%; dark outlines mark MTA treatment zones.",
             ha="center", fontsize=8.5, color="#4e5b60")
    fig.tight_layout(rect=(0, .06, 1, .93))
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, dpi=170, bbox_inches="tight")
    plt.close(fig)
