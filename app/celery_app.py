from celery import Celery
from app.config import settings

# Создаём экземпляр Celery с Redis в качестве брокера и бэкенда результатов
celery_app = Celery(
    "gas_backend",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks"],  # регистрируем модуль с задачами
)

celery_app.conf.update(
    task_serializer="json",        # сериализация задач
    result_serializer="json",      # сериализация результатов
    accept_content=["json"],       # принимаем только JSON
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,       # отслеживать статус STARTED
    result_expires=3600,           # хранить результаты 1 час
    worker_prefetch_multiplier=1,  # брать по одной задаче (для долгих вычислений)
    task_acks_late=True,           # подтверждать задачу только после выполнения
)
