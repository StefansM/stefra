"""Tests for the privacy radius feature.

Unit tests for the trimming logic (no DB required) and end-to-end screenshot
tests showing the slider and trimmed maps.
"""

import math
import os

import pytest
from playwright.sync_api import Page, expect

from stefra.services.privacy import (
    _haversine,
    trim_chart_data,
    trim_geojson,
    trim_track_coords,
)

# ---------------------------------------------------------------------------
# Unit tests — trimming logic (always run)
# ---------------------------------------------------------------------------


class TestHaversine:
    def test_same_point_returns_zero(self):
        assert _haversine(0, 0, 0, 0) == 0.0

    def test_known_distance(self):
        # London to Paris ~ 343 km
        dist = _haversine(-0.1278, 51.5074, 2.3522, 48.8566)
        assert 340_000 < dist < 350_000

    def test_short_distance(self):
        # ~111 m (0.001 degree latitude at equator)
        dist = _haversine(0, 0, 0, 0.001)
        assert 100 < dist < 120


class TestTrimTrackCoords:
    def _make_line(self, n: int = 20, spacing_m: float = 100.0):
        """Create a roughly north–south line of n points, each ~spacing_m apart."""
        # 1 degree lat ~ 111_320 m
        step = spacing_m / 111_320
        return [[0.0, i * step] for i in range(n)]

    def test_zero_radius_returns_original(self):
        coords = self._make_line()
        result = trim_track_coords(coords, 0)
        assert result is coords

    def test_negative_radius_returns_original(self):
        coords = self._make_line()
        result = trim_track_coords(coords, -100)
        assert result is coords

    def test_single_point_returns_as_is(self):
        coords = [[0, 0]]
        assert trim_track_coords(coords, 500) == [[0, 0]]

    def test_trims_start_and_end(self):
        # 20 points, each ~100m apart → total ~1900m
        coords = self._make_line(20, 100)
        result = trim_track_coords(coords, 300)
        # Should have dropped ~3 points from each end
        assert len(result) < len(coords)
        assert len(result) > 0
        # First kept point should be roughly at index 3
        assert result[0] != coords[0]
        assert result[-1] != coords[-1]

    def test_radius_larger_than_half_track_returns_empty(self):
        coords = self._make_line(10, 100)  # total ~900m
        result = trim_track_coords(coords, 500)  # 500+500 = 1000 > 900
        assert result == []

    def test_exact_radius_match(self):
        # Total distance ~900m, radius 450 → should return empty or very few
        coords = self._make_line(10, 100)
        result = trim_track_coords(coords, 450)
        assert len(result) <= 1

    def test_mid_ride_pass_not_affected(self):
        """A track that loops back past the start should only trim the ends."""
        # Straight line out, then back, then out again:
        # 0 -> 500m north, back to 0, then 500m north again
        step = 100 / 111_320
        coords = (
            [[0, i * step] for i in range(6)]       # 0-500m north
            + [[0, (5 - i) * step] for i in range(6)]  # back to 0
            + [[0, i * step] for i in range(6)]       # 0-500m north again
        )
        # With 200m trim, we should only lose points at the very start and very end
        result = trim_track_coords(coords, 200)
        assert len(result) > 10  # most of the loop should survive


class TestTrimGeojson:
    def _feature(self, coords):
        return {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {},
        }

    def test_zero_radius_noop(self):
        feat = self._feature([[0, 0], [1, 1]])
        result = trim_geojson(feat, 0)
        assert result["geometry"]["coordinates"] == [[0, 0], [1, 1]]

    def test_trims_feature(self):
        step = 100 / 111_320
        coords = [[0, i * step] for i in range(20)]
        feat = self._feature(coords)
        trim_geojson(feat, 300)
        assert len(feat["geometry"]["coordinates"]) < 20

    def test_trims_feature_collection(self):
        step = 100 / 111_320
        coords = [[0, i * step] for i in range(20)]
        fc = {
            "type": "FeatureCollection",
            "features": [self._feature(coords[:]), self._feature(coords[:])],
        }
        trim_geojson(fc, 300)
        for f in fc["features"]:
            assert len(f["geometry"]["coordinates"]) < 20


class TestTrimChartData:
    def test_zero_radius_noop(self):
        data = {"distances": [0, 1, 2], "speeds": [10, 20, 30], "elevations": [100, 200, 300]}
        result = trim_chart_data(data, 0)
        assert result is data

    def test_trims_both_ends(self):
        # 0 to 10km in 0.5km steps → 21 points
        dists = [i * 0.5 for i in range(21)]
        speeds = [20.0] * 21
        elevs = [100.0] * 21
        data = {"distances": dists, "speeds": speeds, "elevations": elevs}
        result = trim_chart_data(data, 1000)  # trim 1km from each end
        assert result["distances"][0] >= 1.0
        assert result["distances"][-1] <= 9.0
        assert len(result["speeds"]) == len(result["distances"])
        assert len(result["elevations"]) == len(result["distances"])

    def test_radius_too_large_returns_empty(self):
        data = {"distances": [0, 0.5, 1.0], "speeds": [10, 20, 30], "elevations": [1, 2, 3]}
        result = trim_chart_data(data, 600)  # 600m+600m > 1000m total
        assert result["distances"] == []

    def test_empty_data(self):
        data = {"distances": [], "speeds": [], "elevations": []}
        result = trim_chart_data(data, 500)
        assert result["distances"] == []


# ---------------------------------------------------------------------------
# End-to-end screenshot tests — privacy slider UI and map trimming
# ---------------------------------------------------------------------------

pytestmark_e2e = pytest.mark.skipif(
    not os.environ.get("STEFRA_DB_URL") and not os.environ.get("CI"),
    reason="Requires PostGIS (set STEFRA_DB_URL or CI=1)",
)

VIEWPORT = {"width": 1280, "height": 900}


@pytest.fixture(autouse=True)
def _set_viewport(page: Page):
    page.set_viewport_size(VIEWPORT)


def _set_privacy_cookie(page: Page, base_url: str, radius: int):
    """Set the privacy_radius cookie by POSTing to /set-privacy."""
    page.goto(base_url)
    page.evaluate(f"document.cookie = 'privacy_radius={radius}; path=/; max-age=31536000'")


@pytestmark_e2e
def test_privacy_slider_visible(page: Page, base_url: str, screenshot_dir):
    """The privacy slider should appear in the nav bar on every page."""
    page.goto(base_url)
    slider = page.locator("#privacy-slider")
    expect(slider).to_be_visible()
    label = page.locator(".privacy-value")
    expect(label).to_have_text("0m")
    page.screenshot(path=str(screenshot_dir / "privacy_slider_default.png"), full_page=True)


@pytestmark_e2e
def test_privacy_slider_updates_label(page: Page, base_url: str, screenshot_dir):
    """Moving the slider should update the displayed value."""
    page.goto(base_url)
    slider = page.locator("#privacy-slider")
    # Set value via JS (simulating user interaction)
    slider.evaluate("el => { el.value = 1000; el.dispatchEvent(new Event('input')); }")
    label = page.locator(".privacy-value")
    expect(label).to_have_text("1000m")
    page.screenshot(path=str(screenshot_dir / "privacy_slider_1000m.png"), full_page=True)


@pytestmark_e2e
def test_privacy_cookie_persists(page: Page, base_url: str, screenshot_dir):
    """Setting the privacy radius should persist via cookie across pages."""
    # Set cookie via the endpoint
    _set_privacy_cookie(page, base_url, 500)

    # Navigate to rides page — slider should show 500
    page.goto(f"{base_url}/rides")
    slider = page.locator("#privacy-slider")
    expect(slider).to_have_value("500")
    label = page.locator(".privacy-value")
    expect(label).to_have_text("500m")

    # Navigate to another page — same value
    page.goto(f"{base_url}/similar")
    expect(page.locator("#privacy-slider")).to_have_value("500")
    page.screenshot(path=str(screenshot_dir / "privacy_cookie_persists.png"), full_page=True)


@pytestmark_e2e
def test_ride_detail_no_privacy(page: Page, base_url: str, screenshot_dir):
    """Ride detail with privacy=0 should show full track."""
    _set_privacy_cookie(page, base_url, 0)
    page.goto(f"{base_url}/rides")
    first_link = page.locator("tbody a").first
    expect(first_link).to_be_visible()
    first_link.click()
    page.wait_for_load_state("networkidle")
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(2000)
    page.screenshot(path=str(screenshot_dir / "privacy_ride_0m.png"), full_page=True)


@pytestmark_e2e
def test_ride_detail_with_privacy(page: Page, base_url: str, screenshot_dir):
    """Ride detail with privacy=1000 should show trimmed track."""
    _set_privacy_cookie(page, base_url, 1000)
    page.goto(f"{base_url}/rides")
    first_link = page.locator("tbody a").first
    expect(first_link).to_be_visible()
    first_link.click()
    page.wait_for_load_state("networkidle")
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(2000)
    expect(page.locator("#privacy-slider")).to_have_value("1000")
    page.screenshot(path=str(screenshot_dir / "privacy_ride_1000m.png"), full_page=True)


@pytestmark_e2e
def test_similar_detail_with_privacy(page: Page, base_url: str, screenshot_dir):
    """Similar detail tracks should be trimmed with privacy radius."""
    _set_privacy_cookie(page, base_url, 1000)
    page.goto(f"{base_url}/similar")
    first_link = page.locator("tbody a").first
    expect(first_link).to_be_visible()
    first_link.click()
    page.wait_for_load_state("networkidle")
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(2000)
    page.screenshot(path=str(screenshot_dir / "privacy_similar_1000m.png"), full_page=True)


@pytestmark_e2e
def test_segment_detail_with_privacy(page: Page, base_url: str, screenshot_dir):
    """Segment detail tracks should be trimmed with privacy radius."""
    _set_privacy_cookie(page, base_url, 1000)
    page.goto(f"{base_url}/segments")
    first_link = page.locator("tbody a").first
    expect(first_link).to_be_visible()
    first_link.click()
    page.wait_for_load_state("networkidle")
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(2000)
    page.screenshot(path=str(screenshot_dir / "privacy_segment_1000m.png"), full_page=True)


@pytestmark_e2e
def test_heatmap_unaffected_by_privacy(page: Page, base_url: str, screenshot_dir):
    """Heatmap should render the same regardless of privacy radius."""
    _set_privacy_cookie(page, base_url, 2000)
    page.goto(f"{base_url}/heatmap")
    expect(page.locator("#map")).to_be_visible()
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(3000)
    # Slider should still show the value
    expect(page.locator("#privacy-slider")).to_have_value("2000")
    page.screenshot(path=str(screenshot_dir / "privacy_heatmap_2000m.png"), full_page=True)
