"""Ride routes: list and detail pages."""

import json

from fastapi import APIRouter, Query, Request

from stefra.services import rides as rides_service
from stefra.web.app import get_conn, templates

router = APIRouter()


@router.get("/rides")
def ride_list(
    request: Request,
    page: int = Query(1, ge=1),
    sort: str = Query("date"),
    after: str | None = Query(None),
    before: str | None = Query(None),
    name: str | None = Query(None),
    bike: str | None = Query(None),
):
    with get_conn() as conn:
        data = rides_service.list_rides(
            conn,
            after=after,
            before=before,
            name=name,
            bike=bike,
            sort=sort,
            page=page,
        )
    return templates.TemplateResponse(
        "rides/list.html",
        {
            "request": request,
            "active_nav": "rides",
            "privacy_radius": request.state.privacy_radius,
            **data,
            "sort": sort,
            "after": after or "",
            "before": before or "",
            "name_filter": name or "",
            "bike_filter": bike or "",
        },
    )


@router.get("/rides/{activity_id}")
def ride_detail(request: Request, activity_id: int):
    privacy_radius = request.state.privacy_radius
    with get_conn() as conn:
        activity = rides_service.get_ride_detail(conn, activity_id)
        if activity is None:
            return templates.TemplateResponse(
                "rides/detail.html",
                {"request": request, "active_nav": "rides", "activity": None,
                 "privacy_radius": privacy_radius},
                status_code=404,
            )
        track_geojson = rides_service.get_ride_track_geojson(
            conn, activity_id, privacy_radius=privacy_radius
        )
        chart_data = rides_service.get_ride_chart_data(
            conn, activity_id, privacy_radius=privacy_radius
        )
    return templates.TemplateResponse(
        "rides/detail.html",
        {
            "request": request,
            "active_nav": "rides",
            "privacy_radius": privacy_radius,
            "activity": activity,
            "track_geojson": json.dumps(track_geojson) if track_geojson else "null",
            "chart_data": json.dumps(chart_data),
        },
    )
