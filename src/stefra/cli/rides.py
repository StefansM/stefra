"""Ride viewing commands: list, show, plot."""

import datetime as dt

import click
from rich.console import Console
from rich.table import Table

from stefra import db
from stefra.plots import plot_metric

console = Console()


def _fmt_distance(meters: float | None) -> str:
    if meters is None:
        return "-"
    return f"{meters / 1000:.1f} km"


def _fmt_speed(mps: float | None) -> str:
    if mps is None:
        return "-"
    return f"{mps * 3.6:.1f} km/h"


def _fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    td = dt.timedelta(seconds=int(seconds))
    hours, remainder = divmod(int(td.total_seconds()), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m {secs}s"


def _fmt_elevation(meters: float | None) -> str:
    if meters is None:
        return "-"
    return f"{meters:.0f} m"


@click.group()
def rides() -> None:
    """View and list rides."""
    pass


@rides.command("list")
@click.option("--after", type=str, help="Show rides after this date (YYYY-MM-DD)")
@click.option("--before", type=str, help="Show rides before this date (YYYY-MM-DD)")
@click.option("--name", type=str, help="Filter by name (substring match)")
@click.option(
    "--sort",
    type=click.Choice(["date", "distance", "duration", "speed", "elevation", "name"]),
    default="date",
    help="Sort column",
)
@click.option("--bike", type=str, help="Filter by bike name")
@click.option("--limit", type=int, default=50, help="Number of results")
@click.option("--offset", type=int, default=0, help="Offset for pagination")
@click.option("--all", "show_all", is_flag=True, help="Show all rides (no limit)")
def list_rides(
    after: str | None,
    before: str | None,
    name: str | None,
    sort: str,
    bike: str | None,
    limit: int,
    offset: int,
    show_all: bool,
) -> None:
    """List rides with optional filtering and sorting."""
    conn = db.get_connection()
    try:
        if show_all:
            limit = 100000

        activities = db.list_activities(
            conn, after=after, before=before, name=name,
            bike=bike, sort=sort, limit=limit, offset=offset,
        )
        total = db.count_activities(conn, after=after, before=before, name=name, bike=bike)

        table = Table(title=f"Rides ({len(activities)} of {total})")
        table.add_column("ID", style="dim", justify="right")
        table.add_column("Date", style="cyan")
        table.add_column("Name")
        table.add_column("Distance", justify="right")
        table.add_column("Duration", justify="right")
        table.add_column("Avg Speed", justify="right")
        table.add_column("Elevation", justify="right")
        table.add_column("HR", justify="right")
        table.add_column("Bike", style="dim")

        for a in activities:
            started = a["started_at"]
            date_str = started.strftime("%Y-%m-%d %H:%M") if started else "-"

            table.add_row(
                str(a["id"]),
                date_str,
                a["name"] or "",
                _fmt_distance(a["distance"]),
                _fmt_duration(a["moving_time"]),
                _fmt_speed(a["avg_speed"]),
                _fmt_elevation(a["elevation_gain"]),
                str(a["avg_heart_rate"] or "-"),
                a["bike_name"] or "-",
            )

        console.print(table)
    finally:
        conn.close()


@rides.command("show")
@click.argument("activity_id", type=int)
def show_ride(activity_id: int) -> None:
    """Show detailed information about a ride."""
    conn = db.get_connection()
    try:
        activity = db.get_activity(conn, activity_id)
        if activity is None:
            click.echo(f"Activity {activity_id} not found", err=True)
            return

        started = activity["started_at"]
        date_str = started.strftime("%A, %B %d, %Y at %I:%M %p") if started else "Unknown"

        console.print(f"\n[bold]{activity['name']}[/bold]")
        console.print(f"[dim]{date_str}[/dim]\n")

        # Main stats table
        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("Label", style="bold")
        table.add_column("Value")

        table.add_row("Type", activity["activity_type"])
        table.add_row("Distance", _fmt_distance(activity["distance"]))
        table.add_row("Elapsed Time", _fmt_duration(activity["elapsed_time"]))
        table.add_row("Moving Time", _fmt_duration(activity["moving_time"]))
        table.add_row("Avg Speed", _fmt_speed(activity["avg_speed"]))
        table.add_row("Max Speed", _fmt_speed(activity["max_speed"]))
        table.add_row("Elevation Gain", _fmt_elevation(activity["elevation_gain"]))
        table.add_row("Elevation Loss", _fmt_elevation(activity["elevation_loss"]))

        if activity["avg_heart_rate"]:
            table.add_row("Avg HR", f"{activity['avg_heart_rate']} bpm")
        if activity["max_heart_rate"]:
            table.add_row("Max HR", f"{activity['max_heart_rate']} bpm")
        if activity["avg_watts"]:
            table.add_row("Avg Power", f"{activity['avg_watts']} W")
        if activity["max_watts"]:
            table.add_row("Max Power", f"{activity['max_watts']} W")
        if activity["calories"]:
            table.add_row("Calories", f"{activity['calories']:.0f}")

        table.add_row("Commute", "Yes" if activity["commute"] else "No")
        if activity["bike_name"]:
            table.add_row("Bike", activity["bike_name"])

        console.print(table)

        # Weather
        if activity["weather_condition"]:
            console.print("\n[bold]Weather[/bold]")
            wtable = Table(show_header=False, box=None, padding=(0, 2))
            wtable.add_column("Label", style="bold")
            wtable.add_column("Value")
            wtable.add_row("Condition", activity["weather_condition"])
            if activity["temperature"] is not None:
                wtable.add_row("Temperature", f"{activity['temperature']:.1f}°C")
            if activity["apparent_temperature"] is not None:
                wtable.add_row("Feels Like", f"{activity['apparent_temperature']:.1f}°C")
            if activity["humidity"] is not None:
                wtable.add_row("Humidity", f"{activity['humidity']:.0f}%")
            if activity["wind_speed"] is not None:
                wtable.add_row("Wind", f"{activity['wind_speed']:.1f} m/s")
            console.print(wtable)

        # Description
        if activity["description"]:
            console.print(f"\n[bold]Description[/bold]\n{activity['description']}")
        if activity["private_note"]:
            console.print(f"\n[bold]Private Note[/bold]\n{activity['private_note']}")

        console.print()
    finally:
        conn.close()


@rides.command("plot")
@click.argument("activity_id", type=int)
@click.option(
    "--metric",
    type=click.Choice(["speed", "elevation", "heart_rate", "power"]),
    default="speed",
    help="Metric to plot",
)
def plot_ride(activity_id: int, metric: str) -> None:
    """Plot ride data (speed, elevation, heart rate, or power vs time)."""
    conn = db.get_connection()
    try:
        points = db.get_activity_points(conn, activity_id)
        if not points:
            click.echo(f"No track points for activity {activity_id}", err=True)
            return

        activity = db.get_activity(conn, activity_id)
        title = activity["name"] if activity else f"Activity {activity_id}"

        # Build x-axis as cumulative distance in km
        x = []
        y = []
        cum_dist = 0.0

        for p in points:
            cum_dist += p["delta_m"]
            x_val = cum_dist / 1000

            if metric == "speed":
                y_val = p["speed"] * 3.6  # m/s -> km/h
            elif metric == "elevation":
                y_val = p["elevation_dem"] or p["elevation_gps"] or 0
            elif metric == "heart_rate":
                # Heart rate not stored per-point, skip
                click.echo("Heart rate per-point not available (only ride averages)", err=True)
                return
            elif metric == "power":
                click.echo("Power per-point not available (only ride averages)", err=True)
                return
            else:
                y_val = 0

            x.append(x_val)
            y.append(y_val)

        ylabel_map = {
            "speed": "Speed (km/h)",
            "elevation": "Elevation (m)",
        }

        plot_metric(
            x, y,
            title=f"{title} - {metric.title()}",
            xlabel="Distance (km)",
            ylabel=ylabel_map.get(metric, metric),
        )
    finally:
        conn.close()
