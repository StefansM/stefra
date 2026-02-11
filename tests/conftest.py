"""Shared test fixtures."""

import datetime as dt
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).parent / "data"
SCREENSHOT_DIR = Path(__file__).parent / "screenshots"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def web_server():
    """Start uvicorn on a free port, yield the base URL, then shut down."""
    port = _find_free_port()
    env = os.environ.copy()
    # Use default DB URL unless overridden
    env.setdefault("STEFRA_DB_URL", "postgresql://stefra:stefra@localhost:5432/stefra")

    proc = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn",
            "stefra.web.app:create_app",
            "--factory",
            "--host", "127.0.0.1",
            "--port", str(port),
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    base_url = f"http://127.0.0.1:{port}"

    # Wait for server to be ready
    for _ in range(30):
        try:
            urllib.request.urlopen(base_url, timeout=1)
            break
        except Exception:
            time.sleep(0.5)
    else:
        proc.kill()
        stdout, stderr = proc.communicate()
        raise RuntimeError(
            f"Web server failed to start on port {port}.\n"
            f"stdout: {stdout.decode()}\nstderr: {stderr.decode()}"
        )

    yield base_url

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture(scope="session")
def screenshot_dir() -> Path:
    SCREENSHOT_DIR.mkdir(exist_ok=True)
    return SCREENSHOT_DIR


@pytest.fixture(scope="session")
def base_url(web_server: str) -> str:
    """Override pytest-playwright's base_url to point at our test server."""
    return web_server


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
