"""Assistant: explains the state of a zone and proposes a draft schedule.

The numbers always come from the deterministic analytics: smoothed moisture,
trend, plan versus fact, alerts and the draft computed by
:func:`app.analytics.schedule_draft.draft_schedule`, which already respects
the zone limits. A language model, when an API key is configured, only turns
these facts into a readable explanation. Without the key, or if the call
fails, the explanation is assembled from localized templates. The draft is
never stored: an operator saves it through ``POST /schedules``.
"""

import json
import logging

import httpx
from bson import ObjectId
from pymongo.database import Database

from app.analytics.schedule_draft import daily_loss_liters, draft_schedule
from app.core.config import get_settings
from app.core.i18n import translate
from app.repositories.entities import AlertRepository, ZoneRepository
from app.schemas.analytics import AssistantAnswer, ScheduleDraftOut, ZoneState
from app.services.irrigation_service import IrrigationService

logger = logging.getLogger(__name__)
HISTORY_DAYS = 7
LLM_TIMEOUT_SECONDS = 20
LANGUAGE_NAMES = {"uk": "Ukrainian", "en": "English"}


class AssistantService:
    def __init__(self, db: Database) -> None:
        self.zones = ZoneRepository(db)
        self.alerts = AlertRepository(db)
        self.irrigation = IrrigationService(db)

    def advise(self, zone_id: ObjectId, locale: str) -> AssistantAnswer:
        zone = self.zones.get_or_raise(zone_id)
        recommendation = self.irrigation.recommend(zone_id, locale)
        state = recommendation.state
        draft = self._draft(zone, state)
        runs = self.irrigation.efficiency(zone_id, HISTORY_DAYS)
        open_alerts = self.alerts.find({"zoneId": zone_id, "acknowledged": False})
        facts = {
            "zone": zone["name"],
            "soil": zone["soil"],
            "areaM2": zone["areaM2"],
            "targetRange": zone["moisture"],
            "state": state.model_dump(exclude={"zoneId"}),
            "recommendation": recommendation.reason,
            "runs": len(runs),
            "runsOffPlan": sum(1 for row in runs if not row.withinTolerance),
            "alerts": [alert["code"] for alert in open_alerts],
            "draft": draft.model_dump() if draft else None,
        }
        explanation = self._ask_model(facts, locale)
        source = "llm"
        if explanation is None:
            explanation, source = self._explain_with_rules(facts, locale), "rules"
        return AssistantAnswer(
            source=source, explanation=explanation, draft=draft, alerts=len(open_alerts)
        )

    @staticmethod
    def _draft(zone: dict, state: ZoneState) -> ScheduleDraftOut | None:
        if state.trendPerHour is None:
            return None
        loss = daily_loss_liters(zone["areaM2"], zone["rootDepthM"], state.trendPerHour)
        limits = zone["limits"]
        draft = draft_schedule(
            loss, zone["nominalFlowLpm"], limits["maxLiters"], limits["maxMinutes"]
        )
        return ScheduleDraftOut(**draft.__dict__) if draft else None

    @staticmethod
    def _ask_model(facts: dict, locale: str) -> str | None:
        """Call the Messages API; ``None`` means fall back to templates."""
        settings = get_settings()
        if not settings.llm_api_key:
            return None
        prompt = (
            f"You help an irrigation operator. Using only these facts, explain in "
            f"{LANGUAGE_NAMES[locale]} in at most 5 sentences whether the zone needs "
            f"attention and why, and comment on the draft schedule. Do not invent numbers "
            f"and do not give fertilizer or plant disease advice.\n"
            f"{json.dumps(facts, ensure_ascii=False, default=str)}"
        )
        try:
            response = httpx.post(
                settings.llm_url,
                headers={
                    "x-api-key": settings.llm_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": settings.llm_model,
                    "max_tokens": 500,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=LLM_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            blocks = response.json()["content"]
            text = "".join(block.get("text", "") for block in blocks).strip()
            return text or None
        except (httpx.HTTPError, KeyError, ValueError) as error:
            logger.warning("Language model is unavailable, using templates: %s", error)
            return None

    @staticmethod
    def _explain_with_rules(facts: dict, locale: str) -> str:
        """Readable summary assembled from localized sentences."""
        state = facts["state"]
        parts = [facts["recommendation"]]
        if state["trendPerHour"] is not None:
            parts.append(translate("asst_trend", locale, rate=abs(state["trendPerHour"])))
        if state["hoursToLowerBound"]:
            parts.append(translate("asst_forecast", locale, hours=state["hoursToLowerBound"]))
        if facts["runs"]:
            parts.append(
                translate("asst_runs", locale, runs=facts["runs"], off=facts["runsOffPlan"])
            )
        if facts["alerts"]:
            codes = ", ".join(translate(f"alert_name_{code}", locale) for code in facts["alerts"])
            parts.append(translate("asst_alerts", locale, alerts=codes))
        draft = facts["draft"]
        if draft:
            parts.append(
                translate(
                    "asst_draft",
                    locale,
                    runs=len(draft["days"]),
                    liters=draft["planLiters"],
                    minutes=draft["planMinutes"],
                    loss=draft["dailyLossLiters"],
                )
            )
        return " ".join(parts)
