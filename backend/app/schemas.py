from datetime import datetime, timezone
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class ReadingCreate(BaseModel):
    temp_c: Annotated[float, Field(ge=-40, le=80)]
    humidity: Annotated[float, Field(ge=0, le=100)]
    source: str = "arduino-uno-dht11"
    # Normally left out, so the server stamps the reading. Used to load past data.
    recorded_at: AwareDatetime | None = None

    @field_validator("recorded_at")
    @classmethod
    def convert_to_utc(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value else None


class Reading(ReadingCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    recorded_at: datetime

    @field_validator("recorded_at")
    @classmethod
    def convert_to_utc(cls, value: datetime) -> datetime:
        # SQLite drops the time zone, so a bare time is one we stored as UTC.
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


class RoomSample(BaseModel):
    at: datetime
    temp_c: float
    humidity: float
    water: float


class RoomEvent(BaseModel):
    kind: str
    start: datetime
    end: datetime
    temp_change: float
    water_change: float


class CurvePoint(BaseModel):
    at: datetime
    water: float


class RoomDecay(BaseModel):
    condition: str
    start: datetime
    end: datetime
    rate: float
    low: float
    high: float
    half_life_minutes: float
    curve: list[CurvePoint]


class AirExchange(BaseModel):
    rate: float
    low: float
    high: float
    half_life_minutes: float
    measurements: int


class RoomReport(BaseModel):
    source: str | None
    sources: list[str]
    hours: float
    samples: list[RoomSample]
    events: list[RoomEvent]
    decays: list[RoomDecay]
    closed: AirExchange | None
    airing: AirExchange | None
