// Runs the real Tempest firmware on an emulated Arduino Uno, in real time.
//
//   node emulator/run.mjs                 board view on http://localhost:3100
//   node emulator/run.mjs | python tools/serial_forwarder.py --stdin
//
// Serial output goes to stdout, exactly as it would come over USB. Everything
// else goes to stderr so the pipe stays clean.
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { parseArgs } from "node:util";

import { TempestUno } from "./uno.mjs";

const { values } = parseArgs({ options: { port: { type: "string", default: "3100" } } });
const port = Number(values.port);
const here = (path) => new URL(path, import.meta.url);

const serial = [];
let clients = new Set();
const uno = new TempestUno(readFileSync(here("./tempest_sensor_node.hex"), "utf8"), {
  onLine(line) {
    console.log(line);
    serial.push(line);
    if (serial.length > 6) serial.shift();
  },
});

let origin = performance.now();
setInterval(() => {
  const now = performance.now();
  const behind = (now - origin) / 1000 - uno.seconds;
  if (behind > 0.25) origin = now - uno.seconds * 1000 - 50; // slept or too slow: don't race to catch up
  uno.runUntil((performance.now() - origin) / 1000);
}, 10);

const state = () => ({
  lines: uno.lcd.lines,
  serial,
  air: uno.sensor.air,
  connected: uno.sensor.connected,
  seconds: uno.seconds,
});
setInterval(() => {
  const message = `data: ${JSON.stringify(state())}\n\n`;
  for (const client of clients) client.write(message);
}, 100);

const files = {
  "/": ["./board.html", "text/html; charset=utf-8"],
  "/elements.js": [
    "./node_modules/@wokwi/elements/dist/wokwi-elements.bundle.min.js",
    "text/javascript",
  ],
};

const server = createServer(async (request, response) => {
  if (files[request.url]) {
    const [path, type] = files[request.url];
    return response.writeHead(200, { "Content-Type": type }).end(readFileSync(here(path)));
  }
  if (request.url === "/state") {
    response.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store" });
    clients.add(response);
    return request.on("close", () => clients.delete(response));
  }
  if (request.url === "/air" && request.method === "POST") {
    let body = "";
    for await (const chunk of request) body += chunk;
    try {
      const { tempC, humidity, connected } = JSON.parse(body);
      if (Number.isFinite(tempC)) uno.sensor.air.tempC = tempC;
      if (Number.isFinite(humidity)) uno.sensor.air.humidity = humidity;
      if (typeof connected === "boolean") uno.sensor.connected = connected;
      return response.writeHead(204).end();
    } catch {
      return response.writeHead(400).end("Expected JSON");
    }
  }
  response.writeHead(404).end("Not found");
});
server.on("error", (error) => {
  console.error(`Board view could not start on port ${port}: ${error.message}`);
  process.exit(1);
});
server.listen(port, "127.0.0.1", () => console.error(`Board view: http://localhost:${port}`));
