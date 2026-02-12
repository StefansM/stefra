"""Correlations CLI: backfill time series bins for existing activities."""

import click
from tqdm import tqdm

from stefra import db
from stefra.cli.import_cmd import _compute_and_insert_bins


@click.group()
def correlations() -> None:
    """Correlation analysis commands."""
    pass


@correlations.command()
def backfill() -> None:
    """Compute 1-minute bins for activities that don't have them yet."""
    conn = db.get_connection()
    try:
        db.init_schema(conn)

        activities = db.get_activities_without_bins(conn)
        if not activities:
            click.echo("All activities already have bins.")
            return

        click.echo(f"Found {len(activities)} activities to backfill")

        for act in tqdm(activities, desc="Backfilling"):
            activity_id = act["id"]
            points_dicts = db.get_activity_points(conn, activity_id)
            if not points_dicts:
                continue

            # Convert dicts back to the tuple format expected by _compute_and_insert_bins
            points = [
                (
                    p["seq"],
                    p["time"],
                    p["latitude"],
                    p["longitude"],
                    p["elevation_gps"],
                    p["elevation_dem"],
                    p["delta_m"],
                    p["delta_t"],
                    p["speed"],
                )
                for p in points_dicts
            ]

            try:
                _compute_and_insert_bins(conn, activity_id, points)
                conn.commit()
            except Exception as e:
                conn.rollback()
                click.echo(f"Error backfilling activity {activity_id}: {e}", err=True)

        click.echo("Backfill complete.")
    finally:
        conn.close()
