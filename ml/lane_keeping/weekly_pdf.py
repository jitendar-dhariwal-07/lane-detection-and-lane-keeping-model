"""Five-page LaneGuard performance report from aggregated source records."""
from datetime import datetime, timezone
import hashlib
import json


def report_identity(report):
    content = {k: v for k, v in report.items() if k not in
               {"report_id", "report_status", "report_generated_at", "report_archive", "today", "available_weeks"}}
    encoded = json.dumps({"format": 2, "report": content}, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()[:20]


def write_weekly_pdf(report, destination, display_name="Local driver", generated_at=None):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, Table, TableStyle
    from reportlab.pdfgen import canvas
    from xml.sax.saxutils import escape

    identity = report_identity(report)
    generated_at = generated_at or datetime.now(timezone.utc).isoformat()
    c = canvas.Canvas(destination, pagesize=A4)
    c.setTitle("LaneGuard weekly performance")
    width, height = A4
    navy, cyan, ink, muted = "#102638", "#1689AA", "#173044", "#526879"
    pct = lambda x: "Unavailable" if x is None else f"{x:.1f}%"
    duration = lambda x: "Unavailable" if x is None else f"{x:.1f} s"
    def color(value):
        return colors.HexColor(value)
    def text(x, y, value, size=10, shade=ink, bold=False):
        c.setFillColor(color(shade))
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(x, y, str(value))
    def paragraph(x, top, value, available=505, size=10):
        style = ParagraphStyle("body", fontName="Helvetica", fontSize=size, leading=size*1.4,
                               textColor=color(ink))
        para = Paragraph(escape(str(value)), style)
        _, h = para.wrap(available, 700)
        para.drawOn(c, x, top-h)
        return top-h-9
    def page(number, title, subtitle):
        c.setFillColor(color(navy))
        c.rect(0, height-105, width, 105, fill=1, stroke=0)
        text(36, height-27, "LANEGUARD  /  DRIVER PERFORMANCE", 10, "#63D9EF", True)
        text(36, height-58, title, 21, "#FFFFFF", True)
        text(36, height-82, subtitle, 10, "#C4DDE9")
        c.setStrokeColor(color("#C9DCE5"))
        c.line(36, 39, width-36, 39)
        text(36, 24, "Report " + identity, 8, muted)
        text(width-94, 24, f"Page {number} / 5", 8, muted)
    def heading(y, value):
        text(36, y, value, 14, navy, True)
        return y-22
    def table(y, rows, widths, fontsize=8):
        t = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),color(navy)),
            ("TEXTCOLOR",(0,0),(-1,0),colors.white), ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),
            ("FONTNAME",(0,1),(-1,-1),"Helvetica"), ("FONTSIZE",(0,0),(-1,-1),fontsize),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[color("#EAF4F8"),colors.white]),
            ("VALIGN",(0,0),(-1,-1),"MIDDLE"), ("TOPPADDING",(0,0),(-1,-1),8),
            ("BOTTOMPADDING",(0,0),(-1,-1),8)]))
        _, h = t.wrap(available_width := sum(widths), 700)
        t.drawOn(c, 36, y-h)
        return y-h-22
    def bars(y, key, title):
        y = heading(y, title)
        for d in report["daily"]:
            value = d.get(key)
            text(36, y, d["date"], 9, muted)
            c.setFillColor(color("#E2EDF2")); c.rect(115, y-2, 300, 10, fill=1, stroke=0)
            if value is not None:
                c.setFillColor(color(cyan)); c.rect(115, y-2, min(100, max(0, value))*3, 10, fill=1, stroke=0)
            text(430, y, pct(value), 9)
            y -= 14
        return y-15

    page(1, "Weekly performance overview", report["start_date"] + " to " + report["end_date"])
    y = 710
    y = paragraph(36, y, f"Driver: {display_name}  |  Week {report.get('week_number', 1)}")
    profiles = sorted({v.get("drive_side", "Unknown") for v in report.get("vehicle_profiles", [])})
    y = paragraph(36, y, "Vehicle: " + (", ".join(profiles) if profiles else "Unavailable"))
    y = paragraph(36, y, "Generated: " + generated_at[:19].replace("T", " "))
    y = heading(y-12, "Activity and completion")
    streak = report.get("streak", {})
    y = paragraph(36, y, f"Qualifying days this week: {report['active_days']} / 7  |  Total qualifying days: {report.get('total_qualifying_days', 'Unavailable')}")
    y = paragraph(36, y, f"Current day streak: {streak.get('current', 0)}  |  Best day streak: {streak.get('longest', 0)}")
    y = paragraph(36, y, f"Analysed: {duration(report.get('analysed_seconds'))}  |  Valid: {duration(report['valid_seconds'])}  |  Valid sessions: {report.get('valid_sessions', report['sessions'])}")
    y = heading(y-14, "Performance indicators")
    for label, key in [("Lane keeping", "lane_keeping_pct"), ("Lane breach", "breach_pct"), ("Drift", "drift_pct")]:
        text(36, y, label, 11, ink, True)
        text(170, y, pct(report.get(key)), 11, cyan, True)
        y -= 28
    paragraph(36, y-12, "Data quality: " + report.get("quality_status", "Unavailable"))
    c.showPage()

    page(2, "Daily performance breakdown", "Seven-day calendar and recorded activity")
    rows = [["Day / date", "Sessions", "Total s", "Valid s", "Keep", "Breach", "Drift", "L / R", "Quality"]]
    for d in report["daily"]:
        rows.append([f"{d.get('day_number', '')} {d['date'][5:]}", str(d["sessions"]),
            f"{d.get('analysed_seconds', sum(d['seconds'].values())):.1f}", f"{d['valid_seconds']:.1f}",
            pct(d["lane_keeping_pct"]), pct(d["breach_pct"]), pct(d.get("drift_pct")),
            f"{d['events']['breach_left']}/{d['events']['breach_right']}", d.get("quality_status", d["status"])])
    y = table(710, rows, [70,52,50,50,52,52,52,40,94], 7)
    heading(y, "Calendar states")
    y -= 25
    for d in report["daily"]:
        text(36, y, f"{d['date']}   {d.get('calendar_state', d['status'])}", 10, muted)
        y -= 18
    c.showPage()

    page(3, "Lane-keeping analysis", "Duration-weighted model estimates")
    sec, ev = report["seconds"], report["events"]
    y = 710
    for label, value in [
        ("Lane-safe duration", duration(sec["safe"])),
        ("Breach duration", duration(sec["breach_left"]+sec["breach_right"])),
        ("Left breach", duration(sec["breach_left"]) + " / " + pct(report["breach_left_pct"])),
        ("Right breach", duration(sec["breach_right"]) + " / " + pct(report["breach_right_pct"])),
        ("Drift events L / R", f"{ev['drift_left']} / {ev['drift_right']}"),
        ("Boundary approaches", f"{ev['drift_left']+ev['drift_right']} (drift-event proxy)"),
        ("Mean lateral offset", report.get("average_offset")),
        ("Maximum absolute offset", report.get("max_abs_offset")),
        ("Mean detection confidence", report.get("average_confidence")),
        ("Uncertain duration", duration(sec["uncertain"]))]:
        text(36, y, label, 9, muted)
        text(290, y, "Unavailable" if value is None else value, 9)
        y -= 17
    y = bars(y-14, "lane_keeping_pct", "Daily lane keeping")
    y = bars(y, "breach_pct", "Daily lane breach")
    bars(y, "drift_pct", "Daily drift")
    c.showPage()

    page(4, "Events and insights", "Recorded events and evidence-based comparisons")
    y = 710
    for label, key in [("Best day", "best_day"), ("Highest-breach day", "highest_breach_day"),
                       ("Frequent breach direction", "frequent_breach_direction")]:
        y = paragraph(36, y, label + ": " + str(report.get(key) or "Unavailable"))
    change = report.get("change_percentage_points")
    y = paragraph(36, y, "Prior week change: " + ("Unavailable" if change is None else f"{change:+.1f} percentage points"))
    y = heading(y-8, "Recorded breach events")
    events = report.get("event_details", [])[:10]
    if events:
        rows = [["Time / source", "Direction", "Duration", "Peak offset"]]
        for e in events:
            rows.append([str(e.get("time") or "Unavailable")[:30], str(e.get("direction") or "Unknown"),
                         duration(e.get("duration_sec")), str(e.get("peak_offset") if e.get("peak_offset") is not None else "Unavailable")])
        y = table(y, rows, [205,85,85,90], 8)
    else:
        y = paragraph(36, y, "Event timestamps were not recorded for this period.")
    y = heading(y-8, "Observations")
    if report.get("highest_breach_day"):
        y = paragraph(36, y, "Review the highest-breach day alongside its valid duration and recorded events.")
    else:
        y = paragraph(36, y, "Insufficient data for a reliable performance comparison.")
    paragraph(36, y, "Events shown are the longest recorded events, up to ten. Video times are source-relative.")
    c.showPage()

    page(5, "Methodology and data quality", "Definitions, provenance and limitations")
    y = 710
    for title, body in [
        ("Calculation", "Lane keeping, breach and drift percentages divide their respective non-overlapping durations by total lane-evaluable duration. Uncertain intervals and unconfirmed short breaches are excluded."),
        ("Completion", f"A day requires {report['minimum_valid_seconds']:.0f} valid seconds and at least {report.get('minimum_valid_fraction', .5)*100:.0f}% evaluable time. Future days cannot qualify. A weekly streak requires one qualifying day per week."),
        ("Model context", json.dumps(report.get("model_contexts") or "Historical model metadata unavailable", sort_keys=True)),
        ("Vehicle and calibration", ", ".join(profiles) if profiles else "Vehicle configuration unavailable"),
        ("Calibration", "Image-space offsets are approximate and are not physical distances. Boundary approaches use drift events as a proxy. Historical sessions may lack event or model metadata."),
        ("Limitations", "LaneGuard provides AI-based driving analysis. It is not a certified safety assessment. Lighting, occlusion, road markings and camera placement can affect results.")]:
        y = heading(y, title)
        y = paragraph(36, y, body, size=10)-9
    c.showPage()
    c.save()
    return identity
