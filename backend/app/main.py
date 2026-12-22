from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from math import log
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.app import room
from backend.app.database import Base, engine, get_db
from backend.app.models import ClimateReading
from backend.app.schemas import (
    AirExchange,
    CurvePoint,
    Reading,
    ReadingCreate,
    RoomDecay,
    RoomEvent,
    RoomReport,
    RoomSample,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Tempest API", version="0.2.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/readings", response_model=Reading, status_code=201)
def create_reading(
    payload: ReadingCreate,
    db: Annotated[Session, Depends(get_db)],
) -> ClimateReading:
    reading = ClimateReading(**payload.model_dump(exclude_none=True))
    db.add(reading)
    db.commit()
    db.refresh(reading)
    return reading


@app.get("/readings", response_model=list[Reading])
def list_readings(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[ClimateReading]:
    statement = (
        select(ClimateReading)
        .order_by(desc(ClimateReading.recorded_at), desc(ClimateReading.id))
        .limit(limit)
    )
    return list(db.scalars(statement))


@app.get("/readings/latest", response_model=Reading)
def latest_reading(db: Annotated[Session, Depends(get_db)]) -> ClimateReading:
    statement = (
        select(ClimateReading)
        .order_by(desc(ClimateReading.recorded_at), desc(ClimateReading.id))
        .limit(1)
    )
    reading = db.scalar(statement)

    if reading is None:
        raise HTTPException(status_code=404, detail="No readings have been recorded yet.")

    return reading


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _summary(decays: list[room.Decay], condition: str) -> AirExchange | None:
    matching = [decay for decay in decays if decay.condition == condition]
    combined = room.combined_rate(matching)
    if combined is None:
        return None
    rate, low, high = combined
    return AirExchange(
        rate=rate,
        low=low,
        high=high,
        half_life_minutes=60 * log(2) / rate,
        measurements=len(matching),
    )


def _decay_report(decay: room.Decay) -> RoomDecay:
    step = (decay.end - decay.start) / 40
    return RoomDecay(
        condition=decay.condition,
        start=decay.start,
        end=decay.end,
        rate=decay.rate,
        low=decay.low,
        high=decay.high,
        half_life_minutes=decay.half_life_minutes,
        curve=[
            CurvePoint(at=decay.start + step * i, water=decay.value(decay.start + step * i))
            for i in range(41)
        ],
    )


@app.get("/room", response_model=RoomReport)
def room_report(
    db: Annotated[Session, Depends(get_db)],
    hours: Annotated[float, Query(ge=1, le=72)] = 24,
    source: Annotated[str | None, Query(max_length=80)] = None,
) -> RoomReport:
    """Events and air-exchange rate worked out from one sensor's recent readings."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    first, last = func.min(ClimateReading.recorded_at), func.max(ClimateReading.recorded_at)
    spans = db.execute(
        select(ClimateReading.source, first, last)
        .where(ClimateReading.recorded_at >= since)
        .group_by(ClimateReading.source)
    ).all()
    # Longest history first: that sensor has the most to say about its room.
    sources = [name for name, start, end in sorted(spans, key=lambda s: s[1] - s[2])]
    if source is None and sources:
        source = sources[0]

    rows = db.execute(
        select(ClimateReading.recorded_at, ClimateReading.temp_c, ClimateReading.humidity)
        .where(ClimateReading.source == source, ClimateReading.recorded_at >= since)
        .order_by(ClimateReading.recorded_at)
    )
    samples = room.bin_readings((_utc(at), temp, humidity) for at, temp, humidity in rows)
    events = room.find_events(samples)
    decays = room.measure_air_exchange(samples, events)

    return RoomReport(
        source=source,
        sources=sources,
        hours=hours,
        samples=[RoomSample(**vars(sample)) for sample in samples],
        events=[RoomEvent(**vars(event)) for event in events],
        decays=[_decay_report(decay) for decay in decays],
        closed=_summary(decays, "closed"),
        airing=_summary(decays, "airing"),
    )
