"""
ReportLab PDF After-Action Report Generator (Task B10)
Owner: Prem (Member B, 25% Backend)

Generates downloadable application/pdf bytes containing:
  - Executive summary table (camera, hazard, peak severity, peak CPI, chain status)
  - Matplotlib CPI(t) trend chart (with WARN 40 / HIGH 70 / CRITICAL 85 bands)
  - Chronological incident timeline table
  - Embedded blurred/redacted evidence JPGs ONLY
  - SHA-256 verification hashes for tamper-evident accountability
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from backend.core.schemas import utc_now_iso
from backend.forensics.db import AlertRow, AuditLogRow, IncidentRow, MetricsRow
from backend.forensics.verifier import verify_chain

_PRIMARY = colors.HexColor("#1E293B")
_ACCENT = colors.HexColor("#4F46E5")
_BORDER = colors.HexColor("#CBD5E1")
_LIGHT_BG = colors.HexColor("#F8FAFC")
_VALID_GREEN = colors.HexColor("#15803D")
_INVALID_RED = colors.HexColor("#B91C1C")


def _build_cpi_chart_png(
    metrics_rows: List[MetricsRow],
    alerts: List[AlertRow],
) -> bytes:
    """Render a crisp Matplotlib CPI(t) line chart into PNG bytes."""
    fig, ax = plt.subplots(figsize=(7.2, 2.7), dpi=140)
    fig.patch.set_facecolor("white")

    if metrics_rows:
        labels = [m.timestamp_utc[-9:-1] if len(m.timestamp_utc) >= 9 else str(i) for i, m in enumerate(metrics_rows)]
        values = [float(m.cpi_score) for m in metrics_rows]
        subtitle = f"From {len(metrics_rows)} persisted CrowdMetrics samples"
    elif alerts:
        labels = [a.timestamp_utc[-9:-1] if len(a.timestamp_utc) >= 9 else str(i) for i, a in enumerate(alerts)]
        values = [float(a.cpi_score) for a in alerts]
        subtitle = f"Derived from {len(alerts)} incident alerts"
    else:
        labels = ["T0", "T1"]
        values = [0.0, 0.0]
        subtitle = "No CPI samples recorded yet"

    xs = list(range(len(values)))
    ax.plot(xs, values, color="#4F46E5", linewidth=2.2, marker="o", markersize=3.5, label="CPI(t)")
    ax.fill_between(xs, values, 0, color="#6366F1", alpha=0.14)

    ax.axhline(40, color="#F59E0B", linestyle="--", linewidth=0.9, label="WARN (40)")
    ax.axhline(70, color="#F97316", linestyle="--", linewidth=0.9, label="HIGH (70)")
    ax.axhline(85, color="#EF4444", linestyle="--", linewidth=0.9, label="CRITICAL (85)")

    ax.set_ylim(0, 105)
    ax.set_ylabel("CPI Score (0-100)", fontsize=8.5, color="#334155")
    ax.set_title(f"Crowd Pressure Index Trend — {subtitle}", fontsize=9.5, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(axis="y", linestyle=":", alpha=0.5, color="#94A3B8")

    step = max(1, len(labels) // 8)
    ax.set_xticks(xs[::step])
    ax.set_xticklabels(labels[::step], fontsize=7, color="#475569", rotation=15)
    ax.tick_params(axis="y", labelsize=7.5, colors="#475569")
    ax.legend(loc="upper left", ncol=4, fontsize=7, frameon=True, facecolor="white", edgecolor="#E2E8F0")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)

    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def _query_incident_data(
    db: Session,
    incident_id: str,
) -> Tuple[Optional[IncidentRow], List[AlertRow], List[AuditLogRow], List[MetricsRow]]:
    incident = db.get(IncidentRow, incident_id)

    alerts = (
        db.query(AlertRow)
        .filter(AlertRow.incident_id == incident_id)
        .order_by(AlertRow.timestamp_utc.asc())
        .all()
    )
    if not alerts:
        # Also allow generating report directly by alert_id or camera_id
        by_alert = db.query(AlertRow).filter(AlertRow.alert_id == incident_id).all()
        if by_alert:
            alerts = by_alert
        else:
            alerts = (
                db.query(AlertRow)
                .filter(AlertRow.camera_id == incident_id)
                .order_by(AlertRow.timestamp_utc.asc())
                .all()
            )

    alert_ids = [a.alert_id for a in alerts]
    audit_rows: List[AuditLogRow] = []
    if alert_ids:
        audit_rows = (
            db.query(AuditLogRow)
            .filter(AuditLogRow.alert_id.in_(alert_ids))
            .order_by(AuditLogRow.index.asc())
            .all()
        )
    else:
        audit_rows = db.query(AuditLogRow).order_by(AuditLogRow.index.desc()).limit(10).all()
        audit_rows.reverse()

    cam_id = incident.camera_id if incident else (alerts[0].camera_id if alerts else None)
    metrics_q = db.query(MetricsRow)
    if cam_id:
        metrics_q = metrics_q.filter(MetricsRow.camera_id == cam_id)
    metrics_rows = metrics_q.order_by(MetricsRow.timestamp_utc.asc()).limit(120).all()

    return incident, alerts, audit_rows, metrics_rows


def generate_incident_pdf(db: Session, incident_id: str) -> bytes:
    """Build an After-Action Incident PDF report and return raw bytes."""
    incident, alerts, audit_rows, metrics_rows = _query_incident_data(db, incident_id)
    chain_status = verify_chain(db)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=f"Incident Report - {incident_id}",
        author="Privacy-First Multi-Hazard CCTV Early-Warning System",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.white,
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#E2E8F0"),
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=_PRIMARY,
        spaceBefore=12,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "BodySmall",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#334155"),
        leading=12,
    )
    mono_style = ParagraphStyle(
        "MonoSmall",
        parent=styles["Normal"],
        fontName="Courier",
        fontSize=7,
        textColor=colors.HexColor("#1E293B"),
        leading=9.5,
        wordWrap="CJK",
    )

    story = []

    # 1. Header Banner
    header_tbl = Table(
        [
            [Paragraph("AFTER-ACTION INCIDENT & FORENSIC REPORT", title_style)],
            [
                Paragraph(
                    f"Incident ID: <b>{incident_id}</b>  |  Generated: {utc_now_iso()}  |  "
                    "Privacy Mode: REDACTED EVIDENCE ONLY (Faces Blurred)",
                    sub_style,
                )
            ],
        ],
        colWidths=[18.0 * cm],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _PRIMARY),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (0, 0), 10),
                ("BOTTOMPADDING", (0, -1), (0, -1), 10),
            ]
        )
    )
    story.append(header_tbl)
    story.append(Spacer(1, 0.35 * cm))

    # 2. Executive Summary
    story.append(Paragraph("1. Executive Summary", h2_style))
    peak_cpi = (
        incident.peak_cpi
        if incident
        else max((a.cpi_score for a in alerts), default=max((m.cpi_score for m in metrics_rows), default=0.0))
    )
    primary_cam = incident.camera_id if incident else (alerts[0].camera_id if alerts else "N/A")
    primary_hazard = incident.hazard_type if incident else (alerts[0].hazard_type if alerts else "none_recorded")
    sev_order = {"INFO": 0, "WARN": 1, "HIGH": 2, "CRITICAL": 3}
    peak_sev = (
        incident.severity
        if incident
        else max((a.severity for a in alerts), key=lambda s: sev_order.get(s, 0), default="INFO")
    )
    chain_label = "INTACT (VERIFIED)" if chain_status.valid else "INTEGRITY FAILED"
    chain_color = _VALID_GREEN if chain_status.valid else _INVALID_RED
    latest_hash = audit_rows[-1].record_hash if audit_rows else "N/A"

    summary_rows = [
        ["Incident ID", incident_id, "Camera ID", primary_cam],
        ["Primary Hazard", primary_hazard.replace("_", " ").title(), "Peak Severity", peak_sev],
        ["Peak CPI Score", f"{float(peak_cpi):.1f} / 100", "Total Alerts", str(len(alerts))],
        [
            "SHA-256 Chain",
            Paragraph(f'<font color="{chain_color.hexval()}"><b>{chain_label}</b></font> ({chain_status.checked_records} recs)', body_style),
            "Evidence Files",
            str(sum(1 for r in audit_rows if r.redacted_snapshot_path)),
        ],
    ]
    sum_tbl = Table(summary_rows, colWidths=[3.4 * cm, 5.6 * cm, 3.4 * cm, 5.6 * cm])
    sum_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), _LIGHT_BG),
                ("BACKGROUND", (2, 0), (2, -1), _LIGHT_BG),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                ("TEXTCOLOR", (0, 0), (-1, -1), _PRIMARY),
                ("GRID", (0, 0), (-1, -1), 0.5, _BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(sum_tbl)
    story.append(Spacer(1, 0.2 * cm))
    if incident and incident.summary:
        story.append(Paragraph(f"<b>Summary:</b> {incident.summary}", body_style))
    elif not alerts:
        story.append(
            Paragraph(
                f"No persisted alerts matched incident ID <b>{incident_id}</b> at report generation time. "
                "The forensic chain verification status above reflects the current audit log.",
                body_style,
            )
        )

    # 3. CPI Trend Chart (Matplotlib)
    story.append(Paragraph("2. Crowd Pressure Index (CPI) Trend", h2_style))
    chart_png = _build_cpi_chart_png(metrics_rows, alerts)
    story.append(RLImage(io.BytesIO(chart_png), width=17.5 * cm, height=6.5 * cm))

    # 4. Incident Timeline Table
    story.append(Paragraph("3. Incident Timeline", h2_style))
    tl_data = [["UTC Time", "Camera", "Hazard", "Severity", "CPI", "Summary"]]
    if alerts:
        for a in alerts[:30]:
            tl_data.append(
                [
                    Paragraph(a.timestamp_utc, mono_style),
                    Paragraph(a.camera_id, body_style),
                    Paragraph(a.hazard_type.replace("_", " "), body_style),
                    Paragraph(f"<b>{a.severity}</b>", body_style),
                    f"{a.cpi_score:.1f}",
                    Paragraph(a.summary[:160], body_style),
                ]
            )
    else:
        tl_data.append(["—", "—", "—", "—", "—", Paragraph("No alert events recorded for this incident.", body_style)])

    tl_tbl = Table(tl_data, colWidths=[3.0 * cm, 2.1 * cm, 2.5 * cm, 1.9 * cm, 1.3 * cm, 7.2 * cm])
    tl_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _ACCENT),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.4, _BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(tl_tbl)

    # 5. Redacted Evidence Snapshots
    snap_entries = [
        r for r in audit_rows
        if r.redacted_snapshot_path
        and Path(r.redacted_snapshot_path).suffix.lower() in (".jpg", ".jpeg")
        and Path(r.redacted_snapshot_path).is_file()
    ][:4]
    story.append(Paragraph("4. Redacted Evidence Snapshots (Blurred Only)", h2_style))
    if snap_entries:
        cells = []
        row_buf = []
        for r in snap_entries:
            img = RLImage(str(Path(r.redacted_snapshot_path)), width=8.2 * cm, height=5.2 * cm, kind="proportional")
            cap = Paragraph(
                f"<b>{r.record_id}</b> ({r.hazard_type}, {r.severity})<br/>"
                f"SHA-256 img: {r.frame_digest_sha256[:24]}…",
                mono_style,
            )
            row_buf.append([img, Spacer(1, 0.1 * cm), cap])
            if len(row_buf) == 2:
                cells.append(row_buf)
                row_buf = []
        if row_buf:
            row_buf.append("")
            cells.append(row_buf)
        img_tbl = Table(cells, colWidths=[8.9 * cm, 8.9 * cm])
        img_tbl.setStyle(
            TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 0.4, _BORDER),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, _BORDER),
                    ("PADDING", (0, 0), (-1, -1), 6),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(img_tbl)
    else:
        story.append(Paragraph("No redacted snapshot images attached to this incident.", body_style))

    # 6. Forensic Verification Block
    story.append(Paragraph("5. SHA-256 Forensic Chain Verification", h2_style))
    ver_box = [
        [Paragraph(f"<b>Verification Result:</b> {chain_status.message}", body_style)],
        [Paragraph(f"<b>Latest Record Hash (H_n):</b> {latest_hash}", mono_style)],
        [
            Paragraph(
                "Hash Formula: SHA-256(prev_hash | frame_digest_sha256 | canonical_json(metadata) | timestamp_utc)",
                mono_style,
            )
        ],
    ]
    ver_tbl = Table(ver_box, colWidths=[18.0 * cm])
    ver_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _LIGHT_BG),
                ("BOX", (0, 0), (-1, -1), 0.8, chain_color),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(ver_tbl)

    doc.build(story)
    return buf.getvalue()
