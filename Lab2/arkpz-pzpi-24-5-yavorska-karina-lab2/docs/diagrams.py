"""Draw the Lab 2 diagrams: use cases, ER model and database structure.

Usage: ``python docs/diagrams.py`` → PNG files next to this script.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyArrowPatch, Rectangle

OUT = Path(__file__).resolve().parent
FONT = "DejaVu Sans"
plt.rcParams["font.family"] = FONT


def _canvas(width: float, height: float):
    fig, ax = plt.subplots(figsize=(width, height))
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis("off")
    return fig, ax


def _save(fig, name: str) -> None:
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(OUT / name)


# ------------------------------------------------------------------ use cases


def _actor(ax, x: float, y: float, name: str) -> None:
    ax.add_patch(plt.Circle((x, y + 0.55), 0.13, fill=False, lw=1.4))
    ax.plot([x, x], [y + 0.42, y + 0.05], color="black", lw=1.4)
    ax.plot([x - 0.25, x + 0.25], [y + 0.3, y + 0.3], color="black", lw=1.4)
    ax.plot([x, x - 0.2], [y + 0.05, y - 0.25], color="black", lw=1.4)
    ax.plot([x, x + 0.2], [y + 0.05, y - 0.25], color="black", lw=1.4)
    ax.text(x, y - 0.45, name, ha="center", va="top", fontsize=10)


def _use_case(ax, x: float, y: float, text: str, width: float = 3.6) -> tuple[float, float]:
    ax.add_patch(Ellipse((x, y), width, 0.62, fill=True, fc="white", ec="black", lw=1.1))
    ax.text(x, y, text, ha="center", va="center", fontsize=8.6)
    return x, y


def _link(ax, start, end, style: str = "-", label: str | None = None, dashed: bool = False):
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle=style,
        mutation_scale=12,
        lw=0.9,
        linestyle="--" if dashed else "-",
        color="black",
        shrinkA=4,
        shrinkB=4,
    )
    ax.add_patch(arrow)
    if label:
        mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
        ax.text(mx, my + 0.08, label, ha="center", fontsize=7.5, style="italic")


def use_case_diagram() -> None:
    fig, ax = _canvas(17, 12.5)
    ax.add_patch(Rectangle((3.0, 0.4), 10.6, 11.6, fill=False, lw=1.3))
    ax.text(8.3, 11.75, "Серверна частина AquaZone", ha="center", fontsize=11, weight="bold")

    actors = {
        "viewer": (1.2, 10.2, "Спостерігач"),
        "tech": (1.2, 7.4, "Технік"),
        "operator": (1.2, 4.6, "Оператор"),
        "admin": (1.2, 1.6, "Адміністратор"),
        "device": (15.8, 4.6, "IoT-пристрій\n(ESP32)"),
    }
    for x, y, name in actors.values():
        _actor(ax, x, y, name)
    # Generalization: every role can do what the less privileged role can.
    for child, parent in (("tech", "viewer"), ("operator", "tech"), ("admin", "operator")):
        cx, cy, _ = actors[child]
        px, py, _ = actors[parent]
        _link(ax, (cx, cy + 0.75), (px, py - 0.9), style="-|>")

    left, right = 6.0, 10.8
    cases = {
        "login": _use_case(ax, left, 11.0, "Увійти, зареєструватися"),
        "view_zones": _use_case(ax, left, 10.1, "Переглядати зони й графіки"),
        "journal": _use_case(ax, left, 9.2, "Переглядати журнал поливів"),
        "reports": _use_case(ax, left, 8.3, "Переглядати звіти план і факт"),
        "sensors": _use_case(ax, left, 7.1, "Додавати й видаляти датчики"),
        "devices_view": _use_case(ax, left, 6.2, "Переглядати пристрої"),
        "zones": _use_case(ax, left, 5.0, "Керувати зонами й лімітами"),
        "schedules": _use_case(ax, left, 4.1, "Керувати графіками поливу"),
        "command": _use_case(ax, left, 3.2, "Створити команду поливу"),
        "stop": _use_case(ax, left, 2.3, "Скасувати або зупинити полив"),
        "users": _use_case(ax, left, 1.5, "Керувати користувачами"),
        "register": _use_case(ax, left, 0.85, "Зареєструвати пристрій, видати токен"),
        "rules": _use_case(ax, right, 3.2, "Перевірити правила безпеки", 3.4),
        "bind": _use_case(ax, right, 5.0, "Прив'язати зону до каналу", 3.4),
        "telemetry": _use_case(ax, right + 1.0, 8.0, "Надіслати пакет телеметрії", 3.6),
        "poll": _use_case(ax, right + 1.0, 7.0, "Отримати команди", 3.6),
        "ack": _use_case(ax, right + 1.0, 6.0, "Підтвердити виконання команди", 3.6),
    }
    role_cases = {
        "viewer": ["login", "view_zones", "journal", "reports"],
        "tech": ["sensors", "devices_view"],
        "operator": ["zones", "schedules", "command", "stop"],
        "admin": ["users", "register"],
        "device": ["telemetry", "poll", "ack"],
    }
    for role, names in role_cases.items():
        ax_x, ax_y, _ = actors[role]
        anchor = (ax_x + (0.35 if role != "device" else -0.35), ax_y + 0.3)
        for name in names:
            cx, cy = cases[name]
            half = 1.8 if role != "device" else -1.8
            _link(ax, anchor, (cx - half, cy))
    _link(ax, (left + 1.8, 3.2), (right - 1.7, 3.2), style="->", label="«include»", dashed=True)
    _link(ax, (right - 1.7, 5.0), (left + 1.8, 5.0), style="->", label="«extend»", dashed=True)
    _save(fig, "use-case-server.png")


# ------------------------------------------------------------------ ER model


def _entity(ax, x: float, y: float, title: str, attributes: list[str], width: float = 3.4):
    """Entity box with title and attributes; returns its centre and size."""
    height = 0.42 + 0.3 * len(attributes)
    ax.add_patch(Rectangle((x, y - height), width, height, fc="white", ec="black", lw=1.2))
    ax.add_patch(Rectangle((x, y - 0.42), width, 0.42, fc="#e8e8e8", ec="black", lw=1.2))
    ax.text(x + width / 2, y - 0.21, title, ha="center", va="center", fontsize=9.5, weight="bold")
    for index, attribute in enumerate(attributes):
        ax.text(x + 0.1, y - 0.6 - 0.3 * index, attribute, va="center", fontsize=8.2)
    return {"x": x, "y": y, "w": width, "h": height}


def _side(box: dict, side: str) -> tuple[float, float]:
    x, y, w, h = box["x"], box["y"], box["w"], box["h"]
    return {
        "left": (x, y - h / 2),
        "right": (x + w, y - h / 2),
        "top": (x + w / 2, y),
        "bottom": (x + w / 2, y - h),
    }[side]


def _relation(ax, a: dict, a_side: str, b: dict, b_side: str, label: str, card=("1", "N")):
    start, end = _side(a, a_side), _side(b, b_side)
    ax.plot([start[0], end[0]], [start[1], end[1]], color="black", lw=1)
    mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    if abs(end[0] - start[0]) > abs(end[1] - start[1]) * 2:
        my += 0.25  # label above a nearly horizontal line
    ax.text(
        mx,
        my,
        label,
        ha="center",
        va="center",
        fontsize=8,
        style="italic",
        bbox={"fc": "white", "ec": "none", "pad": 1},
    )
    for (px, py), (qx, qy), text in ((start, end, card[0]), (end, start, card[1])):
        ax.text(
            px + (qx - px) * 0.08, py + (qy - py) * 0.08 + 0.12, text, fontsize=9, weight="bold"
        )


def er_diagram() -> None:
    fig, ax = _canvas(17, 11.2)
    col_a, col_b, col_c, col_d, width = 0.2, 4.6, 9.0, 13.4, 3.2
    session = _entity(
        ax, col_a, 10.8, "Сесія", ["PK id", "FK користувач", "хеш токена", "строк дії"], width
    )
    user = _entity(
        ax,
        col_b,
        10.8,
        "Користувач",
        [
            "PK id",
            "логін (унікальний)",
            "ПІБ, email",
            "роль",
            "мова, одиниці, часовий пояс",
            "хеш пароля",
        ],
        width,
    )
    zone = _entity(
        ax,
        col_c,
        10.8,
        "Зона зрошення",
        [
            "PK id",
            "назва (унікальна)",
            "ґрунт, площа, глибина",
            "діапазон вологості",
            "ліміти об'єму й часу",
            "номінальна витрата",
            "FK пристрій, канал клапана",
            "активна",
        ],
        width,
    )
    device = _entity(
        ax,
        col_d,
        10.8,
        "Пристрій",
        [
            "PK id",
            "серійний номер",
            "назва, стан",
            "кількість каналів",
            "код датчика рівня",
            "хеш токена",
        ],
        width,
    )
    schedule = _entity(
        ax,
        col_b,
        6.6,
        "Графік поливу",
        [
            "PK id",
            "FK зона, FK автор",
            "дні тижня, час початку",
            "план: хвилини, літри",
            "активний",
        ],
        width,
    )
    sensor = _entity(
        ax,
        col_c,
        6.6,
        "Датчик",
        ["код (унікальний)", "тип: вологість, витрата, рівень", "модель, дата встановлення"],
        width,
    )
    packet = _entity(
        ax,
        col_d,
        6.6,
        "Пакет телеметрії",
        ["PK id", "FK пристрій", "ідентифікатор пакета", "час отримання, кількість"],
        width,
    )
    log = _entity(ax, col_b, 2.6, "Запис журналу", ["час, подія", "примітка, виконавець"], width)
    watering = _entity(
        ax,
        col_c,
        3.4,
        "Команда поливу",
        [
            "PK id",
            "FK зона, FK пристрій",
            "тип, стан",
            "план і факт, л",
            "час створення, надсилання,",
            "запуску, завершення",
            "причина відхилення",
        ],
        width,
    )
    reading = _entity(
        ax,
        col_d,
        3.4,
        "Вимірювання",
        ["час", "FK пристрій, FK зона", "код і тип датчика", "значення"],
        width,
    )

    _relation(ax, user, "left", session, "right", "відкриває")
    _relation(ax, user, "bottom", schedule, "top", "створює")
    _relation(ax, zone, "bottom", sensor, "top", "містить")
    _relation(ax, device, "left", zone, "right", "керує клапаном", card=("1", "0..N"))
    _relation(ax, zone, "left", schedule, "right", "має")
    _relation(ax, schedule, "bottom", watering, "top", "породжує", card=("0..1", "N"))
    _relation(ax, watering, "left", log, "right", "фіксує")
    _relation(ax, device, "bottom", packet, "top", "надсилає")
    _relation(ax, packet, "bottom", reading, "top", "містить")
    _relation(ax, watering, "right", device, "left", "виконує", card=("N", "1"))
    ax.text(0.2, 0.3, "PK – первинний ключ, FK – посилання на інший документ", fontsize=8.5)
    _save(fig, "er-diagram.png")


# ------------------------------------------------------------------ DB structure


COLLECTIONS = {
    "users": (
        0.3,
        11.6,
        [
            "_id: ObjectId",
            "username: string (unique)",
            "fullName: string",
            "email: string",
            "role: enum",
            "passwordHash: string",
            "locale: enum uk|en",
            "units: enum",
            "timezone: string",
            "createdAt: date",
        ],
    ),
    "sessions": (
        0.3,
        7.6,
        [
            "_id: ObjectId",
            "userId: ObjectId → users",
            "tokenHash: string (unique)",
            "createdAt: date",
            "expiresAt: date (TTL)",
        ],
    ),
    "devices": (
        12.8,
        11.6,
        [
            "_id: ObjectId",
            "serial: string (unique)",
            "name: string",
            "status: enum",
            "tokenHash: string (unique)",
            "valveChannels: int",
            "levelSensorCode: string",
            "firmware: string",
            "lastSeenAt: date",
            "createdAt: date",
        ],
    ),
    "zones": (
        6.3,
        11.6,
        [
            "_id: ObjectId",
            "name: string (unique)",
            "description: string",
            "soil: enum",
            "areaM2, rootDepthM: number",
            "moisture: {min, max}",
            "limits: {maxLiters, maxMinutes}",
            "nominalFlowLpm: number",
            "sensors: [{code, type, model,",
            "    installedAt, calibratedAt}]",
            "deviceId: ObjectId → devices",
            "valveChannel: int",
            "timezone: string",
            "active: bool",
            "createdAt: date",
        ],
    ),
    "schedules": (
        0.3,
        5.3,
        [
            "_id: ObjectId",
            "zoneId: ObjectId → zones",
            "name: string",
            "days: [int 0..6]",
            'startTime: "HH:MM"',
            "planMinutes: int",
            "planLiters: number",
            "active: bool",
            "createdBy: ObjectId → users",
        ],
    ),
    "waterings": (
        6.3,
        6.3,
        [
            "_id: ObjectId",
            "zoneId: ObjectId → zones",
            "deviceId: ObjectId → devices",
            "scheduleId: ObjectId → schedules",
            "type: enum",
            "status: enum",
            "createdBy: ObjectId → users",
            "planLiters, planMinutes",
            "usedLiters: number",
            "createdAt, sentAt, startedAt,",
            "    finishedAt: date",
            "stopRequested: bool",
            "reasonCode, reason: string",
            "log: [{at, event, note, actor}]",
        ],
    ),
    "readings (time series)": (
        12.8,
        7.6,
        [
            "time: date (timeField)",
            "meta: {deviceId, zoneId,",
            "    code, type} (metaField)",
            "value: number",
        ],
    ),
    "telemetry_packets": (
        12.8,
        5.3,
        [
            "_id: ObjectId",
            "deviceId: ObjectId → devices",
            "packetId: string",
            "receivedAt: date (TTL 7 днів)",
            "count: int",
            "unique(deviceId, packetId)",
        ],
    ),
}


def db_structure_diagram() -> None:
    fig, ax = _canvas(17.6, 12)
    for name, (x, y, fields) in COLLECTIONS.items():
        _entity(ax, x, y, name, fields, width=4.3 if name != "zones" else 5.0)
    notes = [
        "Валідація кожної колекції: $jsonSchema (типи, обов'язкові поля, enum, діапазони).",
        "Індекси: унікальні username, serial, name зони, sensors.code, (deviceId, valveChannel);",
        "складені (zoneId, createdAt), (deviceId, status); TTL для sessions і telemetry_packets.",
    ]
    for index, note in enumerate(notes):
        ax.text(0.3, 1.0 - 0.32 * index, note, fontsize=8.8)
    _save(fig, "db-structure.png")


if __name__ == "__main__":
    use_case_diagram()
    er_diagram()
    db_structure_diagram()
