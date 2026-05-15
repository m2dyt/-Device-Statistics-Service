"""
Locust-сценарии нагрузочного тестирования сервиса Device Statistics Service.

Сценарии:
  1. Отправка измерений на устройство (POST /devices/{id}/measurements)
  2. Получение аналитики за всё время (GET /analytics/devices/{id})
  3. Получение аналитики за временной диапазон
  4. Запуск асинхронной задачи + получение результата
  5. Аналитика по пользователю (GET /analytics/users/{id})

Запуск с веб-интерфейсом:
  locust -f tests/locustfile.py --host=http://localhost:8000

Запуск в headless-режиме:
  locust -f tests/locustfile.py --host=http://localhost:8000 \\
         --users=200 --spawn-rate=20 --run-time=60s --headless \\
         --csv=results/load_test
"""
import random
import uuid
from datetime import datetime, timedelta, timezone

from locust import HttpUser, task, between, events


# Общие списки ID устройств и пользователей, заполняются при старте
DEVICE_IDS: list[str] = []
USER_IDS: list[str] = []

# Количество тестовых устройств и пользователей
NUM_DEVICES = 5
NUM_USERS = 2


class DeviceStatsUser(HttpUser):
    """
    Смешанная нагрузка:
    - интенсивная запись измерений
    - чтение аналитики
    - асинхронные задачи
    """
    wait_time = between(0.1, 0.5)

    def on_start(self):
        """Создаём тестовых пользователей и устройства перед началом теста."""
        global DEVICE_IDS, USER_IDS

        # Создаём пользователей (только если ещё не созданы)
        if not USER_IDS:
            for i in range(NUM_USERS):
                uid = str(uuid.uuid4())[:8]
                resp = self.client.post(
                    "/api/v1/users/",
                    json={"username": f"loaduser_{uid}", "email": f"loaduser_{uid}@test.com"},
                )
                if resp.status_code == 201:
                    USER_IDS.append(resp.json()["id"])

        # Создаём устройства (только если ещё не созданы)
        if not DEVICE_IDS:
            owner_id = USER_IDS[0] if USER_IDS else None
            for i in range(NUM_DEVICES):
                resp = self.client.post(
                    "/api/v1/devices/",
                    json={
                        "name": f"Тестовое устройство {i}",
                        "description": "Устройство для нагрузочного тестирования",
                        "owner_id": owner_id,
                    },
                )
                if resp.status_code == 201:
                    DEVICE_IDS.append(resp.json()["id"])

    def _random_device(self) -> str:
        """Выбрать случайное устройство из пула тестовых устройств."""
        return random.choice(DEVICE_IDS) if DEVICE_IDS else str(uuid.uuid4())

    def _random_measurement(self) -> dict:
        """Сгенерировать случайные показания для трёх осей."""
        return {
            "x": round(random.uniform(-100.0, 100.0), 4),
            "y": round(random.uniform(-100.0, 100.0), 4),
            "z": round(random.uniform(-100.0, 100.0), 4),
        }

    @task(5)
    def post_measurement(self):
        """Высокочастотный сценарий: отправка измерения от устройства."""
        device_id = self._random_device()
        self.client.post(
            f"/api/v1/devices/{device_id}/measurements",
            json=self._random_measurement(),
            name="/api/v1/devices/[id]/measurements POST",
        )

    @task(2)
    def get_analytics_all_time(self):
        """Чтение: аналитика за всё время для устройства."""
        device_id = self._random_device()
        self.client.get(
            f"/api/v1/analytics/devices/{device_id}",
            name="/api/v1/analytics/devices/[id] GET",
        )

    @task(2)
    def get_analytics_time_range(self):
        """Чтение: аналитика за последние 24 часа для устройства."""
        device_id = self._random_device()
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=24)
        self.client.get(
            f"/api/v1/analytics/devices/{device_id}",
            params={
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
            name="/api/v1/analytics/devices/[id] GET (диапазон)",
        )

    @task(1)
    def get_user_analytics(self):
        """Чтение: агрегированная аналитика по всем устройствам пользователя."""
        if not USER_IDS:
            return
        user_id = random.choice(USER_IDS)
        self.client.get(
            f"/api/v1/analytics/users/{user_id}",
            name="/api/v1/analytics/users/[id] GET",
        )

    @task(1)
    def async_analytics_task(self):
        """Запуск асинхронной Celery-задачи и немедленный опрос результата."""
        device_id = self._random_device()
        resp = self.client.post(
            f"/api/v1/analytics/devices/{device_id}/async",
            name="/api/v1/analytics/devices/[id]/async POST",
        )
        if resp.status_code == 202:
            task_id = resp.json().get("task_id")
            if task_id:
                # Опрашиваем статус задачи
                self.client.get(
                    f"/api/v1/analytics/tasks/{task_id}",
                    name="/api/v1/analytics/tasks/[id] GET",
                )

    @task(1)
    def list_devices(self):
        """Чтение: получить список всех устройств."""
        self.client.get("/api/v1/devices/", name="/api/v1/devices/ GET")

    @task(1)
    def health_check(self):
        """Системный: проверка работоспособности сервиса."""
        self.client.get("/health", name="/health GET")


class HighWriteUser(HttpUser):
    """
    Сценарий максимальной нагрузки на запись.
    Симулирует устройства, непрерывно отправляющие измерения.
    """
    wait_time = between(0.05, 0.2)

    def on_start(self):
        """Выбрать случайное устройство для записи."""
        global DEVICE_IDS
        self.device_id = random.choice(DEVICE_IDS) if DEVICE_IDS else None

    @task
    def post_measurement(self):
        """
        Интенсивная запись: симуляция акселерометра.
        X, Y — нормальное распределение с μ=0; Z — симуляция силы тяжести (μ≈9.8).
        """
        if not self.device_id:
            return
        self.client.post(
            f"/api/v1/devices/{self.device_id}/measurements",
            json={
                "x": round(random.gauss(0, 10), 4),
                "y": round(random.gauss(0, 10), 4),
                "z": round(random.gauss(9.8, 0.5), 4),
            },
            name="/api/v1/devices/[id]/measurements POST (write-heavy)",
        )
