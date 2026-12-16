from __future__ import annotations

import json
import ast
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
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

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Kicker", parent=styles["Normal"], fontName="Helvetica-Bold",
                              fontSize=8, textColor=colors.HexColor("#176b72"), spaceAfter=6))
    styles.add(ParagraphStyle(name="Subhead", parent=styles["Heading2"], fontName="Helvetica-Bold",
                              fontSize=13, leading=16, textColor=colors.HexColor("#153a4a"),
                              spaceBefore=9, spaceAfter=5))
    styles.add(ParagraphStyle(name="BodySmall", parent=styles["BodyText"], fontSize=8.5, leading=12,
                              spaceAfter=5, alignment=TA_LEFT))
    styles.add(ParagraphStyle(name="Alert", parent=styles["BodyText"], fontName="Helvetica-Bold",
                              fontSize=9, leading=13, textColor=colors.HexColor("#8c2f24"),
                              backColor=colors.HexColor("#fff1ed"), borderColor=colors.HexColor("#e7b5aa"),
                              borderWidth=.5, borderPadding=8, spaceBefore=4, spaceAfter=10))
    doc = SimpleDocTemplate(str(dest), pagesize=letter, rightMargin=.58*inch, leftMargin=.58*inch,
                            topMargin=.55*inch, bottomMargin=.55*inch,
                            title="ZoneShift monthly analysis brief")
    coverage = "SYNTHETIC DEMO DATA - NOT AN EMPIRICAL ANALYSIS" if synthetic else "24 monthly TLC files | Jan 2024-Dec 2025 | 84.4M retained trips"
    story = [Paragraph("ZONESHIFT  /  NYC TAXI POLICY ANALYSIS", styles["Kicker"]),
             Paragraph("Congestion pricing and yellow taxi pickups", styles["Title"]),
             Paragraph(coverage, styles["BodySmall"]),
             Paragraph("INCONCLUSIVE OBSERVATIONAL RESULT. The adjusted model estimates a pickup change of "
                       f"{estimate['percent_change']:.1f}% (95% CI {estimate['ci95_percent'][0]:.1f}% to "
                       f"{estimate['ci95_percent'][1]:.1f}%, p={estimate['p_value']:.3g}). However, "
                       f"{failed} of {len(leads)} pre-policy monthly intervals exclude zero, the joint "
                       f"pre-trend test has p={ptext}, and {significant} of {len(placebos)} fake-date "
                       "placebos are significant. Do not present this estimate as the policy's causal effect.", styles["Alert"]),
             Paragraph("Estimate at a glance", styles["Subhead"])]
    results = [["Model", "Pickup change", "95% CI", "p-value"],
               ["Weather/holiday adjusted", f"{estimate['percent_change']:.1f}%",
                f"{estimate['ci95_percent'][0]:.1f}% to {estimate['ci95_percent'][1]:.1f}%", f"{estimate['p_value']:.3g}"],
               ["Without weather/holiday controls", f"{base['percent_change']:.1f}%",
                f"{base['ci95_percent'][0]:.1f}% to {base['ci95_percent'][1]:.1f}%", f"{base['p_value']:.3g}"]]
    table = Table(results, colWidths=[2.6*inch, 1.15*inch, 1.7*inch, .8*inch], repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#153a4a")),
                               ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                               ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
                               ("FONTNAME", (0,1), (-1,-1), "Helvetica"),
                               ("FONTSIZE", (0,0), (-1,-1), 8),
                               ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f1f6f6")]),
                               ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#cbd5d8")),
                               ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
                               ("LEFTPADDING", (0,0), (-1,-1), 7), ("RIGHTPADDING", (0,0), (-1,-1), 7),
                               ("TOPPADDING", (0,0), (-1,-1), 6), ("BOTTOMPADDING", (0,0), (-1,-1), 6)]))
    story += [table, Spacer(1, 8), Paragraph("Research design", styles["Subhead"]),
              Paragraph("The outcome is log(1 + daily pickups) by taxi zone. Treatment uses the MTA's 38-zone "
                        "Central Business District crosswalk. Difference-in-differences includes zone and date "
                        "fixed effects; standard errors are clustered by zone. January 2025 is excluded as a "
                        "transition month; December 2024 is the event-study reference month.", styles["BodySmall"]),
              Paragraph("Daily mean temperature, precipitation, snowfall, and US federal-holiday flags enter as "
                        "treated-group interactions. Date fixed effects absorb common citywide daily shocks. "
                        "The weather series is one grid point for central NYC, not zone-specific observations.", styles["BodySmall"]),
              Paragraph("Alternative comparison groups", styles["Subhead"])]
    rdata = [["Comparison", "Change", "95% CI", "p-value", "Zones"]]
    for _, r in robust.iterrows():
        ci_values = ast.literal_eval(str(r.ci95_percent))
        ci = f"{float(ci_values[0]):.1f}% to {float(ci_values[1]):.1f}%"
        spec = str(r.specification).replace(" (weather/holiday adjusted)", "")
        rdata.append([spec, f"{r.percent_change:.1f}%", ci, f"{r.p_value:.3g}", str(int(r.n_zones))])
    rtable = Table(rdata, colWidths=[2.3*inch, .8*inch, 1.6*inch, .75*inch, .55*inch], repeatRows=1)
    rtable.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#176b72")),
                                ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
                                ("FONTSIZE", (0,0), (-1,-1), 7.4), ("GRID", (0,0), (-1,-1), .3, colors.HexColor("#cbd5d8")),
                                ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f1f6f6")]),
                                ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
                                ("LEFTPADDING", (0,0), (-1,-1), 5), ("RIGHTPADDING", (0,0), (-1,-1), 5),
                                ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5)]))
    story += [Paragraph("Sensitivity estimates include weather and holiday interactions.", styles["BodySmall"]),
              rtable, PageBreak(), Paragraph("Zone-level descriptive map", styles["Subhead"]),
              Paragraph("Observed pickup change by taxi zone from 2024 to February-December 2025. Colors are clipped at +/-50% for readability. Dark outlines identify MTA treatment zones. These are unadjusted descriptive differences, not causal estimates.", styles["BodySmall"])]
    map_path = out / "zone_map.png"
    if map_path.exists():
        story.append(Image(str(map_path), width=7.15*inch, height=6.15*inch, kind="proportional"))
    story += [PageBreak(), Paragraph("Event study and placebo checks", styles["Subhead"]),
              Paragraph(f"Monthly lead coefficients are jointly tested against zero using zone-clustered uncertainty: "
                        f"Wald statistic {statistic_text}, p={ptext}. "
                        f"{failed} of {len(leads)} lead-month intervals exclude zero. December 2024 is the reference month; January 2025 is excluded.", styles["BodySmall"])]
    event_path = out / "event_study.png"
    if event_path.exists(): story.append(Image(str(event_path), width=7.15*inch, height=3.55*inch, kind="proportional"))
    placebo_rows = [["Fake date", "Estimate (log points)", "p-value"]]
    for _, p in placebos.iterrows():
        placebo_rows.append([p.placebo_date, f"{p.estimate:.3f}", f"{p.p_value:.3g}"])
    placebo_table = Table(placebo_rows, colWidths=[2.0*inch, 2.0*inch, 1.1*inch], repeatRows=1)
    placebo_table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#153a4a")),
                                       ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                                       ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
                                       ("FONTSIZE", (0,0), (-1,-1), 8),
                                       ("GRID", (0,0), (-1,-1), .3, colors.HexColor("#cbd5d8")),
                                       ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f1f6f6")]),
                                       ("TOPPADDING", (0,0), (-1,-1), 4), ("BOTTOMPADDING", (0,0), (-1,-1), 4)]))
    story += [Spacer(1, 5), placebo_table, PageBreak(), Paragraph("Daily pickup trends and data quality", styles["Subhead"]),
              Paragraph("The gray band marks the January transition month omitted from the model. Zone counts are averaged within the treated and comparison groups.", styles["BodySmall"])]
    trends_path = out / "daily_trends.png"
    if trends_path.exists(): story.append(Image(str(trends_path), width=7.15*inch, height=3.55*inch, kind="proportional"))
    story += [Paragraph("Data quality and limitations", styles["Subhead"]),
              Paragraph(f"Source rows: {quality['raw_rows']:,}; retained after sequential checks: "
                        f"{quality['clean_rows']:,}. Daily trip fee and zone-touch checks are reported in the "
                        "companion CSVs. Taxi zones approximate neighborhoods, not road-level entry into the "
                        "charge area; trips can move between treated and control zones. The estimate is limited "
                        "to yellow taxi pickups and does not measure total vehicle traffic, transit use, driver "
                        "income, or welfare. The pre-trends and placebos currently make causal attribution "
                        "unreliable.", styles["BodySmall"]),
              Paragraph("Sources: NYC TLC yellow taxi trip records and data dictionary; MTA Central Business "
                        "District taxi-zone list; Open-Meteo Historical Weather Archive. Weather and trip files "
                        "are identified by source URL and SHA-256 in the project manifests.", styles["BodySmall"])]

    b = json.loads((out/'forecast.json').read_text())
    story += [Paragraph("Seasonal cross-check",styles["Subhead"]),
              Paragraph(f"Daily pickups across treated zones averaged {b['actual_daily']:,.0f} against an eight-week weekday forecast of {b['expected_daily']:,.0f} ({b['gap_pct']:+.1f}%). Across {b['folds']} rolling 28-day backtests, mean absolute error was {b['mae']:,.0f} pickups per day. The forecast tracks total volume. The regression gives each zone equal weight and measures relative growth. The two approaches can disagree even when pickups rise.",styles["BodySmall"])]
    if (out/'sensitivity.csv').exists():
        story.append(Paragraph("Additional adjusted comparisons",styles["Subhead"]))
        for name, effect, low, high, zones in pd.read_csv(out/'sensitivity.csv').itertuples(index=False,name=None):
            story.append(Paragraph(f"{name}   {effect:+.1f}% (95% CI {low:+.1f}% to {high:+.1f}%, {zones} zones)",styles["BodySmall"]))
        story.append(Paragraph("Fare and time use zones with positive daily means throughout. Trip mix can change both.",styles["BodySmall"]))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#d8e1e3")); canvas.line(.58*inch, .42*inch, 7.92*inch, .42*inch)
        canvas.setFont("Helvetica", 7); canvas.setFillColor(colors.HexColor("#596c73"))
        canvas.drawString(.58*inch, .27*inch, "ZoneShift | Exploratory analysis | Data: TLC / MTA / Open-Meteo")
        canvas.drawRightString(7.92*inch, .27*inch, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return dest
