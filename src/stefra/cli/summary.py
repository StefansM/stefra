"""Summary commands: year, month, calendar, heatmap."""

import calendar
import datetime as dt

import click
from rich.console import Console
from rich.table import Table

from stefra import db
from stefra.cli.rides import _fmt_distance, _fmt_duration, _fmt_speed
from stefra.plots import plot_bar, plot_heatmap

console = Console()

MONTH_NAMES = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


@click.group()
def summary() -> None:
    """View ride summaries and statistics."""
    pass


@summary.command("year")
@click.argument("year", type=int, default=None, required=False)
def year_summary_cmd(year: int | None) -> None:
    """Show yearly ride summary with monthly breakdown."""
    if year is None:
        year = dt.date.today().year

    conn = db.get_connection()
    try:
        stats = db.year_summary(conn, year)
        months = db.monthly_breakdown(conn, year)

        console.print(f"\n[bold]{year} Summary[/bold]\n")

        # Overall stats
        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("Label", style="bold")
        table.add_column("Value")

        table.add_row("Total Rides", str(stats["rides"]))
        table.add_row("Total Distance", _fmt_distance(stats["total_distance"]))
        table.add_row("Total Elevation", f"{stats['total_elevation']:.0f} m")
        table.add_row("Total Moving Time", _fmt_duration(stats["total_moving_time"]))
        table.add_row("Avg Speed", _fmt_speed(stats["avg_speed"]))
        table.add_row("Longest Ride", _fmt_distance(stats["longest_ride"]))
        table.add_row("Fastest Avg", _fmt_speed(stats["fastest_avg"]))

        console.print(table)

        # Monthly breakdown
        if months:
            console.print("\n[bold]Monthly Breakdown[/bold]\n")
            mtable = Table()
            mtable.add_column("Month")
            mtable.add_column("Rides", justify="right")
            mtable.add_column("Distance", justify="right")
            mtable.add_column("Elevation", justify="right")
            mtable.add_column("Time", justify="right")

            for m in months:
                mtable.add_row(
                    MONTH_NAMES[m["month"]],
                    str(m["rides"]),
                    _fmt_distance(m["total_distance"]),
                    f"{m['total_elevation']:.0f} m",
                    _fmt_duration(m["total_moving_time"]),
                )

            console.print(mtable)

            # Bar chart of rides per month
            labels = [MONTH_NAMES[m["month"]] for m in months]
            values = [m["rides"] for m in months]
            plot_bar(labels, values, title=f"{year} - Rides per Month", ylabel="Rides")

        console.print()
    finally:
        conn.close()


@summary.command("month")
@click.argument("year_month", type=str, default=None, required=False)
def month_summary_cmd(year_month: str | None) -> None:
    """Show monthly ride summary with weekly breakdown."""
    if year_month is None:
        now = dt.date.today()
        year, month = now.year, now.month
    else:
        parts = year_month.split("-")
        year = int(parts[0])
        month = int(parts[1])

    conn = db.get_connection()
    try:
        stats = db.month_summary(conn, year, month)
        weeks = db.weekly_breakdown(conn, year, month)

        month_name = calendar.month_name[month]
        console.print(f"\n[bold]{month_name} {year}[/bold]\n")

        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("Label", style="bold")
        table.add_column("Value")

        table.add_row("Rides", str(stats["rides"]))
        table.add_row("Distance", _fmt_distance(stats["total_distance"]))
        table.add_row("Elevation", f"{stats['total_elevation']:.0f} m")
        table.add_row("Moving Time", _fmt_duration(stats["total_moving_time"]))
        table.add_row("Avg Speed", _fmt_speed(stats["avg_speed"]))

        console.print(table)

        if weeks:
            console.print("\n[bold]Weekly Breakdown[/bold]\n")
            wtable = Table()
            wtable.add_column("Week")
            wtable.add_column("Rides", justify="right")
            wtable.add_column("Distance", justify="right")
            wtable.add_column("Time", justify="right")

            for w in weeks:
                wtable.add_row(
                    f"W{w['week']}",
                    str(w["rides"]),
                    _fmt_distance(w["total_distance"]),
                    _fmt_duration(w["total_moving_time"]),
                )

            console.print(wtable)

        console.print()
    finally:
        conn.close()


@click.command("calendar")
@click.argument("year", type=int, default=None, required=False)
def calendar_cmd(year: int | None) -> None:
    """Show an ASCII calendar with ride counts per day."""
    if year is None:
        year = dt.date.today().year

    conn = db.get_connection()
    try:
        days = db.daily_counts(conn, year)
        day_map = {d["day"]: d for d in days}

        console.print(f"\n[bold]{year} Ride Calendar[/bold]\n")

        for month in range(1, 13):
            cal = calendar.monthcalendar(year, month)
            month_name = calendar.month_abbr[month]

            table = Table(title=month_name, box=None, padding=(0, 1), show_edge=False)
            for day_name in ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]:
                table.add_column(day_name, justify="center", width=4)

            for week in cal:
                row = []
                for day in week:
                    if day == 0:
                        row.append("")
                    else:
                        d = dt.date(year, month, day)
                        info = day_map.get(d)
                        if info:
                            rides = info["rides"]
                            if rides >= 2:
                                row.append(f"[bold green]{day}[/bold green]")
                            else:
                                row.append(f"[green]{day}[/green]")
                        else:
                            row.append(f"[dim]{day}[/dim]")
                table.add_row(*row)

            console.print(table)
            console.print()

        # Summary
        total_days = len(days)
        total_rides = sum(d["rides"] for d in days)
        console.print(f"[bold]{total_rides}[/bold] rides on [bold]{total_days}[/bold] days")
        console.print()
    finally:
        conn.close()


@click.command("heatmap")
def heatmap_cmd() -> None:
    """Show an ASCII heatmap of ride frequency by grid cell."""
    conn = db.get_connection()
    try:
        data = db.heatmap_data(conn)
        if not data:
            click.echo("No ride data available for heatmap", err=True)
            return

        lons = [d["grid_lon"] for d in data]
        lats = [d["grid_lat"] for d in data]
        counts = [d["count"] for d in data]

        plot_heatmap(lons, lats, counts, title="Ride Frequency Heatmap")
    finally:
        conn.close()
