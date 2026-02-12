# Stefra

A tool for viewing and analysing cycling activities from a Strava data export.
Stores tracks in PostGIS for spatial queries, with both a CLI and a web UI.

## Features

- Import rides, segments, and bikes from a Strava data export
- Browse, filter, and sort rides by date, distance, speed, elevation, bike
- Automatic detection of similar/repeated routes using PostGIS corridor overlap
- Strava segment matching with effort history and personal bests
- Year, month, and date-range summaries with charts
- Ride calendar showing activity frequency
- Geographic heatmap of all rides
- Privacy radius slider to hide start/end points when sharing screenshots
- Correlation scatter plots of binned ride data (gradient vs speed, etc.) with Pearson r
- Both a terminal CLI (Rich tables, plotext charts) and a web UI (FastAPI, Leaflet maps, Chart.js)

## Web UI

The web interface runs on FastAPI with server-side rendered Jinja2 templates, Leaflet maps, and Chart.js charts.

**Ride list** — filterable by date, name, bike; sortable by any column:

![Ride list](docs/screenshots/rides_list.png)

**Ride detail** — map, stats, elevation and speed charts (with 1km privacy trim):

![Ride detail](docs/screenshots/ride_detail.png)

**Year summary** — totals, monthly breakdown chart and table:

![Year summary](docs/screenshots/year_summary.png)

**Ride calendar** — green-highlighted days with ride counts:

![Calendar](docs/screenshots/calendar.png)

**Heatmap** — geographic heat overlay of all rides:

![Heatmap](docs/screenshots/heatmap.png)

**Similar rides** — overlay map of grouped routes with speed/duration trend chart:

![Similar detail](docs/screenshots/similar_detail.png)

**Segment detail** — effort tracks overlaid on map with PR table:

![Segment detail](docs/screenshots/segment_detail.png)

**Correlations** — scatter plots of binned ride time series (e.g. gradient vs speed):

![Correlations](docs/screenshots/correlations_scatter.png)

## Getting Started

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- Docker and Docker Compose (for PostGIS)
- A [Strava data export](https://support.strava.com/hc/en-us/articles/216918437-Exporting-your-Data-and-Bulk-Export) (the bulk export ZIP, extracted)

### Start the stack

```bash
docker compose up -d --build
```

This starts PostGIS on port 5432 and the web UI on port 8000.

### Import data

```bash
uv run stefra import /path/to/strava-export
```

The import reads `activities.csv`, `bikes.csv`, and all GPX files from the export directory. It parses tracks, computes per-point speeds, and optionally looks up DEM elevations via SRTM data.

Use `--skip-elevation` to skip the DEM lookup (faster, uses GPS elevations only).

### Open the web UI

Visit [http://localhost:8000](http://localhost:8000) after starting the stack.

## CLI Usage

The CLI is available via `uv run stefra`. All commands read from the PostGIS database.

### Rides

```bash
uv run stefra rides list                          # List rides (newest first)
uv run stefra rides list --sort speed --limit 10  # Top 10 by speed
uv run stefra rides list --after 2024-01-01 --before 2024-12-31
uv run stefra rides list --bike "Bike Name"
uv run stefra rides show 123                      # Detailed stats for a ride
uv run stefra rides plot 123                      # Terminal speed chart
uv run stefra rides plot 123 --metric elevation   # Elevation profile
```

### Summaries

```bash
uv run stefra summary year 2024          # Year totals + monthly breakdown
uv run stefra summary month 2024-06      # Month totals + weekly breakdown
uv run stefra calendar 2024              # ASCII calendar with ride counts
uv run stefra heatmap                    # ASCII geographic heatmap
```

### Similar ride detection

```bash
uv run stefra similar detect             # Auto-detect route groups
uv run stefra similar list               # List all groups
uv run stefra similar show 1             # Show rides in a group
uv run stefra similar plot 1             # Speed trend over time
uv run stefra similar plot 1 --metric duration
```

### Segments

```bash
uv run stefra segments import            # Import segments from Strava export
uv run stefra segments list              # List all segments
uv run stefra segments show 1            # Show efforts for a segment
uv run stefra segments create "My Climb" \
    --start-lat 51.4 --start-lon -0.2 \
    --end-lat 51.5 --end-lon -0.1       # Create a custom segment
```

### Correlations

```bash
uv run stefra correlations backfill   # Compute 1-minute bins for all rides
```

The backfill command computes per-minute binned time series (avg speed,
elevation delta, gradient, distance from start) for any rides that don't have
bins yet. Bins are also computed automatically during `stefra import`. The web
UI at `/correlations` lets you plot any two series against each other as a
scatter chart.

## How Similarity Detection Works

The `similar detect` command finds groups of rides that follow the same route.
It runs a three-stage algorithm entirely inside PostGIS:

1. **Coarse filter** — Find candidate pairs where both the start points are
   within 200m of each other AND the end points are within 200m (configurable
   via `--start-radius` and `--end-radius`). This uses PostGIS geography
   distance and quickly eliminates the vast majority of pairs.

2. **Corridor overlap** — For each candidate pair, buffer each track by 50m
   (configurable via `--buffer`) and count what fraction of the other track's
   simplified points fall inside the buffer. The overlap score is the minimum
   of both directions (A-in-B and B-in-A), making it symmetric. Pairs scoring
   above the threshold (default 80%, configurable via `--threshold`) are kept.

3. **Clustering** — The surviving pairs form edges in a graph. A union-find
   algorithm extracts connected components: if ride A is similar to B, and B
   is similar to C, then A, B, and C form one group (transitive similarity).
   Only groups with 2+ members are stored.

The result is a set of named route groups. The web UI shows overlaid tracks,
member tables, and speed/duration trend charts for each group.

## Privacy Radius

The nav bar includes a privacy slider (0–2000m). When set, it trims the first
and last N meters of travel distance from every displayed track and chart.
This hides your home or office location when sharing screenshots.

The trimming works by cumulative distance walked along the track, not by
geographic proximity — so a mid-ride pass through your start area is not
affected. The setting is stored in a cookie and persists across sessions.

The heatmap is unaffected since it uses pre-aggregated grid cells.

## Development

```bash
uv run pytest                # Run tests (unit + Playwright E2E)
uv run ruff check src/       # Lint
uv run mypy src/             # Type check
```

E2E screenshot tests require a running PostGIS with imported data:

```bash
STEFRA_DB_URL="postgresql://stefra:stefra@localhost:5432/stefra" uv run pytest
```

To regenerate the README screenshots from test output:

```bash
uv run python scripts/crop_screenshots.py
```

## Tech Stack

- **Database**: PostGIS 17 (spatial queries, corridor overlap, heatmap aggregation)
- **Python**: 3.12+, psycopg3 with raw SQL (no ORM)
- **CLI**: Click + Rich (tables) + plotext (terminal charts)
- **Web**: FastAPI + Jinja2 SSR + Leaflet + Chart.js
- **Data**: Polars (CSV/DataFrame ops), gpxpy (GPX parsing), srtm.py (DEM elevation)
- **Packaging**: uv + hatchling
