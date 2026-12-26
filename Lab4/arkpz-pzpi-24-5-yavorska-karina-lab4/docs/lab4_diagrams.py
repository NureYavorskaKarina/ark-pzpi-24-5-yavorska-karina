"""Lab 4 diagrams: use cases and activities of the IoT client (ESP32 node).

Usage: ``python docs/lab4_diagrams.py`` → PNG files next to this script.
"""

from pathlib import Path

from matplotlib.patches import Rectangle
from uml import (
    action,
    actor,
    association,
    canvas,
    decision,
    dependency,
    end,
    flow,
    save,
    start,
    use_case,
)

OUT = Path(__file__).resolve().parent


def use_cases() -> None:
    fig, ax = canvas(19, 13)
    ax.add_patch(Rectangle((3.2, 2.4), 12.6, 10.1, fill=False, lw=1.3))
    ax.text(9.5, 12.15, "IoT-вузол AquaZone (ESP32)", ha="center", fontsize=11, weight="bold")
    left, center, right = 5.3, 9.2, 13.4
    uc = {
        "measure": use_case(ax, center, 11.4, "Вимірювати вологість, рівень і витрату", width=4.8),
        "process": use_case(ax, center, 10.4, "Калібрувати й згладжувати вимірювання", width=4.8),
        "auto": use_case(ax, right, 9.3, "Поливати автономно без зв’язку", width=4.4),
        "send": use_case(ax, right, 8.2, "Буферизувати й надсилати\nтелеметрію", width=4.4, height=0.8),
        "poll": use_case(ax, right, 7.1, "Отримувати команди поливу", width=4.4),
        "ack": use_case(ax, right, 6.1, "Підтверджувати виконання\nкоманди", width=4.4, height=0.8),
        "stop": use_case(ax, right, 5.0, "Зупиняти полив за запитом\nсервера", width=4.4, height=0.8),
        "run": use_case(ax, center, 7.4, "Виконувати полив", width=3.4),
        "safety": use_case(ax, center, 6.0, "Контролювати рівень\nводи й потік", width=3.4, height=0.8),
        "button": use_case(ax, left, 8.6, "Аварійно зупинити\nкнопкою", width=3.4, height=0.8),
        "config": use_case(ax, left, 5.0, "Налаштовувати параметри\n(Serial, BLE)", width=3.6, height=0.8),
        "calib": use_case(ax, left, 3.3, "Калібрувати датчик\nвологості", width=3.4, height=0.8),
        "test": use_case(ax, center, 3.3, "Перевіряти клапан\nлокально", width=3.4, height=0.8),
    }
    actor(ax, 1.4, 6.0, "Технік\n(мобільний\nзастосунок)")
    actor(ax, 17.7, 6.6, "Сервер\nAquaZone")
    actor(ax, 17.7, 10.4, "Таймер")
    tech = (1.7, 6.2)
    for key in ("button", "config", "calib"):
        association(ax, tech, uc[key]["left"])
    server = (17.4, 6.8)
    for key in ("send", "poll", "ack", "stop"):
        association(ax, server, uc[key]["right"])
    timer = (17.4, 10.6)
    association(ax, timer, uc["measure"]["right"])
    association(ax, timer, uc["auto"]["right"])
    dependency(ax, uc["measure"]["bottom"], uc["process"]["top"], "«include»")
    dependency(ax, uc["run"]["bottom"], uc["safety"]["top"], "«include»")
    dependency(ax, uc["auto"]["left"], uc["run"]["top"], "«include»")
    dependency(ax, uc["calib"]["top"], uc["config"]["bottom"], "«extend»")
    dependency(ax, uc["test"]["left"], (left + 1.4, 4.65), "«extend»")
    dependency(ax, uc["button"]["right"], uc["run"]["left"], "«extend»")
    save(fig, OUT / "use-case-iot.png")


def main_loop_activity() -> None:
    fig, ax = canvas(14, 17.5)
    x, side, route = 5.6, 10.6, 13.3
    s_bottom, _ = start(ax, x, 17.1)
    a0 = action(ax, x, 16.35, "Прочитати налаштування з NVS, підключити Wi-Fi,\nзапустити BLE і NTP", width=5.0)
    a1 = action(ax, x, 15.3, "Забрати імпульси витратомірів з переривань,\nперевірити кнопку зупинки", width=5.0)
    d1 = decision(ax, x, 14.3, "минув інтервал вимірювання?")
    m1 = action(ax, side, 14.3, "Медіана 5 зчитувань АЦП, калібрування\nθ = (Rсух − R)/(Rсух − Rвол)·100,\nEMA; рівень бака з ультразвуку", width=4.6, height=1.0)
    d2 = decision(ax, side, 12.9, "офлайн довше порогу\nі θ < θmin?")
    m2 = action(ax, side, 11.75, "Автономний полив: V = A·d·(θц − θ)·10,\nобмежити лімітами, t = ⌈V/Q⌉", width=4.6, height=0.8)
    a2 = action(ax, x, 10.6, "Оновити автомат поливу: зупинка, рівень,\nоб’єм, граничний час, відсутність потоку", width=5.0)
    d3 = decision(ax, x, 9.6, "минув інтервал звіту?")
    r1 = action(ax, side, 9.6, "Додати вимірювання в кільцевий буфер,\nнадіслати пакет з packetId", width=4.6)
    d4 = decision(ax, side, 8.5, "сервер відповів?")
    r2 = action(ax, side, 7.45, "Залишити пакет у буфері,\nповторити з тим самим packetId", width=4.6)
    r3 = action(ax, route - 0.05, 6.35, "Видалити\nпакет з буфера", width=2.2, height=0.7)
    d5 = decision(ax, x, 6.35, "минув інтервал опитування?")
    p1 = action(ax, x, 5.25, "Доставити чергу підтверджень і звітів,\nGET /device/commands", width=5.0)
    p2 = action(ax, x, 4.25, "Синхронізувати час, виконати запити stop,\nзапустити команду start", width=5.0)
    a3 = action(ax, x, 3.2, "Подати сигнали на клапани й насос", width=5.0)
    d6 = decision(ax, x, 2.3, "")
    end_top = end(ax, 1.0, 2.3)

    flow(ax, [s_bottom, a0["top"]])
    flow(ax, [a0["bottom"], a1["top"]])
    flow(ax, [a1["bottom"], d1["top"]])
    flow(ax, [d1["right"], m1["left"]], "так", label_offset=(-0.3, 0.08))
    flow(ax, [m1["bottom"], d2["top"]])
    flow(ax, [d2["bottom"], m2["top"]], "так")
    flow(ax, [d2["right"], (route, 12.9), (route, 11.0), (x, 11.0), a2["top"]], "ні", label_offset=(0.05, 0.08))
    flow(ax, [m2["bottom"], (side, 11.0), (x, 11.0), a2["top"]])
    flow(ax, [d1["bottom"], a2["top"]], "ні")
    flow(ax, [a2["bottom"], d3["top"]])
    flow(ax, [d3["right"], r1["left"]], "так", label_offset=(-0.3, 0.08))
    flow(ax, [r1["bottom"], d4["top"]])
    flow(ax, [d4["bottom"], r2["top"]], "ні")
    flow(ax, [d4["right"], (route - 0.05, 8.5), r3["top"]], "так", label_offset=(0.05, 0.08))
    flow(ax, [r2["left"], (x + 0.6, 7.45), (x + 0.6, 6.85)])
    flow(ax, [r3["left"], d5["right"]])
    flow(ax, [d3["bottom"], d5["top"]], "ні")
    flow(ax, [d5["bottom"], p1["top"]], "так")
    flow(ax, [p1["bottom"], p2["top"]])
    flow(ax, [p2["bottom"], a3["top"]])
    flow(ax, [d5["left"], (2.4, 6.35), (2.4, 3.2), a3["left"]], "ні", label_offset=(-0.4, 0.08))
    flow(ax, [a3["bottom"], d6["top"]])
    flow(ax, [d6["left"], (1.22, 2.3)], "перезапуск", label_offset=(-0.9, 0.1))
    flow(ax, [d6["bottom"], (x, 1.5), (0.4, 1.5), (0.4, 15.3), (x - 2.5, 15.3)], "наступний\nпрохід", label_at=1, label_offset=(-1.5, 0.1))
    save(fig, OUT / "activity-iot-loop.png")


def run_activity() -> None:
    fig, ax = canvas(12.5, 13.5)
    x, side, route = 4.8, 9.4, 11.9
    s_bottom, _ = start(ax, x, 13.1)
    a1 = action(ax, x, 12.35, "Отримати команду: канал, V, t\n(від сервера або автономно)", width=4.6)
    d1 = decision(ax, x, 11.35, "канал існує, план > 0,\nрівень відомий і ≥ мінімуму?")
    f1 = action(ax, side, 11.35, "Стан Failed, підтвердження\nfailed з причиною", width=3.6)
    a2 = action(ax, x, 10.35, "Обнулити лічильник об’єму, відкрити\nклапан і ввімкнути насос; ack started", width=4.8)
    a3 = action(ax, x, 9.3, "Оновити вимірювання: рівень,\nоб’єм за імпульсами, витрата", width=4.6)
    d2 = decision(ax, x, 8.3, "запит зупинки або кнопка?")
    o2 = action(ax, side, 8.3, "Stopped", width=2.4)
    d3 = decision(ax, x, 7.2, "рівень < мінімуму\nабо невідомий?")
    o3 = action(ax, side, 7.2, "Failed: low_level", width=2.8)
    d4 = decision(ax, x, 6.1, "об’єм ≥ V?")
    o4 = action(ax, side, 6.1, "Finished", width=2.4)
    d5 = decision(ax, x, 5.0, "час ≥ min(t·1,2; tmax)?")
    o5 = action(ax, side, 5.0, "Finished: time_limit", width=3.0)
    d6 = decision(ax, x, 3.9, "минуло 30 с і\nвитрата < 0,5 л/хв?")
    o6 = action(ax, side, 3.9, "Failed: no_flow", width=2.8)
    a4 = action(ax, side, 2.6, "Закрити клапан, вимкнути насос,\nнадіслати ack з usedLiters", width=4.4)
    end_top = end(ax, side, 1.5)
    flow(ax, [s_bottom, a1["top"]])
    flow(ax, [a1["bottom"], d1["top"]])
    flow(ax, [d1["right"], f1["left"]], "ні", label_offset=(-0.1, 0.08))
    flow(ax, [d1["bottom"], a2["top"]], "так")
    flow(ax, [a2["bottom"], a3["top"]])
    flow(ax, [a3["bottom"], d2["top"]])
    for diamond, outcome in ((d2, o2), (d3, o3), (d4, o4), (d5, o5), (d6, o6)):
        flow(ax, [diamond["right"], outcome["left"]], "так", label_offset=(-0.2, 0.08))
        flow(ax, [outcome["right"], (route, outcome["right"][1]), (route, 2.6), a4["right"]])
    flow(ax, [d2["bottom"], d3["top"]], "ні")
    flow(ax, [d3["bottom"], d4["top"]], "ні")
    flow(ax, [d4["bottom"], d5["top"]], "ні")
    flow(ax, [d5["bottom"], d6["top"]], "ні")
    flow(ax, [d6["left"], (1.2, 3.9), (1.2, 9.3), a3["left"]], "ні", label_offset=(-0.4, 0.08))
    flow(ax, [f1["right"], (route, 11.35), (route, 1.5), (side + 0.22, 1.5)])
    flow(ax, [a4["bottom"], end_top])
    save(fig, OUT / "activity-iot-run.png")


if __name__ == "__main__":
    use_cases()
    main_loop_activity()
    run_activity()
