"""How well does Room X-ray recover a known air-exchange rate?

Simulates rooms whose true rate is known, passes them through a DHT11 with
datasheet errors, and compares the estimate with the truth.

    python -m tools.benchmark_room --rooms 300
"""

import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from math import exp, log
from statistics import median

from backend.app.room import bin_readings, find_events, measure_air_exchange
from tools.room_sim import Dht11Reading, OpenWindow, Room, Shower

EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)


def one_room(rng: random.Random, wall_uptake: float, window: bool) -> dict:
    ach = exp(rng.uniform(log(0.4), log(6)))
    opened = exp(rng.uniform(log(4), log(15)))
    if window:
        ach = rng.uniform(0.3, 1.0)
        events = [OpenWindow(60, 45, opened)]
    else:
        events = [Shower(60, rng.uniform(8, 20), rng.uniform(10, 25))]
    truth = opened if window else ach
    room = Room(
        ach=ach,
        volume_m3=rng.uniform(12, 40),
        outdoor_temp=rng.uniform(-5, 10 if window else 18),
        start_temp=rng.uniform(19, 24),
        start_rh=rng.uniform(30, 50),
        wall_uptake=wall_uptake,
        events=events,
    )
    sensor = Dht11Reading(rng)
    rows = [
        (EPOCH + timedelta(minutes=minute), *sensor.read(temp, humidity))
        for minute, temp, humidity in room.run(300)
    ]
    samples = bin_readings(rows)
    decays = measure_air_exchange(samples, find_events(samples))
    decays = [d for d in decays if d.condition == ("airing" if window else "closed")]
    if not decays:
        return {"true": truth, "estimate": None}
    first = decays[0]
    return {"true": truth, "estimate": first.rate, "low": first.low, "high": first.high}


def summarise(results: list[dict]) -> dict:
    answered = [r for r in results if r["estimate"]]
    errors = [abs(r["estimate"] / r["true"] - 1) for r in answered]
    return {
        "rooms": len(results),
        "answered": len(answered),
        "median_error": median(errors),
        "within_25_percent": sum(e <= 0.25 for e in errors) / len(errors),
        "median_bias": median(r["estimate"] / r["true"] - 1 for r in answered),
        "interval_coverage": sum(r["low"] <= r["true"] <= r["high"] for r in answered)
        / len(answered),
        "below_upper": sum(r["true"] <= r["high"] for r in answered) / len(answered),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rooms", type=int, default=300)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--json", help="also write every simulated room to this file")
    args = parser.parse_args()

    scenarios = {
        "bare room": (0.0, False),
        "absorbent walls": (0.5, False),
        "open window": (0.5, True),
    }
    dump = {}
    for name, (uptake, window) in scenarios.items():
        rng = random.Random(args.seed)
        results = [one_room(rng, uptake, window) for _ in range(args.rooms)]
        dump[name] = results
        stats = summarise(results)
        print(
            f"{name:16} answered {stats['answered']}/{stats['rooms']}  "
            f"median error {stats['median_error']:.0%}  "
            f"within 25% {stats['within_25_percent']:.0%}  "
            f"bias {stats['median_bias']:+.0%}  "
            f"95% interval covers truth {stats['interval_coverage']:.0%}  "
            f"truth below upper end {stats['below_upper']:.0%}"
        )
    if args.json:
        with open(args.json, "w", encoding="utf-8") as file:
            json.dump(dump, file)


if __name__ == "__main__":
    main()
