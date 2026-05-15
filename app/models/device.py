import uuid
from datetime import datetime

from sqlalchemy import String, ForeignKey, DateTime, func, Float, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class Device(Base):
    """Модель устройства — источника измерений."""

    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Владелец устройства (опционально)
    owner: Mapped["User | None"] = relationship("User", back_populates="devices")

    # Все измерения устройства (каскадное удаление)
    measurements: Mapped[list["Measurement"]] = relationship(
        "Measurement", back_populates="device", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Устройство id={self.id} name={self.name}>"


class Measurement(Base):
    """
    Модель измерения — одна запись данных {x, y, z} от устройства.
    Составной индекс (device_id, timestamp) ускоряет аналитику по диапазону дат.
    """

    __tablename__ = "measurements"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    z: Mapped[float] = mapped_column(Float, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    # Ссылка на устройство
    device: Mapped["Device"] = relationship("Device", back_populates="measurements")

    # Составной индекс для быстрых запросов по устройству + времени
    __table_args__ = (
        Index("ix_measurements_device_timestamp", "device_id", "timestamp"),
    )

    def __repr__(self) -> str:
        return f"<Измерение id={self.id} device_id={self.device_id} ts={self.timestamp}>"
