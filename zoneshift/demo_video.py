from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


NAVY = "#153a4a"
TEAL = "#176b72"
INK = "#263943"
RED = "#9e3a2b"


def _slide(path: Path, title: str, subtitle: str, *, image: Path | None = None,
           lines: list[str] | None = None, alert: str | None = None) -> None:
    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor="white")
    fig.text(.06, .94, "ZONESHIFT  /  NYC TAXI POLICY ANALYSIS", fontsize=10, weight="bold", color=TEAL)
    fig.text(.06, .875, title, fontsize=24, weight="bold", color=NAVY)
    fig.text(.06, .82, subtitle, fontsize=12, color=INK)
    if image and image.exists():
        ax = fig.add_axes([.06, .10, .88, .66])
        ax.imshow(plt.imread(image), aspect="equal"); ax.axis("off")
    elif lines:
        y = .67
        for line in lines:
            fig.text(.10, y, line, fontsize=17 if y > .4 else 14, color=INK, va="top")
            y -= .12
    if alert:
        fig.text(.06, .07, alert, fontsize=12, weight="bold", color=RED,
                 bbox={"boxstyle": "round,pad=.55", "facecolor": "#fff1ed", "edgecolor": "#e7b5aa"})
    fig.text(.94, .035, "Source: NYC TLC | MTA | Open-Meteo", fontsize=8, color="#64777e", ha="right")
    fig.savefig(path, dpi=100, facecolor="white")
    plt.close(fig)


def build_demo_video(root: Path) -> Path | None:
    if shutil.which("ffmpeg") is None:
        return None
    out = root / "output"
    work = root / "tmp" / "demo_video"
    work.mkdir(parents=True, exist_ok=True)
    estimate = json.loads((out / "estimate.json").read_text(encoding="utf-8"))
    pretrend = json.loads((out / "pretrend_test.json").read_text(encoding="utf-8"))
    quality = json.loads((out / "quality.json").read_text(encoding="utf-8"))
    synthetic = quality.get("synthetic", False)
    robust = pd.read_csv(out / "robustness_results.csv")
    event = pd.read_csv(out / "event_study.csv")
    leads = event[event.month < -1]
    failed = int(((leads.lower > 0) | (leads.upper < 0)).sum())
    p = pretrend.get("p_value")
    ptext = f"{p:.2g}" if p is not None else "not estimable"
    near = robust[robust.specification.eq("Near-boundary Manhattan")].iloc[0]
    north = robust[robust.specification.eq("Northern Manhattan")].iloc[0]
    slides = work / "slides"; slides.mkdir(exist_ok=True)
    _slide(slides / "slide_00.png", "What changed after congestion pricing?",
           "SYNTHETIC DEMO ONLY" if synthetic else "A warehouse and cautious analysis of 89.9 million NYC yellow taxi records.",
           lines=["Policy start: January 5, 2025", "Study: 2024 compared with February-December 2025",
                  "Outcome: daily taxi-zone pickups", "January 2025 is held out as a transition month."],
           alert="Synthetic figures are not policy findings." if synthetic else "The estimates are observational and the diagnostics fail.")
    _slide(slides / "slide_01.png", "First, compare the daily trends",
           "Counts move together unevenly over time; the January transition is excluded.", image=out / "daily_trends.png")
    _slide(slides / "slide_02.png", "The map shows descriptive change by zone",
           "Raw 2024 vs February-December 2025 pickup changes; color scale is clipped at +/-50%.",
           image=out / "zone_map.png", alert="Synthetic map; not a policy finding." if synthetic else "This map is not a causal-effect map.")
    _slide(slides / "slide_03.png", "Checking trends before pricing began",
           f"Joint monthly lead test p={ptext}; {failed} of {len(leads)} lead intervals exclude zero.",
           image=out / "event_study.png")
    _slide(slides / "slide_04.png", "How the comparison group matters",
           "Synthetic pipeline demonstration." if synthetic else "The fitted estimates are not robust to the comparison group.",
           lines=[f"All other Manhattan controls: {estimate['percent_change']:+.1f}%",
                  f"Near-boundary controls: {near.percent_change:+.1f}%",
                  f"Northern Manhattan controls: {north.percent_change:+.1f}%",
                  "Conclusion: the current design cannot isolate a causal policy effect."],
           alert="Synthetic figures are not policy findings." if synthetic else "Report the estimate as inconclusive, not as the policy impact.")
    video = out / "ZoneShift_demo.mp4"
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-framerate", "1/7", "-start_number", "0",
               "-i", str(slides / "slide_%02d.png"), "-vf", "fps=30,format=yuv420p",
               "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-movflags", "+faststart", str(video)]
    subprocess.run(command, check=True, capture_output=True, text=True)
    return video
