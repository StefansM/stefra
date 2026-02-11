"""Summary service: year/month stats, calendar, and heatmap data."""

import calendar
import datetime as dt

import psycopg

from stefra import db


def get_year_summary(conn: psycopg.Connection, year: int) -> dict:
    stats = db.year_summary(conn, year)
    months = db.monthly_breakdown(conn, year)
    return {"year": year, "stats": stats, "months": months}


def get_month_summary(conn: psycopg.Connection, year: int, month: int) -> dict:
    stats = db.month_summary(conn, year, month)
    weeks = db.weekly_breakdown(conn, year, month)
    month_name = calendar.month_name[month]
    return {"year": year, "month": month, "month_name": month_name, "stats": stats, "weeks": weeks}


def get_calendar_data(conn: psycopg.Connection, year: int) -> dict:
    days = db.daily_counts(conn, year)
    day_map = {d["day"]: d for d in days}

    months = []
    for month in range(1, 13):
        cal = calendar.monthcalendar(year, month)
        month_name = calendar.month_abbr[month]
        weeks = []
        for week in cal:
            week_days = []
            for day in week:
                if day == 0:
                    week_days.append({"day": 0, "rides": 0})
                else:
                    d = dt.date(year, month, day)
                    info = day_map.get(d)
                    rides = info["rides"] if info else 0
                    week_days.append({"day": day, "rides": rides})
            weeks.append(week_days)
        months.append({"name": month_name, "month": month, "weeks": weeks})

    total_days = len(days)
    total_rides = sum(d["rides"] for d in days)
    return {
        "year": year,
        "months": months,
        "total_days": total_days,
        "total_rides": total_rides,
    }


def get_range_summary(
    conn: psycopg.Connection,
    after: str | None = None,
    before: str | None = None,
) -> dict:
    stats = db.date_range_summary(conn, after=after, before=before)
    breakdown = db.period_breakdown(conn, after=after, before=before)
    # Determine if breakdown is by year or month
    by_year = breakdown and breakdown[0].get("month") is None
    return {
        "stats": stats,
        "breakdown": breakdown,
        "by_year": by_year,
        "after": after,
        "before": before,
    }


def get_heatmap_data(conn: psycopg.Connection) -> list[dict]:
    data = db.heatmap_data(conn)
    return [
        {"lat": d["grid_lat"], "lon": d["grid_lon"], "count": d["count"]}
        for d in data
    ]
