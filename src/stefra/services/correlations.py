"""Correlations service: scatter data, Pearson r, series options."""

import math

import psycopg

from stefra import db

# 10-colour palette for ride datasets
PALETTE = [
    "#fc4c02",  # Strava orange
    "#3b82f6",  # blue
    "#22c55e",  # green
    "#f59e0b",  # amber
    "#8b5cf6",  # violet
    "#ef4444",  # red
    "#06b6d4",  # cyan
    "#ec4899",  # pink
    "#14b8a6",  # teal
    "#f97316",  # orange
]


def get_series_options(conn: psycopg.Connection) -> list[dict]:
    """Return all available series from the catalog."""
    return db.list_series(conn)


def _pearson_r(xs: list[float], ys: list[float]) -> float | None:
    """Compute Pearson correlation coefficient."""
    n = len(xs)
    if n < 2:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return None
    return num / (den_x * den_y)


def get_scatter_data(
    conn: psycopg.Connection,
    x_series: str,
    y_series: str,
    *,
    after: str | None = None,
    before: str | None = None,
    name: str | None = None,
    bike: str | None = None,
    ride: int | None = None,
) -> dict:
    """Build scatter chart data grouped by ride, with stats."""
    # Get series metadata
    all_series = {s["name"]: s for s in db.list_series(conn)}
    x_info = all_series.get(x_series, {"label": x_series, "unit": ""})
    y_info = all_series.get(y_series, {"label": y_series, "unit": ""})

    rows = db.get_correlation_data(
        conn, x_series, y_series,
        after=after, before=before, name=name, bike=bike, ride=ride,
    )

    # Group by ride
    rides: dict[int, dict] = {}
    all_x: list[float] = []
    all_y: list[float] = []

    for row in rows:
        aid = row["activity_id"]
        if aid not in rides:
            rides[aid] = {
                "name": row["activity_name"],
                "points": [],
            }
        rides[aid]["points"].append({"x": row["x"], "y": row["y"]})
        all_x.append(row["x"])
        all_y.append(row["y"])

    # Build Chart.js datasets
    datasets = []
    ride_ids = list(rides.keys())
    for i, aid in enumerate(ride_ids):
        ride_data = rides[aid]
        colour = PALETTE[i % len(PALETTE)]
        datasets.append({
            "label": ride_data["name"],
            "data": ride_data["points"],
            "backgroundColor": colour,
            "borderColor": colour,
            "pointRadius": 2.5,
            "pointHoverRadius": 5,
        })

    r = _pearson_r(all_x, all_y)
    if r is not None and math.isnan(r):
        r = None

    return {
        "chart_data": {
            "datasets": datasets,
        },
        "x_series": x_info,
        "y_series": y_info,
        "stats": {
            "n": len(all_x),
            "ride_count": len(rides),
            "r": round(r, 3) if r is not None else None,
        },
    }
