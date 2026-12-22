import random
import unittest
from datetime import datetime, timedelta, timezone

from backend.app.room import (
    absolute_humidity,
    bin_readings,
    combined_rate,
    find_events,
    measure_air_exchange,
)
from tools.room_sim import Dht11Reading, Heater, OpenWindow, Room, Shower
from tools.seed_demo import demo_rows

EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)


def observe(room: Room, minutes: float, humidity_offset: float = 0.0):
    sensor = Dht11Reading(random.Random(3))
    sensor.temp_offset, sensor.humidity_offset = 0.0, humidity_offset
    return bin_readings(
        (EPOCH + timedelta(minutes=minute), *sensor.read(temp, humidity))
        for minute, temp, humidity in room.run(minutes)
    )


class RoomXrayTests(unittest.TestCase):
    def test_absolute_humidity_matches_published_value(self) -> None:
        # Saturated air at 20 C holds about 17.3 g/m3.
        self.assertAlmostEqual(absolute_humidity(20, 100), 17.3, delta=0.1)

    def test_recovers_known_air_exchange(self) -> None:
        for true_rate in (0.8, 2.0, 5.0):
            samples = observe(Room(ach=true_rate, events=[Shower(60, 12, 18)]), 300)
            decays = measure_air_exchange(samples, find_events(samples))
            self.assertEqual(len(decays), 1)
            self.assertAlmostEqual(decays[0].rate / true_rate, 1, delta=0.15)

    def test_calibration_offset_does_not_change_the_answer(self) -> None:
        rates = []
        for offset in (-5.0, 0.0, 5.0):
            samples = observe(Room(ach=2, events=[Shower(60, 12, 18)]), 300, offset)
            rates.append(measure_air_exchange(samples, find_events(samples))[0].rate)
        self.assertLess(max(rates) / min(rates), 1.1)

    def test_heating_is_not_mistaken_for_drying(self) -> None:
        samples = observe(Room(events=[Heater(60, 40, 6)]), 180)
        during = [s for s in samples if 60 <= (s.at - EPOCH).total_seconds() / 60 <= 100]
        self.assertLess(during[-1].humidity, during[0].humidity - 3)  # RH falls...
        self.assertEqual({e.kind for e in find_events(samples)}, {"heating"})  # ...water does not

    def test_open_window_is_detected_and_measured(self) -> None:
        samples = observe(Room(ach=0.6, events=[OpenWindow(60, 45, 7)]), 200)
        events = find_events(samples)
        self.assertIn("airing", {e.kind for e in events})
        decay = next(d for d in measure_air_exchange(samples, events) if d.condition == "airing")
        self.assertAlmostEqual(decay.rate / 7, 1, delta=0.25)

    def test_quiet_room_reports_nothing(self) -> None:
        for seed in range(20):
            sensor = Dht11Reading(random.Random(seed))
            samples = bin_readings(
                (EPOCH + timedelta(minutes=minute), *sensor.read(temp, humidity))
                for minute, temp, humidity in Room().run(600)
            )
            self.assertEqual(find_events(samples), [])

    def test_gaps_do_not_create_events(self) -> None:
        rows = [(EPOCH + timedelta(minutes=m), 21.0, 40.0) for m in range(60)]
        rows += [(EPOCH + timedelta(minutes=300 + m), 24.0, 60.0) for m in range(60)]
        self.assertEqual(find_events(bin_readings(rows)), [])

    def test_empty_and_single_inputs(self) -> None:
        self.assertEqual(find_events(bin_readings([])), [])
        self.assertEqual(find_events(bin_readings([(EPOCH, 21.0, 40.0)])), [])
        self.assertIsNone(combined_rate([]))

    def test_demo_day_shows_every_kind_of_event(self) -> None:
        rows = demo_rows(EPOCH)
        samples = bin_readings(
            (datetime.fromisoformat(r["recorded_at"]), r["temp_c"], r["humidity"]) for r in rows
        )
        events = find_events(samples)
        self.assertEqual(
            [e.kind for e in events],
            # The second "heating" is the room recovering after the window closes.
            ["moisture", "heating", "airing", "heating", "moisture"],
        )


if __name__ == "__main__":
    unittest.main()
