# ZoneShift monthly analysis brief

> **PRELIMINARY OBSERVATIONAL ESTIMATE.** This output is based on the TLC files listed in the local manifest. It is not a finding about the policy unless real source files were processed.

## Headline

The estimated change in daily yellow taxi pickups in CRZ taxi zones relative to other Manhattan zones is **-21.8%** (95% CI -33.6% to -7.8%; p=0.00338) in the weather- and holiday-adjusted two-way fixed-effects DiD model. The same specification without weather/holiday interactions is -21.6% (95% CI -33.5% to -7.5%).

**Interpretation: inconclusive.** Pre-period event-study intervals exclude zero for 4 of 11 lead months, the joint pre-trend Wald test has p=2.33e-25, and 1 of 4 fake-date placebos have p < 0.05. These diagnostics weaken the parallel-trends case; do not interpret the primary coefficient as a causal policy effect. The coefficient is an association under a parallel-trends assumption; it does not establish that congestion pricing alone caused the observed change.

## Design and coverage

- Pre period: 2024-01-01 to 2024-12-31; post period: 2025-02-01 to 2025-12-31.
- January 2025 is excluded from the primary estimate because the policy began on January 5.
- 46,900 zone-days across 67 zones; balanced zone-day panel.
- Change in levels: 74.29 trips per zone-day.
- Input rows: 89,892,322; retained after validity rules: 84,414,124.

## Validity checks

- Formal joint pre-trend Wald test: statistic **144.14645058936327**, p **2.33e-25**, 11 monthly lead restrictions.
- Pre-event-study intervals excluding zero: **4 of 11** lead months.
- Fake-date placebo estimates are in `placebo_results.csv`; every date is shown.
- Alternative comparison groups are in `robustness_results.csv`:

| Specification | Pickup change | 95% CI | p-value | Zones |
|---|---:|---:|---:|---:|
| All other Manhattan zones (weather/holiday adjusted) | -21.8% | -33.6% to -7.8% | p=0.00338 | 67 |
| Near-boundary Manhattan | 11.1% | 5.1% to 17.5% | p=0.000214 | 48 |
| Northern Manhattan | -43.5% | -54.3% to -30.1% | p=1.42e-07 | 51 |
- Among cleaned records with a pickup or drop-off in an MTA-listed CRZ zone from Jan 5 onward, 98.6% have a positive `cbd_congestion_fee`; there are 387 positive-fee records before Jan 5. This is a coarse data check, not a treatment definition.
- Daily fee and CRZ-touch counts are in `data_quality_daily.csv`.
- Sequential input filters and retained counts are in `data_quality_by_reason.csv`.

## Weather and holiday controls

Daily mean temperature, precipitation, and snowfall come from the Open-Meteo historical archive for central NYC; the calendar flags US federal holidays. The date fixed effects absorb citywide daily shocks, while treated-by-weather and treated-by-holiday interactions allow treated zones to respond differently. These controls do not provide zone-level weather measurements.

## Caveats

Zone assignment is an approximation: yellow taxi pickup zones do not encode road-level CRZ crossings, and mixed-use boundary zones can be misclassified. Trips may move between treated and comparison areas, violating no-spillover assumptions. The weather series is a single citywide grid point; holidays are US federal holidays and do not capture every local event. Standard errors are clustered by taxi zone and the number of clusters is modest. Treat estimates as exploratory given the pre-trend and placebo results.

## Reproducibility

Run `python -m zoneshift.cli run`; the input manifest and `zoneshift.duckdb` record which files were processed. The result tables, figures, and quality report are generated in `output/`.

## Additional adjusted estimates

- Drop-offs -6.9% (95% CI -13.1% to -0.2%, 67 zones)
- Pickups excluding holiday weeks -21.2% (95% CI -32.9% to -7.5%, 67 zones)
- Metered fare -1.9% (95% CI -3.9% to +0.2%, 61 zones)
- Journey time -4.3% (95% CI -7.2% to -1.4%, 61 zones)

Fare and duration use zones with positive daily means throughout. Trip mix can affect these outcomes.

## Seasonal cross-check

Observed daily pickups across treated zones averaged 70,902, a +5.9% gap against the eight-week weekday baseline of 66,950. Across 11 rolling 28-day backtests, mean absolute error was 7,992 pickups per day. The daily band uses the middle 95% of backtest errors. It cannot establish uncertainty over the full post period.

The forecast measures total demand. The regression weights zones equally and compares log(1 + pickups) against other zones. Different growth rates among small control zones can change even the sign. Neither comparison identifies the policy effect.
