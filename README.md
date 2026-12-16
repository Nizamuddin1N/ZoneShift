# ZoneShift

**Did congestion pricing change demand for yellow taxis in Manhattan?**

[Explore the Streamlit dashboard](https://zoneshift-nyc.streamlit.app/) | [Compare estimates on Tableau Public](https://public.tableau.com/app/profile/nizamuddin.nizamuddin/viz/ZoneShift-NYCYellowTaxiPickupsandCongestionPricing/Comparisongroups)

ZoneShift is a local-first analytics project for NYC yellow taxi trips. It ingests public TLC Parquet files, validates their schema, builds a DuckDB warehouse, estimates changes in trip demand with a difference-in-differences (DiD) design, and publishes a Streamlit dashboard and a Markdown brief.

**The direction changes with the comparison group.** The adjusted relative pickup estimate is -21.8% using other Manhattan zones, +11.1% near the boundary and -43.5% farther north. Trends already differed in 2024. This study cannot isolate the effect of pricing.

[Brief](output/pdf/ZoneShift_monthly_brief.pdf) | [Dashboard source](app/dashboard.py) | [Methods](docs/method.md) | [Demo](output/ZoneShift_demo.mp4) | [Dashboard walkthrough](output/ZoneShift_dashboard.mp4)

## Run locally

Use Python 3.12 from the project root. The portfolio package includes the aggregate output needed to open the dashboard. The real-data rebuild downloads 24 files and uses a separate dbt and Dagster environment. Reserve at least 20 GB of working space. FFmpeg enables the captioned summary.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app/streamlit_app.py
```

For a full rebuild, install the tools once and run the pipeline.

```powershell
python -m venv .tools
.tools\Scripts\python.exe -m pip install -r requirements-tools.txt
python -m zoneshift.cli run
```

The synthetic command `python -m zoneshift.cli demo` writes under `tmp/synthetic`. Open the app with `?demo=1` for that sample. The clean command removes the real outputs and local DuckDB file while preserving raw downloads.

## Operations

The dbt project builds nine models over the cleaned DuckDB table. Six checks cover dimension keys, zone references, ranges and reconciliation. The CI workflow uses a synthetic slice. To load the Dagster definitions, set `$env:ZONE_PYTHON = (Get-Command python).Source` in the activated analysis environment and launch `.tools\Scripts\dagster.exe dev -f orchestration.py` after installing dagster-webserver in the tools environment. The schedule is opt-in. It rebuilds the fixed 2024-2025 study on the 15th at 06:00 New York time. It does not extend the research window. Existing cached downloads are checksum-checked against the pinned manifest.

The Tableau Public view compares three adjusted estimates and their 95% confidence intervals from [the robustness results](output/robustness_results.csv). The separate downloadable Tableau package contains three bar-chart sheets and a companion map image. Its archive and XML were checked locally. Rendering in Tableau Desktop remains unverified.

## Research design

- **Intervention:** congestion pricing began on 2025-01-05. For a clean monthly DiD panel, January 2025 is treated as a transition month and excluded from the primary estimate.
- **Outcome:** daily pickup counts by taxi zone; secondary outcomes include mean fare, tip, and trip distance. Count estimates use `log1p` daily trips; level estimates are reported as a sensitivity check.
- **Treatment:** zones in the MTA's 38-zone Central Business District taxi-zone list, maintained in `config/crz_zone_ids.json`; comparison zones are other Manhattan taxi zones. Keeping comparison zones geographically closer reduces borough composition differences, but spillovers remain possible.
- **Estimator:** two-way fixed effects with zone and date fixed effects, standard errors clustered by zone. Pre-period event-study coefficients and fake-date placebos are reported as diagnostics, not proof of identification.
- **Weather and holidays:** daily mean temperature, precipitation, snowfall, and US federal-holiday flags enter as treated-zone interactions. Date fixed effects absorb common daily shocks; the weather series is one central NYC grid point, not zone-level weather.
- **Robustness:** the full Manhattan control group is compared with near-boundary and northern Manhattan subsets; each specification is published.
- **Alternative controls:** `near_boundary_manhattan` uses ten upper-Manhattan zones around the 60th Street edge; `northern_manhattan` uses thirteen zones farther north. These sensitivity sets are not interchangeable untreated populations.
- **Limits:** taxi-zone trips do not measure vehicle entries, all travel modes, driver income, or the policy's total welfare effect. Trips crossing the boundary can have imperfect zone exposure. This is an observational estimate and depends on parallel trends and limited spillovers.

Every dashboard and brief labels these assumptions and reports diagnostics. The analysis must not be described as a causal fact if pre-trends or placebos raise concerns.

## Pipeline

1. Download selected monthly TLC Parquet files and record SHA-256, size, and source URL in `data/manifest.csv`.
2. Check each source file against the required-column contract and log row-level validity failures by reason.
3. Load raw trips into DuckDB, normalize the 2024/2025 schema, and build daily zone marts in SQL.
4. Fetch daily weather and taxi-zone geometry if absent; retain checksums and source URLs.
5. Run quality checks and save failures and row counts to `output/quality.json` and `output/data_quality_by_reason.csv`.
6. Estimate adjusted/unadjusted DiD, a monthly event study with a joint pre-trend Wald test, placebo dates, and two alternative comparison groups.
7. Generate a zone map, Markdown/PDF briefs, charts, and result tables in `output/`; explore results in Streamlit.

## Data sources

- NYC TLC trip-record landing page: <https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page>
- TLC yellow taxi data dictionary: <https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf>
- TLC taxi-zone lookup and boundaries: <https://s3.amazonaws.com/nyc-tlc/misc/taxi+zone_lookup.csv> and <https://s3.amazonaws.com/nyc-tlc/misc/taxi_zones.zip>
- MTA Central Business District Taxi Zones crosswalk (dataset yfdc-w5jh): <https://data.ny.gov/Transportation/MTA-Central-Business-District-Taxi-Zones/yfdc-w5jh>
- Open-Meteo Historical Weather Archive: <https://open-meteo.com/en/docs/historical-weather-api>
- NYC taxi-zone polygons (NYC Open Data dataset 8meu-9t5y): <https://data.cityofnewyork.us/Transportation/NYC-Taxi-Zones/8meu-9t5y>
- Policy start date and CRZ boundary: <https://congestionreliefzone.mta.info/>.

TLC notes that 2025 onward yellow taxi records include `cbd_congestion_fee`; it is used as a data-validity diagnostic, not to define treatment. Read the current TLC terms before redistributing source data. Raw trips are never committed.

## Repository map

```text
app/                   Streamlit dashboard
config/                Analysis settings and MTA zone crosswalk
data/                  Downloaded raw files and DuckDB database (ignored)
docs/                  Method note and data contract
output/                Generated result tables, figures and brief (ignored)
tests/                 Synthetic estimator checks
zoneshift/             CLI, downloader, DuckDB warehouse, analysis and reporting
```

## Results from the current run

| Specification | Pickup change | 95% CI | p-value |
|---|---:|---:|---|
| Manhattan controls, weather/holiday adjusted | -21.8% | -33.6% to -7.8% | .0034 |
| Manhattan controls, unadjusted | -21.6% | -33.5% to -7.5% | .0040 |
| Near-boundary Manhattan controls | +11.1% | +5.1% to +17.5% | .00021 |
| Northern Manhattan controls | -43.5% | -54.3% to -30.1% | <.000001 |

**Causal attribution remains inconclusive.** The adjusted event-study's joint pre-trend test rejects zero leads (p=2.33e-25); 4 of 11 monthly lead intervals exclude zero; one fake-date placebo is significant (July 7, 2024, p=.00197); and alternate control groups produce opposite signs. The estimate is sensitive to the comparison group.

Analysis used 89,892,322 TLC rows from January 2024 through December 2025; 84,414,124 passed the stated validity filters. January 2025 was excluded as a transition month. Regenerate results with `python -m zoneshift.cli run` after changing model code.

## Cross-checks

Treated-zone daily pickups averaged 70,902 against a weekday forecast of 66,950 (+5.9%). The last eight weeks of 2024 define the forecast. Eleven rolling four-week backtests gave a daily mean absolute error of 7,992. The model misses annual seasonality. A separate regression on counts gives +74.3 trips per zone-day. Large and small zones differ substantially, so the log coefficient cannot be read as a citywide loss of trips.

[TransitLab](https://docs.transitlab.nyc/methods/congestion-pricing-cars/) also reports sensitivity to comparison trends. Its weekday daytime trip selection and longer window differ from this all-day pickup panel. [Yale's traffic research](https://tobin.yale.edu/research/new-yorks-congestion-pricing-sped-traffic-across-city) studies network speeds. Changes in yellow taxi journey duration also reflect changing trip distance and mix.

## License and privacy

Code is MIT licensed. TLC source data retain their own terms. Only aggregated zone-day output is intended for publication; never publish individual trip records.
