import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class MeasurementCreate(BaseModel):
    """Схема входящего измерения от устройства."""

    x: float = Field(..., description="Значение по оси X")
    y: float = Field(..., description="Значение по оси Y")
    z: float = Field(..., description="Значение по оси Z")


class MeasurementResponse(BaseModel):
    """Схема ответа — одно измерение из БД."""

    id: uuid.UUID
    device_id: uuid.UUID
    x: float
    y: float
    z: float
    timestamp: datetime

    model_config = {"from_attributes": True}


class AxisStats(BaseModel):
    """Числовые характеристики одной оси (x, y или z)."""

    min: float     # минимальное значение
    max: float     # максимальное значение
    count: int     # количество измерений
    sum: float     # сумма всех значений
    median: float  # медиана


class AnalyticsResponse(BaseModel):
    """Полный результат аналитики по устройству за период."""

    device_id: uuid.UUID
    period_start: Optional[datetime] = None  # начало периода (None = с самого начала)
    period_end: Optional[datetime] = None    # конец периода (None = по текущий момент)
    total_measurements: int
    x: AxisStats
    y: AxisStats
    z: AxisStats


class AnalyticsTask(BaseModel):
    """Ответ при постановке асинхронной задачи в очередь Celery."""

    task_id: str
    status: str
    message: str


class AnalyticsTaskResult(BaseModel):
    """Результат опроса статуса Celery-задачи."""

    task_id: str
    status: str
    result: Optional[AnalyticsResponse] = None  # заполнено при status=SUCCESS
    error: Optional[str] = None                 # заполнено при status=FAILURE
