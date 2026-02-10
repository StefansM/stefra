"""Tests for database module.

These tests require a running PostGIS instance.
Run with: docker compose up -d && pytest tests/test_db.py
"""

import os

import pytest

# Skip all tests if no database connection available
pytestmark = pytest.mark.skipif(
    not os.environ.get("STEFRA_DB_URL") and not os.environ.get("CI"),
    reason="Requires PostGIS (set STEFRA_DB_URL or run docker compose up)",
)


@pytest.fixture
def conn():
    from stefra.db import get_connection, init_schema

    c = get_connection()
    init_schema(c)
    yield c
    c.close()


def test_insert_bike(conn):
    from stefra.db import insert_bike

    bike_id = insert_bike(conn, "Test Bike", "TestBrand", "TestModel")
    assert bike_id > 0
    conn.rollback()


def test_insert_and_get_activity(conn):
    from stefra.db import get_activity, insert_activity

    activity_id = insert_activity(
        conn,
        strava_id=999999,
        name="Test Ride",
        activity_type="Ride",
        started_at="2024-01-01T10:00:00+00:00",
        elapsed_time=3600.0,
        moving_time=3000.0,
        distance=25000.0,
        max_speed=12.0,
        avg_speed=8.3,
        elevation_gain=150.0,
        elevation_loss=140.0,
        max_heart_rate=175,
        avg_heart_rate=145,
        max_watts=350,
        avg_watts=200,
        calories=600.0,
        bike_id=None,
        commute=False,
        description="A test ride",
        private_note=None,
        weather_condition="Clear",
        temperature=15.0,
        apparent_temperature=14.0,
        humidity=60.0,
        wind_speed=3.0,
        wind_gust=5.0,
        wind_bearing=180,
        precipitation_intensity=0.0,
        cloud_cover=20.0,
        track_wkt=None,
    )
    assert activity_id > 0

    activity = get_activity(conn, activity_id)
    assert activity is not None
    assert activity["name"] == "Test Ride"
    assert activity["distance"] == 25000.0

    conn.rollback()
