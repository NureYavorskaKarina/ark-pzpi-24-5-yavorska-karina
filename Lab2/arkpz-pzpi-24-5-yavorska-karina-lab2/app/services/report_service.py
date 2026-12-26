"""Read-only reports built with MongoDB aggregation pipelines."""

from bson import ObjectId
from pymongo.database import Database

from app.models.enums import FINISHED_WATERING_STATUSES, SensorType
from app.repositories.base import Document
from app.schemas.common import TimeRange, to_plain
from app.schemas.devices import ReadingOut
from app.schemas.reports import DailyWaterRow, MoistureDailyRow, PlanFactRow

ZONE_NAME_LOOKUP = [
    {"$lookup": {"from": "zones", "localField": "_id.zoneId", "foreignField": "_id", "as": "zone"}},
    {"$set": {"zone": {"$ifNull": [{"$first": "$zone.name"}, "?"]}}},
]


class ReportService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def plan_vs_fact(self, period: TimeRange, zone_id: ObjectId | None) -> list[PlanFactRow]:
        """Planned and measured water per zone and the deviation in percent."""
        pipeline = [
            {"$match": self._finished(period, zone_id)},
            {
                "$group": {
                    "_id": {"zoneId": "$zoneId"},
                    "runs": {"$sum": 1},
                    "planLiters": {"$sum": "$planLiters"},
                    "usedLiters": {"$sum": {"$ifNull": ["$usedLiters", 0]}},
                }
            },
            *ZONE_NAME_LOOKUP,
            {
                "$project": {
                    "_id": 0,
                    "zoneId": "$_id.zoneId",
                    "zone": 1,
                    "runs": 1,
                    "planLiters": {"$round": ["$planLiters", 1]},
                    "usedLiters": {"$round": ["$usedLiters", 1]},
                    "diffLiters": {"$round": [{"$subtract": ["$usedLiters", "$planLiters"]}, 1]},
                    "deviationPercent": {
                        "$cond": [
                            {"$gt": ["$planLiters", 0]},
                            {
                                "$round": [
                                    {
                                        "$multiply": [
                                            {
                                                "$divide": [
                                                    {"$subtract": ["$usedLiters", "$planLiters"]},
                                                    "$planLiters",
                                                ]
                                            },
                                            100,
                                        ]
                                    },
                                    1,
                                ]
                            },
                            None,
                        ]
                    },
                }
            },
            {"$sort": {"zone": 1}},
        ]
        return [PlanFactRow(**to_plain(row)) for row in self.db.waterings.aggregate(pipeline)]

    def daily_water(self, period: TimeRange, zone_id: ObjectId | None) -> list[DailyWaterRow]:
        """Measured water per zone and day (day boundaries in UTC)."""
        pipeline = [
            {"$match": self._finished(period, zone_id)},
            {
                "$group": {
                    "_id": {
                        "zoneId": "$zoneId",
                        "day": {"$dateToString": {"format": "%Y-%m-%d", "date": "$startedAt"}},
                    },
                    "liters": {"$sum": {"$ifNull": ["$usedLiters", 0]}},
                    "runs": {"$sum": 1},
                }
            },
            *ZONE_NAME_LOOKUP,
            {
                "$project": {
                    "_id": 0,
                    "day": "$_id.day",
                    "zoneId": "$_id.zoneId",
                    "zone": 1,
                    "liters": {"$round": ["$liters", 1]},
                    "runs": 1,
                }
            },
            {"$sort": {"day": 1, "zone": 1}},
        ]
        return [DailyWaterRow(**to_plain(row)) for row in self.db.waterings.aggregate(pipeline)]

    def moisture_daily(self, period: TimeRange, zone_id: ObjectId | None) -> list[MoistureDailyRow]:
        """Daily average, minimum and maximum soil moisture per zone."""
        match: Document = {"meta.type": SensorType.MOISTURE, "meta.zoneId": {"$exists": True}}
        if zone_id is not None:
            match["meta.zoneId"] = zone_id
        if period.as_query():
            match["time"] = period.as_query()
        pipeline = [
            {"$match": match},
            {
                "$group": {
                    "_id": {
                        "zoneId": "$meta.zoneId",
                        "day": {"$dateToString": {"format": "%Y-%m-%d", "date": "$time"}},
                    },
                    "avg": {"$avg": "$value"},
                    "min": {"$min": "$value"},
                    "max": {"$max": "$value"},
                    "count": {"$sum": 1},
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "day": "$_id.day",
                    "zoneId": "$_id.zoneId",
                    "avg": {"$round": ["$avg", 1]},
                    "min": 1,
                    "max": 1,
                    "count": 1,
                }
            },
            {"$sort": {"day": 1, "zoneId": 1}},
        ]
        return [MoistureDailyRow(**to_plain(row)) for row in self.db.readings.aggregate(pipeline)]

    def readings(
        self,
        zone_id: ObjectId | None,
        device_id: ObjectId | None,
        sensor_type: SensorType | None,
        period: TimeRange,
        limit: int,
    ) -> list[ReadingOut]:
        """Raw telemetry, newest first."""
        query: Document = {}
        if zone_id is not None:
            query["meta.zoneId"] = zone_id
        if device_id is not None:
            query["meta.deviceId"] = device_id
        if sensor_type is not None:
            query["meta.type"] = sensor_type
        if period.as_query():
            query["time"] = period.as_query()
        cursor = self.db.readings.find(query).sort("time", -1).limit(limit)
        return [_reading_out(document) for document in cursor]

    @staticmethod
    def _finished(period: TimeRange, zone_id: ObjectId | None) -> Document:
        match: Document = {"status": {"$in": list(FINISHED_WATERING_STATUSES)}}
        if zone_id is not None:
            match["zoneId"] = zone_id
        if period.as_query():
            match["startedAt"] = period.as_query()
        return match


def _reading_out(document: Document) -> ReadingOut:
    meta = to_plain(document["meta"])
    return ReadingOut(time=document["time"], value=document["value"], **meta)
