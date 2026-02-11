"""Similar ride detection commands."""

import click
from rich.console import Console
from rich.table import Table

from stefra import db
from stefra.plots import plot_trend
from stefra.services.formatting import fmt_distance, fmt_duration, fmt_speed
from stefra.similarity import detect_similar_rides

console = Console()


@click.group()
def similar() -> None:
    """Detect and view similar rides."""
    pass


@similar.command("detect")
@click.option("--buffer", type=float, default=50, help="Corridor buffer width in meters")
@click.option("--threshold", type=float, default=0.8, help="Overlap threshold (0-1)")
@click.option(
    "--start-radius", type=float, default=200,
    help="Max distance between start points (meters)",
)
@click.option(
    "--end-radius", type=float, default=200,
    help="Max distance between end points (meters)",
)
def detect(buffer: float, threshold: float, start_radius: float, end_radius: float) -> None:
    """Detect groups of similar rides based on corridor overlap."""
    conn = db.get_connection()
    try:
        # Clear previous auto-detected groups
        db.clear_auto_groups(conn)
        conn.commit()

        click.echo("Running similarity detection (batch PostGIS query)...")
        groups = detect_similar_rides(
            conn,
            buffer_m=buffer,
            threshold=threshold,
            start_radius=start_radius,
            end_radius=end_radius,
        )

        click.echo(f"\nFound {len(groups)} groups of similar rides")

        # Save groups to database
        for i, member_ids in enumerate(groups):
            # Get representative name from the first activity
            activity = db.get_activity(conn, member_ids[0])
            group_name = activity["name"] if activity else f"Group {i + 1}"

            group_id = db.insert_ride_group(
                conn,
                name=group_name,
                description=f"Auto-detected group with {len(member_ids)} rides",
                auto_detected=True,
            )
            db.add_to_ride_group(conn, group_id, member_ids)

        conn.commit()

        # Show summary
        table = Table(title="Detected Ride Groups")
        table.add_column("Group", justify="right")
        table.add_column("Name")
        table.add_column("Rides", justify="right")

        for i, member_ids in enumerate(groups):
            activity = db.get_activity(conn, member_ids[0])
            group_name = activity["name"] if activity else f"Group {i + 1}"
            table.add_row(str(i + 1), group_name, str(len(member_ids)))

        console.print(table)
    finally:
        conn.close()


@similar.command("list")
def list_groups() -> None:
    """List all ride groups."""
    conn = db.get_connection()
    try:
        groups = db.list_ride_groups(conn)

        table = Table(title="Ride Groups")
        table.add_column("ID", justify="right", style="dim")
        table.add_column("Name")
        table.add_column("Rides", justify="right")
        table.add_column("Avg Distance", justify="right")
        table.add_column("Avg Speed", justify="right")
        table.add_column("Auto", justify="center")

        for g in groups:
            table.add_row(
                str(g["id"]),
                g["name"],
                str(g["member_count"]),
                fmt_distance(g["avg_distance"]),
                fmt_speed(g["avg_speed"]),
                "Y" if g["auto_detected"] else "N",
            )

        console.print(table)
    finally:
        conn.close()


@similar.command("show")
@click.argument("group_id", type=int)
@click.option(
    "--sort",
    type=click.Choice(["date", "duration", "speed", "distance"]),
    default="date",
)
def show_group(group_id: int, sort: str) -> None:
    """Show rides in a group with stats."""
    conn = db.get_connection()
    try:
        members = db.get_ride_group_members(conn, group_id, sort=sort)
        if not members:
            click.echo(f"Group {group_id} not found or empty", err=True)
            return

        table = Table(title=f"Group {group_id} - {len(members)} rides")
        table.add_column("ID", justify="right", style="dim")
        table.add_column("Date", style="cyan")
        table.add_column("Name")
        table.add_column("Distance", justify="right")
        table.add_column("Moving Time", justify="right")
        table.add_column("Avg Speed", justify="right")
        table.add_column("Max Speed", justify="right")
        table.add_column("Elevation", justify="right")
        table.add_column("HR", justify="right")

        for m in members:
            started = m["started_at"]
            date_str = started.strftime("%Y-%m-%d %H:%M") if started else "-"
            table.add_row(
                str(m["id"]),
                date_str,
                m["name"] or "",
                fmt_distance(m["distance"]),
                fmt_duration(m["moving_time"]),
                fmt_speed(m["avg_speed"]),
                fmt_speed(m["max_speed"]),
                f"{m['elevation_gain']:.0f} m" if m["elevation_gain"] else "-",
                str(m["avg_heart_rate"] or "-"),
            )

        console.print(table)
    finally:
        conn.close()


@similar.command("plot")
@click.argument("group_id", type=int)
@click.option(
    "--metric",
    type=click.Choice(["speed", "duration"]),
    default="speed",
)
def plot_group(group_id: int, metric: str) -> None:
    """Plot trends for a group of similar rides over time."""
    conn = db.get_connection()
    try:
        members = db.get_ride_group_members(conn, group_id, sort="date")
        if not members:
            click.echo(f"Group {group_id} not found or empty", err=True)
            return

        dates = []
        values = []

        for m in members:
            if m["started_at"] is None:
                continue
            dates.append(m["started_at"].strftime("%Y-%m-%d"))

            if metric == "speed":
                val = (m["avg_speed"] or 0) * 3.6
            else:
                val = (m["moving_time"] or 0) / 60
            values.append(val)

        ylabel = "Avg Speed (km/h)" if metric == "speed" else "Duration (min)"
        plot_trend(dates, values, title=f"Group {group_id} - {metric.title()} Trend", ylabel=ylabel)
    finally:
        conn.close()
