// Minimal Intel HEX loader for the 32 KB flash of an ATmega328P.
export function loadHex(source) {
  const bytes = new Uint8Array(0x8000);
  for (const line of source.split(/\r?\n/)) {
    if (!line.startsWith(":") || line.slice(7, 9) !== "00") continue;
    const count = parseInt(line.slice(1, 3), 16);
    const address = parseInt(line.slice(3, 7), 16);
    for (let i = 0; i < count; i++) {
      bytes[address + i] = parseInt(line.slice(9 + i * 2, 11 + i * 2), 16);
    }
  }
  return new Uint16Array(bytes.buffer);
}
