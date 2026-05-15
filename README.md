# Сервис учёта и анализа данных устройств

Сервис сбора и анализа телеметрических данных с IoT-устройств. Реализован на **FastAPI + PostgreSQL + Celery + Redis**, разворачивается через **Docker Compose**.

---

## Архитектура

```
┌─────────────┐    HTTP     ┌─────────────────────────────────┐
│   Клиент    │────────────▶│   FastAPI (4 uvicorn workers)   │
└─────────────┘             └─────────┬───────────────────────┘
                                      │
                    ┌─────────────────┼─────────────────────┐
                    ▼                 ▼                     ▼
             ┌──────────┐    ┌──────────────┐    ┌──────────────┐
             │PostgreSQL│    │    Redis     │    │Celery Worker │
             │  (данные)│    │(брокер+кэш) │    │ (аналитика)  │
             └──────────┘    └──────────────┘    └──────────────┘
                                      │
                             ┌────────────────┐
                             │   Flower UI    │
                             │    :5555       │
                             └────────────────┘
```

### Компоненты

| Компонент       | Технология                  | Назначение                              |
|-----------------|-----------------------------|-----------------------------------------|
| REST API        | FastAPI 0.115               | Приём данных, маршрутизация запросов    |
| База данных     | PostgreSQL 16               | Хранение измерений и метаданных         |
| Очередь задач   | Celery 5.4 + Redis          | Асинхронная аналитика                   |
| Мониторинг      | Flower                      | Веб-дашборд очередей Celery             |
| ORM             | SQLAlchemy 2.0 (async)      | Работа с БД                             |
| Миграции        | Alembic                     | Управление схемой БД                    |

---

## Модель данных

```
users
├── id          UUID (первичный ключ)
├── username    VARCHAR(100) UNIQUE
├── email       VARCHAR(255) UNIQUE
└── created_at  TIMESTAMPTZ

devices
├── id          UUID (первичный ключ)
├── name        VARCHAR(200)
├── description VARCHAR(500)
├── owner_id    UUID (внешний ключ → users.id)
└── created_at  TIMESTAMPTZ

measurements
├── id          UUID (первичный ключ)
├── device_id   UUID (внешний ключ → devices.id, CASCADE DELETE)
├── x           FLOAT
├── y           FLOAT
├── z           FLOAT
└── timestamp   TIMESTAMPTZ (индексировано)
```

Составной индекс `(device_id, timestamp)` обеспечивает эффективные запросы по временному диапазону.

---

## API Endpoints

### Устройства — `/api/v1/devices`

| Метод    | Путь                           | Описание                                |
|----------|--------------------------------|-----------------------------------------|
| `POST`   | `/`                            | Создать устройство                      |
| `GET`    | `/`                            | Список устройств (фильтр по owner_id)   |
| `GET`    | `/{device_id}`                 | Получить устройство по ID               |
| `DELETE` | `/{device_id}`                 | Удалить устройство                      |
| `POST`   | `/{device_id}/measurements`    | **Принять измерение** `{x, y, z}`       |
| `GET`    | `/{device_id}/measurements`    | Список измерений (пагинация + диапазон) |

### Пользователи — `/api/v1/users`

| Метод    | Путь         | Описание                  |
|----------|--------------|---------------------------|
| `POST`   | `/`          | Создать пользователя      |
| `GET`    | `/`          | Список пользователей      |
| `GET`    | `/{user_id}` | Получить пользователя     |
| `DELETE` | `/{user_id}` | Удалить пользователя      |

### Аналитика — `/api/v1/analytics`

| Метод  | Путь                            | Описание                                              |
|--------|---------------------------------|-------------------------------------------------------|
| `GET`  | `/devices/{device_id}`          | Статистика устройства (синхронно)                     |
| `GET`  | `/users/{user_id}`              | Статистика всех устройств пользователя (синхронно)    |
| `POST` | `/devices/{device_id}/async`    | Запустить async-задачу аналитики (Celery)             |
| `POST` | `/users/{user_id}/async`        | Запустить async-задачу для пользователя               |
| `GET`  | `/tasks/{task_id}`              | Получить результат задачи                             |

> Параметры фильтрации по времени: `?start=ISO8601&end=ISO8601` (оба опциональны).

### Система

| Метод | Путь      | Описание         |
|-------|-----------|------------------|
| `GET` | `/health` | Проверка работы  |
| `GET` | `/docs`   | Swagger UI       |
| `GET` | `/redoc`  | ReDoc            |

---

## Формат ответа аналитики

```json
{
  "device_id": "uuid",
  "period_start": "2024-01-01T00:00:00Z",
  "period_end": "2024-01-31T23:59:59Z",
  "total_measurements": 10000,
  "x": {
    "min": -99.8,
    "max": 98.7,
    "count": 10000,
    "sum": 125.4,
    "median": 0.23
  },
  "y": { "min": "...", "max": "...", "count": "...", "sum": "...", "median": "..." },
  "z": { "min": "...", "max": "...", "count": "...", "sum": "...", "median": "..." }
}
```

> Медиана вычисляется через PostgreSQL `percentile_cont(0.5) WITHIN GROUP` — без загрузки данных в память Python.

---

## Запуск

### 1. Клонировать репозиторий и настроить окружение

```bash
git clone <ссылка-на-репозиторий>
cd gas_backend
cp .env.example .env
```

### 2. Запустить через Docker Compose

```bash
docker-compose up -d --build
```

После запуска доступны следующие сервисы:

| Сервис          | URL                          |
|-----------------|------------------------------|
| FastAPI         | http://localhost:8000        |
| Swagger UI      | http://localhost:8000/docs   |
| Flower (Celery) | http://localhost:5555        |
| PostgreSQL      | localhost:5432               |
| Redis           | localhost:6379               |

### 3. Проверить состояние

```bash
docker-compose ps
curl http://localhost:8000/health
```

---

## Нагрузочное тестирование (Locust)

### Установка

```bash
pip install locust==2.32.2
```

### Запуск с веб-интерфейсом

```bash
locust -f tests/locustfile.py --host=http://localhost:8000
# Открыть http://localhost:8089
```

### Запуск в headless-режиме

```bash
mkdir -p results

# Сценарий 1: 100 пользователей
locust -f tests/locustfile.py \
  --host=http://localhost:8000 \
  --users=100 --spawn-rate=10 \
  --run-time=60s --headless \
  --csv=results/scenario1

# Сценарий 2: 200 пользователей (пиковая нагрузка)
locust -f tests/locustfile.py \
  --host=http://localhost:8000 \
  --users=200 --spawn-rate=20 \
  --run-time=60s --headless \
  --csv=results/scenario2
```

Подробные результаты тестирования — в файле [LOAD_TEST_RESULTS.md](./LOAD_TEST_RESULTS.md).

---

## Разработка без Docker

```bash
# Поднять только инфраструктуру
docker-compose up -d db redis

# Установить зависимости
pip install -r requirements.txt

# Применить миграции
alembic upgrade head

# Запустить API
uvicorn app.main:app --reload --port 8000

# Запустить Celery worker
celery -A app.celery_app worker --loglevel=info
```

---

## Структура проекта

```
gas_backend/
├── app/
│   ├── main.py              # FastAPI приложение, lifespan, middleware
│   ├── config.py            # Настройки через Pydantic Settings
│   ├── database.py          # Async SQLAlchemy engine и сессии
│   ├── celery_app.py        # Фабрика Celery
│   ├── tasks.py             # Celery-задачи (синхронная аналитика)
│   ├── models/
│   │   ├── user.py          # ORM-модель пользователя
│   │   └── device.py        # ORM-модели устройства и измерения
│   ├── schemas/
│   │   ├── user.py          # Pydantic-схемы для пользователей/устройств
│   │   └── measurement.py   # Pydantic-схемы для аналитики
│   ├── api/
│   │   ├── devices.py       # Роутер устройств и измерений
│   │   ├── users.py         # Роутер пользователей
│   │   └── analytics.py     # Роутер аналитики (sync + async)
│   └── services/
│       └── analytics.py     # Сервис вычисления аналитики (async)
├── alembic/
│   ├── env.py               # Async конфигурация Alembic
│   └── versions/
│       └── 0001_initial.py  # Начальная миграция
├── tests/
│   └── locustfile.py        # Сценарии нагрузочного тестирования
├── Dockerfile
├── docker-compose.yml       # FastAPI + PostgreSQL + Redis + Celery + Flower
├── requirements.txt         # Зависимости для продакшена
├── requirements-dev.txt     # Зависимости для разработки/тестирования
├── alembic.ini              # Конфигурация Alembic
├── LOAD_TEST_RESULTS.md     # Результаты нагрузочного тестирования
└── .env.example             # Пример переменных окружения
```

---

## Технические решения

| Решение | Обоснование |
|---------|------------|
| **PostgreSQL `percentile_cont(0.5)`** | Медиана вычисляется на стороне БД — данные не загружаются в память Python |
| **Составной индекс `(device_id, timestamp)`** | Ускоряет запросы аналитики по временным диапазонам |
| **Async SQLAlchemy 2.0** | Полностью неблокирующий I/O в FastAPI |
| **Sync engine в Celery** | Celery-воркер синхронный — используется отдельный sync-движок |
| **4 uvicorn workers + uvloop + httptools** | Максимальная пропускная способность на 4 vCPU |
| **Alembic миграции** | Версионируемое управление схемой БД в продакшене |
