"""Summary routes: year, month, calendar, and heatmap pages."""

import datetime as dt
import json

from fastapi import APIRouter, Request

from stefra.services import summary as summary_service
from stefra.web.app import get_conn, templates

router = APIRouter()


@router.get("/summary")
def summary_range(
    request: Request,
    after: str | None = None,
    before: str | None = None,
):
    with get_conn() as conn:
        data = summary_service.get_range_summary(conn, after=after, before=before)
    today = dt.date.today()
    twelve_months_ago = (today - dt.timedelta(days=365)).isoformat()
    return templates.TemplateResponse(
        "summary/summary.html",
        {
            "request": request,
            "active_nav": "summary",
            "privacy_radius": request.state.privacy_radius,
            "current_year": today.year,
            "twelve_months_ago": twelve_months_ago,
            **data,
        },
    )


@router.get("/summary/year")
@router.get("/summary/year/{year}")
def year_summary(request: Request, year: int | None = None):
    if year is None:
        year = dt.date.today().year
    with get_conn() as conn:
        data = summary_service.get_year_summary(conn, year)
    return templates.TemplateResponse(
        "summary/year.html",
        {"request": request, "active_nav": "summary",
         "privacy_radius": request.state.privacy_radius, **data},
    )


@router.get("/summary/month/{year}/{month}")
def month_summary(request: Request, year: int, month: int):
    with get_conn() as conn:
        data = summary_service.get_month_summary(conn, year, month)
    return templates.TemplateResponse(
        "summary/month.html",
        {"request": request, "active_nav": "summary",
         "privacy_radius": request.state.privacy_radius, **data},
    )


@router.get("/calendar")
@router.get("/calendar/{year}")
def calendar_view(request: Request, year: int | None = None):
    if year is None:
        year = dt.date.today().year
    with get_conn() as conn:
        data = summary_service.get_calendar_data(conn, year)
    return templates.TemplateResponse(
        "summary/calendar.html",
        {"request": request, "active_nav": "calendar",
         "privacy_radius": request.state.privacy_radius, **data},
    )


@router.get("/heatmap")
def heatmap(request: Request):
    with get_conn() as conn:
        data = summary_service.get_heatmap_data(conn)
    return templates.TemplateResponse(
        "heatmap.html",
        {"request": request, "active_nav": "heatmap",
         "privacy_radius": request.state.privacy_radius, "heatmap_data": json.dumps(data)},
    )
