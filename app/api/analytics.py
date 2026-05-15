import uuid
from typing import Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from celery.result import AsyncResult

from app.database import get_db
from app.models.device import Device
from app.models.user import User
from app.schemas.measurement import AnalyticsResponse, AnalyticsTask, AnalyticsTaskResult
from app.services.analytics import compute_analytics, compute_user_analytics
from app.tasks import compute_device_analytics, compute_user_analytics as celery_user_analytics

router = APIRouter(prefix="/analytics", tags=["Аналитика"])


# ─── Синхронные эндпоинты аналитики ───────────────────────────────────────────

@router.get("/devices/{device_id}", response_model=AnalyticsResponse)
async def get_device_analytics(
    device_id: uuid.UUID,
    start: Optional[datetime] = Query(None, description="Начало периода (ISO 8601)"),
    end: Optional[datetime] = Query(None, description="Конец периода (ISO 8601)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Синхронная аналитика по устройству.
    Возвращает min, max, count, sum, медиану для осей x, y, z.
    Параметры start/end позволяют ограничить период анализа.
    Если оба не указаны — анализируется вся история.
    """
    device = await db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Устройство не найдено")

    return await compute_analytics(db, device_id, start, end)


@router.get("/users/{user_id}")
async def get_user_analytics(
    user_id: uuid.UUID,
    start: Optional[datetime] = Query(None, description="Начало периода (ISO 8601)"),
    end: Optional[datetime] = Query(None, description="Конец периода (ISO 8601)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Синхронная аналитика по всем устройствам пользователя.
    Возвращает агрегированную статистику и разбивку по каждому устройству.
    """
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    return await compute_user_analytics(db, user_id, start, end)


# ─── Асинхронная аналитика через Celery ───────────────────────────────────────

@router.post("/devices/{device_id}/async", response_model=AnalyticsTask, status_code=202)
async def start_device_analytics_task(
    device_id: uuid.UUID,
    start: Optional[datetime] = Query(None, description="Начало периода (ISO 8601)"),
    end: Optional[datetime] = Query(None, description="Конец периода (ISO 8601)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Поставить в очередь Celery задачу аналитики по устройству.
    Возвращает task_id — используйте его для получения результата через
    GET /analytics/tasks/{task_id}.
    """
    device = await db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Устройство не найдено")

    task = compute_device_analytics.delay(
        str(device_id),
        start.isoformat() if start else None,
        end.isoformat() if end else None,
    )
    return AnalyticsTask(
        task_id=task.id,
        status="PENDING",
        message="Задача принята. Получить результат: GET /analytics/tasks/{task_id}",
    )


@router.post("/users/{user_id}/async", response_model=AnalyticsTask, status_code=202)
async def start_user_analytics_task(
    user_id: uuid.UUID,
    start: Optional[datetime] = Query(None, description="Начало периода (ISO 8601)"),
    end: Optional[datetime] = Query(None, description="Конец периода (ISO 8601)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Поставить в очередь Celery задачу аналитики по всем устройствам пользователя.
    """
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    task = celery_user_analytics.delay(
        str(user_id),
        start.isoformat() if start else None,
        end.isoformat() if end else None,
    )
    return AnalyticsTask(
        task_id=task.id,
        status="PENDING",
        message="Задача принята. Получить результат: GET /analytics/tasks/{task_id}",
    )


@router.get("/tasks/{task_id}", response_model=AnalyticsTaskResult)
async def get_task_result(task_id: str):
    """
    Опросить статус и результат Celery-задачи.

    Возможные статусы:
    - PENDING  — задача ещё не взята воркером
    - STARTED  — задача выполняется
    - SUCCESS  — задача успешно завершена, result содержит данные
    - FAILURE  — задача завершилась с ошибкой, error содержит описание
    """
    result = AsyncResult(task_id)
    if result.state == "PENDING":
        return AnalyticsTaskResult(task_id=task_id, status="PENDING")
    elif result.state == "STARTED":
        return AnalyticsTaskResult(task_id=task_id, status="STARTED")
    elif result.state == "SUCCESS":
        return AnalyticsTaskResult(task_id=task_id, status="SUCCESS", result=result.result)
    elif result.state == "FAILURE":
        return AnalyticsTaskResult(
            task_id=task_id, status="FAILURE", error=str(result.result)
        )
    return AnalyticsTaskResult(task_id=task_id, status=result.state)
