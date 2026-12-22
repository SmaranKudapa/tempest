"""Load 24 hours of simulated readings so Room X-ray has something to look at.

    python -m tools.seed_demo --backend-url http://127.0.0.1:8000/readings

The readings come from tools/room_sim.py, not from a real room, and are stored
under the source name "simulated-room". The room's true air exchange is
0.8 per hour closed and 7 per hour with the window open.
"""

import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

from tools.room_sim import Dht11Reading, Heater, OpenWindow, Room, Shower

SOURCE = "simulated-room"
HOURS = 24


def demo_day() -> Room:
    return Room(
        ach=0.8,
        volume_m3=28,
        outdoor_temp=7,
        outdoor_rh=70,
        start_temp=21.5,
        start_rh=40,
        wall_uptake=0.1,
        events=[
            Shower(3.0 * 60, 12, 17),
            Heater(8.0 * 60, 40, 5.5),
            OpenWindow(12.0 * 60, 45, 7),
            Shower(17.5 * 60, 25, 10),
        ],
    )


def demo_rows(end: datetime, seed: int = 7) -> list[dict]:
    start = end - timedelta(hours=HOURS)
    sensor = Dht11Reading(random.Random(seed))
    rows = []
    for i, (minute, temp, humidity) in enumerate(demo_day().run(HOURS * 60)):
        temp_c, rh = sensor.read(temp, humidity)
        if i % 3 == 0:  # one reading every 30 s is plenty for a day-long view
            at = start + timedelta(minutes=minute)
            rows.append(
                {
                    "temp_c": temp_c,
                    "humidity": rh,
                    "source": SOURCE,
                    "recorded_at": at.isoformat(),
                }
            )
    return rows


def seed(backend_url: str) -> int:
    rows = demo_rows(datetime.now(timezone.utc))
    for row in rows:
        request = Request(
            backend_url,
            data=json.dumps(row).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10):
            pass
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--backend-url", default="http://127.0.0.1:8000/readings")
    args = parser.parse_args()
    print(f"stored {seed(args.backend_url)} simulated readings as '{SOURCE}'")


if __name__ == "__main__":
    main()
