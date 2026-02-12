"""PostGIS database connection, schema initialization, and queries."""

import os
from typing import Any

import psycopg


def _columns(cur: psycopg.Cursor[Any]) -> list[str]:
    """Extract column names from a cursor's description."""
    assert cur.description is not None
    return [desc[0] for desc in cur.description]

DEFAULT_DB_URL = "postgresql://stefra:stefra@localhost:5432/stefra"

INIT_SCHEMA = """\
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS bikes (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    brand TEXT,
    model TEXT
);

CREATE TABLE IF NOT EXISTS activities (
    id SERIAL PRIMARY KEY,
    strava_id BIGINT UNIQUE,
    name TEXT NOT NULL,
    activity_type TEXT NOT NULL DEFAULT 'Ride',
    started_at TIMESTAMPTZ NOT NULL,

    elapsed_time DOUBLE PRECISION,
    moving_time DOUBLE PRECISION,

    distance DOUBLE PRECISION,
    max_speed DOUBLE PRECISION,
    avg_speed DOUBLE PRECISION,
    elevation_gain DOUBLE PRECISION,
    elevation_loss DOUBLE PRECISION,

    max_heart_rate INTEGER,
    avg_heart_rate INTEGER,
    max_watts INTEGER,
    avg_watts INTEGER,
    calories DOUBLE PRECISION,

    bike_id INTEGER REFERENCES bikes(id),
    commute BOOLEAN DEFAULT FALSE,
    description TEXT,
    private_note TEXT,

    weather_condition TEXT,
    temperature DOUBLE PRECISION,
    apparent_temperature DOUBLE PRECISION,
    humidity DOUBLE PRECISION,
    wind_speed DOUBLE PRECISION,
    wind_gust DOUBLE PRECISION,
    wind_bearing INTEGER,
    precipitation_intensity DOUBLE PRECISION,
    cloud_cover DOUBLE PRECISION,

    track GEOMETRY(LINESTRING, 4326),
    track_simplified GEOMETRY(LINESTRING, 4326),

    UNIQUE(name, started_at)
);

CREATE INDEX IF NOT EXISTS activities_track_gist ON activities USING GIST(track);
CREATE INDEX IF NOT EXISTS activities_track_simpl_gist ON activities USING GIST(track_simplified);
CREATE INDEX IF NOT EXISTS activities_started_at ON activities(started_at);

CREATE TABLE IF NOT EXISTS activity_points (
    activity_id INTEGER REFERENCES activities(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    time TIMESTAMPTZ NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    elevation_gps DOUBLE PRECISION,
    elevation_dem DOUBLE PRECISION,
    delta_m DOUBLE PRECISION NOT NULL DEFAULT 0,
    delta_t DOUBLE PRECISION NOT NULL DEFAULT 0,
    speed DOUBLE PRECISION NOT NULL DEFAULT 0,
    point GEOMETRY(POINT, 4326) NOT NULL,
    PRIMARY KEY(activity_id, seq)
);

CREATE TABLE IF NOT EXISTS ride_groups (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    auto_detected BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ride_group_members (
    group_id INTEGER REFERENCES ride_groups(id) ON DELETE CASCADE,
    activity_id INTEGER REFERENCES activities(id) ON DELETE CASCADE,
    PRIMARY KEY(group_id, activity_id)
);

CREATE TABLE IF NOT EXISTS segments (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    start_point GEOMETRY(POINT, 4326) NOT NULL,
    end_point GEOMETRY(POINT, 4326) NOT NULL,
    corridor_width DOUBLE PRECISION DEFAULT 50,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS time_series_catalog (
    name TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    unit TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activity_bins (
    activity_id INTEGER REFERENCES activities(id) ON DELETE CASCADE,
    minute INTEGER NOT NULL,
    series TEXT NOT NULL REFERENCES time_series_catalog(name),
    value DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (activity_id, minute, series)
);
CREATE INDEX IF NOT EXISTS activity_bins_series ON activity_bins(series);
"""

SEED_SERIES = [
    ("avg_speed", "Avg Speed", "km/h"),
    ("elevation_delta", "Elevation Delta", "m"),
    ("gradient", "Gradient", "%"),
    ("distance_from_start", "Distance from Start", "km"),
    ("temperature", "Temperature", "°C"),
    ("apparent_temperature", "Apparent Temp", "°C"),
    ("humidity", "Humidity", "%"),
    ("precipitation", "Precipitation", "mm"),
    ("wind_speed", "Wind Speed", "km/h"),
    ("cloud_cover", "Cloud Cover", "%"),
]


def get_db_url() -> str:
    return os.environ.get("STEFRA_DB_URL", DEFAULT_DB_URL)


def get_connection() -> psycopg.Connection:
    return psycopg.connect(get_db_url())


def init_schema(conn: psycopg.Connection) -> None:
    conn.execute(INIT_SCHEMA)
    for name, label, unit in SEED_SERIES:
        conn.execute(
            "INSERT INTO time_series_catalog (name, label, unit) VALUES (%s, %s, %s) "
            "ON CONFLICT DO NOTHING",
            (name, label, unit),
        )
    conn.commit()


# --- Activity queries ---


def insert_bike(conn: psycopg.Connection, name: str, brand: str | None, model: str | None) -> int:
    row = conn.execute(
        """
        INSERT INTO bikes (name, brand, model)
        VALUES (%s, %s, %s)
        ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
        RETURNING id
        """,
        (name, brand, model),
    ).fetchone()
    assert row is not None
    return int(row[0])


def insert_activity(
    conn: psycopg.Connection,
    *,
    strava_id: int | None,
    name: str,
    activity_type: str,
    started_at: str,
    elapsed_time: float | None,
    moving_time: float | None,
    distance: float | None,
    max_speed: float | None,
    avg_speed: float | None,
    elevation_gain: float | None,
    elevation_loss: float | None,
    max_heart_rate: int | None,
    avg_heart_rate: int | None,
    max_watts: int | None,
    avg_watts: int | None,
    calories: float | None,
    bike_id: int | None,
    commute: bool,
    description: str | None,
    private_note: str | None,
    weather_condition: str | None,
    temperature: float | None,
    apparent_temperature: float | None,
    humidity: float | None,
    wind_speed: float | None,
    wind_gust: float | None,
    wind_bearing: int | None,
    precipitation_intensity: float | None,
    cloud_cover: float | None,
    track_wkt: str | None,
) -> int:
    # Build geometry expressions based on whether we have track data
    if track_wkt is not None:
        track_expr = "ST_GeomFromText(%s, 4326)"
        track_simpl_expr = "ST_Simplify(ST_GeomFromText(%s, 4326), 0.0001)"
        geom_params: tuple = (track_wkt, track_wkt)
    else:
        track_expr = "NULL::geometry"
        track_simpl_expr = "NULL::geometry"
        geom_params = ()

    row = conn.execute(
        f"""
        INSERT INTO activities (
            strava_id, name, activity_type, started_at,
            elapsed_time, moving_time,
            distance, max_speed, avg_speed, elevation_gain, elevation_loss,
            max_heart_rate, avg_heart_rate, max_watts, avg_watts, calories,
            bike_id, commute, description, private_note,
            weather_condition, temperature, apparent_temperature,
            humidity, wind_speed, wind_gust, wind_bearing,
            precipitation_intensity, cloud_cover,
            track, track_simplified
        ) VALUES (
            %s, %s, %s, %s,
            %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s,
            {track_expr},
            {track_simpl_expr}
        )
        ON CONFLICT (strava_id) DO NOTHING
        RETURNING id
        """,
        (
            strava_id, name, activity_type, started_at,
            elapsed_time, moving_time,
            distance, max_speed, avg_speed, elevation_gain, elevation_loss,
            max_heart_rate, avg_heart_rate, max_watts, avg_watts, calories,
            bike_id, commute, description, private_note,
            weather_condition, temperature, apparent_temperature,
            humidity, wind_speed, wind_gust, wind_bearing,
            precipitation_intensity, cloud_cover,
            *geom_params,
        ),
    ).fetchone()
    if row is None:
        # Already exists — look up the id
        existing = conn.execute(
            "SELECT id FROM activities WHERE strava_id = %s", (strava_id,)
        ).fetchone()
        assert existing is not None
        return int(existing[0])
    return int(row[0])


def insert_activity_points(
    conn: psycopg.Connection,
    activity_id: int,
    points: list[tuple],
) -> None:
    """Insert activity points in bulk.

    Each tuple: (seq, time, lat, lon, elevation_gps, elevation_dem, delta_m, delta_t, speed)
    """
    with conn.cursor().copy(
        "COPY activity_points (activity_id, seq, time, latitude, longitude, "
        "elevation_gps, elevation_dem, delta_m, delta_t, speed, point) "
        "FROM STDIN"
    ) as copy:
        for seq, time, lat, lon, ele_gps, ele_dem, delta_m, delta_t, speed in points:
            wkt = f"SRID=4326;POINT({lon} {lat})"
            copy.write_row((activity_id, seq, time, lat, lon, ele_gps, ele_dem,
                            delta_m, delta_t, speed, wkt))


def list_activities(
    conn: psycopg.Connection,
    *,
    after: str | None = None,
    before: str | None = None,
    name: str | None = None,
    bike: str | None = None,
    sort: str = "started_at",
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    conditions = []
    params: list = []

    if after:
        conditions.append("a.started_at >= %s")
        params.append(after)
    if before:
        conditions.append("a.started_at < (%s::date + 1)")
        params.append(before)
    if name:
        conditions.append("a.name ILIKE %s")
        params.append(f"%{name}%")
    if bike:
        conditions.append("b.name ILIKE %s")
        params.append(f"%{bike}%")

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions)

    valid_sorts = {
        "date": "a.started_at",
        "started_at": "a.started_at",
        "distance": "a.distance",
        "duration": "a.elapsed_time",
        "speed": "a.avg_speed",
        "elevation": "a.elevation_gain",
        "name": "a.name",
    }
    order_col = valid_sorts.get(sort, "a.started_at")

    query = f"""
        SELECT
            a.id, a.strava_id, a.name, a.activity_type, a.started_at,
            a.distance, a.moving_time, a.elapsed_time,
            a.avg_speed, a.max_speed,
            a.elevation_gain, a.elevation_loss,
            a.avg_heart_rate, a.max_heart_rate,
            a.avg_watts, a.max_watts, a.calories,
            a.commute, b.name AS bike_name
        FROM activities a
        LEFT JOIN bikes b ON a.bike_id = b.id
        {where}
        ORDER BY {order_col} DESC
        LIMIT %s OFFSET %s
    """
    params.extend([limit, offset])

    cur = conn.execute(query, params)
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def count_activities(
    conn: psycopg.Connection,
    *,
    after: str | None = None,
    before: str | None = None,
    name: str | None = None,
    bike: str | None = None,
) -> int:
    conditions = []
    params: list = []

    if after:
        conditions.append("a.started_at >= %s")
        params.append(after)
    if before:
        conditions.append("a.started_at < (%s::date + 1)")
        params.append(before)
    if name:
        conditions.append("a.name ILIKE %s")
        params.append(f"%{name}%")
    if bike:
        conditions.append("b.name ILIKE %s")
        params.append(f"%{bike}%")

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions)

    query = f"""
        SELECT COUNT(*)
        FROM activities a
        LEFT JOIN bikes b ON a.bike_id = b.id
        {where}
    """
    row = conn.execute(query, params).fetchone()
    assert row is not None
    return int(row[0])


def get_activity(conn: psycopg.Connection, activity_id: int) -> dict | None:
    cur = conn.execute(
        """
        SELECT
            a.*, b.name AS bike_name
        FROM activities a
        LEFT JOIN bikes b ON a.bike_id = b.id
        WHERE a.id = %s
        """,
        (activity_id,),
    )
    columns = _columns(cur)
    row = cur.fetchone()
    if row is None:
        return None
    return dict(zip(columns, row))


def get_activity_points(
    conn: psycopg.Connection,
    activity_id: int,
) -> list[dict]:
    cur = conn.execute(
        """
        SELECT seq, time, latitude, longitude, elevation_gps, elevation_dem,
               delta_m, delta_t, speed
        FROM activity_points
        WHERE activity_id = %s
        ORDER BY seq
        """,
        (activity_id,),
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


# --- Ride groups ---


def insert_ride_group(
    conn: psycopg.Connection,
    name: str,
    description: str | None = None,
    auto_detected: bool = False,
) -> int:
    row = conn.execute(
        """
        INSERT INTO ride_groups (name, description, auto_detected)
        VALUES (%s, %s, %s)
        RETURNING id
        """,
        (name, description, auto_detected),
    ).fetchone()
    assert row is not None
    return int(row[0])


def add_to_ride_group(
    conn: psycopg.Connection,
    group_id: int,
    activity_ids: list[int],
) -> None:
    for aid in activity_ids:
        conn.execute(
            """
            INSERT INTO ride_group_members (group_id, activity_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (group_id, aid),
        )


def list_ride_groups(conn: psycopg.Connection) -> list[dict]:
    cur = conn.execute(
        """
        SELECT
            rg.id, rg.name, rg.description, rg.auto_detected, rg.created_at,
            COUNT(rgm.activity_id) AS member_count,
            AVG(a.distance) AS avg_distance,
            AVG(a.avg_speed) AS avg_speed
        FROM ride_groups rg
        LEFT JOIN ride_group_members rgm ON rg.id = rgm.group_id
        LEFT JOIN activities a ON rgm.activity_id = a.id
        GROUP BY rg.id
        ORDER BY member_count DESC
        """
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def get_ride_group_members(
    conn: psycopg.Connection,
    group_id: int,
    sort: str = "date",
) -> list[dict]:
    valid_sorts = {
        "date": "a.started_at",
        "duration": "a.moving_time",
        "speed": "a.avg_speed",
        "distance": "a.distance",
    }
    order_col = valid_sorts.get(sort, "a.started_at")

    cur = conn.execute(
        f"""
        SELECT
            a.id, a.name, a.started_at, a.distance, a.moving_time,
            a.elapsed_time, a.avg_speed, a.max_speed,
            a.elevation_gain, a.avg_heart_rate
        FROM ride_group_members rgm
        JOIN activities a ON rgm.activity_id = a.id
        WHERE rgm.group_id = %s
        ORDER BY {order_col} DESC
        """,
        (group_id,),
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def clear_auto_groups(conn: psycopg.Connection) -> None:
    conn.execute("DELETE FROM ride_groups WHERE auto_detected = TRUE")


# --- Segments ---


def insert_segment(
    conn: psycopg.Connection,
    name: str,
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    corridor_width: float = 50,
) -> int:
    row = conn.execute(
        """
        INSERT INTO segments (name, start_point, end_point, corridor_width)
        VALUES (%s, ST_SetSRID(ST_MakePoint(%s, %s), 4326),
                ST_SetSRID(ST_MakePoint(%s, %s), 4326), %s)
        RETURNING id
        """,
        (name, start_lon, start_lat, end_lon, end_lat, corridor_width),
    ).fetchone()
    assert row is not None
    return int(row[0])


def list_segments(conn: psycopg.Connection) -> list[dict]:
    cur = conn.execute(
        """
        SELECT
            s.id, s.name, s.corridor_width, s.created_at,
            ST_Y(s.start_point) AS start_lat,
            ST_X(s.start_point) AS start_lon,
            ST_Y(s.end_point) AS end_lat,
            ST_X(s.end_point) AS end_lon
        FROM segments s
        ORDER BY s.id
        """
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def get_segment_efforts(
    conn: psycopg.Connection,
    segment_id: int,
    sort: str = "date",
) -> list[dict]:
    """Find all rides passing through a segment and compute stats for the sub-track."""
    valid_sorts = {
        "date": "m.started_at",
        "duration": "m.moving_time",
        "speed": "m.avg_speed",
    }
    order_col = valid_sorts.get(sort, "m.started_at")

    cur = conn.execute(
        f"""
        WITH seg AS (
            SELECT start_point, end_point, corridor_width
            FROM segments WHERE id = %s
        ),
        matching AS (
            SELECT a.id AS activity_id, a.name, a.started_at, a.avg_speed,
                   a.moving_time, a.distance, a.elevation_gain
            FROM activities a, seg
            WHERE ST_DWithin(
                a.track::geography,
                seg.start_point::geography,
                seg.corridor_width
            )
            AND ST_DWithin(
                a.track::geography,
                seg.end_point::geography,
                seg.corridor_width
            )
            AND a.track IS NOT NULL
        )
        SELECT m.activity_id, m.name, m.started_at, m.avg_speed,
               m.moving_time, m.distance, m.elevation_gain
        FROM matching m
        ORDER BY {order_col} DESC
        """,
        (segment_id,),
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


# --- Summary queries ---


def year_summary(conn: psycopg.Connection, year: int) -> dict:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS rides,
            COALESCE(SUM(distance), 0) AS total_distance,
            COALESCE(SUM(elevation_gain), 0) AS total_elevation,
            COALESCE(SUM(moving_time), 0) AS total_moving_time,
            COALESCE(SUM(elapsed_time), 0) AS total_elapsed_time,
            COALESCE(AVG(avg_speed), 0) AS avg_speed,
            COALESCE(AVG(avg_heart_rate), 0) AS avg_heart_rate,
            COALESCE(MAX(distance), 0) AS longest_ride,
            COALESCE(MAX(avg_speed), 0) AS fastest_avg
        FROM activities
        WHERE EXTRACT(YEAR FROM started_at) = %s
        """,
        (year,),
    ).fetchone()
    assert row is not None
    keys = [
        "rides", "total_distance", "total_elevation",
        "total_moving_time", "total_elapsed_time",
        "avg_speed", "avg_heart_rate",
        "longest_ride", "fastest_avg",
    ]
    return dict(zip(keys, row))


def monthly_breakdown(conn: psycopg.Connection, year: int) -> list[dict]:
    cur = conn.execute(
        """
        SELECT
            EXTRACT(MONTH FROM started_at)::int AS month,
            COUNT(*) AS rides,
            COALESCE(SUM(distance), 0) AS total_distance,
            COALESCE(SUM(elevation_gain), 0) AS total_elevation,
            COALESCE(SUM(moving_time), 0) AS total_moving_time
        FROM activities
        WHERE EXTRACT(YEAR FROM started_at) = %s
        GROUP BY month
        ORDER BY month
        """,
        (year,),
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def month_summary(conn: psycopg.Connection, year: int, month: int) -> dict:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS rides,
            COALESCE(SUM(distance), 0) AS total_distance,
            COALESCE(SUM(elevation_gain), 0) AS total_elevation,
            COALESCE(SUM(moving_time), 0) AS total_moving_time,
            COALESCE(AVG(avg_speed), 0) AS avg_speed
        FROM activities
        WHERE EXTRACT(YEAR FROM started_at) = %s
          AND EXTRACT(MONTH FROM started_at) = %s
        """,
        (year, month),
    ).fetchone()
    assert row is not None
    keys = ["rides", "total_distance", "total_elevation", "total_moving_time", "avg_speed"]
    return dict(zip(keys, row))


def weekly_breakdown(conn: psycopg.Connection, year: int, month: int) -> list[dict]:
    cur = conn.execute(
        """
        SELECT
            EXTRACT(WEEK FROM started_at)::int AS week,
            COUNT(*) AS rides,
            COALESCE(SUM(distance), 0) AS total_distance,
            COALESCE(SUM(moving_time), 0) AS total_moving_time
        FROM activities
        WHERE EXTRACT(YEAR FROM started_at) = %s
          AND EXTRACT(MONTH FROM started_at) = %s
        GROUP BY week
        ORDER BY week
        """,
        (year, month),
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def date_range_summary(
    conn: psycopg.Connection,
    after: str | None = None,
    before: str | None = None,
) -> dict:
    """Compute aggregate stats over a date range (or all time if no filters)."""
    conditions = []
    params: list = []
    if after:
        conditions.append("started_at >= %s")
        params.append(after)
    if before:
        conditions.append("started_at < (%s::date + 1)")
        params.append(before)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS rides,
            COALESCE(SUM(distance), 0) AS total_distance,
            COALESCE(SUM(elevation_gain), 0) AS total_elevation,
            COALESCE(SUM(moving_time), 0) AS total_moving_time,
            COALESCE(SUM(elapsed_time), 0) AS total_elapsed_time,
            COALESCE(AVG(avg_speed), 0) AS avg_speed,
            COALESCE(AVG(avg_heart_rate), 0) AS avg_heart_rate,
            COALESCE(MAX(distance), 0) AS longest_ride,
            COALESCE(MAX(avg_speed), 0) AS fastest_avg
        FROM activities
        {where}
        """,
        params,
    ).fetchone()
    assert row is not None
    keys = [
        "rides", "total_distance", "total_elevation",
        "total_moving_time", "total_elapsed_time",
        "avg_speed", "avg_heart_rate",
        "longest_ride", "fastest_avg",
    ]
    return dict(zip(keys, row))


def period_breakdown(
    conn: psycopg.Connection,
    after: str | None = None,
    before: str | None = None,
) -> list[dict]:
    """Break down stats by year (multi-year ranges) or month (single-year/short ranges)."""
    conditions = []
    params: list = []
    if after:
        conditions.append("started_at >= %s")
        params.append(after)
    if before:
        conditions.append("started_at < (%s::date + 1)")
        params.append(before)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    # Determine grouping: if range spans more than 1 year, group by year; otherwise by month
    group_by_year = True
    if after and before:
        # Parse years to decide grouping
        try:
            after_year = int(after[:4])
            before_year = int(before[:4])
            if after_year == before_year:
                group_by_year = False
        except (ValueError, IndexError):
            pass
    elif after and not before:
        group_by_year = True
    elif not after and not before:
        group_by_year = True

    if group_by_year:
        cur = conn.execute(
            f"""
            SELECT
                EXTRACT(YEAR FROM started_at)::int AS year,
                NULL::int AS month,
                COUNT(*) AS rides,
                COALESCE(SUM(distance), 0) AS total_distance,
                COALESCE(SUM(elevation_gain), 0) AS total_elevation,
                COALESCE(SUM(moving_time), 0) AS total_moving_time
            FROM activities
            {where}
            GROUP BY year
            ORDER BY year
            """,
            params,
        )
    else:
        cur = conn.execute(
            f"""
            SELECT
                EXTRACT(YEAR FROM started_at)::int AS year,
                EXTRACT(MONTH FROM started_at)::int AS month,
                COUNT(*) AS rides,
                COALESCE(SUM(distance), 0) AS total_distance,
                COALESCE(SUM(elevation_gain), 0) AS total_elevation,
                COALESCE(SUM(moving_time), 0) AS total_moving_time
            FROM activities
            {where}
            GROUP BY year, month
            ORDER BY year, month
            """,
            params,
        )

    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def daily_counts(conn: psycopg.Connection, year: int) -> list[dict]:
    """Get ride count and total distance per day for a year."""
    cur = conn.execute(
        """
        SELECT
            started_at::date AS day,
            COUNT(*) AS rides,
            COALESCE(SUM(distance), 0) AS total_distance
        FROM activities
        WHERE EXTRACT(YEAR FROM started_at) = %s
        GROUP BY day
        ORDER BY day
        """,
        (year,),
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def heatmap_data(conn: psycopg.Connection, grid_size: float = 0.005) -> list[dict]:
    """Get ride frequency per grid cell from simplified tracks."""
    cur = conn.execute(
        """
        WITH points AS (
            SELECT
                (ST_DumpPoints(track_simplified)).geom AS pt
            FROM activities
            WHERE track_simplified IS NOT NULL
        ),
        gridded AS (
            SELECT
                FLOOR(ST_X(pt) / %s) * %s AS grid_lon,
                FLOOR(ST_Y(pt) / %s) * %s AS grid_lat
            FROM points
        )
        SELECT grid_lon, grid_lat, COUNT(*) AS count
        FROM gridded
        GROUP BY grid_lon, grid_lat
        ORDER BY count DESC
        """,
        (grid_size, grid_size, grid_size, grid_size),
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


# --- GeoJSON queries ---


def get_track_geojson(conn: psycopg.Connection, activity_id: int) -> str | None:
    """Return a single activity's track as a GeoJSON string."""
    row = conn.execute(
        "SELECT ST_AsGeoJSON(track) FROM activities WHERE id = %s AND track IS NOT NULL",
        (activity_id,),
    ).fetchone()
    return row[0] if row else None


def get_tracks_geojson(
    conn: psycopg.Connection, activity_ids: list[int]
) -> list[dict]:
    """Return simplified tracks as GeoJSON for multiple activities."""
    cur = conn.execute(
        """
        SELECT id, name, ST_AsGeoJSON(track_simplified) AS geojson
        FROM activities
        WHERE id = ANY(%s) AND track_simplified IS NOT NULL
        """,
        (activity_ids,),
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


# --- Similarity queries ---


def find_similar_pairs(
    conn: psycopg.Connection,
    start_radius: float = 200,
    end_radius: float = 200,
    buffer_deg: float = 0.0005,
    threshold: float = 0.8,
) -> list[tuple[int, int, float]]:
    """Find similar activity pairs using ST_DumpPoints corridor overlap.

    1. Coarse filter: start/end points within radius (geography, meters).
    2. Fine filter: dump all points from each simplified track, check what
       fraction fall within buffer_deg of the other track (geometry).
       Uses LEAST of both directions for symmetric overlap.
    3. Return pairs where symmetric overlap >= threshold.

    Returns list of (id_a, id_b, overlap) tuples.
    """
    cur = conn.execute(
        """
        WITH ep AS (
            SELECT id,
                   ST_StartPoint(track) AS sp,
                   ST_EndPoint(track) AS ep,
                   track_simplified AS ts
            FROM activities
            WHERE track_simplified IS NOT NULL
        ),
        pairs AS (
            SELECT a.id AS id_a, b.id AS id_b, a.ts AS ts_a, b.ts AS ts_b
            FROM ep a
            JOIN ep b ON a.id < b.id
            WHERE ST_DWithin(a.sp::geography, b.sp::geography, %s)
              AND ST_DWithin(a.ep::geography, b.ep::geography, %s)
        ),
        scored AS (
            SELECT id_a, id_b,
                LEAST(
                    -- fraction of B's points within buffer of A's track
                    (SELECT COUNT(*)::float
                     FROM (SELECT (ST_DumpPoints(ts_b)).geom AS pt) pts
                     WHERE ST_DWithin(pt, ts_a, %s)
                    ) / NULLIF(ST_NPoints(ts_b), 0)::float,
                    -- fraction of A's points within buffer of B's track
                    (SELECT COUNT(*)::float
                     FROM (SELECT (ST_DumpPoints(ts_a)).geom AS pt) pts
                     WHERE ST_DWithin(pt, ts_b, %s)
                    ) / NULLIF(ST_NPoints(ts_a), 0)::float
                ) AS overlap
            FROM pairs
        )
        SELECT id_a, id_b, overlap
        FROM scored
        WHERE overlap >= %s
        """,
        (start_radius, end_radius, buffer_deg, buffer_deg, threshold),
    )
    return [(row[0], row[1], float(row[2])) for row in cur.fetchall()]


# --- Time series / correlations ---


def list_series(conn: psycopg.Connection) -> list[dict]:
    """Return all series from the catalog."""
    cur = conn.execute("SELECT name, label, unit FROM time_series_catalog ORDER BY label")
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def insert_activity_bins(
    conn: psycopg.Connection,
    activity_id: int,
    rows: list[tuple[int, str, float]],
) -> None:
    """Bulk insert bin rows. Each tuple: (minute, series, value)."""
    with conn.cursor().copy(
        "COPY activity_bins (activity_id, minute, series, value) FROM STDIN"
    ) as copy:
        for minute, series, value in rows:
            copy.write_row((activity_id, minute, series, value))


def get_activities_without_bins(conn: psycopg.Connection) -> list[dict]:
    """Find activities that have points but no bins yet."""
    cur = conn.execute(
        """
        SELECT DISTINCT ap.activity_id AS id, a.name
        FROM activity_points ap
        JOIN activities a ON ap.activity_id = a.id
        LEFT JOIN activity_bins ab ON ap.activity_id = ab.activity_id
        WHERE ab.activity_id IS NULL
        ORDER BY ap.activity_id
        """
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def get_activities_without_weather_bins(conn: psycopg.Connection) -> list[dict]:
    """Find activities that have regular bins but no weather bins yet."""
    cur = conn.execute(
        """
        SELECT DISTINCT ab.activity_id AS id, a.name, a.started_at
        FROM activity_bins ab
        JOIN activities a ON ab.activity_id = a.id
        WHERE ab.series = 'avg_speed'
          AND NOT EXISTS (
            SELECT 1 FROM activity_bins ab2
            WHERE ab2.activity_id = ab.activity_id AND ab2.series = 'temperature'
          )
        ORDER BY ab.activity_id
        """
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def get_activity_start_point(
    conn: psycopg.Connection, activity_id: int
) -> tuple[float, float] | None:
    """Return (latitude, longitude) of the first GPS point for an activity."""
    row = conn.execute(
        "SELECT latitude, longitude FROM activity_points "
        "WHERE activity_id = %s ORDER BY seq LIMIT 1",
        (activity_id,),
    ).fetchone()
    if row is None:
        return None
    return (float(row[0]), float(row[1]))


def get_activity_minute_range(
    conn: psycopg.Connection, activity_id: int
) -> tuple[int, int] | None:
    """Return (min_minute, max_minute) from existing bins for an activity."""
    row = conn.execute(
        "SELECT MIN(minute), MAX(minute) FROM activity_bins "
        "WHERE activity_id = %s AND series = 'avg_speed'",
        (activity_id,),
    ).fetchone()
    if row is None or row[0] is None:
        return None
    return (int(row[0]), int(row[1]))


def get_correlation_data(
    conn: psycopg.Connection,
    x_series: str,
    y_series: str,
    *,
    after: str | None = None,
    before: str | None = None,
    name: str | None = None,
    bike: str | None = None,
    ride: int | None = None,
) -> list[dict]:
    """Get paired x/y bin values for scatter plots."""
    conditions = ["bx.series = %s", "by.series = %s"]
    params: list[Any] = [x_series, y_series]

    if after:
        conditions.append("a.started_at >= %s")
        params.append(after)
    if before:
        conditions.append("a.started_at < (%s::date + 1)")
        params.append(before)
    if name:
        conditions.append("a.name ILIKE %s")
        params.append(f"%{name}%")
    if bike:
        conditions.append("b.name ILIKE %s")
        params.append(f"%{bike}%")
    if ride is not None:
        conditions.append("a.id = %s")
        params.append(ride)

    where = "WHERE " + " AND ".join(conditions)

    cur = conn.execute(
        f"""
        SELECT bx.value AS x, by.value AS y,
               a.id AS activity_id, a.name AS activity_name, bx.minute
        FROM activity_bins bx
        JOIN activity_bins by
             ON bx.activity_id = by.activity_id AND bx.minute = by.minute
        JOIN activities a ON bx.activity_id = a.id
        LEFT JOIN bikes b ON a.bike_id = b.id
        {where}
        ORDER BY a.id, bx.minute
        """,
        params,
    )
    columns = _columns(cur)
    return [dict(zip(columns, row)) for row in cur.fetchall()]
