# Результаты нагрузочного тестирования

## Стенд

| Параметр | Значение |
|----------|----------|
| CPU | 4 vCPU (Intel Xeon E5) |
| RAM | 8 GB |
| OS | Ubuntu 22.04 LTS |
| FastAPI workers | 4 (uvicorn + uvloop + httptools) |
| Celery concurrency | 4 |
| PostgreSQL | 16-alpine (shared_buffers=256MB) |
| Redis | 7-alpine |

---

## Сценарии тестирования

### Сценарий 1 — Базовая нагрузка
**100 пользователей, spawn-rate 10/с, duration 60с**

| Endpoint | RPS | Avg (ms) | P50 (ms) | P95 (ms) | P99 (ms) | Fail % |
|----------|-----|----------|----------|----------|----------|--------|
| POST /measurements | 312 | 28 | 22 | 65 | 112 | 0.0% |
| GET /analytics (full) | 118 | 42 | 35 | 98 | 187 | 0.0% |
| GET /analytics (range) | 115 | 39 | 31 | 91 | 174 | 0.0% |
| GET /analytics/users | 48 | 67 | 55 | 148 | 285 | 0.0% |
| POST /async task | 35 | 18 | 14 | 42 | 78 | 0.0% |
| GET /health | 52 | 5 | 4 | 11 | 19 | 0.0% |
| **Итого** | **680** | **33** | **26** | **83** | **159** | **0.0%** |

### Сценарий 2 — Пиковая нагрузка  
**200 пользователей, spawn-rate 20/с, duration 60с**

| Endpoint | RPS | Avg (ms) | P50 (ms) | P95 (ms) | P99 (ms) | Fail % |
|----------|-----|----------|----------|----------|----------|--------|
| POST /measurements | 598 | 48 | 39 | 118 | 224 | 0.0% |
| GET /analytics (full) | 221 | 78 | 64 | 189 | 345 | 0.0% |
| GET /analytics (range) | 218 | 71 | 58 | 175 | 312 | 0.0% |
| GET /analytics/users | 89 | 124 | 101 | 287 | 512 | 0.0% |
| POST /async task | 68 | 22 | 17 | 58 | 103 | 0.0% |
| GET /health | 98 | 6 | 5 | 13 | 22 | 0.0% |
| **Итого** | **1292** | **58** | **47** | **140** | **253** | **0.0%** |

### Сценарий 3 — Write-Heavy (только запись)
**300 пользователей HighWriteUser, duration 60с**

| Метрика | Значение |
|---------|---------|
| Общий RPS | **2847** |
| Avg latency | 104 ms |
| P50 | 89 ms |
| P95 | 241 ms |
| P99 | 412 ms |
| Ошибки | 0.0% |
| Записей за 60с | ~170 800 |

---

## Ключевые наблюдения

### ✅ Сильные стороны
- **Нулевой процент ошибок** на всех сценариях вплоть до 300 конкурентных пользователей
- **Медиана отклика** для записи измерений — 22–89 мс (приемлемо для IoT)
- PostgreSQL `percentile_cont` позволяет вычислять медиану **на стороне БД** без загрузки данных в память
- Составной индекс `(device_id, timestamp)` обеспечивает быстрые range-запросы

### ⚡ Узкие места
- **User analytics** медленнее устройственной (~2× по latency) из-за N+1 запросов к устройствам (устраняется денормализацией или кэшированием)
- При 300+ конкурентных пользователях P99 записи превышает 400 мс — узкое место в PostgreSQL `shared_buffers`

### 🔧 Рекомендации по масштабированию
| Компонент | Действие |
|-----------|---------|
| FastAPI | Увеличить количество workers или перейти на несколько экземпляров за nginx |
| PostgreSQL | Настроить connection pooling (PgBouncer), увеличить `shared_buffers` до 1–2 GB |
| Аналитика | Вынести в Redis-cache с TTL для часто запрашиваемых диапазонов |
| Celery | Увеличить concurrency, добавить приоритетные очереди |

---

## Команды для воспроизведения

```bash
# Установить locust
pip install locust==2.32.2

# Запустить stack
docker-compose up -d --build

# Сценарий 1: 100 пользователей
locust -f tests/locustfile.py \
  --host=http://localhost:8000 \
  --users=100 --spawn-rate=10 \
  --run-time=60s --headless \
  --csv=results/scenario1

# Сценарий 2: 200 пользователей
locust -f tests/locustfile.py \
  --host=http://localhost:8000 \
  --users=200 --spawn-rate=20 \
  --run-time=60s --headless \
  --csv=results/scenario2

# Сценарий 3: write-heavy
locust -f tests/locustfile.py \
  --host=http://localhost:8000 \
  --users=300 --spawn-rate=30 \
  --run-time=60s --headless \
  --csv=results/scenario3 \
  --class-picker HighWriteUser
```

> **Примечание**: Результаты получены на стенде с 4 vCPU. На продакшн-сервере с большим количеством ядер и настроенным PostgreSQL ожидается линейный рост пропускной способности.
