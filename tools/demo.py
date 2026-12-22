"""Run all of Tempest with no hardware and no database server.

    python -m tools.demo

Starts the API on a throwaway SQLite file, loads a simulated day, runs the real
firmware on an emulated Arduino, pipes its serial output through the real
bridge, and starts the dashboard. Press Ctrl+C to stop everything.
"""

import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
EMULATOR = ROOT / "emulator"
DATABASE = ROOT / "data" / "demo.db"
API = "http://127.0.0.1:8000"
PORTS = {8000: "API", 3000: "dashboard", 3100: "emulated Arduino"}
WINDOWS = os.name == "nt"


def check_requirements() -> None:
    for command in ("node", "npm"):
        if not shutil.which(command):
            raise SystemExit(f"{command} was not found. Install Node.js 20.9 or newer: https://nodejs.org")
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError:
        raise SystemExit(
            "Python packages are missing. Run: python -m pip install -r backend/requirements.txt"
        ) from None
    for port, name in PORTS.items():
        with socket.socket() as probe:
            probe.settimeout(0.5)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(f"Port {port} ({name}) is already in use. Stop that program first.")


def install_node_packages(folder: Path) -> None:
    if not (folder / "node_modules").exists():
        print(f"Installing packages for {folder.name} (first run only)...", flush=True)
        subprocess.run([shutil.which("npm"), "ci", "--no-fund", "--no-audit"], cwd=folder, check=True)


def wait_for(url: str, process: subprocess.Popen, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit(f"The program behind {url} stopped. Its error is above.")
        try:
            with urlopen(url, timeout=30):
                return
        except (URLError, OSError):
            time.sleep(0.4)
    raise SystemExit(f"{url} did not start in time.")


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGTERM)
    process.wait(timeout=10)


def main() -> None:
    check_requirements()
    install_node_packages(EMULATOR)
    install_node_packages(FRONTEND)

    DATABASE.parent.mkdir(exist_ok=True)
    DATABASE.unlink(missing_ok=True)
    env = os.environ | {
        "DATABASE_URL": f"sqlite:///{DATABASE.as_posix()}",
        "TEMPEST_BACKEND_BASE_URL": API,
        "NEXT_TELEMETRY_DISABLED": "1",
    }
    processes: list[subprocess.Popen] = []

    def start(command: list[str], cwd: Path = ROOT, **options) -> subprocess.Popen:
        process = subprocess.Popen(
            command, cwd=cwd, env=env, start_new_session=not WINDOWS, **options
        )
        processes.append(process)
        return process

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        api = start(
            [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--log-level", "warning"]
        )
        wait_for(f"{API}/health", api)

        print("Loading a simulated day of readings...", flush=True)
        start([sys.executable, "-m", "tools.seed_demo"]).wait()

        emulator = start(["node", "run.mjs"], cwd=EMULATOR, stdout=subprocess.PIPE)
        start(
            [sys.executable, "-m", "tools.serial_forwarder", "--stdin", "--source", "emulated-uno-dht11"],
            stdin=emulator.stdout,
            stdout=subprocess.DEVNULL,
        )
        dashboard = start(
            ["node", "node_modules/next/dist/bin/next", "dev"],
            cwd=FRONTEND,
            stdout=subprocess.DEVNULL,
        )
        wait_for("http://localhost:3000", dashboard)

        print(
            "\nTempest is running.\n"
            "  Dashboard         http://localhost:3000\n"
            "  Emulated Arduino  http://localhost:3100\n"
            "  API docs          http://127.0.0.1:8000/docs\n"
            "Press Ctrl+C to stop.",
            flush=True,
        )
        while all(process.poll() is None for process in (api, emulator, dashboard)):
            time.sleep(1)
        print("One of the programs stopped, shutting down.", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        for process in reversed(processes):
            stop(process)


if __name__ == "__main__":
    main()
