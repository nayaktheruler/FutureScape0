from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.security import sanitize_csv_cell


def generate_safe_csv_bytes(headers: List[str], rows: List[List[Any]]) -> bytes:
    """Export rows to CSV with spreadsheet formula injection protection on every cell."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([sanitize_csv_cell(str(h)) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue().encode("utf-8")


def generate_run_csv_report(run_meta: Dict[str, Any], result_data: Dict[str, Any]) -> bytes:
    headers = [
        "month",
        "price",
        "customers",
        "new_customers",
        "churned_customers",
        "units",
        "revenue",
        "variable_cost",
        "gross_profit",
        "operating_cost",
        "net_profit",
        "cash",
        "gross_margin_pct",
    ]
    rows: List[List[Any]] = []
    series = result_data.get("monthly_series", [])
    for pt in series:
        rows.append([pt.get(h, "") for h in headers])
    return generate_safe_csv_bytes(headers, rows)


def generate_audit_csv_export(events: List[Dict[str, Any]]) -> bytes:
    headers = ["created_at", "actor_email", "action", "entity_type", "entity_id", "ip_address", "correlation_id", "metadata"]
    rows = [
        [
            e.get("created_at", ""),
            e.get("actor_email", ""),
            e.get("action", ""),
            e.get("entity_type", ""),
            e.get("entity_id", ""),
            e.get("ip_address", ""),
            e.get("correlation_id", ""),
            str(e.get("metadata", {})),
        ]
        for e in events
    ]
    return generate_safe_csv_bytes(headers, rows)


def generate_decision_brief_pdf(
    project: Dict[str, Any],
    run_meta: Dict[str, Any],
    result_data: Dict[str, Any],
    limitations: List[str],
    explanation_text: str = "",
) -> bytes:
    """Generate a structured executive PDF decision brief from persisted simulation results."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "FsTitle",
        parent=styles["Heading1"],
        fontSize=20,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "FsSubtitle",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#475569"),
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "FsH2",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "FsBody",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#1E293B"),
        leading=14,
    )
    warn_style = ParagraphStyle(
        "FsWarn",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#92400E"),
        leading=12,
    )

    story: List[Any] = []
    story.append(Paragraph("FUTURESCAPE — DECISION BRIEF", title_style))
    story.append(
        Paragraph(
            f"Project: <b>{project.get('name', 'Untitled')}</b> &nbsp;|&nbsp; "
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            subtitle_style,
        )
    )

    if project.get("is_synthetic_demo"):
        story.append(
            Paragraph(
                "NOTICE: This report was generated from an explicitly labeled SYNTHETIC DEMO dataset.",
                warn_style,
            )
        )
        story.append(Spacer(1, 8))

    story.append(Paragraph("Decision Statement", h2_style))
    story.append(Paragraph(project.get("decision_statement") or "Not specified.", body_style))

    # Provenance table
    story.append(Paragraph("Simulation Provenance & Reproducibility", h2_style))
    prov_rows = [
        ["Run ID", str(run_meta.get("id", ""))],
        ["Scenario", str(run_meta.get("scenario_name", ""))],
        ["Run Type / Iterations", f"{run_meta.get('run_type', '')} ({run_meta.get('iterations', 1)} iter)"],
        ["Random Seed", str(run_meta.get("random_seed", ""))],
        ["Model Version ID", str(run_meta.get("model_version_id", ""))],
        ["Dataset Version ID", str(run_meta.get("dataset_version_id") or "None (assumption-only)")],
        ["Engine Version", str(run_meta.get("engine_version", "1.0.0"))],
    ]
    prov_tbl = Table(prov_rows, colWidths=[1.9 * inch, 5.1 * inch])
    prov_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(prov_tbl)

    # KPI Summary
    story.append(Paragraph("Key Computed Outcomes", h2_style))
    currency = project.get("currency", "USD")
    if run_meta.get("run_type") == "monte_carlo" and "metrics" in result_data:
        kpi_rows = [["Metric", "P10 (Downside)", "P50 (Median)", "P90 (Upside)", "Mean", "Breach Prob"]]
        for key, label in [
            ("total_revenue", f"Cumulative Revenue ({currency})"),
            ("total_net_profit", f"Cumulative Net Profit ({currency})"),
            ("ending_customers", "Ending Customers"),
            ("ending_cash", f"Ending Cash ({currency})"),
        ]:
            m = result_data["metrics"].get(key)
            if m:
                bp = f"{m.get('breach_probability', 0) * 100:.1f}%" if "breach_probability" in m else "—"
                kpi_rows.append([label, f"{m['p10']:,.0f}", f"{m['p50']:,.0f}", f"{m['p90']:,.0f}", f"{m['mean']:,.0f}", bp])
        kpi_tbl = Table(kpi_rows, colWidths=[2.2 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch, 0.9 * inch, 0.9 * inch])
    else:
        summary = result_data.get("summary") or result_data.get("deterministic_baseline") or {}
        kpi_rows = [
            ["Metric", "Computed Value"],
            [f"Cumulative Revenue ({currency})", f"{summary.get('total_revenue', 0):,.2f}"],
            [f"Cumulative Gross Profit ({currency})", f"{summary.get('total_gross_profit', 0):,.2f}"],
            [f"Cumulative Net Profit ({currency})", f"{summary.get('total_net_profit', 0):,.2f}"],
            ["Gross Margin", f"{summary.get('gross_margin_pct', 0):.2f}%"],
            ["Net Margin", f"{summary.get('net_margin_pct', 0):.2f}%"],
            ["Ending Active Customers", f"{summary.get('ending_customers', 0):,.1f}"],
            [f"Ending Cash Balance ({currency})", f"{summary.get('ending_cash', 0):,.2f}"],
            ["Cash Runway (months)", "Cash Positive" if summary.get("runway_months", 0) >= 999 else f"{summary.get('runway_months', 0):.1f}"],
        ]
        kpi_tbl = Table(kpi_rows, colWidths=[3.8 * inch, 3.2 * inch])

    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(kpi_tbl)

    if explanation_text:
        story.append(Paragraph("Why Outcomes Changed (Engine Attribution)", h2_style))
        story.append(Paragraph(explanation_text, body_style))

    # Parameters snapshot
    params = result_data.get("params") or run_meta.get("resolved_params") or {}
    if params:
        story.append(Paragraph("Assumption & Parameter Snapshot", h2_style))
        p_rows = [["Parameter", "Value"]]
        for k in sorted(params.keys()):
            p_rows.append([k, f"{params[k]}"])
        p_tbl = Table(p_rows, colWidths=[3.5 * inch, 3.5 * inch])
        p_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(p_tbl)

    # Limitations
    story.append(Paragraph("Model Limitations & Uncertainty Notice", h2_style))
    all_lims = list(limitations or []) + [
        "All simulated outputs are conditional estimates produced by the Futurescape simulation engine, not guaranteed predictions or financial advice."
    ]
    for lim in all_lims:
        story.append(Paragraph(f"• {lim}", body_style))

    doc.build(story)
    return buf.getvalue()
