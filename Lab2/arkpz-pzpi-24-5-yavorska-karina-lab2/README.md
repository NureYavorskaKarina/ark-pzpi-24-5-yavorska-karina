# Лабораторна робота №2. Серверна частина AquaZone

База даних MongoDB і REST API програмної системи для контролю системи зрошення.
Мова: Python 3.12, фреймворк FastAPI, драйвер pymongo.

## Будова

```
app/
  main.py            створення застосунку, middleware мови, підключення роутерів
  core/              налаштування, локалізація uk/en, помилки, хешування паролів і токени
  db/                підключення до MongoDB, схема: колекції, $jsonSchema, індекси
  models/enums.py    ролі, типи ґрунту й датчиків, стани команди поливу
  repositories/      єдине місце, де будуються запити до MongoDB
  schemas/           моделі запитів і відповідей (Pydantic), з них будується OpenAPI
  services/          бізнес-правила: допуск команди, життєвий цикл поливу, пристрої, звіти
  api/v1/            HTTP-ендпоїнти
scripts/             init_db (створення БД), seed_demo (демо-дані)
tests/               автоматичні тести на окремій базі aquazone_test
docs/                діаграма прецедентів, ER-діаграма, структура БД (скрипт diagrams.py)
```

## Запуск

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m scripts.seed_demo        # створює БД і демо-дані, друкує токен пристрою
.venv/bin/uvicorn app.main:app --reload
```

Swagger UI: http://127.0.0.1:8000/docs, специфікація OpenAPI: `/api/v1/openapi.json`.
Або в Docker: `docker compose up --build`.

Демо-користувачі: `admin/admin12345`, `operator1/operator123`, `tech1/tech12345`, `viewer1/viewer123`.

## Тести та стиль коду

```bash
.venv/bin/python -m pytest -q      # 42 тести
.venv/bin/ruff check .
```

## Автентифікація

- Користувач: `POST /api/v1/auth/login` → `Authorization: Bearer <accessToken>`.
- IoT-пристрій: заголовок `X-Device-Token`, токен видає адміністратор під час реєстрації пристрою.
- Мова повідомлень про помилки: `Accept-Language: uk` або `en`.

## Команда поливу

`pending → sent → running → done | stopped`, також `rejected` і `cancelled`.
Команда відхиляється (і зберігається в журналі з причиною), якщо зона неактивна, до зони не
прив'язано пристрій, план перевищує ліміти, у зоні вже є незавершена команда, насос пристрою
зайнятий, немає даних рівня води, вони застаріли або рівень нижчий за 20 %.
