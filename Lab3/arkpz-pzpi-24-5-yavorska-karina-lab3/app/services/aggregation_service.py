"""Daily aggregates of every zone, materialized into ``zone_daily``.

Two aggregation pipelines write into the same collection with ``$merge``:
moisture statistics from the time-series ``readings`` and water volumes from
``waterings``. The unique index ``(zoneId, day)`` lets ``$merge`` update the
document of a day instead of inserting a copy, so a rebuild is idempotent.
"""

from datetime import UTC, date, datetime, time, timedelta

from bson import ObjectId
from pymongo.database import Database

from app.core.security import utc_now
from app.models.enums import FINISHED_WATERING_STATUSES, SensorType
from app.schemas.analytics import ZoneDailyOut
from app.schemas.common import to_plain

MERGE_TARGET = {
    "into": "zone_daily",
    "on": ["zoneId", "day"],
    "whenMatched": "merge",
    "whenNotMatched": "insert",
}


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=UTC)
    return start, start + timedelta(days=1)


class AggregationService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def build_day(self, day: date) -> int:
        """Rebuild aggregates of one UTC day; returns the number of zone rows."""
        start, end = day_bounds(day)
        label = day.isoformat()
        built_at = utc_now()
        self.db.readings.aggregate(
            [
                {
                    "$match": {
                        "meta.type": SensorType.MOISTURE,
                        "meta.zoneId": {"$exists": True},
                        "time": {"$gte": start, "$lt": end},
                    }
                },
                {
                    "$group": {
                        "_id": "$meta.zoneId",
                        "avg": {"$avg": "$value"},
                        "min": {"$min": "$value"},
                        "max": {"$max": "$value"},
                        "count": {"$sum": 1},
                    }
                },
                {
                    "$project": {
                        "_id": 0,
                        "zoneId": "$_id",
                        "day": label,
                        "moistureAvg": {"$round": ["$avg", 1]},
                        "moistureMin": "$min",
                        "moistureMax": "$max",
                        "readings": "$count",
                        "builtAt": built_at,
                    }
                },
                {"$merge": MERGE_TARGET},
            ]
        )
        self.db.waterings.aggregate(
            [
                {
                    "$match": {
                        "status": {"$in": list(FINISHED_WATERING_STATUSES)},
                        "startedAt": {"$gte": start, "$lt": end},
                    }
                },
                {
                    "$group": {
                        "_id": "$zoneId",
                        "liters": {"$sum": {"$ifNull": ["$usedLiters", 0]}},
                        "planLiters": {"$sum": "$planLiters"},
                        "runs": {"$sum": 1},
                    }
                },
                {
                    "$project": {
                        "_id": 0,
                        "zoneId": "$_id",
                        "day": label,
                        "liters": {"$round": ["$liters", 1]},
                        "planLiters": {"$round": ["$planLiters", 1]},
                        "runs": "$runs",
                        "builtAt": built_at,
                    }
                },
                {"$merge": MERGE_TARGET},
            ]
        )
        return self.db.zone_daily.count_documents({"day": label})

    def build_range(self, first: date, last: date) -> int:
        """Rebuild every day of ``[first, last]``; returns the total row count."""
        total = 0
        day = first
        while day <= last:
            total += self.build_day(day)
            day += timedelta(days=1)
        return total

    def find(
        self, zone_id: ObjectId | None, first: date | None, last: date | None
    ) -> list[ZoneDailyOut]:
        query: dict = {}
        if zone_id is not None:
            query["zoneId"] = zone_id
        period = {}
        if first:
            period["$gte"] = first.isoformat()
        if last:
            period["$lte"] = last.isoformat()
        if period:
            query["day"] = period
        rows = self.db.zone_daily.find(query, {"_id": 0, "builtAt": 0}).sort([("day", 1)])
        return [
            ZoneDailyOut(
                **({"readings": 0, "liters": 0, "planLiters": 0, "runs": 0} | to_plain(row))
            )
            for row in rows
        ]
