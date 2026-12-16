from __future__ import annotations

import json
from pathlib import Path
import pandas as pd

from zoneshift.analysis import prepare_panel, estimate_did, event_study, placebo_tests, save_plot, write_brief, zone_effects
from zoneshift.support_data import ensure_support_data
from zoneshift.pdf_report import build_pdf
from zoneshift.map_chart import save_zone_map
from zoneshift.warehouse import build_warehouse, load_cached_warehouse
from zoneshift.demo_video import build_demo_video


def run_pipeline(root: Path, synthetic: bool = False) -> None:
    config = json.loads((root / "config" / "crz_zone_ids.json").read_text(encoding="utf-8"))
    zone_ids = config["zone_ids"]
    support = ensure_support_data(root)
    weather = pd.read_csv(root / "data" / "weather_daily.csv")
    out = root / "output"; out.mkdir(exist_ok=True)
    source_dir = root / "data" / "demo" if synthetic else root / "data" / "raw"
    result = load_cached_warehouse(root, zone_ids, source_dir) or build_warehouse(root, zone_ids, source_dir)
    try:
        mart = result["mart"]
        lookup_path = root / "data" / ("demo_zone_lookup.csv" if synthetic else "taxi_zone_lookup.csv")
        if lookup_path.exists():
            lookup = pd.read_csv(lookup_path)
            manhattan = set(lookup.loc[lookup.Borough.eq("Manhattan"), "LocationID"].astype(int))
            manhattan |= set(zone_ids)
            mart = mart[mart.zone_id.isin(manhattan)]
        panel = prepare_panel(mart, zone_ids, weather)
        estimate_unadjusted = estimate_did(panel, controls=False)
        estimate = estimate_did(panel, controls=True)
        event = event_study(panel)
        placebo = placebo_tests(panel, controls=True)
        pretrend_test = event.attrs.get("pretrend_joint_test", {})
        robustness = [{"specification": "All other Manhattan zones (weather/holiday adjusted)", **estimate}]
        robustness_specs = config.get("robustness_control_zone_ids", {})
        robustness_labels = {"near_boundary_manhattan": "Near-boundary Manhattan",
                             "northern_manhattan": "Northern Manhattan"}
        for name, comparison_ids in robustness_specs.items():
            robust_zones = sorted(set(zone_ids) | set(comparison_ids))
            robust_mart = result["mart"][result["mart"].zone_id.isin(robust_zones)]
            robust_panel = prepare_panel(robust_mart, zone_ids, weather)
            alt = estimate_did(robust_panel, controls=True)
            robustness.append({"specification": robustness_labels.get(name, name.replace("_", " ").title()), **alt})
        robustness_df = pd.DataFrame(robustness)
        lookup_map = lookup if lookup_path.exists() else pd.DataFrame(columns=["LocationID", "Zone", "Borough"])
        zone_change = zone_effects(panel, lookup_map, zone_ids)
        quality = {"counts": result["counts"], "raw_rows": result["counts"]["raw_union"],
                   "clean_rows": result["counts"]["clean_trips"],
                   "daily_quality_rows": result["quality"].to_dict(orient="records"),
                   "contract_issues": result["contract_issues"],
                   "zone_crosswalk_source": config["source"], "support_data": support,
                   "synthetic": synthetic}
        (out / "quality.json").write_text(json.dumps(quality, indent=2, default=str), encoding="utf-8")
        (out / "estimate.json").write_text(json.dumps(estimate, indent=2), encoding="utf-8")
        (out / "estimate_unadjusted.json").write_text(json.dumps(estimate_unadjusted, indent=2), encoding="utf-8")
        (out / "pretrend_test.json").write_text(json.dumps(pretrend_test, indent=2), encoding="utf-8")
        robustness_df.to_csv(out / "robustness_results.csv", index=False)
        zone_change.to_csv(out / "zone_effects.csv", index=False)
        panel.to_csv(out / "zone_day_panel.csv", index=False)
        event.to_csv(out / "event_study.csv", index=False)
        placebo.to_csv(out / "placebo_results.csv", index=False)
        result["quality"].to_csv(out / "data_quality_daily.csv", index=False)
        result["reason_counts"].to_csv(out / "data_quality_by_reason.csv", index=False)
        from zoneshift.forecast import forecast
        benchmark = forecast(out)
        save_plot(panel, event, out)
        if (root / "data" / "taxi_zones.geojson").exists():
            save_zone_map(root / "data" / "taxi_zones.geojson", out / "zone_effects.csv", out / "zone_map.png")
        write_brief(out, estimate, event, placebo, quality, synthetic,
                    unadjusted=estimate_unadjusted, robustness=robustness_df, pretrend_result=pretrend_test)
        from zoneshift.forecast import append_summary
        append_summary(out)
        if not synthetic:
            from zoneshift.tableau import package
            package(out)
        pdf_path = build_pdf(out)
        video_path = build_demo_video(root)
        print(f"Pipeline complete. {quality['clean_rows']:,} clean trips; estimate {estimate['percent_change']:.2f}% (95% CI {estimate['ci95_percent'][0]:.2f}%, {estimate['ci95_percent'][1]:.2f}%).")
        print(f"PDF brief: {pdf_path}")
        if video_path: print(f"Demo video: {video_path}")
        if synthetic: print("DEMO ONLY: do not present these generated figures as real results.")
    finally:
        result["connection"].close()
