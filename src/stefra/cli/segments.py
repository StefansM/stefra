"""Segment commands: create, import, list, show."""

from pathlib import Path

import click
import polars as pl
from rich.console import Console
from rich.table import Table

from stefra import db
from stefra.services.formatting import fmt_distance, fmt_duration, fmt_speed

console = Console()


@click.group()
def segments() -> None:
    """Manage and view segments."""
    pass


@segments.command("create")
@click.argument("name")
@click.option("--start-lat", type=float, required=True)
@click.option("--start-lon", type=float, required=True)
@click.option("--end-lat", type=float, required=True)
@click.option("--end-lon", type=float, required=True)
@click.option("--width", type=float, default=50, help="Corridor width in meters")
def create_segment(
    name: str,
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    width: float,
) -> None:
    """Create a new segment from start/end coordinates."""
    conn = db.get_connection()
    try:
        seg_id = db.insert_segment(conn, name, start_lat, start_lon, end_lat, end_lon, width)
        conn.commit()
        click.echo(f"Created segment {seg_id}: {name}")
    finally:
        conn.close()


@segments.command("import")
@click.argument(
    "strava_dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    required=False,
    default=None,
)
def import_segments(strava_dir: Path | None) -> None:
    """Import segments from Strava segments.csv."""
    if strava_dir is None:
        strava_dir = Path("/home/stefans/Downloads/strava-2")

    csv_path = strava_dir / "segments.csv"
    if not csv_path.exists():
        click.echo(f"Error: {csv_path} not found", err=True)
        return

    df = pl.read_csv(csv_path)
    conn = db.get_connection()
    try:
        db.init_schema(conn)
        count = 0
        for row in df.iter_rows(named=True):
            name = row["Segment Name"]
            start_lat = row["Starting Latitude"]
            start_lon = row["Starting Longitude"]
            end_lat = row["Ending Latitude"]
            end_lon = row["Ending Longitude"]

            db.insert_segment(conn, name, start_lat, start_lon, end_lat, end_lon)
            count += 1

        conn.commit()
        click.echo(f"Imported {count} segments")
    finally:
        conn.close()


@segments.command("list")
def list_segments() -> None:
    """List all segments."""
    conn = db.get_connection()
    try:
        segs = db.list_segments(conn)

        table = Table(title="Segments")
        table.add_column("ID", justify="right", style="dim")
        table.add_column("Name")
        table.add_column("Start", justify="right")
        table.add_column("End", justify="right")
        table.add_column("Width", justify="right")

        for s in segs:
            table.add_row(
                str(s["id"]),
                s["name"],
                f"{s['start_lat']:.4f}, {s['start_lon']:.4f}",
                f"{s['end_lat']:.4f}, {s['end_lon']:.4f}",
                f"{s['corridor_width']:.0f} m",
            )

        console.print(table)
    finally:
        conn.close()


@segments.command("show")
@click.argument("segment_id", type=int)
@click.option(
    "--sort",
    type=click.Choice(["date", "duration", "speed"]),
    default="date",
)
def show_segment(segment_id: int, sort: str) -> None:
    """Show all rides matching a segment with stats."""
    conn = db.get_connection()
    try:
        efforts = db.get_segment_efforts(conn, segment_id, sort=sort)

        if not efforts:
            click.echo(f"No rides found matching segment {segment_id}", err=True)
            return

        # Get segment info
        segs = db.list_segments(conn)
        seg_name = next((s["name"] for s in segs if s["id"] == segment_id), f"Segment {segment_id}")

        table = Table(title=f"{seg_name} - {len(efforts)} efforts")
        table.add_column("#", justify="right", style="dim")
        table.add_column("Date", style="cyan")
        table.add_column("Name")
        table.add_column("Distance", justify="right")
        table.add_column("Moving Time", justify="right")
        table.add_column("Avg Speed", justify="right")
        table.add_column("Elevation", justify="right")

        for i, e in enumerate(efforts, 1):
            started = e["started_at"]
            date_str = started.strftime("%Y-%m-%d %H:%M") if started else "-"

            table.add_row(
                str(i),
                date_str,
                e["name"] or "",
                fmt_distance(e["distance"]),
                fmt_duration(e["moving_time"]),
                fmt_speed(e["avg_speed"]),
                f"{e['elevation_gain']:.0f} m" if e["elevation_gain"] else "-",
            )

        console.print(table)
    finally:
        conn.close()
