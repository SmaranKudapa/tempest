#!/usr/bin/env bash
# Rebuild tempest_sensor_node.hex after editing the firmware.
# Needs arduino-cli: https://arduino.github.io/arduino-cli/latest/installation/
set -euo pipefail
cd "$(dirname "$0")"
arduino-cli core install arduino:avr
arduino-cli lib install "DHT sensor library" "Adafruit Unified Sensor" LiquidCrystal
out="$(mktemp -d)"
arduino-cli compile --fqbn arduino:avr:uno --output-dir "$out" ../firmware/tempest_sensor_node
cp "$out/tempest_sensor_node.ino.hex" tempest_sensor_node.hex
rm -r "$out"
npm test
