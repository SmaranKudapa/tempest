// A DHT11 at the wire level. The firmware's DHT library times these pulses in
// CPU cycles, so the emulated sensor has to answer with datasheet timing.
import { PinState } from "avr8js";

const CYCLES_PER_US = 16;

export function encodeFrame(tempC, humidity) {
  const rh = Math.round(Math.min(95, Math.max(5, humidity)));
  const tenths = Math.round(Math.min(60, Math.max(0, tempC)) * 10);
  const frame = [rh, 0, Math.floor(tenths / 10), tenths % 10];
  return [...frame, frame.reduce((sum, byte) => sum + byte, 0) & 0xff];
}

export class Dht11 {
  constructor(cpu, port, pin) {
    this.cpu = cpu;
    this.port = port;
    this.pin = pin;
    this.air = { tempC: 22, humidity: 45 };
    this.connected = true;
    this.lowSince = null;
    port.setPin(pin, true); // idle bus: pull-up holds the line high
    port.addListener(() => this.onBusChange());
  }

  onBusChange() {
    const state = this.port.pinState(this.pin);
    if (state === PinState.Low) {
      this.lowSince ??= this.cpu.cycles;
      return;
    }
    if (this.lowSince === null) return;

    const heldLowMs = (this.cpu.cycles - this.lowSince) / CYCLES_PER_US / 1000;
    this.lowSince = null;
    this.port.setPin(this.pin, true);
    if (this.connected && heldLowMs >= 18) this.reply();
  }

  reply() {
    // [line level, microseconds]
    const pulses = [[true, 30], [false, 80], [true, 80]];
    for (const byte of encodeFrame(this.air.tempC, this.air.humidity)) {
      for (let bit = 7; bit >= 0; bit--) {
        pulses.push([false, 50], [true, (byte >> bit) & 1 ? 70 : 27]);
      }
    }
    pulses.push([false, 50]);

    // Schedule against absolute time so rounding never accumulates.
    let at = this.cpu.cycles;
    const step = (index) => {
      if (index === pulses.length) return this.port.setPin(this.pin, true);
      const [level, us] = pulses[index];
      this.port.setPin(this.pin, level);
      at += us * CYCLES_PER_US;
      this.cpu.addClockEvent(() => step(index + 1), Math.max(1, at - this.cpu.cycles));
    };
    step(0);
  }
}
