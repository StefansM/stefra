"""Correlations CLI: backfill time series bins for existing activities."""

import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import click
import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from tqdm import tqdm

from stefra import db
from stefra.cli.import_cmd import _compute_and_insert_bins

OPENMETEO_URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY_VARS = (
    "temperature_2m,apparent_temperature,relative_humidity_2m,"
    "precipitation,wind_speed_10m,cloud_cover"
)
SERIES_MAP = {
    "temperature_2m": "temperature",
    "apparent_temperature": "apparent_temperature",
    "relative_humidity_2m": "humidity",
    "precipitation": "precipitation",
    "wind_speed_10m": "wind_speed",
    "cloud_cover": "cloud_cover",
}


@retry(
    retry=retry_if_exception_type(requests.RequestException),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=5, min=5, max=60),
    reraise=True,
)
def _fetch_weather_raw(params: dict) -> requests.Response:
    """Make the actual HTTP request with tenacity retry."""
    return requests.get(OPENMETEO_URL, params=params, timeout=30)


def _fetch_weather(lat: float, lon: float, date_str: str) -> dict | None:
    """Fetch hourly weather from Open-Meteo for a single day at a location."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": date_str,
        "end_date": date_str,
        "hourly": HOURLY_VARS,
    }
    try:
        resp = _fetch_weather_raw(params)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    data = resp.json()
    if "hourly" not in data:
        return None
    return data["hourly"]


def _parse_hourly_times(time_strings: list[str]) -> list[datetime]:
    """Parse Open-Meteo time strings (ISO format without tz) as UTC datetimes."""
    result = []
    for ts in time_strings:
        dt = datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)
        result.append(dt)
    return result


def _interpolate_hourly(
    hourly_times: list[datetime],
    hourly_values: list[float | None],
    target_dt: datetime,
) -> float | None:
    """Linearly interpolate between surrounding hourly values.

    Falls back to nearest-neighbor if target is outside the hour range.
    Returns None if no valid data is available.
    """
    # Build list of valid (time, value) pairs
    valid = [(t, v) for t, v in zip(hourly_times, hourly_values) if v is not None]
    if not valid:
        return None

    # Before first valid point: use first value
    if target_dt <= valid[0][0]:
        return valid[0][1]
    # After last valid point: use last value
    if target_dt >= valid[-1][0]:
        return valid[-1][1]

    # Find surrounding pair
    for i in range(len(valid) - 1):
        t0, v0 = valid[i]
        t1, v1 = valid[i + 1]
        if t0 <= target_dt <= t1:
            total = (t1 - t0).total_seconds()
            if total == 0:
                return v0
            frac = (target_dt - t0).total_seconds() / total
            return v0 + frac * (v1 - v0)

    return valid[-1][1]


@click.group()
def correlations() -> None:
    """Correlation analysis commands."""
    pass


@correlations.command()
def backfill() -> None:
    """Compute 1-minute bins for activities that don't have them yet."""
    conn = db.get_connection()
    try:
        db.init_schema(conn)

        activities = db.get_activities_without_bins(conn)
        if not activities:
            click.echo("All activities already have bins.")
            return

        click.echo(f"Found {len(activities)} activities to backfill")

        for act in tqdm(activities, desc="Backfilling"):
            activity_id = act["id"]
            points_dicts = db.get_activity_points(conn, activity_id)
            if not points_dicts:
                continue

            # Convert dicts back to the tuple format expected by _compute_and_insert_bins
            points = [
                (
                    p["seq"],
                    p["time"],
                    p["latitude"],
                    p["longitude"],
                    p["elevation_gps"],
                    p["elevation_dem"],
                    p["delta_m"],
                    p["delta_t"],
                    p["speed"],
                )
                for p in points_dicts
            ]

            try:
                _compute_and_insert_bins(conn, activity_id, points)
                conn.commit()
            except Exception as e:
                conn.rollback()
                click.echo(f"Error backfilling activity {activity_id}: {e}", err=True)

        click.echo("Backfill complete.")
    finally:
        conn.close()


@correlations.command()
def weather() -> None:
    """Fetch hourly weather from Open-Meteo and interpolate to 1-minute bins."""
    conn = db.get_connection()
    try:
        db.init_schema(conn)

        activities = db.get_activities_without_weather_bins(conn)
        if not activities:
            click.echo("All activities already have weather bins.")
            return

        click.echo(f"Found {len(activities)} activities needing weather data")

        # Gather metadata for each activity
        activity_meta: list[dict] = []
        for act in activities:
            aid = act["id"]
            start_point = db.get_activity_start_point(conn, aid)
            if start_point is None:
                continue
            minute_range = db.get_activity_minute_range(conn, aid)
            if minute_range is None:
                continue
            lat, lon = start_point
            activity_meta.append({
                "id": aid,
                "name": act["name"],
                "started_at": act["started_at"],
                "lat": lat,
                "lon": lon,
                "min_minute": minute_range[0],
                "max_minute": minute_range[1],
            })

        if not activity_meta:
            click.echo("No activities with GPS points and bins found.")
            return

        # Group by (rounded_lat, rounded_lon, date) to batch API calls
        groups: dict[tuple[float, float, str], list[dict]] = defaultdict(list)
        for meta in activity_meta:
            rounded_lat = round(meta["lat"], 1)
            rounded_lon = round(meta["lon"], 1)
            date_str = meta["started_at"].strftime("%Y-%m-%d")
            groups[(rounded_lat, rounded_lon, date_str)].append(meta)

        click.echo(
            f"Grouped into {len(groups)} API calls "
            f"(from {len(activity_meta)} activities)"
        )

        errors = 0
        for (rlat, rlon, date_str), group_activities in tqdm(
            groups.items(), desc="Fetching weather"
        ):
            hourly = _fetch_weather(rlat, rlon, date_str)
            if hourly is None:
                errors += 1
                continue

            hourly_times = _parse_hourly_times(hourly["time"])

            for meta in group_activities:
                started_at = meta["started_at"]
                # Ensure started_at is timezone-aware
                if started_at.tzinfo is None:
                    started_at = started_at.replace(tzinfo=timezone.utc)

                rows: list[tuple[int, str, float]] = []
                for minute in range(meta["min_minute"], meta["max_minute"] + 1):
                    target_dt = started_at + timedelta(minutes=minute)

                    for api_var, series_name in SERIES_MAP.items():
                        values = hourly.get(api_var)
                        if values is None:
                            continue
                        interpolated = _interpolate_hourly(
                            hourly_times, values, target_dt
                        )
                        if interpolated is not None:
                            rows.append((minute, series_name, round(interpolated, 2)))

                if rows:
                    try:
                        db.insert_activity_bins(conn, meta["id"], rows)
                        conn.commit()
                    except Exception as e:
                        conn.rollback()
                        click.echo(
                            f"Error inserting weather for activity {meta['id']}: {e}",
                            err=True,
                        )
                        errors += 1

            # Be polite to the free API
            time.sleep(0.5)

        if errors:
            click.echo(f"Completed with {errors} errors.")
        else:
            click.echo("Weather data import complete.")
    finally:
        conn.close()
