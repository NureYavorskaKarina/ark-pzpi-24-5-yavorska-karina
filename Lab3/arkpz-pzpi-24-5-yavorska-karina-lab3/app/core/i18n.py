"""Localization of server messages (Ukrainian and English).

Every error has a stable code. Clients may rely on the code and show the
localized ``message`` that is chosen from the ``Accept-Language`` header.
"""

from app.core.config import get_settings

SUPPORTED_LOCALES = ("uk", "en")

MESSAGES: dict[str, dict[str, str]] = {
    "not_found": {"uk": "Об'єкт «{entity}» не знайдено", "en": "{entity} not found"},
    "invalid_id": {"uk": "Некоректний ідентифікатор: {value}", "en": "Invalid identifier: {value}"},
    "validation_error": {"uk": "Некоректні вхідні дані", "en": "Invalid input data"},
    "schema_violation": {
        "uk": "Документ не відповідає схемі колекції",
        "en": "The document does not match the collection schema",
    },
    "database_error": {"uk": "Помилка роботи з базою даних", "en": "Database error"},
    "internal_error": {"uk": "Внутрішня помилка сервера", "en": "Internal server error"},
    "duplicate": {
        "uk": "Запис із таким значенням поля «{field}» уже існує",
        "en": "A record with this '{field}' already exists",
    },
    "nothing_to_update": {"uk": "Немає полів для оновлення", "en": "No fields to update"},
    "not_authenticated": {"uk": "Потрібна автентифікація", "en": "Authentication required"},
    "token_invalid": {
        "uk": "Недійсний або прострочений токен",
        "en": "Invalid or expired token",
    },
    "invalid_credentials": {
        "uk": "Неправильний логін або пароль",
        "en": "Incorrect username or password",
    },
    "device_token_invalid": {"uk": "Недійсний токен пристрою", "en": "Invalid device token"},
    "device_disabled": {"uk": "Пристрій вимкнено адміністратором", "en": "The device is disabled"},
    "forbidden": {"uk": "Недостатньо прав для цієї дії", "en": "Insufficient permissions"},
    "own_role": {"uk": "Не можна змінити власну роль", "en": "You cannot change your own role"},
    "own_account": {
        "uk": "Не можна видалити власний обліковий запис через адміністрування",
        "en": "You cannot delete your own account via administration",
    },
    "moisture_range": {
        "uk": "Нижня межа вологості має бути меншою за верхню",
        "en": "The lower moisture bound must be below the upper bound",
    },
    "exceeds_limits": {
        "uk": "План перевищує ліміти зони: {max_minutes} хв, {max_liters} л",
        "en": "The plan exceeds zone limits: {max_minutes} min, {max_liters} L",
    },
    "zone_has_history": {
        "uk": "Зона має журнал поливів, деактивуйте її замість видалення",
        "en": "The zone has watering history, deactivate it instead",
    },
    "device_has_zones": {
        "uk": "До пристрою прив'язані зони, спочатку відв'яжіть їх",
        "en": "Zones are bound to the device, unbind them first",
    },
    "sensor_exists": {
        "uk": "Датчик із кодом «{sensor}» уже існує",
        "en": "Sensor '{sensor}' already exists",
    },
    "channel_taken": {
        "uk": "Канал клапана {channel} пристрою вже зайнятий іншою зоною",
        "en": "Valve channel {channel} of the device is used by another zone",
    },
    "channel_out_of_range": {
        "uk": "Пристрій має {total} каналів, канал {channel} не існує",
        "en": "The device has {total} channels, channel {channel} does not exist",
    },
    "invalid_transition": {
        "uk": "Перехід зі стану «{src}» у «{dst}» не дозволено",
        "en": "Transition from '{src}' to '{dst}' is not allowed",
    },
    "command_not_for_device": {
        "uk": "Команда не належить цьому пристрою",
        "en": "The command does not belong to this device",
    },
    "batch_too_large": {
        "uk": "Пакет перевищує {max} вимірювань",
        "en": "The batch exceeds {max} readings",
    },
    "unknown_sensor": {
        "uk": "Датчик «{sensor}» не прив'язаний до зон цього пристрою",
        "en": "Sensor '{sensor}' is not bound to zones of this device",
    },
    # Reasons for rejecting a watering command (stored in the journal).
    "reject_zone_inactive": {"uk": "Зона неактивна", "en": "The zone is inactive"},
    "reject_no_device": {
        "uk": "До зони не прив'язано пристрій",
        "en": "No device is bound to the zone",
    },
    "reject_volume_limit": {
        "uk": "Перевищено ліміт об'єму: {value} л > {limit} л",
        "en": "Volume limit exceeded: {value} L > {limit} L",
    },
    "reject_duration_limit": {
        "uk": "Перевищено ліміт тривалості: {value} хв > {limit} хв",
        "en": "Duration limit exceeded: {value} min > {limit} min",
    },
    "reject_zone_busy": {
        "uk": "У зоні вже є незавершена команда",
        "en": "The zone already has an unfinished command",
    },
    "reject_pump_busy": {
        "uk": "Насос пристрою зайнятий поливом іншої зони",
        "en": "The device pump is busy with another zone",
    },
    "reject_no_level": {
        "uk": "Немає даних про рівень води в баку",
        "en": "No tank water level data",
    },
    "reject_level_stale": {
        "uk": "Дані рівня води застаріли: {age} хв",
        "en": "Water level data is stale: {age} min",
    },
    "reject_low_level": {
        "uk": "Низький рівень води в баку: {value} % < {limit} %",
        "en": "Low tank water level: {value} % < {limit} %",
    },
    # Recommendations of the irrigation logic.
    "rec_no_data": {
        "uk": "Немає даних вологості за період аналізу, рішення не прийнято.",
        "en": "No moisture data for the analysis period, no decision made.",
    },
    "rec_dry": {
        "uk": "Вологість {value} % нижча за нижню межу {limit} %, потрібен полив.",
        "en": "Moisture {value} % is below the lower bound {limit} %, watering is needed.",
    },
    "rec_dry_soon": {
        "uk": "Вологість досягне нижньої межі приблизно за {hours} год, полив доцільний зараз.",
        "en": "Moisture reaches the lower bound in about {hours} h, watering now is reasonable.",
    },
    "rec_moist_enough": {
        "uk": "Вологість {value} % не нижча за межу {limit} %, полив не потрібен.",
        "en": "Moisture {value} % is not below the bound {limit} %, no watering needed.",
    },
    "skip_soil_moist": {
        "uk": "Полив за розкладом пропущено: вологість {value} % уже досягла цілі {limit} %",
        "en": "Scheduled run skipped: moisture {value} % already reached the target {limit} %",
    },
    # Alerts.
    "alert_leak": {
        "uk": "Можливий витік: витрата {flow} л/хв без активного поливу",
        "en": "Possible leak: flow {flow} L/min without an active run",
    },
    "alert_clog": {
        "uk": "Можливе засмічення: середня витрата {flow} л/хв при номінальній {nominal} л/хв",
        "en": "Possible clog: mean flow {flow} L/min with nominal {nominal} L/min",
    },
    "alert_sensor_fault": {
        "uk": "Можлива несправність датчика: після {liters} л вологість зросла лише на {gain} %",
        "en": "Possible sensor fault: after {liters} L moisture rose only by {gain} %",
    },
    "alert_stuck_sensor": {
        "uk": "Датчик вологості передає незмінне значення {value} %",
        "en": "The moisture sensor reports a constant value {value} %",
    },
    "alert_name_leak": {"uk": "витік", "en": "leak"},
    "alert_name_clog": {"uk": "засмічення", "en": "clog"},
    "alert_name_sensor_fault": {"uk": "несправний датчик", "en": "faulty sensor"},
    "alert_name_stuck_sensor": {"uk": "завислий датчик", "en": "stuck sensor"},
    # Assistant sentences.
    "asst_trend": {
        "uk": "Ґрунт висихає зі швидкістю {rate} % на годину.",
        "en": "The soil dries at {rate} % per hour.",
    },
    "asst_forecast": {
        "uk": "Нижньої межі буде досягнуто приблизно за {hours} год.",
        "en": "The lower bound will be reached in about {hours} h.",
    },
    "asst_runs": {
        "uk": "За тиждень виконано поливів: {runs}, з них поза допуском плану: {off}.",
        "en": "Runs during the week: {runs}, outside the plan tolerance: {off}.",
    },
    "asst_alerts": {
        "uk": "Непідтверджені сповіщення: {alerts}; перевірте обладнання зони.",
        "en": "Unacknowledged alerts: {alerts}; check the zone equipment.",
    },
    "asst_draft": {
        "uk": "Добова втрата води близько {loss} л, тому пропонується {runs} поливів на "
        "тиждень по {liters} л і {minutes} хв.",
        "en": "Daily water loss is about {loss} L, so {runs} runs per week of {liters} L "
        "and {minutes} min are proposed.",
    },
    # Administration.
    "invalid_backup": {
        "uk": "Файл не є резервною копією AquaZone або пошкоджений",
        "en": "The file is not an AquaZone backup or is damaged",
    },
    "invalid_backup_name": {
        "uk": "Некоректна назва резервної копії: {name}",
        "en": "Invalid backup name: {name}",
    },
    "upload_too_large": {
        "uk": "Файл перевищує {max} МБ",
        "en": "The file exceeds {max} MB",
    },
    "invalid_period": {
        "uk": "Початок періоду пізніший за кінець",
        "en": "The period starts after it ends",
    },
    "cert_invalid": {
        "uk": "Сертифікат або ключ не у форматі PEM",
        "en": "The certificate or the key is not valid PEM",
    },
    "cert_key_mismatch": {
        "uk": "Закритий ключ не відповідає сертифікату",
        "en": "The private key does not match the certificate",
    },
    "cert_active": {
        "uk": "Не можна видалити активний сертифікат",
        "en": "The active certificate cannot be deleted",
    },
    "invalid_cert_name": {
        "uk": "Некоректна назва сертифіката: {name}",
        "en": "Invalid certificate name: {name}",
    },
    "last_admin": {
        "uk": "Не можна видалити єдиного адміністратора",
        "en": "The only administrator cannot be deleted",
    },
}


def negotiate_locale(accept_language: str | None) -> str:
    """Pick the first supported language from an ``Accept-Language`` header."""
    if accept_language:
        for part in accept_language.split(","):
            language = part.split(";")[0].strip().lower()[:2]
            if language in SUPPORTED_LOCALES:
                return language
    return get_settings().default_locale


def translate(code: str, locale: str, **params: object) -> str:
    """Return the localized text of ``code`` with parameters substituted."""
    variants = MESSAGES.get(code)
    if variants is None:
        return code
    template = variants.get(locale) or variants[get_settings().default_locale]
    return template.format(**params)
