"""Import command: load Strava data export into PostGIS."""

import datetime as dt
import logging
from pathlib import Path

import click
import polars as pl
from tqdm import tqdm

from stefra import db
from stefra.elevation import batch_elevations
from stefra.gpx import df_to_linestring_wkt, parse_gpx

logger = logging.getLogger(__name__)

# Strava CSV date format
STRAVA_DATE_FORMAT = "%b %d, %Y, %I:%M:%S %p"


def _compute_and_insert_bins(conn, activity_id: int, points: list[tuple]) -> None:
    """Compute 1-minute binned time series and insert into activity_bins.

    Each point tuple: (seq, time, lat, lon, ele_gps, ele_dem, delta_m, delta_t, speed)
    """
    if len(points) < 2:
        return

    start_time = points[0][1]  # time field

    # Group points by minute
    bins: dict[int, list[tuple]] = {}
    for p in points:
        t = p[1]
        diff = (t - start_time).total_seconds()
        minute = int(diff // 60)
        bins.setdefault(minute, []).append(p)

    rows: list[tuple[int, str, float]] = []
    cum_distance = 0.0
    prev_cum = 0.0

    # We need cumulative distance up to each bin, so pre-compute
    cum_distances: dict[int, float] = {}
    running = 0.0
    for p in points:
        running += p[6]  # delta_m
        t = p[1]
        diff = (t - start_time).total_seconds()
        minute = int(diff // 60)
        cum_distances[minute] = running  # last point in bin wins

    for minute in sorted(bins.keys()):
        bin_points = bins[minute]

        # avg_speed: mean of point speeds, convert m/s -> km/h
        speeds = [p[8] for p in bin_points]  # speed field
        avg_speed = sum(speeds) / len(speeds) * 3.6
        rows.append((minute, "avg_speed", round(avg_speed, 2)))

        # elevation_delta: last - first elevation in bin (prefer DEM)
        def _elev(p):
            return p[5] if p[5] is not None else (p[4] or 0)  # ele_dem or ele_gps

        first_elev = _elev(bin_points[0])
        last_elev = _elev(bin_points[-1])
        elev_delta = last_elev - first_elev
        rows.append((minute, "elevation_delta", round(elev_delta, 2)))

        # gradient: elevation_delta / horizontal_distance * 100
        horiz_dist = sum(p[6] for p in bin_points)  # delta_m
        if horiz_dist >= 1.0:
            gradient = elev_delta / horiz_dist * 100
        else:
            gradient = 0.0
        rows.append((minute, "gradient", round(gradient, 2)))

        # distance_from_start: cumulative distance at end of bin, in km
        dist_km = cum_distances.get(minute, 0.0) / 1000
        rows.append((minute, "distance_from_start", round(dist_km, 2)))

    if rows:
        db.insert_activity_bins(conn, activity_id, rows)


def _safe_int(val) -> int | None:
    if val is None or (isinstance(val, float) and (val != val)):  # NaN check
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def _safe_float(val) -> float | None:
    if val is None or (isinstance(val, float) and (val != val)):
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _import_bikes(conn, strava_dir: Path) -> dict[str, int]:
    """Import bikes.csv and return a mapping of bike name -> bike id."""
    bikes_file = strava_dir / "bikes.csv"
    bike_map: dict[str, int] = {}
    if not bikes_file.exists():
        return bike_map

    bikes_df = pl.read_csv(bikes_file)
    for row in bikes_df.iter_rows(named=True):
        name = row.get("Bike Name", "").strip()
        if not name:
            continue
        brand = row.get("Bike Brand")
        model = row.get("Bike Model")
        if brand:
            brand = brand.strip()
        if model:
            model = model.strip()
        bike_id = db.insert_bike(conn, name, brand, model)
        bike_map[name] = bike_id

    conn.commit()
    return bike_map


def _parse_strava_date(date_str: str) -> dt.datetime:
    """Parse Strava CSV date format to timezone-aware datetime."""
    naive = dt.datetime.strptime(date_str, STRAVA_DATE_FORMAT)
    return naive.replace(tzinfo=dt.timezone.utc)


def _import_activities(
    conn, strava_dir: Path, bike_map: dict[str, int], skip_elevation: bool = False,
) -> None:
    """Import activities from CSV + GPX files."""
    csv_path = strava_dir / "activities.csv"
    if not csv_path.exists():
        click.echo(f"Error: {csv_path} not found", err=True)
        return

    activities_df = pl.read_csv(csv_path, infer_schema_length=5000)

    # Handle duplicate column names that Polars renames
    cols = activities_df.columns
    col_map = {}
    for i, col in enumerate(cols):
        col_map[i] = col

    # Build a more reliable column name mapping using position
    # The CSV has duplicate columns; Polars appends _duplicated_N
    activity_count = len(activities_df)
    click.echo(f"Found {activity_count} activities in CSV")

    pbar = tqdm(activities_df.iter_rows(named=True), total=activity_count, desc="Importing")

    imported = 0
    skipped = 0

    for row in pbar:
        try:
            strava_id = _safe_int(row.get("Activity ID"))
            name = row.get("Activity Name", "Untitled") or "Untitled"
            activity_type = row.get("Activity Type", "Ride") or "Ride"
            date_str = row.get("Activity Date", "")
            description = row.get("Activity Description")
            private_note = row.get("Activity Private Note")
            filename = row.get("Filename")

            if not date_str:
                skipped += 1
                continue

            started_at = _parse_strava_date(date_str)

            # Find the right columns (Polars may have renamed duplicates)
            # Use the _duplicated_ versions which are the detailed numeric ones
            elapsed_time = _safe_float(
                row.get("Elapsed Time_duplicated_0", row.get("Elapsed Time"))
            )
            moving_time = _safe_float(row.get("Moving Time"))
            distance = _safe_float(
                row.get("Distance_duplicated_0", row.get("Distance"))
            )
            max_speed = _safe_float(row.get("Max Speed"))
            avg_speed = _safe_float(row.get("Average Speed"))
            # Compute avg_speed from distance/moving_time if missing
            if avg_speed is None and distance and moving_time and moving_time > 0:
                avg_speed = distance / moving_time
            elevation_gain = _safe_float(row.get("Elevation Gain"))
            elevation_loss = _safe_float(row.get("Elevation Loss"))

            max_hr = _safe_int(
                row.get("Max Heart Rate_duplicated_0", row.get("Max Heart Rate"))
            )
            avg_hr = _safe_int(row.get("Average Heart Rate"))
            max_watts = _safe_int(row.get("Max Watts"))
            avg_watts = _safe_int(row.get("Average Watts"))
            calories = _safe_float(row.get("Calories"))

            # Commute - use the duplicated one (boolean)
            commute_val = row.get("Commute_duplicated_0", row.get("Commute"))
            commute = commute_val is True or commute_val == "true" or commute_val == "TRUE"

            # Bike
            bike_name = row.get("Bike") or row.get("Activity Gear")
            bike_id = None
            if bike_name and isinstance(bike_name, str):
                bike_name = bike_name.strip()
                bike_id = bike_map.get(bike_name)

            # Weather
            weather_condition = row.get("Weather Condition")
            temperature = _safe_float(row.get("Weather Temperature"))
            apparent_temperature = _safe_float(row.get("Apparent Temperature"))
            humidity = _safe_float(row.get("Humidity"))
            wind_speed = _safe_float(row.get("Wind Speed"))
            wind_gust = _safe_float(row.get("Wind Gust"))
            wind_bearing = _safe_int(row.get("Wind Bearing"))
            precipitation_intensity = _safe_float(row.get("Precipitation Intensity"))
            cloud_cover = _safe_float(row.get("Cloud Cover"))

            # Parse GPX if available
            track_wkt = None
            gpx_df = None

            if filename and isinstance(filename, str):
                gpx_path = strava_dir / filename
                if gpx_path.exists():
                    try:
                        gpx_df = parse_gpx(gpx_path)
                        if len(gpx_df) >= 2:
                            track_wkt = df_to_linestring_wkt(gpx_df)
                    except Exception as e:
                        logger.debug("Failed to parse GPX %s: %s", filename, e)

            pbar.set_description(f"{name[:30]}")

            activity_id = db.insert_activity(
                conn,
                strava_id=strava_id,
                name=name,
                activity_type=activity_type,
                started_at=started_at.isoformat(),
                elapsed_time=elapsed_time,
                moving_time=moving_time,
                distance=distance,
                max_speed=max_speed,
                avg_speed=avg_speed,
                elevation_gain=elevation_gain,
                elevation_loss=elevation_loss,
                max_heart_rate=max_hr,
                avg_heart_rate=avg_hr,
                max_watts=max_watts,
                avg_watts=avg_watts,
                calories=calories,
                bike_id=bike_id,
                commute=commute,
                description=description,
                private_note=private_note,
                weather_condition=weather_condition,
                temperature=temperature,
                apparent_temperature=apparent_temperature,
                humidity=humidity,
                wind_speed=wind_speed,
                wind_gust=wind_gust,
                wind_bearing=wind_bearing,
                precipitation_intensity=precipitation_intensity,
                cloud_cover=cloud_cover,
                track_wkt=track_wkt,
            )

            # Insert track points
            if gpx_df is not None and len(gpx_df) > 0:
                # Look up DEM elevations
                dem_elevations: list[float | None]
                if skip_elevation:
                    dem_elevations = [None] * len(gpx_df)
                else:
                    lat_lon_pairs = list(
                        zip(
                            gpx_df["latitude"].to_list(),
                            gpx_df["longitude"].to_list(),
                        )
                    )
                    dem_elevations = batch_elevations(lat_lon_pairs)

                points = []
                for seq, gpx_row in enumerate(gpx_df.iter_rows(named=True)):
                    ele_dem = dem_elevations[seq] if seq < len(dem_elevations) else None
                    delta_t_val = gpx_row["delta_t"]
                    if hasattr(delta_t_val, "total_seconds"):
                        delta_t_secs = delta_t_val.total_seconds()
                    else:
                        delta_t_secs = 0.0

                    points.append((
                        seq,
                        gpx_row["time"],
                        gpx_row["latitude"],
                        gpx_row["longitude"],
                        gpx_row["elevation"],
                        ele_dem,
                        gpx_row["delta_m"],
                        delta_t_secs,
                        gpx_row["speed"],
                    ))

                try:
                    db.insert_activity_points(conn, activity_id, points)
                    _compute_and_insert_bins(conn, activity_id, points)
                except Exception as e:
                    logger.debug("Failed to insert points for %s: %s", name, e)

            conn.commit()
            imported += 1

        except Exception as e:
            logger.error("Error importing activity: %s", e)
            conn.rollback()
            skipped += 1

    click.echo(f"\nImported {imported} activities, skipped {skipped}")


@click.command("import")
@click.argument("strava_dir", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--skip-elevation", is_flag=True, help="Skip DEM elevation lookups")
def import_cmd(strava_dir: Path, skip_elevation: bool) -> None:
    """Import a Strava data export directory."""
    conn = db.get_connection()
    try:
        db.init_schema(conn)
        click.echo("Schema initialized")

        bike_map = _import_bikes(conn, strava_dir)
        click.echo(f"Imported {len(bike_map)} bikes")

        _import_activities(conn, strava_dir, bike_map, skip_elevation=skip_elevation)
    finally:
        conn.close()
