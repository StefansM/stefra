"""Similar rides routes: group list and detail pages."""

import json

from fastapi import APIRouter, Query, Request

from stefra.services import similar as similar_service
from stefra.web.app import get_conn, templates

router = APIRouter()


@router.get("/similar")
def group_list(request: Request):
    with get_conn() as conn:
        groups = similar_service.list_groups(conn)
    return templates.TemplateResponse(
        "similar/list.html",
        {"request": request, "active_nav": "similar", "groups": groups,
         "privacy_radius": request.state.privacy_radius},
    )


@router.get("/similar/{group_id}")
def group_detail(
    request: Request,
    group_id: int,
    sort: str = Query("date"),
    metric: str = Query("speed"),
):
    privacy_radius = request.state.privacy_radius
    with get_conn() as conn:
        data = similar_service.get_group_detail(
            conn, group_id, sort=sort, privacy_radius=privacy_radius
        )
        if data is None:
            return templates.TemplateResponse(
                "similar/detail.html",
                {"request": request, "active_nav": "similar", "group": None,
                 "privacy_radius": privacy_radius},
                status_code=404,
            )
        trend = similar_service.get_group_trend(conn, group_id, metric=metric)
    return templates.TemplateResponse(
        "similar/detail.html",
        {
            "request": request,
            "active_nav": "similar",
            "privacy_radius": privacy_radius,
            **data,
            "tracks_geojson": json.dumps(data["tracks_geojson"]),
            "trend_data": json.dumps(trend),
            "sort": sort,
            "metric": metric,
        },
    )
