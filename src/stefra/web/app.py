"""FastAPI application factory with connection pooling and Jinja2 setup."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from psycopg_pool import ConnectionPool

from stefra import db
from stefra.services.formatting import fmt_distance, fmt_duration, fmt_elevation, fmt_speed

WEB_DIR = Path(__file__).parent
TEMPLATE_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"

templates = Jinja2Templates(directory=str(TEMPLATE_DIR))
templates.env.filters["distance"] = fmt_distance
templates.env.filters["speed"] = fmt_speed
templates.env.filters["duration"] = fmt_duration
templates.env.filters["elevation"] = fmt_elevation

pool: ConnectionPool | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    global pool
    pool = ConnectionPool(
        conninfo=db.get_db_url(),
        min_size=1,
        max_size=10,
        open=False,
    )
    pool.open(wait=False)
    try:
        with pool.connection(timeout=5) as conn:
            db.init_schema(conn)
    except Exception:
        pass  # DB may not be ready yet; schema will be initialized on first successful connection
    yield
    pool.close()


def get_conn() -> psycopg.Connection:
    """Get a connection from the pool."""
    assert pool is not None
    return pool.connection()


def create_app() -> FastAPI:
    app = FastAPI(title="Stefra", lifespan=lifespan)

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    from stefra.web.routes import rides, segments, similar, summary

    app.include_router(rides.router)
    app.include_router(summary.router)
    app.include_router(similar.router)
    app.include_router(segments.router)

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return templates.TemplateResponse("index.html", {"request": request})

    return app
