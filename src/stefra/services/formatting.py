"""Shared formatting utilities for distance, speed, duration, and elevation."""

import datetime as dt


def fmt_distance(meters: float | None) -> str:
    if meters is None:
        return "-"
    return f"{meters / 1000:.1f} km"


def fmt_speed(mps: float | None) -> str:
    if mps is None:
        return "-"
    return f"{mps * 3.6:.1f} km/h"


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    td = dt.timedelta(seconds=int(seconds))
    hours, remainder = divmod(int(td.total_seconds()), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m {secs}s"


def fmt_elevation(meters: float | None) -> str:
    if meters is None:
        return "-"
    return f"{meters:.0f} m"
