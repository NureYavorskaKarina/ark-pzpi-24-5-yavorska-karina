# Лабораторна робота №4. IoT-клієнт AquaZone

Прошивка вузла зрошення на ESP32 (Arduino, C++17) і симулятор того самого вузла для ПК.
Вузол вимірює вологість ґрунту в чотирьох зонах, рівень води в баку й витрату, надсилає
телеметрію серверу з ЛР3, виконує команди поливу, сам зупиняє полив за умовами безпеки й
поливає автономно, коли сервер недоступний.

## Будова

```
firmware/
  lib/aquazone_core/src/   логіка вузла без залежностей від Arduino (тестується на ПК)
    Measurement            калібрування датчика вологості, рівень бака, медіана, EMA,
                           витратомір, потреба у воді V = A·d·(θц − θ)·10
    WateringController     скінченний автомат поливу з перевірками безпеки
    TelemetryBuffer        кільцевий буфер на 2600 вимірювань (доба при обриві зв'язку)
    Config                 усі налаштування за ключами з перевіркою типу й діапазону
    Protocol, Json         повідомлення REST API сервера
    Node                   головний цикл: вимірювання, звіт, команди, автономія, консоль
    Platform.h             інтерфейси Hal, Transport, Storage, Logger
  src/main.cpp             ESP32: GPIO, АЦП, переривання, WiFi, HTTPS, NVS, BLE
  include/Pins.h           призначення виводів
  host/                    симулятор: модель ґрунту й бака, HTTP-клієнт, файл налаштувань
  test/                    25 модульних тестів логіки
  wokwi/                   схема для симулятора Wokwi
docs/                      діаграми прецедентів і діяльності, результат тестів
```

## Обладнання

| Елемент | Вивід ESP32 |
|---|---|
| Ємнісні датчики вологості v1.2, зони 1–4 | GPIO 36, 39, 34, 35 (АЦП) |
| Витратоміри YF-S201, зони 1–4 | GPIO 25, 26, 27, 14 (переривання) |
| Електромагнітні клапани через реле, зони 1–4 | GPIO 16, 17, 18, 19 |
| Реле насоса | GPIO 23 |
| Ультразвуковий датчик рівня HC-SR04 | Trig GPIO 5, Echo GPIO 4 |
| Кнопка аварійної зупинки | GPIO 13 (до GND) |
| Світлодіод стану | GPIO 2 |

## Тести і симулятор на ПК

```bash
cd firmware
make test                      # 25 тестів логіки
make sim                       # симулятор build/aquazone-sim
```

Симулятор працює з реальним сервером ЛР3:

```bash
cd ../../Lab3/arkpz-pzpi-24-5-yavorska-karina-lab3 && .venv/bin/python -m scripts.seed_demo   # друкує токен пристрою
.venv/bin/uvicorn app.main:app --port 8000
cd ../../Lab4/arkpz-pzpi-24-5-yavorska-karina-lab4/firmware
cp node.example.cfg node.cfg   # вставити токен у device.token
./build/aquazone-sim --config node.cfg
```

Команди консолі: `help`, `status`, `get`, `set <ключ> <значення>`, `save`, `calibrate <зона> dry|wet`,
`run <зона> <літри> <хвилини>`, `stop`, `raw`. Команди моделі світу: `sim moisture 2 25`,
`sim leak 1 1.5`, `sim clog 3 0.3`, `sim tank 10`, `sim button`, `sim stuck 4 1`.

## ESP32

```bash
pio run -e esp32dev            # збірка для плати
pio run -e esp32dev -t upload  # прошивка
pio device monitor             # консоль, ті самі команди
pio run -e wokwi               # збірка для Wokwi, потім запуск wokwi/diagram.json
```

Налаштування задаються через Serial або з мобільного застосунку через BLE
(сервіс у стилі Nordic UART, вхід з паролем 123456): `set wifi.ssid ...`, `set wifi.pass ...`,
`set server.url https://...`, `set device.token ...`, `save`. Для HTTPS потрібно один раз
передати сертифікат центру сертифікації командою `ca` і вставити PEM. Без сертифіката вузол
не з'єднується по HTTPS.

## Вузол у Wokwi разом із сервером

Wokwi дає ESP32 мережу `Wokwi-GUEST` без пароля, а комп'ютер, на якому запущено симуляцію,
видно під іменем `host.wokwi.internal`.

1. Запустити сервер: розгортання ЛР5 (`Lab5/scripts/deploy.sh`, потім `scripts/demo-data.sh`)
   або сервер ЛР3 (`uvicorn app.main:app --host 0.0.0.0 --port 8000`).
2. `pio run -e wokwi`, у VS Code `Wokwi: Select Config File` → `firmware/wokwi/wokwi.toml`,
   потім `Wokwi: Start Simulator`.
3. У Serial Monitor:

```
set wifi.ssid Wokwi-GUEST
set server.url https://host.wokwi.internal:8443
set device.token <токен з demo-data.sh>
save
ca
restart
```

Для сервера ЛР3 адреса `http://host.wokwi.internal:8000`, і команда `ca` не потрібна.
Після `ca` вставити вміст `server.crt` розгортання ЛР5.

Сертифікат розгортання ЛР5 містить ім'я `host.wokwi.internal`, тому вузол перевіряє його
звичайним способом. Отримати сертифікат: `docker compose exec nginx cat /data/certs/server.crt`
у теці `Lab5`.

## Безпека поливу

Полив не починається і зупиняється, якщо рівень води нижчий за `safety.min_level` або
датчик рівня не відповідає. Полив переривається, якщо через `safety.no_flow_s` секунд
немає потоку, і завершується за об'ємом, за обмеженням часу (план плюс 20 %, не більше `safety.max_minutes`) або за кнопкою.
Про кожну подію сервер дізнається через підтвердження команди або звіт про локальний полив.
