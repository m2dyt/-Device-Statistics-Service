import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, Base
from app.api.devices import router as devices_router
from app.api.users import router as users_router
from app.api.analytics import router as analytics_router

# Импортируем модели, чтобы SQLAlchemy зарегистрировал их перед create_all
from app.models import user, device  # noqa: F401

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Жизненный цикл приложения:
    - при запуске: создаём таблицы в БД (в продакшене использовать Alembic)
    - при остановке: освобождаем пул соединений
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Таблицы базы данных готовы.")
    yield
    await engine.dispose()
    logger.info("Пул соединений с БД закрыт.")


app = FastAPI(
    title=settings.APP_TITLE,
    version=settings.APP_VERSION,
    description=(
        "REST API для сбора и анализа телеметрических данных с IoT-устройств. "
        "Поддерживает приём данных в реальном времени, запросы по временным диапазонам "
        "и асинхронную аналитику через Celery."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Разрешаем CORS для всех источников (в продакшене ограничить конкретными доменами)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Подключаем роутеры под префиксом /api/v1
app.include_router(devices_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")


@app.get("/health", tags=["Система"])
async def health_check():
    """Проверка работоспособности сервиса."""
    return {"status": "ok", "version": settings.APP_VERSION}
