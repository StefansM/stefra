"""Segments service: listing and effort detail."""

import psycopg

from stefra import db


def list_segments(conn: psycopg.Connection) -> list[dict]:
    return db.list_segments(conn)


def get_segment_detail(
    conn: psycopg.Connection, segment_id: int, sort: str = "date"
) -> dict | None:
    segs = db.list_segments(conn)
    segment = next((s for s in segs if s["id"] == segment_id), None)
    if segment is None:
        return None

    efforts = db.get_segment_efforts(conn, segment_id, sort=sort)
    return {"segment": segment, "efforts": efforts}
