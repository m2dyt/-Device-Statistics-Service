import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    """Схема создания пользователя."""

    username: str = Field(..., min_length=3, max_length=100)
    email: EmailStr


class UserResponse(BaseModel):
    """Схема ответа — данные пользователя."""

    id: uuid.UUID
    username: str
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DeviceCreate(BaseModel):
    """Схема регистрации нового устройства."""

    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    owner_id: Optional[uuid.UUID] = None  # ID владельца (опционально)


class DeviceResponse(BaseModel):
    """Схема ответа — данные устройства."""

    id: uuid.UUID
    name: str
    description: Optional[str]
    owner_id: Optional[uuid.UUID]
    created_at: datetime

    model_config = {"from_attributes": True}


class UserAnalyticsResponse(BaseModel):
    """Схема ответа аналитики по пользователю."""

    user_id: uuid.UUID
    aggregated: Optional[dict] = None    # агрегированные данные по всем устройствам
    per_device: Optional[list[dict]] = None  # данные по каждому устройству отдельно
