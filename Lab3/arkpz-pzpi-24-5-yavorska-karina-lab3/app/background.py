"""Periodic jobs of the server, run in the application event loop.

Every tick: the scheduler creates due commands. Once an hour: anomaly analysis.
After midnight UTC: daily aggregates of the previous day. The work itself is
synchronous (pymongo), so it runs in a worker thread and does not block
HTTP requests. An error in one tick is logged and the loop goes on.
"""

import asyncio
import logging
from datetime import timedelta

from app.core.config import get_settings
from app.core.security import utc_now
from app.db.client import get_database
from app.services.aggregation_service import AggregationService
from app.services.anomaly_service import AnomalyService
from app.services.scheduler_service import SchedulerService
from app.services.settings_service import SettingsService

logger = logging.getLogger(__name__)
ANALYSIS_HOURS = 24


class JobState:
    """Remembers when the hourly and daily jobs ran last time."""

    def __init__(self) -> None:
        self.last_analysis_hour: str | None = None
        self.last_aggregated_day: str | None = None


def run_tick(state: JobState, window_seconds: int) -> None:
    db = get_database()
    if not SettingsService(db).get().schedulerEnabled:
        return
    now = utc_now()
    result = SchedulerService(db).run_due(now, window_seconds)
    if result.created or result.skipped or result.rejected:
        logger.info("Scheduler: %s", result.model_dump())
    hour = f"{now:%Y-%m-%dT%H}"
    if state.last_analysis_hour != hour:
        state.last_analysis_hour = hour
        AnomalyService(db).analyze(ANALYSIS_HOURS, now)
    yesterday = (now - timedelta(days=1)).date()
    if state.last_aggregated_day != yesterday.isoformat():
        state.last_aggregated_day = yesterday.isoformat()
        AggregationService(db).build_day(yesterday)


async def background_loop() -> None:
    interval = get_settings().scheduler_interval_seconds
    state = JobState()
    while True:
        try:
            await asyncio.to_thread(run_tick, state, interval * 2)
        except Exception:
            logger.exception("Background tick failed")
        await asyncio.sleep(interval)
