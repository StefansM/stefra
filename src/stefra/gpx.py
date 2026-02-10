"""GPX parsing and speed calculation, ported from strava2/geom.py."""

import datetime as dt
import math
from pathlib import Path
from typing import TextIO

import gpxpy
import gpxpy.gpx
import polars as pl

EARTH_RADIUS_M = 6371000


def to_df(gpx: gpxpy.gpx.GPX) -> pl.DataFrame:
    """Convert a GPX track to a DataFrame of (time, latitude, longitude, elevation)."""
    points = []
    for track in gpx.tracks:
        for segment in track.segments:
            for point in segment.points:
                points.append({
                    "time": point.time,
                    "latitude": point.latitude,
                    "longitude": point.longitude,
                    "elevation": point.elevation,
                })

    if not points:
        return pl.DataFrame(
            schema={
                "time": pl.Datetime("us", "UTC"),
                "latitude": pl.Float64,
                "longitude": pl.Float64,
                "elevation": pl.Float64,
            }
        )

    return pl.from_dicts(points)


def instantaneous_speed(df: pl.DataFrame) -> pl.DataFrame:
    """Add speed, delta_m, and delta_t columns using Haversine distance."""
    if len(df) == 0:
        return df.with_columns(
            delta_m=pl.lit(0.0),
            delta_t=pl.lit(0.0),
            speed=pl.lit(0.0),
        )

    orig_cols = df.columns

    lat_rad_expr = pl.col("latitude") / 180 * math.pi
    delta_lat_expr = lat_rad_expr - lat_rad_expr.shift(1)

    lon_rad_expr = pl.col("longitude") / 180 * math.pi
    delta_lon_expr = lon_rad_expr - lon_rad_expr.shift(1)

    df = (
        df.with_columns(
            delta_lon_m=EARTH_RADIUS_M * lat_rad_expr.cos() * delta_lon_expr,
            delta_lat_m=EARTH_RADIUS_M * delta_lat_expr,
        )
        .with_columns(
            delta_m=(pl.col("delta_lat_m") ** 2 + pl.col("delta_lon_m") ** 2).sqrt(),
            delta_t=(pl.col("time") - pl.col("time").shift(1)),
        )
        .with_columns(
            speed=(
                pl.col("delta_m") / pl.col("delta_t").dt.total_seconds(fractional=True)
            ),
        )
        .select(orig_cols + ["delta_m", "delta_t", "speed"])
        .with_columns(
            delta_m=pl.col("delta_m").fill_null(0.0),
            speed=pl.col("speed").fill_null(0.0),
            delta_t=pl.col("delta_t").fill_null(dt.timedelta()),
        )
    )
    return df


def parse_gpx(input_file: Path | TextIO | gpxpy.gpx.GPX) -> pl.DataFrame:
    """Parse a GPX file and return a DataFrame with speed/distance columns.

    Returns a DataFrame with columns:
        time, latitude, longitude, elevation, delta_m, delta_t, speed
    """
    match input_file:
        case Path():
            with input_file.open("r") as fin:
                track = gpxpy.parse(fin)
        case gpxpy.gpx.GPX():
            track = input_file
        case _:
            track = gpxpy.parse(input_file)

    base_df = to_df(track)
    if len(base_df) == 0:
        return base_df

    enhanced_df = instantaneous_speed(base_df)
    # Deduplicate by time, keeping last point
    enhanced_df = enhanced_df.unique("time", keep="last").sort("time")
    return enhanced_df


def df_to_linestring_wkt(df: pl.DataFrame) -> str | None:
    """Convert a DataFrame with latitude/longitude columns to a WKT LINESTRING."""
    if len(df) < 2:
        return None

    coords = []
    for row in df.select("longitude", "latitude").iter_rows():
        coords.append(f"{row[0]} {row[1]}")

    return f"LINESTRING({', '.join(coords)})"
