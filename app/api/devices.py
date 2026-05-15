import uuid
from typing import Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.device import Device, Measurement
from app.models.user import User
from app.schemas.user import DeviceCreate, DeviceResponse
from app.schemas.measurement import MeasurementCreate, MeasurementResponse

router = APIRouter(prefix="/devices", tags=["Устройства"])


@router.post("/", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED)
async def create_device(
    payload: DeviceCreate,
    db: AsyncSession = Depends(get_db),
):
    """Зарегистрировать новое устройство. Можно сразу привязать к пользователю через owner_id."""
    if payload.owner_id:
        # Проверяем, что пользователь-владелец существует
        owner = await db.get(User, payload.owner_id)
        if not owner:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Пользователь {payload.owner_id} не найден",
            )

    device = Device(
        name=payload.name,
        description=payload.description,
        owner_id=payload.owner_id,
    )
    db.add(device)
    await db.flush()
    await db.refresh(device)
    return device


@router.get("/", response_model=list[DeviceResponse])
async def list_devices(
    owner_id: Optional[uuid.UUID] = Query(None, description="Фильтр по ID владельца"),
    db: AsyncSession = Depends(get_db),
):
    """Получить список всех устройств. Опционально — фильтр по владельцу."""
    query = select(Device)
    if owner_id:
        query = query.where(Device.owner_id == owner_id)
    result = await db.execute(query.order_by(Device.created_at.desc()))
    return result.scalars().all()


@router.get("/{device_id}", response_model=DeviceResponse)
async def get_device(device_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Получить устройство по его ID."""
    device = await db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Устройство не найдено")
    return device


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(device_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Удалить устройство вместе со всеми его измерениями (каскадное удаление)."""
    device = await db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Устройство не найдено")
    await db.delete(device)


@router.post(
    "/{device_id}/measurements",
    response_model=MeasurementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_measurement(
    device_id: uuid.UUID,
    payload: MeasurementCreate,
    db: AsyncSession = Depends(get_db),
):
    """
    Принять новое измерение от устройства.
    Формат тела запроса: {"x": float, "y": float, "z": float}
    """
    device = await db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Устройство не найдено")

    measurement = Measurement(
        device_id=device_id,
        x=payload.x,
        y=payload.y,
        z=payload.z,
    )
    db.add(measurement)
    await db.flush()
    await db.refresh(measurement)
    return measurement


@router.get("/{device_id}/measurements", response_model=list[MeasurementResponse])
async def list_measurements(
    device_id: uuid.UUID,
    start: Optional[datetime] = Query(None, description="Начало периода (ISO 8601)"),
    end: Optional[datetime] = Query(None, description="Конец периода (ISO 8601)"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить список измерений устройства с пагинацией.
    Поддерживает фильтрацию по временному диапазону через параметры start/end.
    """
    device = await db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Устройство не найдено")

    query = select(Measurement).where(Measurement.device_id == device_id)
    if start:
        query = query.where(Measurement.timestamp >= start)
    if end:
        query = query.where(Measurement.timestamp <= end)
    query = query.order_by(Measurement.timestamp.desc()).limit(limit).offset(offset)

    result = await db.execute(query)
    return result.scalars().all()
