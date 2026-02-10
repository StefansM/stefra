"""Shared test fixtures."""

import datetime as dt
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).parent / "data"


@pytest.fixture
def sample_gpx_path(tmp_path: Path) -> Path:
    """Create a minimal GPX file for testing."""
    gpx_content = """\
<?xml version="1.0" encoding="UTF-8"?>
<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" creator="test">
 <metadata><time>2024-01-01T10:00:00Z</time></metadata>
 <trk>
  <name>Test Ride</name>
  <type>cycling</type>
  <trkseg>
   <trkpt lat="51.5074" lon="-0.1278">
    <ele>10.0</ele>
    <time>2024-01-01T10:00:00Z</time>
   </trkpt>
   <trkpt lat="51.5080" lon="-0.1270">
    <ele>12.0</ele>
    <time>2024-01-01T10:00:10Z</time>
   </trkpt>
   <trkpt lat="51.5090" lon="-0.1260">
    <ele>15.0</ele>
    <time>2024-01-01T10:00:20Z</time>
   </trkpt>
   <trkpt lat="51.5100" lon="-0.1250">
    <ele>13.0</ele>
    <time>2024-01-01T10:00:30Z</time>
   </trkpt>
   <trkpt lat="51.5110" lon="-0.1240">
    <ele>11.0</ele>
    <time>2024-01-01T10:00:40Z</time>
   </trkpt>
  </trkseg>
 </trk>
</gpx>"""
    gpx_file = tmp_path / "test.gpx"
    gpx_file.write_text(gpx_content)
    return gpx_file


@pytest.fixture
def empty_gpx_path(tmp_path: Path) -> Path:
    """Create an empty GPX file (no track points)."""
    gpx_content = """\
<?xml version="1.0" encoding="UTF-8"?>
<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" creator="test">
 <metadata><time>2024-01-01T10:00:00Z</time></metadata>
</gpx>"""
    gpx_file = tmp_path / "empty.gpx"
    gpx_file.write_text(gpx_content)
    return gpx_file
