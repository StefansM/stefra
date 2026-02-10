"""Tests for GPX parsing module."""

from pathlib import Path

from stefra.gpx import df_to_linestring_wkt, instantaneous_speed, parse_gpx, to_df
import gpxpy


def test_parse_gpx_returns_dataframe(sample_gpx_path: Path):
    df = parse_gpx(sample_gpx_path)
    assert len(df) == 5
    assert "latitude" in df.columns
    assert "longitude" in df.columns
    assert "elevation" in df.columns
    assert "time" in df.columns
    assert "speed" in df.columns
    assert "delta_m" in df.columns
    assert "delta_t" in df.columns


def test_parse_gpx_empty(empty_gpx_path: Path):
    df = parse_gpx(empty_gpx_path)
    assert len(df) == 0


def test_parse_gpx_speeds_positive(sample_gpx_path: Path):
    df = parse_gpx(sample_gpx_path)
    # All speeds should be non-negative
    assert (df["speed"] >= 0).all()
    # At least one point should have speed 0 (the initial point)
    assert (df["speed"] == 0.0).any()


def test_parse_gpx_distances(sample_gpx_path: Path):
    df = parse_gpx(sample_gpx_path)
    # Total distance should be positive
    total_dist = df["delta_m"].sum()
    assert total_dist > 0
    # Points are ~100m apart in London
    assert 100 < total_dist < 1000


def test_to_df_from_gpx_object(sample_gpx_path: Path):
    with open(sample_gpx_path) as f:
        gpx = gpxpy.parse(f)
    df = to_df(gpx)
    assert len(df) == 5


def test_df_to_linestring_wkt(sample_gpx_path: Path):
    df = parse_gpx(sample_gpx_path)
    wkt = df_to_linestring_wkt(df)
    assert wkt is not None
    assert wkt.startswith("LINESTRING(")
    assert "-0.1278 51.5074" in wkt


def test_df_to_linestring_wkt_too_few_points(sample_gpx_path: Path):
    df = parse_gpx(sample_gpx_path).head(1)
    wkt = df_to_linestring_wkt(df)
    assert wkt is None


def test_instantaneous_speed_preserves_columns(sample_gpx_path: Path):
    with open(sample_gpx_path) as f:
        gpx = gpxpy.parse(f)
    base_df = to_df(gpx)
    enhanced = instantaneous_speed(base_df)
    # Original columns should still be present
    for col in base_df.columns:
        assert col in enhanced.columns
