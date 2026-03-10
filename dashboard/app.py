"""Dashboard — Dash web app for monitoring the job application pipeline."""

from __future__ import annotations

from datetime import datetime

import dash
import dash_bootstrap_components as dbc
from dash import Input, Output, callback, dash_table, dcc, html
from sqlalchemy import func, select

from config.settings import DASHBOARD_HOST, DASHBOARD_PORT
from models.database import (
    Application,
    ApplicationStatus,
    AuditLog,
    JobListing,
    JobStatus,
    get_session,
    init_db,
)

app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.DARKLY],
    title="Job Application Dashboard",
)


def _get_stats() -> dict:
    """Fetch summary statistics from the database."""
    with get_session() as session:
        total = session.execute(select(func.count(JobListing.id))).scalar() or 0
        matched = session.execute(
            select(func.count(JobListing.id)).where(JobListing.status == JobStatus.MATCHED)
        ).scalar() or 0
        applied = session.execute(
            select(func.count(JobListing.id)).where(JobListing.status == JobStatus.APPLIED)
        ).scalar() or 0
        tailored = session.execute(
            select(func.count(JobListing.id)).where(JobListing.status == JobStatus.TAILORED)
        ).scalar() or 0
        skipped = session.execute(
            select(func.count(JobListing.id)).where(JobListing.status == JobStatus.SKIPPED)
        ).scalar() or 0
        errors = session.execute(
            select(func.count(JobListing.id)).where(JobListing.status == JobStatus.ERROR)
        ).scalar() or 0
    return {
        "total": total,
        "matched": matched,
        "tailored": tailored,
        "applied": applied,
        "skipped": skipped,
        "errors": errors,
    }


def _get_recent_listings(limit: int = 50) -> list[dict]:
    with get_session() as session:
        rows = session.execute(
            select(JobListing).order_by(JobListing.scraped_at.desc()).limit(limit)
        ).scalars().all()
        return [
            {
                "id": r.id,
                "title": r.title,
                "company": r.company,
                "location": r.location,
                "platform": r.platform,
                "fit_score": r.fit_score,
                "status": r.status.value if r.status else "",
                "scraped_at": r.scraped_at.strftime("%Y-%m-%d %H:%M") if r.scraped_at else "",
            }
            for r in rows
        ]


def _get_recent_logs(limit: int = 100) -> list[dict]:
    with get_session() as session:
        rows = session.execute(
            select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit)
        ).scalars().all()
        return [
            {
                "timestamp": r.timestamp.strftime("%Y-%m-%d %H:%M:%S") if r.timestamp else "",
                "agent": r.agent,
                "action": r.action,
                "details": (r.details or "")[:120],
            }
            for r in rows
        ]


def _stat_card(title: str, value: int, color: str) -> dbc.Card:
    return dbc.Card(
        dbc.CardBody([
            html.H4(title, className="card-title text-muted"),
            html.H2(str(value), className=f"text-{color}"),
        ]),
        className="mb-3",
    )


app.layout = dbc.Container([
    html.H1("Job Application Dashboard", className="my-4"),
    dcc.Interval(id="refresh-interval", interval=60_000, n_intervals=0),

    # Stats row
    html.Div(id="stats-row"),

    # Listings table
    html.H3("Recent Listings", className="mt-4"),
    html.Div(id="listings-table"),

    # Audit log
    html.H3("Audit Log", className="mt-4"),
    html.Div(id="audit-table"),
], fluid=True)


@callback(
    Output("stats-row", "children"),
    Output("listings-table", "children"),
    Output("audit-table", "children"),
    Input("refresh-interval", "n_intervals"),
)
def refresh_dashboard(_n):
    stats = _get_stats()
    stats_row = dbc.Row([
        dbc.Col(_stat_card("Total Scraped", stats["total"], "info"), md=2),
        dbc.Col(_stat_card("Matched", stats["matched"], "success"), md=2),
        dbc.Col(_stat_card("Tailored", stats["tailored"], "warning"), md=2),
        dbc.Col(_stat_card("Applied", stats["applied"], "primary"), md=2),
        dbc.Col(_stat_card("Skipped", stats["skipped"], "secondary"), md=2),
        dbc.Col(_stat_card("Errors", stats["errors"], "danger"), md=2),
    ])

    listings = _get_recent_listings()
    listings_table = dash_table.DataTable(
        data=listings,
        columns=[{"name": col, "id": col} for col in ["id", "title", "company", "location", "platform", "fit_score", "status", "scraped_at"]],
        style_table={"overflowX": "auto"},
        style_header={"backgroundColor": "#303030", "color": "white"},
        style_cell={"backgroundColor": "#222", "color": "white", "textAlign": "left", "maxWidth": "200px", "overflow": "hidden", "textOverflow": "ellipsis"},
        sort_action="native",
        filter_action="native",
        page_size=20,
    )

    logs = _get_recent_logs()
    audit_table = dash_table.DataTable(
        data=logs,
        columns=[{"name": col, "id": col} for col in ["timestamp", "agent", "action", "details"]],
        style_table={"overflowX": "auto"},
        style_header={"backgroundColor": "#303030", "color": "white"},
        style_cell={"backgroundColor": "#222", "color": "white", "textAlign": "left", "maxWidth": "300px", "overflow": "hidden", "textOverflow": "ellipsis"},
        page_size=20,
    )

    return stats_row, listings_table, audit_table


def run_dashboard() -> None:
    init_db()
    app.run(host=DASHBOARD_HOST, port=DASHBOARD_PORT, debug=False)


if __name__ == "__main__":
    run_dashboard()
