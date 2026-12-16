from __future__ import annotations

import json
import ast
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_pdf(out: Path) -> Path:
    dest = out / "pdf" / "ZoneShift_monthly_brief.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)
    estimate = json.loads((out / "estimate.json").read_text(encoding="utf-8"))
    base = json.loads((out / "estimate_unadjusted.json").read_text(encoding="utf-8"))
    pretrend = json.loads((out / "pretrend_test.json").read_text(encoding="utf-8"))
    quality = json.loads((out / "quality.json").read_text(encoding="utf-8"))
    synthetic = quality.get("synthetic", False)
    placebos = pd.read_csv(out / "placebo_results.csv")
    event = pd.read_csv(out / "event_study.csv")
    robust = pd.read_csv(out / "robustness_results.csv")
    leads = event[event.month < -1]
    failed = int(((leads.lower > 0) | (leads.upper < 0)).sum())
    significant = int((placebos.p_value < .05).sum())
    pvalue = pretrend.get("p_value")
    ptext = f"{pvalue:.3g}" if pvalue is not None else "not estimable"
    statistic = pretrend.get("statistic")
    statistic_text = f"{statistic:.2f}" if statistic is not None else "not estimable"

    ink = colors.HexColor("#18363C")
    teal = colors.HexColor("#12645F")
    rule = colors.HexColor("#CFDAD9")
    doc = SimpleDocTemplate(
        str(dest), pagesize=letter, leftMargin=42, rightMargin=42,
        topMargin=50, bottomMargin=48, title="ZoneShift | Manhattan yellow taxis",
    )
    width = doc.width - 12  # SimpleDocTemplate adds six points on each side of the frame.
    title = ParagraphStyle("PageTitle", fontName="Times-Bold", fontSize=24, leading=29,
                           textColor=ink, alignment=TA_LEFT, spaceAfter=8)
    heading = ParagraphStyle("Section", fontName="Helvetica-Bold", fontSize=13, leading=17,
                             textColor=teal, spaceBefore=16, spaceAfter=6, keepWithNext=True)
    body = ParagraphStyle("Copy", fontName="Helvetica", fontSize=10, leading=14.5,
                          spaceAfter=7, textColor=ink)
    story = []

    def page(name, description):
        if story:
            story.append(PageBreak())
        story.extend([Paragraph(name, title), Paragraph(description, body)])

    def section(name):
        story.append(Paragraph(name, heading))

    def copy(text):
        story.append(Paragraph(text, body))

    def table(rows, fractions):
        grid = Table(rows, colWidths=[width * f for f in fractions], hAlign="LEFT", repeatRows=1)
        grid.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ink),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("TEXTCOLOR", (0, 1), (-1, -1), ink),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9.5),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F6F5")]),
            ("LINEBELOW", (0, 1), (-1, -1), .4, rule),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ]))
        story.extend([grid, Spacer(1, 8)])

    def figure(filename, height):
        if (out / filename).exists():
            story.append(Image(str(out / filename), width=width, height=height, kind="proportional"))

    def interval(bounds):
        return f"{bounds[0]:.1f}% to {bounds[1]:.1f}%"

    page("Congestion pricing and yellow taxi pickups",
         f"{estimate['n_zones']} Manhattan zones  /  {estimate['n_zone_days']:,} zone-days  /  "
         f"{quality['clean_rows']:,} trips retained citywide")
    copy("Simulated data for testing only." if synthetic else
         "<b>The policy's effect remains uncertain.</b> Pickups rose inside the congestion zone, "
         "but the estimated change relative to other areas switches direction depending on which zones "
         "we compare. The groups already followed different trends in 2024.")
    section("Estimated change relative to other Manhattan zones")
    rows = [["Model", "Change", "95% interval", "p-value"]]
    for name, model in [("Weather and holiday adjustment", estimate), ("Without that adjustment", base)]:
        rows.append([name, f"{model['percent_change']:+.1f}%", interval(model["ci95_percent"]),
                     f"{model['p_value']:.3g}"])
    table(rows, [.42, .15, .26, .17])
    copy(f"Using raw counts, the adjusted difference is {estimate['level_change_trips_zone_day']:+.1f} "
         "pickups per zone per day. The percentage estimate measures relative growth on a log scale. "
         "Small zones can grow quickly in percentage terms while adding few trips.")
    section("What changes with the comparison area?")
    rows = [["Comparison area", "Change", "95% interval", "p-value", "Total zones"]]
    for row in robust.itertuples():
        rows.append([row.specification.replace(" (weather/holiday adjusted)", ""),
                     f"{row.percent_change:+.1f}%", interval(ast.literal_eval(row.ci95_percent)),
                     f"{row.p_value:.3g}", str(int(row.n_zones))])
    table(rows, [.31, .13, .24, .16, .16])
    copy("Each model uses the same group of congestion-zone pickups. Total zones include both groups.")
    section("Study design")
    copy(f"We compare {estimate['pre_period'][0]} through {estimate['pre_period'][1]} with "
         f"{estimate['post_period'][0]} through {estimate['post_period'][1]}. Pricing began January 5, "
         "2025. We exclude January to keep the launch month separate.")
    copy("The difference-in-differences model uses log(1 + daily pickups), zone and date fixed effects "
         "and standard errors clustered by zone. The adjusted model allows the two groups to respond "
         "differently to daily temperature, precipitation, snowfall and federal holidays. Weather comes "
         "from a single central NYC location.")

    page("How pickups changed across Manhattan",
         "The map compares average daily pickups in 2024 with the period after the launch month. "
         "Dark outlines identify zones on the MTA list. Colors stop changing at a 50% gain or loss.")
    figure("zone_map.png", 400)
    section("Reading the map")
    copy("The percentage for each zone compares its own daily averages. Local changes in travel, "
         "taxi availability and reporting can all move these figures. A small starting count can make "
         "even a modest increase in trips look large.")
    copy("The MTA lists 38 taxi zones in the charging area. Pickup locations approximate exposure. "
         "They cannot show the exact route or whether a passenger moved a pickup across the boundary.")
    section("Trip coverage")
    copy(f"Of {quality['raw_rows']:,} source records, {quality['raw_rows']-quality['clean_rows']:,} "
         "failed the timestamp, study date, distance, fare, zone or duration checks. Each excluded "
         "record counts once under the first rule it failed.")

    page("Were the groups already changing differently?",
         f"December 2024 is the reference month. Before launch, {failed} of {len(leads)} monthly "
         f"intervals exclude zero. The joint test of those pre-policy differences gives a Wald "
         f"statistic of {statistic_text} and a p-value of {ptext}.")
    figure("event_study.png", 254)
    section("Testing dates before the policy began")
    copy("Each row uses only 2024 observations and treats a different date as a hypothetical launch. "
         "An apparent change before pricing began raises doubts about attributing later differences to pricing.")
    rows = [["Hypothetical launch", "Estimate in log points", "p-value"]]
    for row in placebos.itertuples():
        rows.append([row.placebo_date, f"{row.estimate:+.4f}", f"{row.p_value:.3g}"])
    table(rows, [.4, .36, .24])
    copy(f"{significant} of {len(placebos)} tests had a p-value below 0.05. The dates share observations, "
         "so these tests are related. Read them alongside the monthly estimates above.")

    page("Daily demand and other outcomes",
         "Each line follows the daily average across the zones in one group. The gap marks January 2025.")
    figure("daily_trends.png", 245)
    b = json.loads((out / "forecast.json").read_text())
    section("How did the weekday forecast perform?")
    copy(f"Across all treated zones, pickups averaged {b['actual_daily']:,.0f} per day against "
         f"{b['expected_daily']:,.0f} expected ({b['gap_pct']:+.1f}%). The forecast repeats weekday "
         f"averages from the last eight weeks of 2024. In {b['folds']} rolling 28-day tests, the mean "
         f"absolute error was {b['mae']:,.0f} pickups per day. This benchmark misses annual seasonality.")
    if (out / "sensitivity.csv").exists():
        section("Additional adjusted comparisons")
        rows = [["Outcome", "Change", "95% interval", "Zones"]]
        for name, effect, low, high, zones in pd.read_csv(out / "sensitivity.csv").itertuples(index=False, name=None):
            rows.append([name, f"{effect:+.1f}%", interval([low, high]), str(zones)])
        table(rows, [.44, .15, .28, .13])
        copy("Fare and duration use zones with positive daily means throughout. Trip mix can affect both.")
    section("Sources")
    copy("NYC TLC yellow taxi records, MTA Central Business District taxi zones, NYC Open Data boundaries "
         "and Open-Meteo historical weather. The project manifests record file sources and checksums.")

    def furniture(canvas, document):
        canvas.saveState()
        canvas.setFillColor(teal)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(48, 758, "ZoneShift")
        canvas.drawRightString(564, 758, "SIMULATED DATA" if synthetic else "MANHATTAN   /   2024-2025")
        canvas.setStrokeColor(rule)
        canvas.line(48, 749, 564, 749)
        canvas.line(48, 44, 564, 44)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(48, 29, "Yellow taxi research brief")
        canvas.drawRightString(564, 29, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=furniture, onLaterPages=furniture)
    return dest
