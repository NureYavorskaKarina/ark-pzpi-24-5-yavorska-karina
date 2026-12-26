"""Application entry point: creates the FastAPI app and wires all components."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from app.api.deps import DbDep
from app.api.v1 import (
    admin,
    analytics,
    auth,
    devices,
    reports,
    schedules,
    users,
    waterings,
    zones,
)
from app.background import background_loop
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.i18n import negotiate_locale
from app.core.security import utc_now

API_DESCRIPTION = """
REST API of the server part of **AquaZone**
(Програмна система для контролю системи зрошення).

* Users authenticate with an opaque token: `Authorization: Bearer <token>`.
* IoT devices authenticate with `X-Device-Token`.
* Error messages are localized with `Accept-Language: uk` or `en`.
* Timestamps are ISO 8601 in UTC; volumes are litres, areas square metres.
"""

OPENAPI_TAGS = [
    {"name": "auth", "description": "Registration, login, own profile"},
    {"name": "users", "description": "User administration"},
    {"name": "zones", "description": "Irrigation zones, sensors, valve channels"},
    {"name": "schedules", "description": "Watering schedules"},
    {"name": "waterings", "description": "Watering commands and the execution journal"},
    {"name": "devices", "description": "Registry of IoT devices"},
    {"name": "device", "description": "Endpoints called by the IoT client"},
    {"name": "reports", "description": "Telemetry and reports"},
    {"name": "analytics", "description": "Business logic: need, trend, alerts, assistant"},
    {"name": "admin", "description": "Settings, backups, import/export, certificates, audit"},
    {"name": "system", "description": "Service status"},
]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Start the scheduler loop with the application and stop it on shutdown."""
    task = asyncio.create_task(background_loop()) if get_settings().scheduler_enabled else None
    yield
    if task is not None:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    """Build the application: middleware, error handlers and routers."""
    settings = get_settings()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    app = FastAPI(
        title=settings.app_name,
        version="1.1.0",
        lifespan=lifespan,
        description=API_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        openapi_url=f"{settings.api_prefix}/openapi.json",
    )

    @app.middleware("http")
    async def locale_middleware(request: Request, call_next) -> Response:
        """Choose the response language once per request."""
        request.state.locale = negotiate_locale(request.headers.get("accept-language"))
        response = await call_next(request)
        response.headers["Content-Language"] = request.state.locale
        return response

    register_error_handlers(app)
    for module in (auth, users, zones, schedules, waterings, devices, reports, analytics, admin):
        app.include_router(module.router, prefix=settings.api_prefix)
    app.include_router(devices.device_router, prefix=settings.api_prefix)

    @app.get(f"{settings.api_prefix}/health", tags=["system"])
    def health(db: DbDep) -> dict:
        """Check that the server and MongoDB respond."""
        db.command("ping")
        return {"status": "ok", "database": "ok", "time": utc_now()}

    return app


app = create_app()
