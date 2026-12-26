# Лабораторна робота №3. Бізнес-логіка та адміністрування серверної частини AquaZone

Продовження серверної частини з ЛР2 (Python 3.12, FastAPI, MongoDB 8.0).
Додано математичну обробку даних, автоматичний полив, планувальник, виявлення аномалій,
помічника, а також функції адміністрування: налаштування бізнес-логіки, резервні копії,
експорт та імпорт, сертифікати, журнал аудиту, права суб'єкта даних (GDPR).

## Нове в будові

```
app/analytics/        чисті математичні методи (без БД)
  water_balance.py    потреба у воді V = A·d·(θц − θ)·10, обмеження лімітами, t = V/Q
  smoothing.py        фільтр Гампеля і експоненційне згладжування EMA
  trend.py            лінійний тренд МНК і прогноз досягнення нижньої межі
  quality.py          відхилення план/факт і ефективність поливу
  anomalies.py        витік, засмічення, несправний і завислий датчик
  schedule_draft.py   чернетка розкладу за швидкістю висихання
app/services/
  irrigation_service  стан зони, рекомендація, автополив, ефективність
  scheduler_service   розклади в часовому поясі зони, розумний пропуск поливу
  anomaly_service     пошук аномалій і сповіщення
  aggregation_service добові агрегати через $merge у колекцію zone_daily
  assistant_service   пояснення від мовної моделі або за шаблонами
  settings_service    параметри бізнес-логіки в БД (змінюються без перезапуску)
  privacy_service     експорт власних даних і видалення облікового запису
  admin/              резервні копії, експорт/імпорт, сертифікати, аудит, стан системи
app/background.py     фоновий цикл: планувальник, аналіз аномалій, агрегати
docs/lab3_diagrams.py діаграми діяльності та взаємодії
```

## Запуск

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m scripts.seed_demo
.venv/bin/uvicorn app.main:app --reload
```

Змінні середовища: `AQUAZONE_SCHEDULER=0` вимикає фоновий цикл,
`AQUAZONE_SCHEDULER_INTERVAL` задає період у секундах, `AQUAZONE_DATA_DIR` визначає каталог
резервних копій і сертифікатів, `AQUAZONE_LLM_API_KEY` вмикає пояснення мовною моделлю
(без ключа працюють шаблони).

## Нові ендпоїнти

| Метод і шлях | Призначення |
|---|---|
| `GET /zones/{id}/state` | згладжена вологість, тренд, потреба у воді |
| `GET /zones/{id}/recommendation` | рішення: поливати, пропустити, немає даних |
| `POST /zones/{id}/auto-watering` | команда з розрахунковим об'ємом через правила допуску |
| `GET /zones/{id}/efficiency` | план/факт і приріст вологості на 100 л |
| `GET /zones/{id}/summary?units=imperial` | дані в одиницях і часовому поясі користувача |
| `POST /zones/{id}/assistant` | пояснення і чернетка розкладу |
| `GET /alerts`, `POST /alerts/analyze`, `POST /alerts/{id}/ack` | аномалії |
| `GET /reports/zone-daily` | добові агрегати |
| `GET/PATCH /admin/settings`, `POST /admin/settings/reset` | параметри бізнес-логіки |
| `POST /admin/scheduler/run`, `POST /admin/aggregates/rebuild` | ручний запуск задач |
| `GET/POST /admin/backups`, `.../{name}/restore`, `.../upload` | резервні копії |
| `GET /admin/export/config`, `POST /admin/import/config` | налаштування у JSON |
| `GET /admin/export/readings.csv`, `POST /admin/import/readings` | телеметрія у CSV |
| `GET /admin/certificates`, `POST .../self-signed`, `.../upload`, `.../{name}/activate` | TLS |
| `GET /admin/audit`, `GET /admin/system` | журнал аудиту, стан БД |
| `GET /auth/me/data`, `DELETE /auth/me` | GDPR: доступ до даних і видалення |

## Тести

```bash
.venv/bin/python -m pytest -q      # 83 тести
.venv/bin/ruff check .
```
