import unittest
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, get_db
from backend.app.main import app
from tools.seed_demo import demo_rows


class BackendApiTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        Base.metadata.create_all(bind=engine)

        def override_get_db():
            db = TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def test_health_check(self) -> None:
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_creates_and_returns_latest_reading(self) -> None:
        payload = {"temp_c": 23.4, "humidity": 41.0, "source": "test-sensor"}

        create_response = self.client.post("/readings", json=payload)
        latest_response = self.client.get("/readings/latest")

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(latest_response.status_code, 200)
        self.assertEqual(latest_response.json()["temp_c"], 23.4)
        self.assertEqual(latest_response.json()["humidity"], 41.0)
        self.assertEqual(latest_response.json()["source"], "test-sensor")

    def test_rejects_invalid_reading(self) -> None:
        response = self.client.post(
            "/readings",
            json={"temp_c": 23.4, "humidity": 140.0, "source": "test-sensor"},
        )

        self.assertEqual(response.status_code, 422)

    def test_latest_reading_returns_404_when_empty(self) -> None:
        response = self.client.get("/readings/latest")

        self.assertEqual(response.status_code, 404)

    def test_accepts_past_timestamp_and_returns_utc(self) -> None:
        payload = {"temp_c": 20, "humidity": 40, "recorded_at": "2026-01-01T07:00:00-05:00"}

        body = self.client.post("/readings", json=payload).json()

        self.assertEqual(datetime.fromisoformat(body["recorded_at"]).hour, 12)

    def test_rejects_timestamp_without_time_zone(self) -> None:
        payload = {"temp_c": 20, "humidity": 40, "recorded_at": "2026-01-01T07:00:00"}

        self.assertEqual(self.client.post("/readings", json=payload).status_code, 422)

    def test_room_report_is_empty_without_readings(self) -> None:
        body = self.client.get("/room").json()

        self.assertEqual((body["samples"], body["events"], body["closed"]), ([], [], None))

    def test_room_report_measures_the_demo_room(self) -> None:
        for row in demo_rows(datetime.now(timezone.utc)):
            self.client.post("/readings", json=row)
        self.client.post("/readings", json={"temp_c": 20, "humidity": 40, "source": "new"})

        body = self.client.get("/room").json()

        self.assertEqual(body["source"], "simulated-room")
        self.assertEqual(body["sources"], ["simulated-room", "new"])
        self.assertLess(0.8, body["closed"]["high"])
        self.assertTrue(body["airing"]["low"] < 7 < body["airing"]["high"])


if __name__ == "__main__":
    unittest.main()
