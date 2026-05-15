import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.device import Measurement, Device
from app.schemas.measurement import AxisStats, AnalyticsResponse


async def compute_analytics(
    db: AsyncSession,
    device_id: uuid.UUID,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
) -> AnalyticsResponse:
    """
    Вычисляет статистику по трём осям (x, y, z) для указанного устройства.

    Медиана рассчитывается через PostgreSQL percentile_cont — на стороне БД,
    без загрузки всех записей в память Python.

    :param db: асинхронная сессия SQLAlchemy
    :param device_id: идентификатор устройства
    :param start: начало временного диапазона (None = с самого начала)
    :param end: конец временного диапазона (None = по текущий момент)
    :return: объект AnalyticsResponse со статистикой по каждой оси
    """
    # Формируем условия фильтрации
    filters = [Measurement.device_id == device_id]
    if start:
        filters.append(Measurement.timestamp >= start)
    if end:
        filters.append(Measurement.timestamp <= end)

    # Один запрос к БД возвращает все агрегаты сразу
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
        # Медиана через PostgreSQL ordered-set aggregate
        func.percentile_cont(0.5).within_group(Measurement.x.asc()).label("x_median"),
        func.percentile_cont(0.5).within_group(Measurement.y.asc()).label("y_median"),
        func.percentile_cont(0.5).within_group(Measurement.z.asc()).label("z_median"),
    ).where(*filters)

    result = await db.execute(agg_query)
    row = result.one()

    count = row.x_count or 0

    # Если измерений нет — возвращаем нулевую статистику
    if count == 0:
        empty = AxisStats(min=0.0, max=0.0, count=0, sum=0.0, median=0.0)
        return AnalyticsResponse(
            device_id=device_id,
            period_start=start,
            period_end=end,
            total_measurements=0,
            x=empty,
            y=empty,
            z=empty,
        )

    return AnalyticsResponse(
        device_id=device_id,
        period_start=start,
        period_end=end,
        total_measurements=count,
        x=AxisStats(
            min=row.x_min,
            max=row.x_max,
            count=row.x_count,
            sum=row.x_sum,
            median=row.x_median,
        ),
        y=AxisStats(
            min=row.y_min,
            max=row.y_max,
            count=row.y_count,
            sum=row.y_sum,
            median=row.y_median,
        ),
        z=AxisStats(
            min=row.z_min,
            max=row.z_max,
            count=row.z_count,
            sum=row.z_sum,
            median=row.z_median,
        ),
    )


async def compute_user_analytics(
    db: AsyncSession,
    user_id: uuid.UUID,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
) -> dict:
    """
    Вычисляет аналитику по всем устройствам пользователя:
    - агрегированная статистика по всем устройствам сразу
    - статистика отдельно по каждому устройству

    :param db: асинхронная сессия SQLAlchemy
    :param user_id: идентификатор пользователя
    :param start: начало периода
    :param end: конец периода
    :return: словарь с полями user_id, aggregated, per_device
    """
    # Получаем список устройств пользователя
    device_query = select(Device.id, Device.name).where(Device.owner_id == user_id)
    device_result = await db.execute(device_query)
    devices = device_result.all()

    if not devices:
        return {
            "user_id": str(user_id),
            "aggregated": None,
            "per_device": [],
        }

    device_ids = [d.id for d in devices]

    # Аналитика по каждому устройству отдельно
    per_device = []
    for device in devices:
        stats = await compute_analytics(db, device.id, start, end)
        per_device.append(
            {
                "device_id": str(device.id),
                "device_name": device.name,
                **stats.model_dump(exclude={"device_id"}),
            }
        )

    # Агрегированная аналитика по всем устройствам пользователя за один запрос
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

    result = await db.execute(agg_query)
    row = result.one()
    count = row.x_count or 0

    if count > 0:
        aggregated = {
            "total_measurements": count,
            "x": AxisStats(
                min=row.x_min, max=row.x_max,
                count=row.x_count, sum=row.x_sum, median=row.x_median,
            ).model_dump(),
            "y": AxisStats(
                min=row.y_min, max=row.y_max,
                count=row.y_count, sum=row.y_sum, median=row.y_median,
            ).model_dump(),
            "z": AxisStats(
                min=row.z_min, max=row.z_max,
                count=row.z_count, sum=row.z_sum, median=row.z_median,
            ).model_dump(),
        }
    else:
        aggregated = None

    return {
        "user_id": str(user_id),
        "period_start": start.isoformat() if start else None,
        "period_end": end.isoformat() if end else None,
        "aggregated": aggregated,
        "per_device": per_device,
    }
