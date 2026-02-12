"""Segment routes: list and detail pages."""

import json

from fastapi import APIRouter, Query, Request

from stefra.services import segments as segments_service
from stefra.web.app import get_conn, templates

router = APIRouter()


@router.get("/segments")
def segment_list(request: Request):
    with get_conn() as conn:
        segs = segments_service.list_segments(conn)
    return templates.TemplateResponse(
        "segments/list.html",
        {"request": request, "active_nav": "segments", "segments": segs,
         "privacy_radius": request.state.privacy_radius},
    )


@router.get("/segments/{segment_id}")
def segment_detail(request: Request, segment_id: int, sort: str = Query("date")):
    privacy_radius = request.state.privacy_radius
    with get_conn() as conn:
        data = segments_service.get_segment_detail(
            conn, segment_id, sort=sort, privacy_radius=privacy_radius
        )
    if data is None:
        return templates.TemplateResponse(
            "segments/detail.html",
            {"request": request, "active_nav": "segments", "segment": None,
             "privacy_radius": privacy_radius},
            status_code=404,
        )
    return templates.TemplateResponse(
        "segments/detail.html",
        {
            "request": request,
            "active_nav": "segments",
            "privacy_radius": privacy_radius,
            "segment": data["segment"],
            "efforts": data["efforts"],
            "tracks_geojson": json.dumps(data["tracks_geojson"]),
            "sort": sort,
        },
    )
