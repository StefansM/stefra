"""Similar rides service: group listing, detail, and trend data."""

import json

import psycopg

from stefra import db
from stefra.services.privacy import trim_geojson
from stefra.similarity import detect_similar_rides


def list_groups(conn: psycopg.Connection) -> list[dict]:
    return db.list_ride_groups(conn)


def get_group_detail(
    conn: psycopg.Connection, group_id: int, sort: str = "date", privacy_radius: int = 0
) -> dict | None:
    members = db.get_ride_group_members(conn, group_id, sort=sort)
    if not members:
        return None

    # Get group info
    groups = db.list_ride_groups(conn)
    group_info = next((g for g in groups if g["id"] == group_id), None)

    # Get tracks for overlay map
    activity_ids = [m["id"] for m in members]
    tracks = db.get_tracks_geojson(conn, activity_ids)
    features = []
    for t in tracks:
        if t["geojson"]:
            features.append({
                "type": "Feature",
                "geometry": json.loads(t["geojson"]),
                "properties": {"id": t["id"], "name": t["name"]},
            })
    geojson_collection = {"type": "FeatureCollection", "features": features}
    if privacy_radius > 0:
        trim_geojson(geojson_collection, privacy_radius)

    return {
        "group": group_info,
        "members": members,
        "tracks_geojson": geojson_collection,
    }


def get_group_trend(
    conn: psycopg.Connection, group_id: int, metric: str = "speed"
) -> dict:
    members = db.get_ride_group_members(conn, group_id, sort="date")
    # DB returns DESC; reverse to oldest-first for the chart
    members = list(reversed(members))
    dates = []
    values = []
    ids = []
    for m in members:
        if m["started_at"] is None:
            continue
        dates.append(m["started_at"].strftime("%Y-%m-%d"))
        ids.append(m["id"])
        if metric == "speed":
            values.append(round((m["avg_speed"] or 0) * 3.6, 1))
        else:
            values.append(round((m["moving_time"] or 0) / 60, 1))
    label = "Avg Speed (km/h)" if metric == "speed" else "Duration (min)"
    return {"dates": dates, "values": values, "ids": ids, "label": label, "metric": metric}


def run_detection(
    conn: psycopg.Connection,
    buffer_m: float = 50,
    threshold: float = 0.8,
    start_radius: float = 200,
    end_radius: float = 200,
) -> list[list[int]]:
    db.clear_auto_groups(conn)
    conn.commit()

    groups = detect_similar_rides(
        conn,
        buffer_m=buffer_m,
        threshold=threshold,
        start_radius=start_radius,
        end_radius=end_radius,
    )

    for i, member_ids in enumerate(groups):
        activity = db.get_activity(conn, member_ids[0])
        group_name = activity["name"] if activity else f"Group {i + 1}"
        group_id = db.insert_ride_group(
            conn,
            name=group_name,
            description=f"Auto-detected group with {len(member_ids)} rides",
            auto_detected=True,
        )
        db.add_to_ride_group(conn, group_id, member_ids)

    conn.commit()
    return groups
