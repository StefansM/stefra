"""Privacy trimming: remove start/end portions of tracks by travel distance."""

import math


def _haversine(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Return distance in meters between two (lon, lat) points."""
    R = 6_371_000  # Earth radius in meters
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def trim_track_coords(
    coords: list[list[float]], radius_m: float
) -> list[list[float]]:
    """Trim coordinates within radius_m of travel distance from start and end.

    Only removes points from the beginning/end of the track based on
    cumulative travel distance — mid-ride passes through start/end areas
    are not affected.
    """
    if radius_m <= 0 or len(coords) < 2:
        return coords

    # Find first index to keep (walking forward)
    start_idx = 0
    cum_dist = 0.0
    for i in range(1, len(coords)):
        cum_dist += _haversine(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1])
        if cum_dist >= radius_m:
            start_idx = i
            break
    else:
        # Entire track is shorter than radius_m from start
        start_idx = len(coords)

    # Find last index to keep (walking backward)
    end_idx = len(coords) - 1
    cum_dist = 0.0
    for i in range(len(coords) - 1, 0, -1):
        cum_dist += _haversine(coords[i][0], coords[i][1], coords[i - 1][0], coords[i - 1][1])
        if cum_dist >= radius_m:
            end_idx = i
            break
    else:
        end_idx = -1

    if start_idx > end_idx:
        return []

    return coords[start_idx : end_idx + 1]


def trim_geojson(geojson_dict: dict, radius_m: float) -> dict:
    """Trim a GeoJSON Feature or FeatureCollection in-place and return it.

    For Features with LineString geometry, trims coordinates.
    For FeatureCollections, trims each Feature's coordinates.
    """
    if radius_m <= 0:
        return geojson_dict

    if geojson_dict.get("type") == "FeatureCollection":
        for feature in geojson_dict.get("features", []):
            _trim_feature(feature, radius_m)
    elif geojson_dict.get("type") == "Feature":
        _trim_feature(geojson_dict, radius_m)

    return geojson_dict


def _trim_feature(feature: dict, radius_m: float) -> None:
    """Trim a single GeoJSON Feature's LineString coordinates."""
    geom = feature.get("geometry")
    if geom and geom.get("type") == "LineString":
        coords = geom.get("coordinates", [])
        geom["coordinates"] = trim_track_coords(coords, radius_m)


def trim_chart_data(chart_data: dict, radius_m: float) -> dict:
    """Trim chart data arrays from both ends by cumulative distance.

    The chart_data dict has parallel arrays: distances (km), speeds, elevations.
    We remove entries whose original cumulative distance (in meters) falls
    within radius_m of the start or end.
    """
    if radius_m <= 0:
        return chart_data

    distances_km = chart_data["distances"]
    if not distances_km:
        return chart_data

    total_m = distances_km[-1] * 1000
    start_km = radius_m / 1000
    end_km = (total_m - radius_m) / 1000

    if start_km >= end_km:
        return {"distances": [], "speeds": [], "elevations": []}

    # Find slice boundaries
    start_idx = 0
    for i, d in enumerate(distances_km):
        if d >= start_km:
            start_idx = i
            break
    else:
        return {"distances": [], "speeds": [], "elevations": []}

    end_idx = len(distances_km) - 1
    for i in range(len(distances_km) - 1, -1, -1):
        if distances_km[i] <= end_km:
            end_idx = i
            break

    if start_idx > end_idx:
        return {"distances": [], "speeds": [], "elevations": []}

    return {
        "distances": chart_data["distances"][start_idx : end_idx + 1],
        "speeds": chart_data["speeds"][start_idx : end_idx + 1],
        "elevations": chart_data["elevations"][start_idx : end_idx + 1],
    }
