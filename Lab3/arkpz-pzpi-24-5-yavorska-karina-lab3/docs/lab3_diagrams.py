"""Lab 3 diagrams: activity diagrams of the business logic and of a restore,
sequence diagrams of a scheduled watering and of a backup restore.

Usage: ``python docs/lab3_diagrams.py`` → PNG files next to this script.
"""

from pathlib import Path

from uml import Sequence, action, bar, canvas, decision, end, flow, save, start

OUT = Path(__file__).resolve().parent


def watering_decision_activity() -> None:
    fig, ax = canvas(13, 16.5)
    x, side, route = 5.5, 10.2, 12.4
    s_bottom, _ = start(ax, x, 16.0)
    a1 = action(ax, x, 15.2, "Отримати вимірювання вологості зони\nза період аналізу (MongoDB)")
    d1 = decision(ax, x, 14.2, "є вимірювання?")
    nodata = action(ax, side, 14.2, "Рішення «немає даних»", width=3.4)
    a2 = action(ax, x, 13.2, "Фільтр Гампеля: замінити викиди\nлокальною медіаною")
    a3 = action(ax, x, 12.2, "Згладити рядок EMA (2):\nsₖ = α·xₖ + (1 − α)·sₖ₋₁")
    fork = bar(ax, x, 11.35, width=6.4)
    a4 = action(ax, 3.0, 10.45, "Тренд за МНК після останнього\nполиву, години до θmin", width=4.2)
    a5 = action(
        ax, 8.1, 10.45, "V = A·d·(θц − θ)·10, обмежити\nлімітами зони, t = ⌈V / Q⌉", width=4.2
    )
    join = bar(ax, x, 9.55, width=6.4)
    d2 = decision(ax, x, 8.65, "θ < θmin або межа\nменш ніж за 1 год?")
    skip = action(ax, side, 7.75, "Рішення «пропустити»,\nзаписати причину", width=3.4)
    a6 = action(
        ax, x, 7.6, "Сформувати команду auto або scheduled\nз об'ємом V і тривалістю t", width=4.4
    )
    a7 = action(
        ax,
        x,
        6.55,
        "Перевірити правила допуску: зона, ліміти,\nзайнятість зони й насоса, рівень води",
        width=4.8,
    )
    d3 = decision(ax, x, 5.55, "правило порушено?")
    reject = action(
        ax, side, 4.65, "Зберегти команду rejected\nз кодом і текстом причини", width=3.4
    )
    a8 = action(ax, x, 4.5, "Зберегти команду pending,\nдодати запис у журнал", width=4.0)
    a9 = action(
        ax, x, 3.5, "Видати команду пристрою під час\nопитування (pending → sent)", width=4.4
    )
    end_top = end(ax, x, 2.4)

    flow(ax, [s_bottom, a1["top"]])
    flow(ax, [a1["bottom"], d1["top"]])
    flow(ax, [d1["right"], nodata["left"]], "ні", label_offset=(-0.2, 0.08))
    flow(ax, [d1["bottom"], a2["top"]], "так")
    flow(ax, [a2["bottom"], a3["top"]])
    flow(ax, [a3["bottom"], fork["top"]])
    flow(ax, [(3.0, 11.3), a4["top"]])
    flow(ax, [(8.1, 11.3), a5["top"]])
    flow(ax, [a4["bottom"], (3.0, 9.6)])
    flow(ax, [a5["bottom"], (8.1, 9.6)])
    flow(ax, [join["bottom"], d2["top"]])
    flow(ax, [d2["right"], (side, 8.65), skip["top"]], "ні", label_offset=(0.1, 0.08))
    flow(ax, [d2["bottom"], a6["top"]], "так")
    flow(ax, [a6["bottom"], a7["top"]])
    flow(ax, [a7["bottom"], d3["top"]])
    flow(ax, [d3["right"], (side, 5.55), reject["top"]], "так", label_offset=(0.1, 0.08))
    flow(ax, [d3["bottom"], a8["top"]], "ні")
    flow(ax, [a8["bottom"], a9["top"]])
    flow(ax, [a9["bottom"], end_top])
    for node in (nodata, skip, reject):
        flow(ax, [node["right"], (route, node["right"][1]), (route, 2.4), (x + 0.22, 2.4)])
    save(fig, OUT / "activity-watering-decision.png")


def restore_activity() -> None:
    fig, ax = canvas(11, 12.5)
    x, side = 4.6, 8.9
    s_bottom, _ = start(ax, x, 12.0)
    a1 = action(
        ax,
        x,
        11.2,
        "Адміністратор обирає резервну копію\n(POST /admin/backups/{name}/restore)",
        width=4.8,
    )
    d1 = decision(ax, x, 10.2, "назва відповідає шаблону\nі файл існує?")
    e400 = action(ax, side, 10.2, "Відповідь 400 або 404", width=3.0)
    a2 = action(
        ax, x, 9.2, "Прочитати заголовок і всі документи\nз gzip-файлу Extended JSON", width=4.8
    )
    d2 = decision(ax, x, 8.2, "формат, версія й кількість\nдокументів збігаються?")
    e422 = action(ax, side, 8.2, "Відповідь 422,\nдані не змінено", width=3.0)
    a3 = action(ax, x, 7.2, "Видалити колекції, наявні в копії", width=4.4)
    a4 = action(
        ax, x, 6.2, "init_database: створити колекції\nз $jsonSchema та індексами", width=4.4
    )
    a5 = action(ax, x, 5.2, "insert_many для кожної колекції", width=4.4)
    a6 = action(ax, x, 4.2, "Записати дію backup.restore\nу журнал аудиту", width=4.4)
    a7 = action(ax, x, 3.2, "Повернути кількість відновлених\nдокументів за колекціями", width=4.4)
    end_top = end(ax, x, 2.2)
    flow(ax, [s_bottom, a1["top"]])
    flow(ax, [a1["bottom"], d1["top"]])
    flow(ax, [d1["right"], e400["left"]], "ні", label_offset=(-0.1, 0.08))
    flow(ax, [d1["bottom"], a2["top"]], "так")
    flow(ax, [a2["bottom"], d2["top"]])
    flow(ax, [d2["right"], e422["left"]], "ні", label_offset=(-0.1, 0.08))
    flow(ax, [d2["bottom"], a3["top"]], "так")
    for upper, lower in ((a3, a4), (a4, a5), (a5, a6), (a6, a7)):
        flow(ax, [upper["bottom"], lower["top"]])
    flow(ax, [a7["bottom"], end_top])
    for node in (e400, e422):
        flow(ax, [node["right"], (10.7, node["right"][1]), (10.7, 2.2), (x + 0.22, 2.2)])
    save(fig, OUT / "activity-restore.png")


def scheduled_watering_sequence() -> None:
    fig, ax = canvas(20, 14)
    seq = Sequence(
        ax,
        [
            ("loop", "Фоновий цикл"),
            ("sched", "SchedulerService"),
            ("irr", "IrrigationService"),
            ("wat", "WateringService"),
            ("db", "MongoDB"),
            ("api", "DeviceService\n(REST API)"),
            ("esp", "IoT-вузол ESP32"),
        ],
        top=13.4,
        bottom=0.6,
        x0=1.4,
        step=2.9,
    )
    y = 12.6
    seq.message("loop", "sched", y, "run_due(now)")
    seq.activation("sched", y, 5.6)
    seq.message("sched", "db", y - 0.5, "find(schedules, active = true)")
    seq.message("db", "sched", y - 0.95, "розклади", reply=True)
    seq.message("sched", "sched", y - 1.3, "local_slot(now, timezone)")
    seq.message("sched", "irr", y - 2.1, "zone_state(zone, now)")
    seq.activation("irr", y - 2.1, y - 3.9)
    seq.message("irr", "db", y - 2.55, "aggregate(readings: зона, вологість)")
    seq.message("db", "irr", y - 3.0, "часовий ряд", reply=True)
    seq.message("irr", "irr", y - 3.25, "Гампель, EMA, V, t")
    seq.message("irr", "sched", y - 3.9, "ZoneState(θ, V, t)", reply=True)
    seq.frame("alt", 3.7, 15.6, y - 4.2, y - 7.2, "[V = 0]")
    seq.message("sched", "wat", y - 4.7, "record_skip(skip_soil_moist)")
    seq.message("wat", "db", y - 5.1, "insert(rejected, «skipped»)")
    seq.divider(3.7, 15.6, y - 5.4, "[V > 0]")
    seq.message("sched", "wat", y - 5.9, "create_command(V, t, slot)")
    seq.activation("wat", y - 5.9, y - 7.0)
    seq.message("wat", "db", y - 6.3, "рівень води, активні команди")
    seq.message("wat", "wat", y - 6.45, "check_command()")
    seq.message("wat", "db", y - 7.0, "insert(pending, slot)")
    seq.message("esp", "api", y - 7.8, "GET /device/poll")
    seq.activation("api", y - 7.8, y - 8.8)
    seq.message("api", "db", y - 8.25, "pending → sent")
    seq.message("api", "esp", y - 8.8, "start: commandId, канал, V, t", reply=True)
    seq.activation("esp", y - 8.8, y - 11.2)
    seq.message("esp", "esp", y - 9.1, "перевірка рівня, полив")
    seq.message("esp", "api", y - 9.9, "POST ack, usedLiters")
    seq.message("api", "db", y - 10.4, "running, done + log")
    seq.message("api", "esp", y - 11.0, "200 OK", reply=True)
    save(fig, OUT / "sequence-scheduled-watering.png")


def anomaly_sequence() -> None:
    fig, ax = canvas(16, 9.5)
    seq = Sequence(
        ax,
        [
            ("op", "Оператор"),
            ("api", "REST API\n/alerts/analyze"),
            ("svc", "AnomalyService"),
            ("math", "analytics.anomalies"),
            ("db", "MongoDB"),
        ],
        top=9.0,
        bottom=1.7,
        x0=1.4,
        step=3.2,
    )
    y = 8.2
    seq.message("op", "api", y, "POST /alerts/analyze?hours=24")
    seq.activation("api", y, y - 5.9)
    seq.message("api", "svc", y - 0.5, "analyze(24)")
    seq.activation("svc", y - 0.5, y - 5.3)
    seq.frame("loop", 4.4, 15.6, y - 0.8, y - 4.8, "[кожна активна зона]")
    seq.message("svc", "db", y - 1.3, "поливи, витрата, вологість")
    seq.message("db", "svc", y - 1.75, "документи й часові ряди", reply=True)
    seq.message("svc", "math", y - 2.3, "detect_leak, detect_stuck_sensor")
    seq.message("svc", "math", y - 2.9, "detect_clog, detect_sensor_fault")
    seq.message("math", "svc", y - 3.4, "Anomaly(code, severity, params)", reply=True)
    seq.message("svc", "db", y - 4.0, "update_one(key, $setOnInsert, upsert)")
    seq.message("db", "svc", y - 4.5, "upserted_id: нове чи повторне", reply=True)
    seq.message("svc", "api", y - 5.3, "AnalysisResult(found, new)", reply=True)
    seq.message("api", "op", y - 5.9, "200 OK, JSON", reply=True)
    save(fig, OUT / "sequence-anomalies.png")


if __name__ == "__main__":
    watering_decision_activity()
    restore_activity()
    scheduled_watering_sequence()
    anomaly_sequence()
