// An Arduino Uno wired exactly like the Tempest prototype:
//   DHT11 data -> D2,  LCD D4..D7 -> D3..D6,  LCD RS -> D7,  LCD Enable -> D8
import {
  AVRIOPort, AVRTimer, AVRUSART, CPU, PinState, avrInstruction,
  portBConfig, portDConfig, timer0Config, timer1Config, timer2Config, usart0Config,
} from "avr8js";
import { Dht11 } from "./dht11.mjs";
import { loadHex } from "./hex.mjs";
import { Lcd1602 } from "./lcd.mjs";

export const CLOCK_HZ = 16_000_000;

export class TempestUno {
  constructor(hexSource, { onLine = () => {} } = {}) {
    this.cpu = new CPU(loadHex(hexSource));
    this.timers = [timer0Config, timer1Config, timer2Config].map((c) => new AVRTimer(this.cpu, c));
    const portB = new AVRIOPort(this.cpu, portBConfig);
    const portD = new AVRIOPort(this.cpu, portDConfig);

    this.sensor = new Dht11(this.cpu, portD, 2);
    this.lcd = new Lcd1602();
    portB.addListener((value, oldValue) => {
      if (!(oldValue & 1) || value & 1) return;
      const high = (pin) => portD.pinState(pin) === PinState.High;
      const nibble = [3, 4, 5, 6].reduce((n, pin, bit) => n | (high(pin) << bit), 0);
      this.lcd.latch(high(7), nibble);
    });

    let buffer = "";
    this.usart = new AVRUSART(this.cpu, usart0Config, CLOCK_HZ);
    this.usart.onByteTransmit = (byte) => {
      const char = String.fromCharCode(byte);
      if (char === "\n") {
        onLine(buffer.trimEnd());
        buffer = "";
      } else {
        buffer += char;
      }
    };
  }

  get seconds() {
    return this.cpu.cycles / CLOCK_HZ;
  }

  runUntil(seconds) {
    const target = seconds * CLOCK_HZ;
    while (this.cpu.cycles < target) {
      avrInstruction(this.cpu);
      this.cpu.tick();
    }
  }
}
