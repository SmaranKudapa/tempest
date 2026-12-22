# Tempest

Tempest turns a $2 temperature and humidity sensor into an indoor climate station that can also measure **how fast a room swaps its air**, a job that normally takes a CO₂ meter or tracer gas.

A DHT11 on an Arduino Uno feeds a Python bridge, a FastAPI backend, a PostgreSQL database and a Next.js dashboard. No hardware? One command runs the whole system, with the real firmware on an emulated Arduino.

[![The emulated Arduino and the dashboard side by side: moving the humidity and temperature sliders changes the LCD, the serial output and the dashboard](docs/demo.gif)](docs/demo.mp4)

*Recorded from the running system. [Watch it as a video](docs/demo.mp4).*

- [Try it without hardware](#try-it-without-hardware)
- [Room X-ray](#room-x-ray)
- [Build the real thing](#build-the-real-thing)
- [How it works](#how-it-works)
- [Development](#development)

## Try it without hardware

You need [Git](https://git-scm.com), [Python](https://www.python.org/downloads/) 3.10 to 3.13 and [Node.js](https://nodejs.org) 20.9 or newer. You don't need Docker, a database or an Arduino.

**Windows (PowerShell)**

```powershell
git clone https://github.com/SmaranKudapa/tempest.git
cd tempest
python -m venv .venv
.venv\Scripts\python -m pip install -r backend/requirements.txt
.venv\Scripts\python -m tools.demo
```

**macOS or Linux**

```bash
git clone https://github.com/SmaranKudapa/tempest.git
cd tempest
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m tools.demo
```

The first run also installs the Node packages. When it says Tempest is running, open:

| Page | Address |
| --- | --- |
| Dashboard | http://localhost:3000 |
| Emulated Arduino | http://localhost:3100 |
| API docs | http://127.0.0.1:8000/docs |

Move the sliders on the emulated Arduino, or unplug its sensor, and watch the dashboard. Press Ctrl+C to stop. The demo keeps its data in `data/demo.db`, starts fresh each time, and never touches a real Tempest database.

### The emulated Arduino is not a mock

`emulator/` runs the compiled firmware from this repo, instruction by instruction, on an emulated ATmega328P. The emulated DHT11 answers with the sensor's real microsecond pulse timing, and the LCD decodes the same 4-bit signals a real one would. The firmware can't tell the difference, and its serial output goes through the same bridge as the real board's.

![The emulated circuit: Arduino Uno, 16x2 LCD and DHT11, wired as in the table below](docs/prototype.png)

## Room X-ray

![Room X-ray panel showing 0.9 air changes per hour with the room closed and 7.6 with outside air let in, above a chart of water in the air over 24 hours](docs/room-xray.png)

*A simulated day. The room's true rates were 0.8 closed and 7 with the window open.*

Relative humidity mixes two things: how much water is in the air, and how warm the air is. Turn on a heater and humidity drops, though no water has left. Tempest converts each reading to grams of water per cubic metre, which separates the two and shows what happened in the room:

| Temperature | Water | Meaning |
| --- | --- | --- |
| Steady | Jumps | Someone showered, cooked or boiled a kettle |
| Falls fast | Falls | Cooler, drier outside air came in |
| Rises | Steady | The room warmed up |

After a jump, the extra water leaves at the rate the room swaps its air. Fitting that decay gives the air changes per hour, *k*:

$$W(t) = W_{base} + A\,e^{-kt}$$

**Why a cheap sensor is good enough:** *k* depends only on the shape of the curve. A constant calibration error moves the baseline and a scale error changes *A*, but neither changes *k*. A DHT11 can be 5% off and still get this right.

### How accurate is it?

The benchmark simulates 900 rooms with known rates, adds the DHT11's datasheet flaws (calibration offset, slow response, whole-percent steps, noise), and compares the estimate with the truth.

![Estimated against true air changes per hour in three scenarios: bare room, absorbent walls and open window](docs/accuracy.png)

| 300 rooms each | Got an answer | Median error | Within 25% of truth | 95% range contains truth |
| --- | --- | --- | --- | --- |
| Closed, bare walls | 277 | 1% | 99% | 98% |
| Closed, absorbent walls | 293 | 30%, reads high | 42% | 15% |
| Window open | 245 | 8% | 97% | 91% |

What to keep in mind:

- **These are simulations.** The method hasn't been checked against a CO₂ meter in a real room yet.
- **Closed-room results tend to read high.** Walls, towels and furniture absorb water too, which looks the same as ventilation. The stated range doesn't include this error. In the benchmark's absorbent rooms, results were about 12% high when the air changed 4 or more times an hour, and about double below 0.7.
- **It needs a signal.** Without a clear rise in moisture it says "Not measured yet" instead of guessing. The window measurement needs air outside that is cooler and drier.
- **It isn't a safety device.** Don't use it to decide whether a room is safe from gas, smoke or carbon monoxide.

Rerun it with `python -m tools.benchmark_room`. The analysis is in [`backend/app/room.py`](backend/app/room.py), in plain Python with no numerical libraries.

## Build the real thing

### Parts

- Arduino Uno R3 and USB cable
- DHT11 temperature and humidity sensor
- 16x2 LCD (HD44780, parallel)
- 10 kΩ potentiometer for LCD contrast
- 220 Ω resistor for the LCD backlight
- Breadboard and jumper wires

### Wiring

Unplug the Arduino from USB while you wire.

| Part | Pin | Connect to |
| --- | --- | --- |
| DHT11 | Data | Arduino D2 |
| DHT11 | VCC, GND | 5V, GND |
| LCD | RS | Arduino D7 |
| LCD | Enable (E) | Arduino D8 |
| LCD | D4, D5, D6, D7 | Arduino D3, D4, D5, D6 |
| LCD | VSS, RW | GND |
| LCD | VDD | 5V |
| LCD | V0 | Middle pin of the potentiometer, with its outer pins on 5V and GND |
| LCD | A, K (backlight) | 5V through the 220 Ω resistor, GND |

Pin order differs between DHT11 boards, so follow the labels printed on yours.

### 1. Upload the firmware

1. Install the [Arduino IDE](https://www.arduino.cc/en/software).
2. In **Library Manager**, install **DHT sensor library** by Adafruit (accept its dependencies) and **LiquidCrystal**.
3. Open `firmware/tempest_sensor_node/tempest_sensor_node.ino`.
4. Choose **Arduino Uno** and its port, then upload.

The LCD should show the temperature and humidity within a few seconds. Note the port name, such as `COM3` on Windows, `/dev/cu.usbmodem1101` on macOS or `/dev/ttyACM0` on Linux. Then close the Serial Monitor, because only one program can use the port at a time.

### 2. Start the database, backend and dashboard

This also needs [Docker](https://docs.docker.com/get-docker/). Clone the repo and create `.venv` as in the demo above, then activate it in every terminal you open:

- Windows: `.venv\Scripts\Activate.ps1`
- macOS or Linux: `source .venv/bin/activate`

From the `tempest` folder:

```bash
python -m pip install -r backend/requirements.txt -r tools/requirements.txt
docker compose up -d postgres
python -m uvicorn backend.app.main:app
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

On Windows, once everything is installed, `.\scripts\start-local.ps1` does both steps.

### 3. Connect the Arduino

In a third terminal, with your own port:

```bash
python tools/serial_forwarder.py --port COM3
```

You should see `sent: temp_c=23.4,humidity=41.0,status=201` every two seconds. Open http://localhost:3000.

### 4. Measure your room

1. Put the sensor in the room, away from windows, vents and direct steam, and let it run for 15 minutes.
2. Add moisture: take a shower with the door open, cook, or boil a kettle for a few minutes.
3. Stop, close the room, and leave it alone for an hour.

Room X-ray shows the result once it is sure enough to give one. Repeat with a window open to compare.

### Troubleshooting

| Problem | Try |
| --- | --- |
| LCD lights up but shows no text | Turn the contrast potentiometer |
| LCD shows `Sensor error` | Check the DHT11's power, ground and D2 wires |
| `could not open port` | Close the Serial Monitor and check the port name |
| `Permission denied` on Linux | Run `sudo usermod -aG dialout $USER`, then log out and in |
| `backend unavailable` | Start the backend. The bridge retries by itself |
| Dashboard shows placeholder data | Check that http://127.0.0.1:8000/health answers |
| `Activate.ps1` is blocked on Windows | Run `Set-ExecutionPolicy -Scope Process RemoteSigned` in that terminal |
| Port 5432 is already in use | Stop the other PostgreSQL server, or change the port in `docker-compose.yml` and `DATABASE_URL` |

## How it works

```mermaid
flowchart LR
    S[DHT11] -->|pulses on D2| A[Arduino Uno<br/>C++ firmware]
    A --> L[16x2 LCD]
    A -->|USB serial| B[Python bridge]
    E[Emulated Uno<br/>same firmware] -->|same serial text| B
    B -->|POST /readings| F[FastAPI]
    F <--> P[(PostgreSQL)]
    F --> X[Room X-ray<br/>analysis]
    F -->|JSON| N[Next.js dashboard]
    X --> F
```

1. Every 2 seconds the firmware reads the DHT11, updates the LCD and prints a line such as `status=ok,temp_c=23.4,humidity=41.0`.
2. The bridge parses the line and posts it to the backend. Failed reads are ignored, so bad data is never stored.
3. FastAPI validates the reading and saves it.
4. The dashboard asks for recent readings every 5 seconds and the Room X-ray report every 30.

An Uno has no Wi-Fi, which is why a bridge on the computer does the networking.

![The full dashboard](docs/dashboard.png)

### API

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Check that the backend is running |
| `POST /readings` | Store a reading |
| `GET /readings?limit=20` | Recent readings, newest first |
| `GET /readings/latest` | The newest reading |
| `GET /room?hours=24` | Room X-ray events, decays and air-exchange rates |

### Project layout

| Folder | Contents |
| --- | --- |
| `firmware/` | Arduino sketch |
| `emulator/` | Emulated Uno, DHT11 and LCD, plus the board view |
| `backend/` | FastAPI app and Room X-ray analysis |
| `frontend/` | Next.js dashboard |
| `tools/` | Serial bridge, demo, room simulator and benchmark |
| `tests/` | Backend, bridge and analysis tests |

## Development

```bash
python -m unittest discover -s tests   # backend, bridge and Room X-ray
cd emulator && npm ci && npm test      # real firmware on the emulated board
cd frontend && npm run build           # type-check and build the dashboard
```

If you change the firmware, run `emulator/build.sh` (needs [arduino-cli](https://arduino.github.io/arduino-cli/)) to rebuild the copy the emulator uses.

To use other settings, copy `.env.example` to `.env` for the backend and `frontend/.env.example` to `frontend/.env.local` for the dashboard.

The emulator is built on [avr8js](https://github.com/wokwi/avr8js) and [Wokwi Elements](https://github.com/wokwi/wokwi-elements). The firmware uses Adafruit's DHT library and Arduino's LiquidCrystal.
