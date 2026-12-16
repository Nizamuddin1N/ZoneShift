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


e, q, b = read("estimate.json"), read("quality.json"), read("forecast.json")
r = table("robustness_results.csv")
st.caption("ZONESHIFT   /   MANHATTAN   /   YELLOW TAXIS")
if q["synthetic"]:
    st.warning("Synthetic demonstration. All results here are simulated.")
st.title("Did congestion pricing change taxi demand?")
st.write(f"Using all Manhattan controls, the adjusted estimate is {e['percent_change']:+.1f}%. Changing the comparison group gives estimates from {r.percent_change.min():+.1f}% to {r.percent_change.max():+.1f}%.")
st.warning("The policy effect remains inconclusive. The groups followed different trends before pricing began." if not q["synthetic"] else "Use this sample to explore the pipeline.")
lo, hi = e["ci95_percent"]
for c, (label,value) in zip(st.columns(4), [
    ("Relative change",f"{e['percent_change']:+.1f}%"),("95% interval",f"{lo:.1f}% to {hi:.1f}%"),
    ("Forecast gap",f"{b['gap_pct']:+.1f}%"),("Clean trips citywide",f"{q['clean_rows']:,}")]):
    c.metric(label,value)

overview, mapping, event, robust, forecast, segments, quality = st.tabs(
    ["Overview","Map","Event study","Robustness","Forecast","Segments","Data quality"])
with overview:
    st.image(str(out/"daily_trends.png"),width="stretch")
    st.write("The regression compares log(1 + daily pickups) with other Manhattan zones, giving each zone equal weight. It adjusts for zone, date and different responses to temperature, precipitation, snow and federal holidays.")
    st.write(f"Using counts instead gives {e['level_change_trips_zone_day']:+.1f} trips per zone per day. Large zones contribute bigger absolute changes. The log estimate does not measure a decline in total trips.")
    for col, path in zip(st.columns(2),[out/"pdf/ZoneShift_monthly_brief.pdf", out/"ZoneShift_demo.mp4"]):
        if path.exists():
            col.download_button("Download "+path.suffix[1:].upper(),path.read_bytes(),path.name)
with mapping:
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
    fig.add_hline(y=0)
    fig.add_vline(x=0,line_dash="dash")
    st.plotly_chart(fig,width="stretch")
    st.write(f"Joint pre-trend Wald test p = {p:.3g}" if p is not None else "Too few independent clusters for joint inference.")
with robust:
    st.subheader("Changing the comparison group")
    st.dataframe(r[["specification","percent_change","ci95_percent","p_value","n_zones"]],hide_index=True)
    st.write(f"Without weather or holiday interactions the estimate is {read('estimate_unadjusted.json')['percent_change']:+.1f}%.")
    st.subheader("Placebo dates in 2024")
    st.dataframe(table("placebo_results.csv").rename(columns={"estimate":"Log points"}),hide_index=True)
with forecast:
    f=table("forecast.csv")
    st.subheader(f"Daily pickups averaged {b['actual_daily']:,.0f} against a forecast of {b['expected_daily']:,.0f}")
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
    st.write(f"Of {q['raw_rows']:,} records, {q['raw_rows']-q['clean_rows']:,} were excluded by the first applicable rule.")
    st.dataframe(table("data_quality_by_reason.csv"),hide_index=True)
    if (out/"source_audit.csv").exists():
        st.dataframe(table("source_audit.csv"),hide_index=True)
        st.caption("Repeated row hashes flag possible duplicates. Trips have no unique ID, so these rows remain in the analysis.")
    st.write(q["zone_crosswalk_source"])
    st.caption("Weather from Open-Meteo · Boundaries from NYC Open Data · Trip records from NYC TLC")
