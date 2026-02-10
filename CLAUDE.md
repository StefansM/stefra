# Stefra - Strava Data Viewer

## Project Overview
CLI tool for viewing and analyzing cycling activities from a Strava data export.
Uses PostGIS for spatial queries, Polars for data manipulation, Click for CLI.

## Tech Stack
- **Database**: PostGIS (docker-compose.yml)
- **Python**: 3.12+, psycopg3 + raw SQL (no ORM)
- **CLI**: Click + Rich (tables) + plotext (terminal charts)
- **Data**: Polars for CSV/DataFrame ops, gpxpy for GPX parsing, srtm.py for DEM elevation

## Key Commands
```bash
docker compose up -d                          # Start PostGIS
uv run stefra import /path/to/strava-export   # Import data
uv run stefra rides list                      # List rides
uv run stefra rides show <id>                 # Show ride details
uv run stefra similar detect                  # Find similar rides
uv run stefra segments import                 # Import Strava segments
uv run stefra summary year 2024              # Year summary
```

## Development
```bash
uv run pytest                # Run tests
uv run ruff check src/       # Lint
uv run mypy src/             # Type check
```

## Database Connection
Default: `postgresql://stefra:stefra@localhost:5432/stefra`
Override with `STEFRA_DB_URL` environment variable.

## Data Location
Strava export: `/home/stefans/Downloads/strava-2`
