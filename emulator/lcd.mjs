// The part of an HD44780 LCD controller that LiquidCrystal uses in 4-bit mode.
export class Lcd1602 {
  constructor() {
    this.ram = new Uint8Array(128).fill(0x20);
    this.address = 0;
    this.eightBit = true;
    this.highNibble = null;
  }

  // Called on every falling edge of the Enable pin.
  latch(isData, nibble) {
    if (this.eightBit) return this.command(nibble << 4);
    if (this.highNibble === null) {
      this.highNibble = nibble;
      return;
    }
    const byte = (this.highNibble << 4) | nibble;
    this.highNibble = null;
    if (isData) {
      this.ram[this.address] = byte;
      this.address = (this.address + 1) & 0x7f;
    } else {
      this.command(byte);
    }
  }

  command(byte) {
    if (byte & 0x80) this.address = byte & 0x7f;
    else if (byte & 0x40) return; // custom characters are not used by Tempest
    else if (byte & 0x20) this.eightBit = Boolean(byte & 0x10);
    else if (byte & 0x1c) return; // shift, display and entry mode: defaults are fine
    else if (byte & 0x02) this.address = 0;
    else if (byte & 0x01) {
      this.ram.fill(0x20);
      this.address = 0;
    }
  }

  get lines() {
    const row = (start) => String.fromCharCode(...this.ram.slice(start, start + 16));
    return [row(0x00), row(0x40)];
  }
}
