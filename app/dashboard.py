import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
st.set_page_config(page_title="ZoneShift | Manhattan", layout="wide")
out = ROOT / ("tmp/synthetic/output" if st.query_params.get("demo") == "1" else "output")
if not (out/"forecast.json").exists():
    st.info("Run the ZoneShift pipeline to generate the dashboard data.")
    st.stop()


def read(name):
    return json.loads((out/name).read_text(encoding="utf-8"))


def table(name):
    return pd.read_csv(out/name)


@st.cache_data(show_spinner=False)
def pickup_series(path, modified):
    # A change to the saved panel invalidates this cache.
    panel = pd.read_csv(path, usecols=["trip_date", "treated", "trips"], parse_dates=["trip_date"])
    return panel.groupby(["trip_date", "treated"]).trips.mean().unstack()


e, q, b = read("estimate.json"), read("quality.json"), read("forecast.json")
r = table("robustness_results.csv")
panel_path = out / "zone_day_panel.csv"
series = pickup_series(panel_path, panel_path.stat().st_mtime_ns)
before = series.loc[:e["pre_period"][1]].mean()
after = series.loc[e["post_period"][0]:].mean()
lo, hi = e["ci95_percent"]
teal, ochre = "#06766F", "#B76518"
period = f"{series.index.min():%b %Y} – {series.index.max():%b %Y}"

st.html('''
<style>
[data-testid="stMainBlockContainer"] {max-width:1120px;padding:4rem 2rem 3rem}
.zs-head {display:flex;align-items:center;justify-content:space-between;
          border-bottom:1px solid #87949466;padding-bottom:12px;font-size:.92rem}
.zs-name {display:flex;align-items:center;gap:10px;font-size:1.14rem;font-weight:700}
.zs-check {width:28px;height:14px;background:conic-gradient(#1b3136 25%,#ffbf33 0 50%,#1b3136 0 75%,#ffbf33 0) 0 0/14px 14px}
.zs-intro h1 {font: bold clamp(1.85rem,4vw,2.65rem)/1.15 Georgia,serif;
              letter-spacing:-.03em;padding:9px 0 8px;margin:0}
.zs-intro p {line-height:1.55;max-width:820px;margin:0;font-size:1.05rem}
[data-testid="stMain"] h2 {font-size:1.23rem;letter-spacing:-.015em;padding:.4rem 0 0}
[data-testid="stMain"] h3 {font-size:1.16rem;letter-spacing:-.01em}
@media(max-width:640px){
  [data-testid="stMainBlockContainer"] {padding:3.6rem 1rem 2rem}
  .zs-head {font-size:.8rem}
  .zs-intro p {font-size:.97rem}
}
</style>
''')
st.html(f'<div class="zs-head"><span class="zs-name"><span class="zs-check"></span>ZoneShift</span><span>{period}</span></div>')
if q["synthetic"]:
    st.warning("Simulated trips for testing. These figures are illustrative.")
st.html(f'''
<div class="zs-intro">
<h1>Manhattan yellow taxis and congestion pricing</h1>
<p>Inside the congestion zone, pickups averaged <b>{before[1]:,.0f}</b> per zone per day in 2024
and <b>{after[1]:,.0f}</b> from February to {series.index.max():%B %Y}.
Trends already differed across Manhattan before pricing began, so the policy’s effect remains uncertain.</p>
</div>
''')

overview, mapping, event, robust, forecast, segments, quality = st.tabs(
    ["Overview", "Map", "Event study", "Comparisons", "Forecast", "Trip segments", "Data quality"]
)
with overview:
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        st.markdown("## Daily pickups per zone")
        daily = st.toggle("Show daily values", value=False)

    # Restore the missing month as a gap before smoothing. Never average across it.
    values = series.asfreq("D")
    if not daily:
        values = values.rolling(7).mean()
    chart = go.Figure()
    for group, label, color in [(1, "Inside zone", teal), (0, "Other zones", ochre)]:
        chart.add_scatter(
            x=values.index, y=values[group], mode="lines", name=label,
            line=dict(color=color, width=1.3 if daily else 2.3),
            connectgaps=False, hovertemplate="%{y:,.0f}<extra>%{fullData.name}</extra>"
        )
    chart.add_vrect(x0="2025-01-01", x1="2025-02-01", fillcolor="#859B9B", opacity=.13, line_width=0)
    chart.add_vline(x="2025-01-05", line_color="#879393", line_dash="dot", line_width=1)
    chart.update_layout(
        height=340, margin=dict(l=0, r=12, t=48, b=0), hovermode="x unified",
        legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", font_size=12),
        xaxis=dict(showgrid=False, tickformat="%b '%y", nticks=7, hoverformat="%b %d, %Y"),
        yaxis=dict(tickformat=",d", gridcolor="rgba(130,145,145,.22)", rangemode="tozero"),
    )
    st.plotly_chart(chart, width="stretch", config={"displayModeBar": False})
    mode = "Daily observations" if daily else "Trailing seven-day averages"
    st.caption(f"{mode} across {e['n_zones']} zones. Pricing began January 5, 2025. The shaded gap excludes the launch month.")
    st.markdown("## How the comparison changes the result")
    st.write(
        f"With all other Manhattan zones as the comparison, the adjusted estimate is **{e['percent_change']:+.1f}%** "
        f"(95% confidence interval {lo:.1f}% to {hi:.1f}%). "
        f"Across the three comparison groups, estimates range from {r.percent_change.min():+.1f}% to {r.percent_change.max():+.1f}%."
    )
    with st.expander("How can pickup counts rise while the estimate falls?"):
        st.write(
            "The model compares growth in log(1 + pickups), giving each zone equal weight. "
            "A small zone can grow quickly in percentage terms while adding few trips. "
            f"Using counts, the adjusted difference is {e['level_change_trips_zone_day']:+.1f} pickups per zone per day."
        )
        st.write("Both models account for zone and date differences and allow weather and holidays to affect the groups differently.")
    with st.container(horizontal=True):
        for label, path, mime in [
            ("Download brief (PDF)", out / "pdf/ZoneShift_monthly_brief.pdf", "application/pdf"),
            ("Download video (MP4)", out / "ZoneShift_demo.mp4", "video/mp4"),
        ]:
            if path.exists():
                st.download_button(label, path.read_bytes(), path.name, mime=mime, on_click="ignore")

with mapping:
    st.markdown("## Change in daily trips by zone")
    options = {"Pickups":"zone_effects.csv"}
    if (out/"dropoffs.csv").exists():
        options["Drop-offs"]="dropoffs.csv"
    choice=st.radio("Endpoint",list(options),horizontal=True)
    z=table(options[choice])
    geo=json.loads((ROOT/"data/taxi_zones.geojson").read_text(encoding="utf-8"))
    fig=go.Figure()
    zones=z.set_index("zone_id")
    for feature in geo["features"]:
        key=int(feature["properties"]["locationid"])
        if key not in zones.index:
            continue
        row=zones.loc[key]
        value=row.observed_pct_change
        shade=px.colors.sample_colorscale("RdBu_r",[max(0,min(1,(value+50)/100))])[0] if pd.notna(value) else "#eeeeee"
        shape=feature["geometry"]
        polygons=shape["coordinates"] if shape["type"]=="MultiPolygon" else [shape["coordinates"]]
        for polygon in polygons:
            ring=polygon[0]
            step=max(1,len(ring)//250)
            x,y=zip(*[pt[:2] for pt in ring[::step]+[ring[-1]]])
            fig.add_scatter(x=x,y=y,mode="lines",fill="toself",fillcolor=shade,
                line=dict(width=1,color="#572934" if row.treated else "#999999"),
                hoveron="fills",hoverinfo="text",text=f"{row.Zone} | {value:+.1f}% | {row.pre_mean_daily_trips:.1f} to {row.post_mean_daily_trips:.1f} per day",
                showlegend=False)
    fig.add_scatter(x=[None,None],y=[None,None],mode="markers",showlegend=False,
        marker=dict(color=[-50,50],colorscale="RdBu_r",showscale=True,colorbar=dict(title="Change %")))
    fig.update_xaxes(visible=False,range=[-74.05,-73.89])
    fig.update_yaxes(visible=False,range=[40.69,40.89],scaleanchor="x",scaleratio=1.32)
    fig.update_layout(height=600,margin=dict(t=0,b=0,l=0,r=0),plot_bgcolor="#f6f8fa")
    st.plotly_chart(fig,width="stretch")
    st.caption("Observed differences in daily averages. January 2025 is excluded. Colors saturate at ±50%. Hover for zone details.")
with event:
    ev=table("event_study.csv")
    p=read("pretrend_test.json")["p_value"]
    st.subheader("Monthly differences relative to December 2024")
    fig=px.scatter(ev,x="month",y="estimate",error_y=ev.upper-ev.estimate,error_y_minus=ev.estimate-ev.lower,
                   labels={"month":"Months from January 2025","estimate":"Log points with 95% intervals"})
    fig.update_traces(marker_color=teal)
    fig.add_hline(y=0)
    fig.add_vline(x=0,line_dash="dash")
    st.plotly_chart(fig,width="stretch")
    st.write(f"Joint pre-trend Wald test p = {p:.3g}" if p is not None else "Too few independent clusters for joint inference.")
with robust:
    st.subheader("Changing the comparison group")
    comparisons = pd.DataFrame({
        "Comparison area": r.specification.str.split(" (", regex=False).str[0],
        "Estimate": r.percent_change.map("{:+.1f}%".format),
        "95% interval": r.ci95_percent.map(lambda pair: " to ".join(f"{v:.1f}%" for v in json.loads(pair))),
        "p-value": r.p_value.map("{:.3g}".format),
        "Total zones": r.n_zones,
    })
    st.dataframe(comparisons, hide_index=True)
    st.write(f"Without weather or holiday interactions the estimate is {read('estimate_unadjusted.json')['percent_change']:+.1f}%.")
    st.subheader("Placebo dates in 2024")
    st.dataframe(table("placebo_results.csv").rename(columns={"estimate":"Log points"}),hide_index=True)
with forecast:
    f=table("forecast.csv")
    st.subheader(f"Daily pickups averaged {b['actual_daily']:,.0f} against a forecast of {b['expected_daily']:,.0f}")
    st.write(f"Actual volume was {b['gap_pct']:+.1f}% relative to the weekday baseline.")
    chart=go.Figure()
    for key in ["low","high","expected","actual"]:
        chart.add_scatter(x=f.trip_date,y=f[key],name=key.title(),mode="lines",fill="tonexty" if key=="high" else None,
            line=dict(color={"expected":"#c27516","actual":"#176b72"}.get(key,"#cedde2"),width=1.5))
    chart.update_layout(yaxis_title="Daily pickups",hovermode="x unified")
    st.plotly_chart(chart,width="stretch")
    st.write(f"The baseline repeats weekday averages from the last eight weeks of 2024. Across {b['folds']} rolling 28-day backtests the mean absolute error was {b['mae']:,.0f} pickups per day. Shading shows the middle 95% of daily backtest errors.")
    st.caption("The forecast tracks total volume and misses annual seasonality. It cannot establish a causal effect.")
with segments:
    if (out/"segments.csv").exists():
        st.subheader("Additional adjusted comparisons")
        st.dataframe(table("sensitivity.csv").round(2),hide_index=True)
        st.caption("Bounds are 95% intervals. Fare and time use zones with positive daily means throughout. Changes in trip mix may affect both.")
        seg=table("segments.csv")
        endpoint=st.selectbox("Trip endpoints",seg.endpoints.unique())
        st.dataframe(seg[seg.endpoints==endpoint].round(2),hide_index=True)
        st.caption("AM peak covers 7–9 and PM peak 16–18 by pickup hour. January 2025 is excluded. Positive fees with both endpoints outside may reflect through trips. Routes are unavailable.")
        st.download_button("Download segments",(out/"segments.csv").read_bytes(),"segments.csv")
    else:
        st.info("Segment tables require the full warehouse build.")
with quality:
    st.markdown(f"## {q['clean_rows']:,} trips passed the citywide checks")
    st.write(f"Of {q['raw_rows']:,} records, {q['raw_rows']-q['clean_rows']:,} were excluded by the first applicable rule.")
    reasons = table("data_quality_by_reason.csv")
    reasons["reason"] = reasons.reason.str.replace("_", " ").str.capitalize()
    st.dataframe(reasons.rename(columns={"reason": "First applicable rule", "rows": "Trips"}), hide_index=True)
    if (out/"source_audit.csv").exists():
        st.dataframe(table("source_audit.csv"),hide_index=True)
        st.caption("Repeated row hashes flag possible duplicates. Trips have no unique ID, so these rows remain in the analysis.")
    st.write(q["zone_crosswalk_source"])
    st.caption("Weather from Open-Meteo · Boundaries from NYC Open Data · Trip records from NYC TLC")
