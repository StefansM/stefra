"""Ride service: listing, detail, track GeoJSON, and chart data."""

import json

import psycopg

from stefra import db
from stefra.services.privacy import trim_chart_data, trim_geojson


def list_rides(
    conn: psycopg.Connection,
    *,
    after: str | None = None,
    before: str | None = None,
    name: str | None = None,
    bike: str | None = None,
    sort: str = "date",
    page: int = 1,
    per_page: int = 50,
) -> dict:
    offset = (page - 1) * per_page
    rides = db.list_activities(
        conn,
        after=after,
        before=before,
        name=name,
        bike=bike,
        sort=sort,
        limit=per_page,
        offset=offset,
    )
    total = db.count_activities(conn, after=after, before=before, name=name, bike=bike)
    total_pages = max(1, (total + per_page - 1) // per_page)
    return {
        "rides": rides,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
    }


def get_ride_detail(conn: psycopg.Connection, activity_id: int) -> dict | None:
    return db.get_activity(conn, activity_id)


def get_ride_track_geojson(
    conn: psycopg.Connection, activity_id: int, privacy_radius: int = 0
) -> dict | None:
    geojson_str = db.get_track_geojson(conn, activity_id)
    if geojson_str is None:
        return None
    geometry = json.loads(geojson_str)
    feature = {
        "type": "Feature",
        "geometry": geometry,
        "properties": {"activity_id": activity_id},
    }
    if privacy_radius > 0:
        trim_geojson(feature, privacy_radius)
    return feature


def get_ride_chart_data(
    conn: psycopg.Connection, activity_id: int, privacy_radius: int = 0
) -> dict:
    points = db.get_activity_points(conn, activity_id)
    distances = []
    speeds = []
    elevations = []
    cum_dist = 0.0
    for p in points:
        cum_dist += p["delta_m"]
        distances.append(round(cum_dist / 1000, 2))
        speeds.append(round(p["speed"] * 3.6, 1))
        elevations.append(p["elevation_dem"] or p["elevation_gps"] or 0)
    chart = {
        "distances": distances,
        "speeds": speeds,
        "elevations": elevations,
    }
    if privacy_radius > 0:
        chart = trim_chart_data(chart, privacy_radius)
    return chart
