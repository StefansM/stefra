"""DEM elevation lookup using srtm.py."""

import logging

import srtm
import srtm.data

logger = logging.getLogger(__name__)

_elevation_data: srtm.data.GeoElevationData | None = None


def _get_data() -> srtm.data.GeoElevationData:
    global _elevation_data
    if _elevation_data is None:
        _elevation_data = srtm.get_data()
    return _elevation_data


def get_elevation(lat: float, lon: float) -> float | None:
    """Look up DEM elevation for a single point."""
    try:
        data = _get_data()
        ele = data.get_elevation(lat, lon)
        if ele is not None:
            return float(ele)
    except Exception:
        logger.debug("Failed to get DEM elevation for (%.6f, %.6f)", lat, lon)
    return None


def batch_elevations(
    points: list[tuple[float, float]],
) -> list[float | None]:
    """Look up DEM elevations for a batch of (lat, lon) points."""
    data = _get_data()
    results = []
    for lat, lon in points:
        try:
            ele = data.get_elevation(lat, lon)
            results.append(float(ele) if ele is not None else None)
        except Exception:
            results.append(None)
    return results
