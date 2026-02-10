"""Tests for elevation module."""

import pytest

from stefra.elevation import batch_elevations, get_elevation


@pytest.mark.skipif(True, reason="Requires SRTM data download")
def test_get_elevation_london():
    """Test DEM elevation lookup for a known London point."""
    ele = get_elevation(51.5074, -0.1278)
    # London is relatively flat, elevation should be roughly 0-30m
    assert ele is not None
    assert 0 < ele < 100


@pytest.mark.skipif(True, reason="Requires SRTM data download")
def test_batch_elevations():
    points = [(51.5074, -0.1278), (51.5080, -0.1270)]
    results = batch_elevations(points)
    assert len(results) == 2
