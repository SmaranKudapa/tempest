"""A small physical room, seen through a DHT11. Used by the demo and the benchmark."""

import random
from collections.abc import Iterator
from dataclasses import dataclass, field

from backend.app.room import absolute_humidity


@dataclass(frozen=True)
class Shower:
    start_min: float
    minutes: float
    grams_per_min: float


@dataclass(frozen=True)
class OpenWindow:
    start_min: float
    minutes: float
    ach: float


@dataclass(frozen=True)
class Heater:
    start_min: float
    minutes: float
    degrees_per_hour: float


@dataclass
class Room:
    ach: float = 1.0
    volume_m3: float = 30.0
    outdoor_temp: float = 6.0
    outdoor_rh: float = 75.0
    start_temp: float = 21.0
    start_rh: float = 38.0
    # Walls, towels and furniture soak up water and give it back (per hour).
    wall_uptake: float = 0.0
    wall_capacity: float = 6.0
    events: list = field(default_factory=list)

    def run(self, minutes: float, step_s: float = 10) -> Iterator[tuple[float, float, float]]:
        """Yield (minute, true temperature, true relative humidity)."""
        dt = step_s / 3600
        temp = self.start_temp
        water = absolute_humidity(temp, self.start_rh)
        wall = water
        outside = absolute_humidity(self.outdoor_temp, self.outdoor_rh)
        # Steady background moisture (people, plants) that holds the starting level.
        background = self.ach * (water - outside)
        # Heat flows back from the building slowly, whatever the air does.
        for i in range(int(minutes * 60 / step_s)):
            minute = i * step_s / 60
            ach, source, heat = self.ach, background, 0.0
            for event in self.events:
                if not event.start_min <= minute < event.start_min + event.minutes:
                    continue
                if isinstance(event, Shower):
                    source += event.grams_per_min * 60 / self.volume_m3
                    heat += 1.5
                elif isinstance(event, OpenWindow):
                    ach = event.ach
                elif isinstance(event, Heater):
                    heat += event.degrees_per_hour
            uptake = self.wall_uptake * (water - wall)
            water += dt * (ach * (outside - water) + source - uptake)
            wall += dt * uptake / self.wall_capacity
            cooling = 0.35 * (ach - self.ach) * (self.outdoor_temp - temp)
            temp += dt * (cooling + heat + 1.2 * (self.start_temp - temp))
            humidity = min(99.0, 100 * water / absolute_humidity(temp, 100))
            yield minute, temp, humidity


class Dht11Reading:
    """Datasheet flaws: +/-5 % and +/-2 C unit offsets, slow response, whole-percent steps."""

    def __init__(self, rng: random.Random, step_s: float = 10) -> None:
        self.rng = rng
        self.temp_offset = rng.uniform(-2, 2)
        self.humidity_offset = rng.uniform(-5, 5)
        self.gain = step_s / (30 + step_s)  # about 30 s lag
        self.state: tuple[float, float] | None = None

    def read(self, temp_c: float, humidity: float) -> tuple[float, float]:
        t, h = self.state or (temp_c, humidity)
        self.state = t + self.gain * (temp_c - t), h + self.gain * (humidity - h)
        noisy_temp = self.state[0] + self.temp_offset + self.rng.gauss(0, 0.05)
        noisy_humidity = self.state[1] + self.humidity_offset + self.rng.gauss(0, 0.4)
        return round(noisy_temp, 1), float(min(95, max(5, round(noisy_humidity))))
