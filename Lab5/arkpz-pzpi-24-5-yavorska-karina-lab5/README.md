# Лабораторна робота №5. Розгортання AquaZone

Програмна система розгортається на сервері Linux у Docker Compose: MongoDB, серверна
частина з ЛР3, Nginx з TLS і симулятор IoT-вузла з ЛР4 для демонстрації.

```
docker-compose.yml          сервіси, мережі, томи, перевірки стану, журнали
.env.example                параметри розгортання (копіюється в .env з паролями)
provision/provision.py      перший адміністратор і самопідписаний сертифікат
nginx/                      зворотний проксі: TLS, переспрямування, заголовки, ліміт входу
simulator/                  образ симульованого вузла (збирається з Lab4/firmware)
scripts/deploy.sh           перше розгортання й оновлення
scripts/check.sh            перевірка розгорнутої системи
scripts/backup.sh           резервна копія БД (mongodump) і тому даних
scripts/restore.sh          відновлення БД з копії
scripts/demo-data.sh        демонстраційні дані та запуск симулятора
docs/deployment.png         діаграма розгортання
```

## Вимоги

Linux з Docker Engine 24+ і Docker Compose v2, `openssl`, `curl`, вільні порти 8080 і 8443
(змінюються в `.env`). Потрібно 2 ГБ оперативної пам'яті й 5 ГБ на диску.

## Розгортання

```bash
cd Lab5/arkpz-pzpi-24-5-yavorska-karina-lab5
./scripts/deploy.sh
```

Перший запуск створює `.env` з випадковими паролями MongoDB та адміністратора, збирає образ
серверної частини, запускає сервіси, чекає, доки всі стануть healthy, і запускає перевірки.
Серверна частина при кожному старті створює колекції та індекси (`scripts.init_db`),
а `provision.py` створює адміністратора й самопідписаний сертифікат, якщо їх ще немає.

Після розгортання: https://localhost:8443/docs (вхід: `AQUAZONE_ADMIN_USER` і
`AQUAZONE_ADMIN_PASSWORD` з `.env`).

## Демонстрація

```bash
./scripts/demo-data.sh            # видаляє БД, завантажує демо-дані, запускає симулятор
docker attach aquazone-simulator-1  # консоль вузла: status, set, calibrate, sim ...
                                    # вийти без зупинки: Ctrl+P, Ctrl+Q
```

Після демо-даних адміністратор: admin / admin12345.

## Обслуговування

| Дія | Команда |
|---|---|
| Стан і перевірки | `./scripts/check.sh` |
| Журнали | `docker compose logs -f api nginx` |
| Оновлення коду | `git pull && ./scripts/deploy.sh` |
| Резервна копія | `./scripts/backup.sh` (у cron щодня) |
| Відновлення | `./scripts/restore.sh backups/aquazone-db-<час>.archive.gz` |
| Свій сертифікат | `POST /api/v1/admin/certificates/upload`, потім `.../activate`; Nginx перечитує за 30 с |
| Зупинка | `docker compose --profile demo down` (дані в томах лишаються) |

## Безпека

MongoDB працює з автентифікацією і доступна лише в мережі `backend` без виходу назовні.
Порт бази на хості не публікується. Серверна частина працює від користувача без прав root.
Nginx приймає лише TLS 1.2 і 1.3, переспрямовує HTTP на HTTPS, додає заголовки HSTS,
`X-Content-Type-Options` і `X-Frame-Options`, а для входу дозволяє 10 спроб на хвилину з
однієї адреси. Файл `.env` і резервні копії мають права 600 і не потрапляють у Git.
