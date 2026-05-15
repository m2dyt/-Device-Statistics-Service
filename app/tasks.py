"""
Celery-задачи для асинхронного вычисления аналитики.

Используется синхронный движок SQLAlchemy, так как Celery-воркеры работают
в синхронном режиме и не могут использовать asyncpg/async-сессии.
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.config import settings
from app.models.device import Measurement, Device
from app.schemas.measurement import AxisStats

# Синхронный движок для Celery-воркеров (отдельный от async-движка FastAPI)
sync_engine = create_engine(
    settings.DATABASE_URL_SYNC,
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True,
)


def _compute_sync(
    session: Session,
    device_id: uuid.UUID,
    start: Optional[datetime],
    end: Optional[datetime],
) -> dict:
    """
    Синхронное вычисление статистики по устройству.
    Вызывается внутри Celery-задачи с уже открытой сессией.
    """
    filters = [Measurement.device_id == device_id]
    if start:
        filters.append(Measurement.timestamp >= start)
    if end:
        filters.append(Measurement.timestamp <= end)

    agg_query = select(
        func.min(Measurement.x).label("x_min"),
        func.max(Measurement.x).label("x_max"),
        func.count(Measurement.x).label("x_count"),
        func.sum(Measurement.x).label("x_sum"),
        func.min(Measurement.y).label("y_min"),
        func.max(Measurement.y).label("y_max"),
        func.count(Measurement.y).label("y_count"),
        func.sum(Measurement.y).label("y_sum"),
        func.min(Measurement.z).label("z_min"),
        func.max(Measurement.z).label("z_max"),
        func.count(Measurement.z).label("z_count"),
        func.sum(Measurement.z).label("z_sum"),
        # Медиана на стороне PostgreSQL
        func.percentile_cont(0.5).within_group(Measurement.x.asc()).label("x_median"),
        func.percentile_cont(0.5).within_group(Measurement.y.asc()).label("y_median"),
        func.percentile_cont(0.5).within_group(Measurement.z.asc()).label("z_median"),
    ).where(*filters)

    row = session.execute(agg_query).one()
    count = row.x_count or 0

    # Если данных нет — возвращаем нулевую статистику
    if count == 0:
        empty = {"min": 0.0, "max": 0.0, "count": 0, "sum": 0.0, "median": 0.0}
        return {
            "device_id": str(device_id),
            "period_start": start.isoformat() if start else None,
            "period_end": end.isoformat() if end else None,
            "total_measurements": 0,
            "x": empty, "y": empty, "z": empty,
        }

    return {
        "device_id": str(device_id),
        "period_start": start.isoformat() if start else None,
        "period_end": end.isoformat() if end else None,
        "total_measurements": count,
        "x": {"min": row.x_min, "max": row.x_max, "count": row.x_count,
               "sum": row.x_sum, "median": row.x_median},
        "y": {"min": row.y_min, "max": row.y_max, "count": row.y_count,
               "sum": row.y_sum, "median": row.y_median},
        "z": {"min": row.z_min, "max": row.z_max, "count": row.z_count,
               "sum": row.z_sum, "median": row.z_median},
    }


@celery_app.task(name="tasks.compute_device_analytics", bind=True)
def compute_device_analytics(
    self,
    device_id: str,
    start_iso: Optional[str] = None,
    end_iso: Optional[str] = None,
) -> dict:
    """
    Celery-задача: асинхронное вычисление аналитики для одного устройства.

    :param device_id: UUID устройства (строка)
    :param start_iso: начало периода в ISO 8601 (опционально)
    :param end_iso: конец периода в ISO 8601 (опционально)
    :return: словарь со статистикой по осям x, y, z
    """
    dev_uuid = uuid.UUID(device_id)
    start = datetime.fromisoformat(start_iso) if start_iso else None
    end = datetime.fromisoformat(end_iso) if end_iso else None

    with Session(sync_engine) as session:
        return _compute_sync(session, dev_uuid, start, end)


@celery_app.task(name="tasks.compute_user_analytics", bind=True)
def compute_user_analytics(
    self,
    user_id: str,
    start_iso: Optional[str] = None,
    end_iso: Optional[str] = None,
) -> dict:
    """
    Celery-задача: асинхронное вычисление аналитики по всем устройствам пользователя.

    Возвращает:
    - aggregated: суммарная статистика по всем устройствам
    - per_device: статистика по каждому устройству отдельно

    :param user_id: UUID пользователя (строка)
    :param start_iso: начало периода в ISO 8601 (опционально)
    :param end_iso: конец периода в ISO 8601 (опционально)
    """
    user_uuid = uuid.UUID(user_id)
    start = datetime.fromisoformat(start_iso) if start_iso else None
    end = datetime.fromisoformat(end_iso) if end_iso else None

    with Session(sync_engine) as session:
        # Получаем все устройства пользователя
        device_rows = session.execute(
            select(Device.id, Device.name).where(Device.owner_id == user_uuid)
        ).all()

        if not device_rows:
            return {"user_id": user_id, "aggregated": None, "per_device": []}

        device_ids = [d.id for d in device_rows]

        # Статистика по каждому устройству
        per_device = []
        for device in device_rows:
            stats = _compute_sync(session, device.id, start, end)
            per_device.append({"device_name": device.name, **stats})

        # Агрегированная статистика по всем устройствам пользователя
        filters = [Measurement.device_id.in_(device_ids)]
        if start:
            filters.append(Measurement.timestamp >= start)
        if end:
            filters.append(Measurement.timestamp <= end)

        agg_query = select(
            func.min(Measurement.x).label("x_min"),
            func.max(Measurement.x).label("x_max"),
            func.count(Measurement.x).label("x_count"),
            func.sum(Measurement.x).label("x_sum"),
            func.min(Measurement.y).label("y_min"),
            func.max(Measurement.y).label("y_max"),
            func.count(Measurement.y).label("y_count"),
            func.sum(Measurement.y).label("y_sum"),
            func.min(Measurement.z).label("z_min"),
            func.max(Measurement.z).label("z_max"),
            func.count(Measurement.z).label("z_count"),
            func.sum(Measurement.z).label("z_sum"),
            func.percentile_cont(0.5).within_group(Measurement.x.asc()).label("x_median"),
            func.percentile_cont(0.5).within_group(Measurement.y.asc()).label("y_median"),
            func.percentile_cont(0.5).within_group(Measurement.z.asc()).label("z_median"),
        ).where(*filters)

        row = session.execute(agg_query).one()
        count = row.x_count or 0
        aggregated = None
        if count > 0:
            aggregated = {
                "total_measurements": count,
                "x": {"min": row.x_min, "max": row.x_max, "count": row.x_count,
                       "sum": row.x_sum, "median": row.x_median},
                "y": {"min": row.y_min, "max": row.y_max, "count": row.y_count,
                       "sum": row.y_sum, "median": row.y_median},
                "z": {"min": row.z_min, "max": row.z_max, "count": row.z_count,
                       "sum": row.z_sum, "median": row.z_median},
            }

        return {
            "user_id": user_id,
            "period_start": start.isoformat() if start else None,
            "period_end": end.isoformat() if end else None,
            "aggregated": aggregated,
            "per_device": per_device,
        }
