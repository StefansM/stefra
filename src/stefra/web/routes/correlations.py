"""Correlations route: scatter plots of binned ride time series."""

import json

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, field_validator

from stefra.services import correlations as corr_service
from stefra.web.app import get_conn, templates

router = APIRouter()


def _empty_to_none(v: object) -> object | None:
    if v == "":
        return None
    return v


class CorrelationParams(BaseModel):
    x: str | None = None
    y: str | None = None
    after: str | None = None
    before: str | None = None
    name: str | None = None
    bike: str | None = None
    ride: int | None = None

    @field_validator("*", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: object) -> object | None:
        return _empty_to_none(v)


@router.get("/correlations")
def correlations_page(request: Request, params: CorrelationParams = Query()):
    with get_conn() as conn:
        series_options = corr_service.get_series_options(conn)

        # Look up ride name when filtering to a single ride
        ride_name: str | None = None
        if params.ride is not None:
            from stefra import db
            act = db.get_activity(conn, params.ride)
            if act:
                ride_name = act["name"]

        scatter = None
        if params.x and params.y:
            scatter = corr_service.get_scatter_data(
                conn, params.x, params.y,
                after=params.after, before=params.before,
                name=params.name, bike=params.bike, ride=params.ride,
            )

    return templates.TemplateResponse(
        "correlations/index.html",
        {
            "request": request,
            "active_nav": "correlations",
            "privacy_radius": request.state.privacy_radius,
            "series_options": series_options,
            "x": params.x or "",
            "y": params.y or "",
            "after": params.after or "",
            "before": params.before or "",
            "name_filter": params.name or "",
            "bike_filter": params.bike or "",
            "ride_id": params.ride,
            "ride_name": ride_name,
            "scatter": scatter,
            "chart_json": json.dumps(scatter["chart_data"]) if scatter else "null",
            "stats": scatter["stats"] if scatter else None,
            "x_series": scatter["x_series"] if scatter else None,
            "y_series": scatter["y_series"] if scatter else None,
        },
    )
