"""End-to-end screenshot tests for the web UI.

Each test navigates to a page, asserts key content is present, and saves a
full-page screenshot to tests/screenshots/.

Requires:
- PostGIS running with imported data
- pytest-playwright installed with Chromium
"""

import os
import re

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.skipif(
    not os.environ.get("STEFRA_DB_URL") and not os.environ.get("CI"),
    reason="Requires PostGIS (set STEFRA_DB_URL or CI=1)",
)

# Viewport for consistent screenshots
VIEWPORT = {"width": 1280, "height": 900}


@pytest.fixture(autouse=True)
def _set_viewport(page: Page):
    page.set_viewport_size(VIEWPORT)


# ---------------------------------------------------------------------------
# Home page
# ---------------------------------------------------------------------------

def test_index(page: Page, base_url: str, screenshot_dir):
    page.goto(base_url)
    expect(page.locator("h1")).to_contain_text("Stefra")
    expect(page.locator(".nav-links a")).to_have_count(7)
    expect(page.locator(".hero-links a")).to_have_count(3)
    page.screenshot(path=str(screenshot_dir / "index.png"), full_page=True)


# ---------------------------------------------------------------------------
# Rides
# ---------------------------------------------------------------------------

def test_rides_list(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/rides")
    expect(page.locator("h1")).to_contain_text("Rides")
    rows = page.locator("tbody tr")
    expect(rows.first).to_be_visible()
    assert rows.count() > 0, "Ride list should have rows"
    page.screenshot(path=str(screenshot_dir / "rides_list.png"), full_page=True)


def test_ride_detail(page: Page, base_url: str, screenshot_dir):
    # Navigate to list, get the first ride link
    page.goto(f"{base_url}/rides")
    first_link = page.locator("tbody a").first
    expect(first_link).to_be_visible()
    first_link.click()

    # Should be on a detail page
    page.wait_for_url(re.compile(r"/rides/\d+"))
    expect(page.locator("h1")).to_be_visible()
    expect(page.locator(".stat-value").first).to_be_visible()

    # Wait for map tiles and charts to render
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass  # Map may not have tiles if no track
    page.wait_for_timeout(2000)

    page.screenshot(path=str(screenshot_dir / "ride_detail.png"), full_page=True)


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

def test_year_summary(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/summary/year/2024")
    expect(page.locator("h1")).to_contain_text("2024 Summary")
    expect(page.locator(".stat-value").first).to_be_visible()
    # Monthly breakdown table
    rows = page.locator("tbody tr")
    assert rows.count() > 0, "Should have monthly data rows"
    # Wait for chart
    page.wait_for_timeout(1500)
    page.screenshot(path=str(screenshot_dir / "year_summary.png"), full_page=True)


def test_month_summary(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/summary/month/2024/6")
    expect(page.locator("h1")).to_be_visible()
    expect(page.locator(".stat-value").first).to_be_visible()
    page.screenshot(path=str(screenshot_dir / "month_summary.png"), full_page=True)


# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------

def test_calendar(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/calendar/2024")
    expect(page.locator("h1")).to_contain_text("Calendar")
    expect(page.locator(".calendar-grid")).to_be_visible()
    # Should have some green days (rides)
    green_days = page.locator(".day-1, .day-2")
    assert green_days.count() > 0, "Calendar should show some ride days"
    page.screenshot(path=str(screenshot_dir / "calendar.png"), full_page=True)


# ---------------------------------------------------------------------------
# Heatmap
# ---------------------------------------------------------------------------

def test_heatmap(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/heatmap")
    expect(page.locator("#map")).to_be_visible()
    # Wait for Leaflet tiles + heatmap layer
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(3000)
    page.screenshot(path=str(screenshot_dir / "heatmap.png"), full_page=True)


# ---------------------------------------------------------------------------
# Similar rides
# ---------------------------------------------------------------------------

def test_similar_list(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/similar")
    expect(page.locator("h1")).to_contain_text("Similar")
    rows = page.locator("tbody tr")
    expect(rows.first).to_be_visible()
    assert rows.count() > 0, "Should have ride groups"
    page.screenshot(path=str(screenshot_dir / "similar_list.png"), full_page=True)


def test_similar_detail(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/similar")
    first_link = page.locator("tbody a").first
    expect(first_link).to_be_visible()
    first_link.click()

    page.wait_for_url(re.compile(r"/similar/\d+"))
    expect(page.locator("h1")).to_be_visible()
    # Members table
    rows = page.locator("tbody tr")
    assert rows.count() > 0, "Should have group members"
    # Wait for map + chart
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(2000)
    page.screenshot(path=str(screenshot_dir / "similar_detail.png"), full_page=True)


# ---------------------------------------------------------------------------
# Segments
# ---------------------------------------------------------------------------

def test_segments_list(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/segments")
    expect(page.locator("h1")).to_contain_text("Segments")
    rows = page.locator("tbody tr")
    expect(rows.first).to_be_visible()
    assert rows.count() > 0, "Should have segments"
    page.screenshot(path=str(screenshot_dir / "segments_list.png"), full_page=True)


def test_segment_detail(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/segments")
    first_link = page.locator("tbody a").first
    expect(first_link).to_be_visible()
    first_link.click()

    page.wait_for_url(re.compile(r"/segments/\d+"))
    expect(page.locator("h1")).to_be_visible()
    expect(page.locator("#map")).to_be_visible()
    # Wait for map tiles
    try:
        page.wait_for_selector(".leaflet-tile-loaded", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(2000)
    page.screenshot(path=str(screenshot_dir / "segment_detail.png"), full_page=True)


# ---------------------------------------------------------------------------
# Correlations
# ---------------------------------------------------------------------------

def test_correlations_empty(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/correlations")
    expect(page.locator("h1")).to_contain_text("Correlations")
    expect(page.locator("select#x")).to_be_visible()
    expect(page.locator("select#y")).to_be_visible()
    page.screenshot(path=str(screenshot_dir / "correlations_empty.png"), full_page=True)


def test_correlations_scatter(page: Page, base_url: str, screenshot_dir):
    page.goto(f"{base_url}/correlations?x=gradient&y=avg_speed")
    expect(page.locator("h1")).to_contain_text("Correlations")
    # Stats card should be visible
    expect(page.locator(".stat-value").first).to_be_visible()
    # Chart should render
    expect(page.locator("#scatterChart")).to_be_visible()
    page.wait_for_timeout(2000)
    page.screenshot(path=str(screenshot_dir / "correlations_scatter.png"), full_page=True)
