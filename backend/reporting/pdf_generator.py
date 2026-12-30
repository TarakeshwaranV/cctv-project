"""Pure ReportLab PDF Audit Report Generator (no matplotlib required!).

Generates crisp, publication-grade multi-page PDF safety audit reports containing:
  - Executive summary & headline KPIs
  - Native vector charts: CPI curve (with WARN/HIGH/CRITICAL bands), People Count curve,
    and Hazard Severity breakdown bars
  - Deduplicated Event Timeline table (exact video time, severity level, score, confidence)
  - Embedded redacted evidence images per hazard event (first / peak / last)
  - Model provenance & SHA-256 integrity hashes
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Dict, List, Optional

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_PRIMARY = colors.HexColor("#111827")
_ACCENT = colors.HexColor("#2563EB")
_WARN = colors.HexColor("#D97706")
_HIGH = colors.HexColor("#EA580C")
_CRIT = colors.HexColor("#DC2626")
_OK = colors.HexColor("#059669")
_MUTED = colors.HexColor("#6B7280")
_LIGHT_BG = colors.HexColor("#F3F4F6")
_BORDER = colors.HexColor("#E5E7EB")


def _fmt_time(seconds: float) -> str:
    s = max(0.0, float(seconds or 0.0))
    m, sec = divmod(int(s), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


def _severity_color(sev: str):
    s = str(sev or "").upper()
    if s == "CRITICAL":
        return _CRIT
    if s == "HIGH":
        return _HIGH
    if s == "WARN":
        return _WARN
    return _OK


def _downsample(timeline: List[Dict[str, Any]], max_pts: int = 80) -> List[Dict[str, Any]]:
    if len(timeline) <= max_pts:
        return timeline
    n = len(timeline)
    return [timeline[round(i * (n - 1) / (max_pts - 1))] for i in range(max_pts)]


def _build_cpi_chart(timeline: List[Dict[str, Any]], duration: float) -> Drawing:
    w, h = 480, 145
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, fillColor=colors.white, strokeColor=_BORDER, strokeWidth=0.5))
    d.add(String(12, h - 14, "Crowd Pressure Index (CPI) Over Time", fontSize=9, fontName="Helvetica-Bold", fillColor=_PRIMARY))

    if not timeline:
        d.add(String(12, h / 2, "No timeline data available.", fontSize=8, fillColor=_MUTED))
        return d

    samples = _downsample(timeline, 70)
    pts = [(float(f.get("timestamp_sec", i)), max(0.0, min(100.0, float(f.get("cpi_score", 0.0))))) for i, f in enumerate(samples)]
    x_max = max(1.0, duration or pts[-1][0] or 1.0)

    plot = LinePlot()
    plot.x, plot.y, plot.width, plot.height = 42, 24, w - 62, h - 48
    plot.data = [pts]
    plot.xValueAxis.valueMin = 0
    plot.xValueAxis.valueMax = x_max
    plot.yValueAxis.valueMin = 0
    plot.yValueAxis.valueMax = 100
    plot.yValueAxis.valueStep = 25
    plot.xValueAxis.labels.fontSize = 6.5
    plot.yValueAxis.labels.fontSize = 6.5
    plot.xValueAxis.labelTextFormat = lambda v: _fmt_time(v)
    plot.lines[0].strokeColor = _ACCENT
    plot.lines[0].strokeWidth = 1.6
    d.add(plot)

    # Threshold reference lines (WARN 40, HIGH 70, CRITICAL 85)
    for val, col, label in [(40, _WARN, "WARN 40"), (70, _HIGH, "HIGH 70"), (85, _CRIT, "CRIT 85")]:
        ly = plot.y + (val / 100.0) * plot.height
        d.add(Line(plot.x, ly, plot.x + plot.width, ly, strokeColor=col, strokeWidth=0.6, strokeDashArray=[3, 2]))
        d.add(String(plot.x + plot.width - 38, ly + 2, label, fontSize=5.5, fillColor=col))
    return d


def _build_people_chart(timeline: List[Dict[str, Any]], duration: float) -> Drawing:
    w, h = 480, 135
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, fillColor=colors.white, strokeColor=_BORDER, strokeWidth=0.5))
    d.add(String(12, h - 14, "Estimated People Count Over Time", fontSize=9, fontName="Helvetica-Bold", fillColor=_PRIMARY))

    if not timeline:
        d.add(String(12, h / 2, "No timeline data available.", fontSize=8, fillColor=_MUTED))
        return d

    samples = _downsample(timeline, 70)
    pts = [(float(f.get("timestamp_sec", i)), float(f.get("people_count", 0))) for i, f in enumerate(samples)]
    y_max = max(5.0, max(p[1] for p in pts) * 1.15)
    x_max = max(1.0, duration or pts[-1][0] or 1.0)

    plot = LinePlot()
    plot.x, plot.y, plot.width, plot.height = 42, 24, w - 62, h - 46
    plot.data = [pts]
    plot.xValueAxis.valueMin = 0
    plot.xValueAxis.valueMax = x_max
    plot.yValueAxis.valueMin = 0
    plot.yValueAxis.valueMax = y_max
    plot.xValueAxis.labels.fontSize = 6.5
    plot.yValueAxis.labels.fontSize = 6.5
    plot.xValueAxis.labelTextFormat = lambda v: _fmt_time(v)
    plot.yValueAxis.labelTextFormat = "%.0f"
    plot.lines[0].strokeColor = _OK
    plot.lines[0].strokeWidth = 1.6
    d.add(plot)
    return d


def _build_hazard_bar_chart(events: List[Dict[str, Any]]) -> Optional[Drawing]:
    if not events:
        return None
    counts: Dict[str, int] = {}
    for ev in events:
        ht = str(ev.get("hazard_type", "other")).replace("_", " ").title()
        counts[ht] = counts.get(ht, 0) + 1
    labels = list(counts.keys())[:8]
    values = [counts[k] for k in labels]

    w, h = 480, 125
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, fillColor=colors.white, strokeColor=_BORDER, strokeWidth=0.5))
    d.add(String(12, h - 14, "Confirmed Hazard Events by Type", fontSize=9, fontName="Helvetica-Bold", fillColor=_PRIMARY))

    bc = VerticalBarChart()
    bc.x, bc.y, bc.width, bc.height = 42, 26, w - 62, h - 50
    bc.data = [values]
    bc.categoryAxis.categoryNames = labels
    bc.categoryAxis.labels.fontSize = 6.5
    bc.valueAxis.valueMin = 0
    bc.valueAxis.valueMax = max(2, max(values) + 1)
    bc.valueAxis.valueStep = 1
    bc.valueAxis.labels.fontSize = 6.5
    bc.bars[0].fillColor = _HIGH
    bc.barLabelFormat = "%d"
    bc.barLabels.fontSize = 6.5
    d.add(bc)
    return d


def generate_video_audit_pdf(result: Dict[str, Any], frames_dir: Path) -> bytes:
    """Build a complete PDF safety audit report for an analyzed video and return PDF bytes."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"WatchAI Audit Report - {result.get('filename', result.get('video_id', 'video'))}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Heading1"], fontSize=17, textColor=_PRIMARY, spaceAfter=4)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=8.5, textColor=_MUTED, spaceAfter=10)
    h2_style = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11.5, textColor=_PRIMARY, spaceBefore=12, spaceAfter=6)
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontSize=8.5, textColor=_PRIMARY, leading=11.5)
    small_style = ParagraphStyle("Small", parent=styles["Normal"], fontSize=7, textColor=_MUTED, leading=9.5)

    vid = str(result.get("video_id", "unknown"))
    ref_id = f"AN-{vid[:8].upper()}"
    filename = str(result.get("filename", "Uploaded CCTV Video"))
    duration = float(result.get("duration_seconds", 0.0) or 0.0)
    fps = float(result.get("fps", 0.0) or 0.0)
    metrics = result.get("summary_metrics") or {}
    events = result.get("events") or []
    timeline = result.get("timeline") or []
    provenance = result.get("provenance") or {}
    integrity = result.get("integrity") or {}

    story: List[Any] = []
    story.append(Paragraph("WatchAI - CCTV Multi-Hazard Safety Audit Report", title_style))
    story.append(Paragraph(
        f"Analysis ID: <b>{ref_id}</b> &nbsp;|&nbsp; Source File: <b>{filename}</b> &nbsp;|&nbsp; "
        f"Duration: {_fmt_time(duration)} ({fps:.1f} FPS) &nbsp;|&nbsp; Mode: {provenance.get('analysis_mode', 'balanced')}",
        sub_style,
    ))
    story.append(Paragraph(result.get("summary", "Automated video analysis completed."), body_style))
    story.append(Spacer(1, 8))

    # KPI Summary Grid
    max_cpi = float(metrics.get("max_cpi", 0.0))
    sev_band = "CRITICAL" if max_cpi >= 85 else "HIGH" if max_cpi >= 70 else "WARN" if max_cpi >= 40 else "INFO"
    kpi_data = [
        ["Peak People (est.)", "Peak Density (est.)", "Max CPI / Band", "Confirmed Events", "Frames Analyzed"],
        [
            str(metrics.get("peak_people_count", 0)),
            f"{float(metrics.get('peak_density_per_m2', 0.0)):.2f} / m²",
            f"{max_cpi:.1f} ({sev_band})",
            str(len(events) if events else metrics.get("event_count", 0)),
            f"{result.get('processed_frames', 0)} / {result.get('total_frames', 0)}",
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[96, 96, 98, 92, 98])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _PRIMARY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7.5),
        ("BACKGROUND", (0, 1), (-1, 1), _LIGHT_BG),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 10.5),
        ("TEXTCOLOR", (2, 1), (2, 1), _severity_color(sev_band)),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, _BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(kpi_tbl)
    story.append(Spacer(1, 10))

    # Visual Charts
    story.append(Paragraph("1. Timeline Analytics & Hazard Distribution", h2_style))
    story.append(_build_cpi_chart(timeline, duration))
    story.append(Spacer(1, 8))
    story.append(_build_people_chart(timeline, duration))
    bar = _build_hazard_bar_chart(events)
    if bar is not None:
        story.append(Spacer(1, 8))
        story.append(bar)
    story.append(Paragraph(
        "Note: People counts and density values are automated model estimates (uncalibrated scene area unless configured per camera).",
        small_style,
    ))

    # Event Timeline Table
    story.append(Paragraph("2. Detailed Hazard Event Timeline", h2_style))
    if not events:
        story.append(Paragraph("No confirmed hazard events were detected in this recording.", body_style))
    else:
        ev_rows = [["Event", "Hazard", "Time Window", "Level / Score", "Conf.", "Summary"]]
        for ev in events:
            htype = str(ev.get("hazard_type", "hazard")).replace("_", " ").title()
            tw = f"{_fmt_time(ev.get('first_indication_sec', 0))} to {_fmt_time(ev.get('ended_at_sec', 0))}"
            lvl = f"{ev.get('severity', 'WARN')} ({ev.get('severity_score', 0)}/100)"
            conf = f"{round(float(ev.get('confidence', 0)) * 100)}%"
            ev_summary = str(ev.get("summary", ""))[:110]
            if ev.get("clip_url"):
                ev_summary += f" [Clip: {ev['clip_url']}]"
            ev_rows.append([
                ev.get("event_id", ""),
                htype,
                tw,
                lvl,
                conf,
                Paragraph(ev_summary, small_style),
            ])
        ev_tbl = Table(ev_rows, colWidths=[42, 68, 72, 72, 34, 192], repeatRows=1)
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), _PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 7.5),
            ("FONTSIZE", (0, 1), (-1, -1), 7),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.4, _BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT_BG]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        for idx, ev in enumerate(events, start=1):
            style_cmds.append(("TEXTCOLOR", (3, idx), (3, idx), _severity_color(str(ev.get("severity", "WARN")))))
            style_cmds.append(("FONTNAME", (3, idx), (3, idx), "Helvetica-Bold"))
        ev_tbl.setStyle(TableStyle(style_cmds))
        story.append(ev_tbl)

    # Evidence Snapshots per Event
    story.append(Paragraph("3. Redacted Visual Evidence Snapshots", h2_style))
    evidence_cells = []
    for ev in events[:12]:
        ev_obj = ev.get("evidence") or {}
        peak_url = ev_obj.get("peak_frame_url") or ev_obj.get("first_frame_url")
        if not peak_url:
            continue
        fname = Path(peak_url).name
        img_path = frames_dir / fname
        if not img_path.is_file():
            continue
        try:
            img = RLImage(str(img_path), width=220, height=124, kind="proportional")
            cap = Paragraph(
                f"<b>{ev.get('event_id')} - {str(ev.get('hazard_type', '')).replace('_', ' ').upper()}</b><br/>"
                f"Level: {ev.get('severity')} ({ev.get('severity_score')}/100) - "
                f"Peak: {_fmt_time(ev.get('peak_at_sec', 0))} - Conf: {round(float(ev.get('confidence', 0))*100)}%",
                small_style,
            )
            evidence_cells.append([img, cap])
        except Exception:
            continue

    if evidence_cells:
        grid_rows = []
        for i in range(0, len(evidence_cells), 2):
            row = [Table([[evidence_cells[i][0]], [evidence_cells[i][1]]], colWidths=[232])]
            if i + 1 < len(evidence_cells):
                row.append(Table([[evidence_cells[i + 1][0]], [evidence_cells[i + 1][1]]], colWidths=[232]))
            else:
                row.append("")
            grid_rows.append(row)
        ev_grid = Table(grid_rows, colWidths=[240, 240])
        ev_grid.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(ev_grid)
    else:
        story.append(Paragraph("No hazard evidence snapshots were generated for this video.", body_style))

    # Provenance & Integrity Section
    story.append(Paragraph("4. Execution Provenance & File Integrity (SHA-256)", h2_style))
    prov_rows = [
        ["Device / Runtime", f"{provenance.get('device', 'cpu')} | YOLO: {provenance.get('yolo_model', 'N/A')} | Fire: {provenance.get('fire_model', 'N/A')}"],
        ["Pose / Fall Model", str(provenance.get("pose_model", "N/A"))],
        ["Video Encoder", str(provenance.get("video_codec", "N/A"))],
        ["Processing Time", f"{provenance.get('processing_seconds', 'N/A')} s ({provenance.get('analysis_fps', 'N/A')} FPS)"],
        ["Source SHA-256", str(integrity.get("source_sha256", "not recorded"))],
        ["Annotated SHA-256", str(integrity.get("annotated_sha256", "not recorded"))],
        ["Privacy Gate", "On-device face & license-plate redaction applied before storage/export"],
    ]
    prov_tbl = Table(prov_rows, colWidths=[110, 370])
    prov_tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.4, _BORDER),
        ("BACKGROUND", (0, 0), (0, -1), _LIGHT_BG),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    story.append(prov_tbl)

    doc.build(story)
    return buf.getvalue()


def generate_incident_pdf(record: Dict[str, Any], snapshot_path: Optional[Path] = None) -> bytes:
    """Single-incident forensic PDF report (GET /api/reports/{incident_id}/pdf)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm)
    styles = getSampleStyleSheet()
    story: List[Any] = [
        Paragraph("WatchAI - Forensic Incident Report", styles["Heading1"]),
        Spacer(1, 6),
    ]
    rows = [
        ["Record ID", str(record.get("record_id", ""))],
        ["Alert ID", str(record.get("alert_id", ""))],
        ["Camera ID", str(record.get("camera_id", ""))],
        ["Hazard Type", str(record.get("hazard_type", "")).replace("_", " ").upper()],
        ["Severity", str(record.get("severity", ""))],
        ["Timestamp (UTC)", str(record.get("timestamp_utc", ""))],
        ["SHA-256 Record Hash", str(record.get("record_hash", ""))],
        ["Previous Chain Hash", str(record.get("prev_hash", ""))],
        ["Frame Digest", str(record.get("frame_digest_sha256", ""))],
        ["Metadata", Paragraph(str(record.get("metadata_json", "")), styles["Normal"])],
    ]
    t = Table(rows, colWidths=[125, 340])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, _BORDER),
        ("BACKGROUND", (0, 0), (0, -1), _LIGHT_BG),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)
    if snapshot_path and snapshot_path.is_file():
        story.append(Spacer(1, 12))
        story.append(Paragraph("Redacted Evidence Snapshot", styles["Heading3"]))
        story.append(RLImage(str(snapshot_path), width=420, height=236, kind="proportional"))
    doc.build(story)
    return buf.getvalue()
