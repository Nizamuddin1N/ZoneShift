from __future__ import annotations

import json
from pathlib import Path
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
import statsmodels.api as sm
from pandas.tseries.holiday import USFederalHolidayCalendar


WEATHER_TERMS = ["temperature_z", "precipitation_log_z", "snowfall_log_z", "is_holiday"]


def prepare_panel(mart: pd.DataFrame, zone_ids: list[int], weather: pd.DataFrame | None = None) -> pd.DataFrame:
    df = mart.copy()
    df["trip_date"] = pd.to_datetime(df["trip_date"])
    df = df[(df.trip_date >= "2024-01-01") & (df.trip_date < "2026-01-01")]
    df["treated"] = df.zone_id.isin(zone_ids).astype(int)
    df["post"] = (df.trip_date >= "2025-02-01").astype(int)
    # Jan 2025 is excluded because the policy began on Jan 5.
    df = df[~((df.trip_date >= "2025-01-01") & (df.trip_date < "2025-02-01"))]
    # Balanced zone-day panel; absent observations are zero pickup days.
    groups = sorted(df.zone_id.unique())
    # Preserve the observed dates after excluding the transition month. A full min-to-max
    # range here would silently put January 2025 back into the panel as zero trips.
    days = pd.DatetimeIndex(df.trip_date.unique()).sort_values()
    grid = pd.MultiIndex.from_product([groups, days], names=["zone_id", "trip_date"]).to_frame(index=False)
    df = grid.merge(df, on=["zone_id", "trip_date"], how="left")
    df["trips"] = df.trips.fillna(0)
    df["treated"] = df.zone_id.isin(zone_ids).astype(int)
    df["post"] = (df.trip_date >= "2025-02-01").astype(int)
    df["log_trips"] = np.log1p(df.trips)
    df["weekday"] = df.trip_date.dt.dayofweek.astype(str)
    if weather is not None:
        weather = weather.copy()
        weather["trip_date"] = pd.to_datetime(weather.trip_date)
        if weather.trip_date.duplicated().any() or weather.isna().any().any() or not df.trip_date.isin(weather.trip_date).all():
            raise ValueError("Weather coverage is incomplete or duplicated")
        df = df.merge(weather, on="trip_date", how="left")
    for column in ["temperature_2m_mean_c", "precipitation_sum_mm", "snowfall_sum_cm"]:
        if column not in df:
            df[column] = 0.0
        df[column] = pd.to_numeric(df[column], errors="coerce").fillna(0.0)
    holiday_dates = USFederalHolidayCalendar().holidays(df.trip_date.min(), df.trip_date.max())
    df["is_holiday"] = df.trip_date.isin(holiday_dates).astype(float)
    df["temperature_z"] = (df.temperature_2m_mean_c - df.temperature_2m_mean_c.mean()) / (df.temperature_2m_mean_c.std() or 1)
    precip = np.log1p(df.precipitation_sum_mm.clip(lower=0))
    snow = np.log1p(df.snowfall_sum_cm.clip(lower=0))
    df["precipitation_log_z"] = (precip - precip.mean()) / (precip.std() or 1)
    df["snowfall_log_z"] = (snow - snow.mean()) / (snow.std() or 1)
    return df


def estimate_did(panel: pd.DataFrame, controls: bool = False) -> dict:
    if panel.treated.nunique() < 2 or panel.post.nunique() < 2:
        raise ValueError("Need treated/control zones and both pre/post observations")
    # Exact within transformation for a rectangular, equally weighted panel.
    if panel.duplicated(['zone_id','trip_date']).any() or len(panel)!=panel.zone_id.nunique()*panel.trip_date.nunique():
        raise ValueError('The fixed effects transformation requires a balanced panel')
    term = 'treated:post'
    X = pd.DataFrame({term: panel.treated*panel.post})
    if controls:
        for key in WEATHER_TERMS:
            X[key] = panel.treated*panel[key]

    def within(v):
        return v-v.groupby(panel.zone_id).transform('mean')-v.groupby(panel.trip_date).transform('mean')+v.mean()

    design = within(X)
    def fit(y):
        return sm.OLS(within(y),design).fit(cov_type='cluster',cov_kwds={'groups':panel.zone_id})

    model = fit(panel.log_trips)
    level = fit(panel.trips)
    # Match the finite-sample correction of the model with explicit fixed effects.
    n = len(panel)
    k = design.shape[1]
    df = n-k-panel.zone_id.nunique()-panel.trip_date.nunique()+1
    se = model.bse[term]*np.sqrt((n-k)/df)
    from scipy.stats import norm
    ci = pd.Series(model.params[term]+se*norm.ppf([.025,.975]))
    return {"estimate_log_points": float(model.params[term]),
            "percent_change": float(100 * np.expm1(model.params[term])),
            "ci95_log_points": [float(ci.iloc[0]), float(ci.iloc[1])],
            "ci95_percent": [float(100 * np.expm1(ci.iloc[0])), float(100 * np.expm1(ci.iloc[1]))],
            "p_value": float(2*norm.sf(abs(model.params[term]/se))),
            "level_change_trips_zone_day": float(level.params[term]),
            "n_zone_days": int(model.nobs), "n_zones": int(panel.zone_id.nunique()),
            "pre_period": [str(panel.loc[panel.post.eq(0), "trip_date"].min().date()),
                           str(panel.loc[panel.post.eq(0), "trip_date"].max().date())],
            "post_period": [str(panel.loc[panel.post.eq(1), "trip_date"].min().date()),
                            str(panel.loc[panel.post.eq(1), "trip_date"].max().date())],
            "weather_holiday_controls": bool(controls)}


def event_study(panel: pd.DataFrame) -> pd.DataFrame:
    df = panel.copy()
    df["event_month"] = (df.trip_date.dt.year * 12 + df.trip_date.dt.month - (2025 * 12 + 1)).astype(int)
    # The panel is balanced. Double-demean outcome and event-month interactions to absorb
    # zone and date fixed effects, then fit the dynamic treated/control differentials.
    y = df.log_trips.to_numpy(dtype=float)
    y_within = y - df.groupby("zone_id").log_trips.transform("mean").to_numpy() \
        - df.groupby("trip_date").log_trips.transform("mean").to_numpy() + y.mean()
    months = sorted(int(m) for m in df.event_month.unique() if int(m) != -1)
    cols = []
    for month in months:
        x = ((df.event_month.eq(month)) & df.treated.eq(1)).astype(float)
        xw = x - x.groupby(df.zone_id).transform("mean") - x.groupby(df.trip_date).transform("mean") + x.mean()
        cols.append(xw.to_numpy())
    control_cols = []
    for name in WEATHER_TERMS:
        x = df[name].to_numpy(dtype=float) * df.treated.to_numpy(dtype=float)
        x = x - pd.Series(x).groupby(df.zone_id).transform("mean").to_numpy() \
            - pd.Series(x).groupby(df.trip_date).transform("mean").to_numpy() + x.mean()
        control_cols.append(x)
    X = np.column_stack(cols + control_cols)
    fitted = sm.OLS(y_within, X).fit(
        cov_type="cluster", cov_kwds={"groups": df.zone_id})
    rows = []
    intervals = fitted.conf_int()
    for i, month in enumerate(months):
        rows.append({"month": month, "estimate": fitted.params[i], "lower": intervals[i, 0], "upper": intervals[i, 1]})
    event = pd.DataFrame(rows)
    lead_indexes = [i for i, month in enumerate(months) if month < -1]
    if lead_indexes:
        cov = np.asarray(fitted.cov_params())[:len(months), :len(months)]
        lead_cov = cov[np.ix_(lead_indexes, lead_indexes)]
        if np.linalg.matrix_rank(lead_cov) < len(lead_indexes):
            event.attrs["pretrend_joint_test"] = {"statistic": None, "p_value": None,
                                                  "restrictions": len(lead_indexes),
                                                  "note": "Cluster covariance rank is below the number of lead restrictions"}
        else:
            restriction = np.zeros((len(lead_indexes), X.shape[1]))
            for row, idx in enumerate(lead_indexes): restriction[row, idx] = 1
            test = fitted.wald_test(restriction, scalar=True)
            event.attrs["pretrend_joint_test"] = {"statistic": float(test.statistic), "p_value": float(test.pvalue),
                                                      "restrictions": len(lead_indexes)}
    else:
        event.attrs["pretrend_joint_test"] = {"statistic": None, "p_value": None, "restrictions": 0}
    return event


def placebo_tests(panel: pd.DataFrame, dates: list[str] | None = None, controls: bool = False) -> pd.DataFrame:
    dates = dates or ["2024-05-05", "2024-07-07", "2024-09-01", "2024-11-03"]
    out = []
    for fake_date in dates:
        p = panel[panel.trip_date < "2025-01-01"].copy()
        p["fake_post"] = (p.trip_date >= pd.Timestamp(fake_date)).astype(int)
        terms = " + " + " + ".join(f"treated:{term}" for term in WEATHER_TERMS) if controls else ""
        m = smf.ols("log_trips ~ treated:fake_post + C(zone_id) + C(trip_date)" + terms, data=p).fit(
            cov_type="cluster", cov_kwds={"groups": p.zone_id})
        out.append({"placebo_date": fake_date, "estimate": float(m.params["treated:fake_post"]),
                    "p_value": float(m.pvalues["treated:fake_post"])})
    return pd.DataFrame(out)


def zone_effects(panel: pd.DataFrame, lookup: pd.DataFrame, treated_zone_ids: list[int]) -> pd.DataFrame:
    by_period = panel.groupby(["zone_id", "post"], as_index=False).agg(mean_daily_trips=("trips", "mean"))
    pre = by_period[by_period.post.eq(0)].set_index("zone_id").mean_daily_trips
    post = by_period[by_period.post.eq(1)].set_index("zone_id").mean_daily_trips
    result = pd.DataFrame({"zone_id": pre.index, "pre_mean_daily_trips": pre.values,
                           "post_mean_daily_trips": post.reindex(pre.index).values})
    result["observed_pct_change"] = 100 * (result.post_mean_daily_trips / result.pre_mean_daily_trips.replace(0,np.nan) - 1)
    result["treated"] = result.zone_id.isin(treated_zone_ids).astype(int)
    names = lookup[["LocationID", "Zone", "Borough"]].copy()
    names["LocationID"] = names.LocationID.astype(int)
    return result.merge(names, left_on="zone_id", right_on="LocationID", how="left").drop(columns="LocationID")


def save_plot(panel: pd.DataFrame, event: pd.DataFrame, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    trends = panel.groupby(["trip_date", "treated"], as_index=False).agg(trips=("trips", "mean"))
    fig, ax = plt.subplots(figsize=(10, 4.8))
    for treated, name in [(1, "CRZ zones"), (0, "Other Manhattan zones")]:
        s = trends[trends.treated.eq(treated)]
        x = s.trip_date.tolist(); y = s.trips.tolist()
        for idx in range(1, len(x)):
            if (x[idx] - x[idx - 1]).days > 1:
                x.insert(idx, x[idx - 1] + pd.Timedelta(days=1)); y.insert(idx, np.nan)
        ax.plot(x, y, label=name, linewidth=1.25, alpha=.88)
    ax.axvline(pd.Timestamp("2025-01-05"), color="#bf4b3d", linestyle="--", label="Policy starts")
    ax.axvspan(pd.Timestamp("2025-01-01"), pd.Timestamp("2025-02-01"), color="#777777", alpha=.10,
               label="Transition month excluded")
    ax.set(title="Average daily yellow taxi pickups by zone group", ylabel="Trips per zone-day", xlabel="Pickup date")
    ax.legend(frameon=False, ncol=3, fontsize=8); ax.grid(alpha=.2); fig.tight_layout()
    fig.savefig(out / "daily_trends.png", dpi=160); plt.close(fig)
    if not event.empty:
        fig, ax = plt.subplots(figsize=(9, 4.5))
        ax.errorbar(event.month, event.estimate, yerr=[event.estimate-event.lower, event.upper-event.estimate],
                    fmt="o", ms=3, capsize=2, color="#176b72")
        ax.axhline(0, color="#555", linewidth=1); ax.axvline(0, color="#bf4b3d", linestyle="--")
        ax.set(title="Event study: treated-zone differential in log pickups", xlabel="Month relative to Jan 2025",
               ylabel="Log-point estimate (95% CI)"); ax.grid(alpha=.2); fig.tight_layout()
        fig.savefig(out / "event_study.png", dpi=160); plt.close(fig)


def write_brief(out: Path, estimate: dict, event: pd.DataFrame, placebos: pd.DataFrame,
                quality: dict, synthetic: bool, *, unadjusted: dict | None = None,
                robustness: pd.DataFrame | None = None, pretrend_result: dict | None = None) -> None:
    typ = "SYNTHETIC DEMO - NOT AN EMPIRICAL FINDING" if synthetic else "PRELIMINARY OBSERVATIONAL ESTIMATE"
    pct = estimate["percent_change"]
    lo, hi = estimate["ci95_percent"]
    pre_events = event[event.month < -1]
    failed_pre = int(((pre_events.lower > 0) | (pre_events.upper < 0)).sum())
    significant_placebos = int((placebos.p_value < .05).sum()) if not placebos.empty else 0
    pretrend_result = pretrend_result or {}
    pre_p = pretrend_result.get("p_value")
    pre_p_text = f"{pre_p:.3g}" if pre_p is not None else "not estimable"
    dq = pd.DataFrame(quality.get("daily_quality_rows", []))
    if not dq.empty:
        dq["trip_date"] = pd.to_datetime(dq.trip_date)
        fee_period = dq[dq.trip_date >= "2025-01-05"]
        fee_den = int(fee_period.trips_touching_crz.sum())
        fee_rate = (int(fee_period.touching_crz_fee_positive.sum()) / fee_den) if fee_den else float("nan")
        pre_fee = int(dq.loc[dq.trip_date < "2025-01-05", "fee_positive_rows"].sum())
    else:
        fee_rate, pre_fee = float("nan"), 0
    caution = (f"Pre-period event-study intervals exclude zero for {failed_pre} of {len(pre_events)} lead months, "
               f"the joint pre-trend Wald test has p={pre_p_text}, "
               f"and {significant_placebos} of {len(placebos)} fake-date placebos have p < 0.05. "
               "These diagnostics weaken the parallel-trends case; do not interpret the primary coefficient as a causal policy effect.")
    robustness_table = "\n".join(f"| {r['specification']} | {r['percent_change']:.1f}% | "
                                  f"{r['ci95_percent'][0]:.1f}% to {r['ci95_percent'][1]:.1f}% | "
                                  f"p={r['p_value']:.3g} | {r['n_zones']} |"
                                  for _, r in robustness.iterrows()) if robustness is not None else ""
    unadjusted_text = (f"The same specification without weather/holiday interactions is {unadjusted['percent_change']:.1f}% "
                       f"(95% CI {unadjusted['ci95_percent'][0]:.1f}% to {unadjusted['ci95_percent'][1]:.1f}%).") if unadjusted else ""
    text = f"""# ZoneShift monthly analysis brief

> **{typ}.** This output is based on {'generated synthetic records' if synthetic else 'the TLC files listed in the local manifest'}. It is not a finding about the policy unless real source files were processed.

## Headline

The estimated change in daily yellow taxi pickups in CRZ taxi zones relative to other Manhattan zones is **{pct:.1f}%** (95% CI {lo:.1f}% to {hi:.1f}%; p={estimate['p_value']:.3g}) in the weather- and holiday-adjusted two-way fixed-effects DiD model. {unadjusted_text}

**Interpretation: inconclusive.** {caution} The coefficient is an association under a parallel-trends assumption; it does not establish that congestion pricing alone caused the observed change.

## Design and coverage

- Pre period: {estimate['pre_period'][0]} to {estimate['pre_period'][1]}; post period: {estimate['post_period'][0]} to {estimate['post_period'][1]}.
- January 2025 is excluded from the primary estimate because the policy began on January 5.
- {estimate['n_zone_days']:,} zone-days across {estimate['n_zones']} zones; balanced zone-day panel.
- Change in levels: {estimate['level_change_trips_zone_day']:.2f} trips per zone-day.
- Input rows: {quality.get('raw_rows', 0):,}; retained after validity rules: {quality.get('clean_rows', 0):,}.

## Validity checks

- Formal joint pre-trend Wald test: statistic **{pretrend_result.get('statistic')}**, p **{pre_p_text}**, {pretrend_result.get('restrictions', len(pre_events))} monthly lead restrictions.
- Pre-event-study intervals excluding zero: **{failed_pre} of {len(pre_events)}** lead months.
- Fake-date placebo estimates are in `placebo_results.csv`; every date is shown.
- Alternative comparison groups are in `robustness_results.csv`:

| Specification | Pickup change | 95% CI | p-value | Zones |
|---|---:|---:|---:|---:|
{robustness_table}
- Among cleaned records with a pickup or drop-off in an MTA-listed CRZ zone from Jan 5 onward, {fee_rate:.1%} have a positive `cbd_congestion_fee`; there are {pre_fee:,} positive-fee records before Jan 5. This is a coarse data check, not a treatment definition.
- Daily fee and CRZ-touch counts are in `data_quality_daily.csv`.
- Sequential input filters and retained counts are in `data_quality_by_reason.csv`.

## Weather and holiday controls

Daily mean temperature, precipitation, and snowfall come from the Open-Meteo historical archive for central NYC; the calendar flags US federal holidays. The date fixed effects absorb citywide daily shocks, while treated-by-weather and treated-by-holiday interactions allow treated zones to respond differently. These controls do not provide zone-level weather measurements.

## Caveats

Zone assignment is an approximation: yellow taxi pickup zones do not encode road-level CRZ crossings, and mixed-use boundary zones can be misclassified. Trips may move between treated and comparison areas, violating no-spillover assumptions. The weather series is a single citywide grid point; holidays are US federal holidays and do not capture every local event. Standard errors are clustered by taxi zone and the number of clusters is modest. Treat estimates as exploratory given the pre-trend and placebo results.

## Reproducibility

Run `python -m zoneshift.cli run`; the input manifest and `zoneshift.duckdb` record which files were processed. The result tables, figures, and quality report are generated in `output/`.
"""
    (out / "monthly_brief.md").write_text(text, encoding="utf-8")
