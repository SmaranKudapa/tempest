"""Room X-ray: what a $2 temperature/humidity sensor knows about a room.

Relative humidity mixes up two things: how much water is in the air, and how
warm the air is. Converting it to absolute humidity (grams of water per cubic
metre) separates them, and water then behaves like a tracer gas. Someone
showers or cooks, the water content jumps, and it falls back at the rate the
room swaps its air with drier air:

    W(t) = W_base + A * exp(-k * t)        k = air changes per hour

k comes only from the *shape* of the curve. A constant calibration offset
moves W_base and a gain error scales A, so neither one touches k. That is why
a sensor with a +/-5 % humidity error can still make this measurement.

One bias remains. Walls and fabrics absorb some of the water too, which looks
the same as ventilation, so closed-room results tend to read high. tools/benchmark_room.py measures how large each error is.
"""

from bisect import bisect_left
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import exp, log, sqrt

BIN_SECONDS = 60
MAX_GAP_MINUTES = 10

SMOOTH_MINUTES = 5
WINDOW_MINUTES = 10
MOISTURE_RISE = 0.7  # g/m3 per WINDOW_MINUTES
AIRING_TEMP_DROP = 0.8  # deg C per WINDOW_MINUTES
AIRING_WATER_DROP = 0.4  # g/m3 per WINDOW_MINUTES
HEATING_RISE = 0.6  # deg C per WINDOW_MINUTES
MIN_EVENT_MINUTES = 5

FIT_MINUTES = 180
MIN_FIT_MINUTES = 25
MIN_FIT_AMPLITUDE = 0.8  # g/m3; the DHT11's 1 % step is about 0.2 g/m3
MIN_RATE, MAX_RATE = 0.05, 20.0
MAX_INTERVAL_RATIO = 4.0
MIN_AIRING_FIT_MINUTES = 12
# Sensor lag, imperfect mixing and temperature drift are not in the residuals,
# so every interval carries at least this much log-scale uncertainty (1 sigma).
MODEL_SIGMA = {"closed": 0.06, "airing": 0.09}


def absolute_humidity(temp_c: float, relative_humidity: float) -> float:
    """Grams of water vapour per cubic metre of air (Magnus formula)."""
    saturation_hpa = 6.112 * exp(17.62 * temp_c / (243.12 + temp_c))
    return 216.7 * (relative_humidity / 100 * saturation_hpa) / (temp_c + 273.15)


@dataclass(frozen=True)
class Sample:
    at: datetime
    temp_c: float
    humidity: float
    water: float


@dataclass(frozen=True)
class Event:
    kind: str  # "moisture" | "airing" | "heating"
    start: datetime
    end: datetime
    temp_change: float
    water_change: float


@dataclass(frozen=True)
class Decay:
    condition: str  # "closed" after a moisture event, "airing" while a window is open
    start: datetime
    end: datetime
    rate: float
    low: float
    high: float
    base: float
    amplitude: float

    @property
    def half_life_minutes(self) -> float:
        return 60 * log(2) / self.rate

    def value(self, at: datetime) -> float:
        hours = (at - self.start).total_seconds() / 3600
        return self.base + self.amplitude * exp(-self.rate * hours)


def bin_readings(rows: Iterable[tuple[datetime, float, float]]) -> list[Sample]:
    """Average raw (time, temp, humidity) rows, oldest first, into one-minute samples."""
    bins: dict[int, list[tuple[datetime, float, float]]] = {}
    for row in rows:
        bins.setdefault(int(row[0].timestamp() // BIN_SECONDS), []).append(row)

    samples = []
    for key in sorted(bins):
        group = bins[key]
        temp = sum(row[1] for row in group) / len(group)
        humidity = sum(row[2] for row in group) / len(group)
        samples.append(Sample(group[0][0], temp, humidity, absolute_humidity(temp, humidity)))
    return samples


def split_at_gaps(samples: Sequence[Sample]) -> list[list[Sample]]:
    runs: list[list[Sample]] = []
    for sample in samples:
        if not runs or sample.at - runs[-1][-1].at > timedelta(minutes=MAX_GAP_MINUTES):
            runs.append([])
        runs[-1].append(sample)
    return runs


def _smooth(times: list[float], values: list[float], minutes: float) -> list[float]:
    prefix = [0.0]
    for value in values:
        prefix.append(prefix[-1] + value)
    half = minutes * 60 / 2
    result = []
    for t in times:
        lo, hi = bisect_left(times, t - half), bisect_left(times, t + half + 1e-6)
        result.append((prefix[hi] - prefix[lo]) / (hi - lo))
    return result


def _classify(temp_change: float, water_change: float) -> str | None:
    if water_change >= MOISTURE_RISE:
        return "moisture"
    if temp_change <= -AIRING_TEMP_DROP and water_change <= -AIRING_WATER_DROP:
        return "airing"
    if temp_change >= HEATING_RISE and abs(water_change) < MOISTURE_RISE / 2:
        return "heating"
    return None


def find_events(samples: Sequence[Sample]) -> list[Event]:
    """Label stretches of time by which way temperature and water move together."""
    events: list[Event] = []
    for run in split_at_gaps(samples):
        times = [sample.at.timestamp() for sample in run]
        temps = _smooth(times, [sample.temp_c for sample in run], SMOOTH_MINUTES)
        water = _smooth(times, [sample.water for sample in run], SMOOTH_MINUTES)

        labels: list[str | None] = []
        for i, t in enumerate(times):
            lo = bisect_left(times, t - WINDOW_MINUTES * 30)
            hi = min(bisect_left(times, t + WINDOW_MINUTES * 30), len(times) - 1)
            covered = times[hi] - times[lo] >= WINDOW_MINUTES * 60 * 0.8
            labels.append(
                _classify(temps[hi] - temps[lo], water[hi] - water[lo]) if covered else None
            )

        start = 0
        for i in range(1, len(run) + 1):
            if i < len(run) and labels[i] == labels[start]:
                continue
            kind, end = labels[start], i - 1
            if kind and times[end] - times[start] >= MIN_EVENT_MINUTES * 60:
                events.append(
                    Event(
                        kind,
                        run[start].at,
                        run[end].at,
                        temps[end] - temps[start],
                        water[end] - water[start],
                    )
                )
            start = i
    return events


def _fit_at_rate(hours: list[float], water: list[float], rate: float) -> tuple[float, float, float]:
    """Best base and amplitude for a fixed rate, and the squared error they leave."""
    n = len(hours)
    basis = [exp(-rate * h) for h in hours]
    mean_x, mean_y = sum(basis) / n, sum(water) / n
    sxx = sum((x - mean_x) ** 2 for x in basis)
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(basis, water))
    amplitude = sxy / sxx if sxx > 1e-12 else 0.0
    base = mean_y - amplitude * mean_x
    error = sum((y - base - amplitude * x) ** 2 for x, y in zip(basis, water))
    return base, amplitude, error


def _widen(half_width: float, condition: str) -> float:
    return sqrt(half_width**2 + (1.96 * MODEL_SIGMA[condition]) ** 2)


def fit_decay(
    samples: Sequence[Sample], condition: str = "closed", min_samples: int = MIN_FIT_MINUTES
) -> Decay | None:
    """Fit the exponential decay, with a 95 % interval from the profile likelihood."""
    if len(samples) < min_samples:
        return None
    hours = [(s.at - samples[0].at).total_seconds() / 3600 for s in samples]
    water = [s.water for s in samples]

    steps = 160
    ratio = MAX_RATE / MIN_RATE
    rates = [MIN_RATE * ratio ** (i / steps) for i in range(steps + 1)]
    errors = [_fit_at_rate(hours, water, rate)[2] for rate in rates]
    best = min(range(len(rates)), key=errors.__getitem__)
    if best in (0, steps):
        return None

    lo, hi = rates[best - 1], rates[best + 1]
    for _ in range(30):
        a, b = lo + (hi - lo) * 0.382, lo + (hi - lo) * 0.618
        if _fit_at_rate(hours, water, a)[2] < _fit_at_rate(hours, water, b)[2]:
            hi = b
        else:
            lo = a
    rate = (lo + hi) / 2
    base, amplitude, error = _fit_at_rate(hours, water, rate)
    if amplitude < MIN_FIT_AMPLITUDE:
        return None

    # Rounding to whole percents makes neighbouring residuals alike, so count
    # only the effectively independent ones before turning error into an interval.
    residuals = [w - base - amplitude * exp(-rate * h) for h, w in zip(hours, water)]
    total = sum(r * r for r in residuals) or 1e-12
    lag1 = sum(a * b for a, b in zip(residuals, residuals[1:])) / total
    lag1 = min(max(lag1, 0.0), 0.95)
    effective = max(len(samples) * (1 - lag1) / (1 + lag1), 5.0)
    limit = error * (1 + 3.84 / (effective - 3))

    inside = [r for r, e in zip(rates, errors) if e <= limit] or [rate]
    if inside[0] <= MIN_RATE:
        return None
    low = rate * exp(-_widen(log(rate / min(inside[0], rate)), condition))
    high = rate * exp(_widen(log(max(inside[-1], rate) / rate), condition))
    if high / low > MAX_INTERVAL_RATIO:
        return None  # too little signal to say anything honest
    return Decay(condition, samples[0].at, samples[-1].at, rate, low, high, base, amplitude)


def measure_air_exchange(samples: Sequence[Sample], events: Sequence[Event]) -> list[Decay]:
    """Fit a decay after every moisture event and during every airing."""
    decays = []
    for run in split_at_gaps(samples):
        for i, event in enumerate(events):
            if not run[0].at <= event.start <= run[-1].at:
                continue
            following = [later.start for later in events[i + 1 :]]
            decay = None
            if event.kind == "moisture":
                decay = _fit_after_moisture(run, event, following)
            elif event.kind == "airing":
                decay = _fit_airing(run, event, following)
            if decay:
                decays.append(decay)
    return decays


def _fit_after_moisture(
    run: Sequence[Sample], event: Event, following: Sequence[datetime]
) -> Decay | None:
    stop = min([event.end + timedelta(minutes=FIT_MINUTES), *following])
    peak_by = min(event.end + timedelta(minutes=20), stop)
    near_peak = [s for s in run if event.start <= s.at <= peak_by]
    if not near_peak:
        return None
    peak = max(near_peak, key=lambda s: s.water)
    # Skip the first minutes after the peak while the air is still mixing.
    start = peak.at + timedelta(minutes=5)
    return fit_decay([s for s in run if start <= s.at <= stop])


def _fit_airing(
    run: Sequence[Sample], event: Event, following: Sequence[datetime]
) -> Decay | None:
    # The window closes when the room stops cooling and starts to warm again.
    stop = min([event.end + timedelta(minutes=60), *following])
    during = [s for s in run if event.start <= s.at <= stop]
    if not during:
        return None
    coldest = min(during, key=lambda s: s.temp_c)
    start = event.start + timedelta(minutes=WINDOW_MINUTES / 2)
    return fit_decay(
        [s for s in during if start <= s.at <= coldest.at], "airing", MIN_AIRING_FIT_MINUTES
    )


def combined_rate(decays: Sequence[Decay]) -> tuple[float, float, float] | None:
    """Precision-weighted average of same-condition decays, as (rate, low, high)."""
    if not decays:
        return None
    if len(decays) == 1:
        return decays[0].rate, decays[0].low, decays[0].high
    sigmas = [log(d.high / d.low) / (2 * 1.96) for d in decays]
    weights = [1 / s**2 for s in sigmas]
    mean = sum(w * log(d.rate) for w, d in zip(weights, decays)) / sum(weights)
    spread = sum(w * (log(d.rate) - mean) ** 2 for w, d in zip(weights, decays))
    inflate = max(1.0, spread / (len(decays) - 1))  # widen if the decays disagree
    # Model error is shared by every decay, so averaging cannot shrink it away.
    half = 1.96 * max(sqrt(inflate / sum(weights)), MODEL_SIGMA[decays[0].condition])
    return exp(mean), exp(mean - half), exp(mean + half)
