"""Segments service: listing and effort detail."""

import json

import psycopg

from stefra import db
from stefra.services.privacy import trim_geojson


def list_segments(conn: psycopg.Connection) -> list[dict]:
    return db.list_segments(conn)


def get_segment_detail(
    conn: psycopg.Connection, segment_id: int, sort: str = "date", privacy_radius: int = 0
) -> dict | None:
    segs = db.list_segments(conn)
    segment = next((s for s in segs if s["id"] == segment_id), None)
    if segment is None:
        return None

    efforts = db.get_segment_efforts(conn, segment_id, sort=sort)

    # Build GeoJSON FeatureCollection of effort tracks
    activity_ids = [e["activity_id"] for e in efforts]
    tracks = db.get_tracks_geojson(conn, activity_ids) if activity_ids else []
    features = []
    for t in tracks:
        if t["geojson"]:
            features.append({
                "type": "Feature",
                "geometry": json.loads(t["geojson"]),
                "properties": {"id": t["id"], "name": t["name"]},
            })
    tracks_geojson = {"type": "FeatureCollection", "features": features}
    if privacy_radius > 0:
        trim_geojson(tracks_geojson, privacy_radius)

    return {"segment": segment, "efforts": efforts, "tracks_geojson": tracks_geojson}
