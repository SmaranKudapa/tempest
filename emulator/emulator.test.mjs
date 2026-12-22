import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { TempestUno } from "./uno.mjs";

const hex = readFileSync(new URL("./tempest_sensor_node.hex", import.meta.url), "utf8");

test("real firmware reads the sensor, prints serial and updates the LCD", () => {
  const lines = [];
  const uno = new TempestUno(hex, { onLine: (line) => lines.push(line) });

  uno.sensor.air = { tempC: 23.4, humidity: 41 };
  uno.runUntil(1);
  assert.deepEqual(uno.lcd.lines, ["Tempest         ", "Starting...     "]);

  uno.runUntil(3);
  assert.equal(lines.at(-1), "status=ok,temp_c=23.4,humidity=41.0");
  assert.deepEqual(uno.lcd.lines, ["Temp: 23.4 C    ", "Hum:  41.0 %    "]);

  uno.sensor.air = { tempC: 19.8, humidity: 67 };
  uno.runUntil(5);
  assert.equal(lines.at(-1), "status=ok,temp_c=19.8,humidity=67.0");
});

test("unplugging the sensor takes the firmware's error path", () => {
  const lines = [];
  const uno = new TempestUno(hex, { onLine: (line) => lines.push(line) });
  uno.sensor.connected = false;
  uno.runUntil(3);
  assert.equal(lines.at(-1), "status=error,error=sensor_read_failed");
  assert.deepEqual(uno.lcd.lines, ["Sensor error    ", "Check DHT11     "]);
});
