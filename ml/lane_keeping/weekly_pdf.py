"""Render a weekly report produced by weekly_report using ReportLab."""
from datetime import datetime, timezone
import hashlib
import json


def write_weekly_pdf(report, destination, display_name="Local driver"):
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    generated = datetime.now(timezone.utc).isoformat()
    identity = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()[:16]
    styles = getSampleStyleSheet()
    safe = lambda value: escape(str(value))
    pct = lambda value: f"{value:.1f}%" if value is not None else "Unavailable"
    doc = SimpleDocTemplate(destination, pagesize=(210 * mm, 297 * mm),
                            title="LaneGuard weekly performance")
    story = [Paragraph("LaneGuard weekly performance", styles["Title"]),
             Paragraph(f"{safe(display_name)} · {safe(report['start_date'])} to {safe(report['end_date'])}", styles["Normal"]),
             Paragraph(f"Report {identity} · {safe(report['timezone'])}<br/>Generated {generated}", styles["Normal"]),
             Spacer(1, 8 * mm), Paragraph("Weekly overview", styles["Heading2"]),
             Paragraph(f"Lane keeping {pct(report['lane_keeping_pct'])} · Breach {pct(report['breach_pct'])} · Drift {pct(report['drift_pct'])}", styles["Normal"]),
             Paragraph(f"Valid duration {report['valid_seconds']:.1f}s · Uncertain {report['seconds']['uncertain']:.1f}s · Sessions {report['sessions']}", styles["Normal"]),
             Paragraph(f"Active days {report['active_days']} of 7 · Confirmed breaches {report['events']['breach_left'] + report['events']['breach_right']}", styles["Normal"]),
             Paragraph(f"Weekly streak {report.get('streak', {}).get('consecutive_weeks', 0)} weeks · Daily streak {report.get('streak', {}).get('current', 0)} days · Weekend active {report.get('weekend', {}).get('active_days', 0)}/2", styles["Normal"]),
             Spacer(1, 5 * mm), Paragraph("Daily breakdown", styles["Heading2"])]
    rows = [["Date", "Sessions", "Valid (s)", "Keeping", "Breach", "Drifts"]]
    for day in report["daily"]:
        rows.append([day["date"], day["sessions"], f"{day['valid_seconds']:.1f}",
                     pct(day["lane_keeping_pct"]), pct(day["breach_pct"]),
                     day["events"]["drift_left"] + day["events"]["drift_right"]])
    table = Table(rows, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102638")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#E4F2FB"), colors.HexColor("#C5DDE8")]),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 7)]))
    story.extend([table, Spacer(1, 7 * mm), Paragraph("Daily lane keeping", styles["Heading2"])])
    from reportlab.graphics.shapes import Drawing, Rect, String
    chart = Drawing(440, 110)
    for i, day in enumerate(report["daily"]):
        value = day["lane_keeping_pct"]
        x = 12 + i * 61
        chart.add(String(x, 3, day["date"][5:], fontSize=8))
        if value is not None:
            chart.add(Rect(x, 17, 30, value * .8, fillColor=colors.HexColor("#1689AA"), strokeColor=None))
        chart.add(String(x, 100, pct(value), fontSize=7))
    story.extend([chart, Spacer(1, 5 * mm), Paragraph(
        "Percentages use valid lane-evaluable duration. Uncertain intervals and unconfirmed short breaches are excluded. "
        "These are model estimates and do not constitute a certified driving-safety assessment.", styles["Normal"])])
    doc.build(story)
    return identity
