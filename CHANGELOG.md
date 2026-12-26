# Changelog

## 0.1.4

- Learning checkboxes and multi-code selection, stable across polling and repeated receptions.
- Explicit open/closed assignment with door/window type and an optional shared image.
- One latched contact binary sensor without a reset timer; native last-state restoration.
- Existing individual devices, settings and entity identifiers preserved.
- 44 Python tests plus panel selection/polling regression tests.

## 0.1.3 — First public release

- Multiple configurable MQTT sources and explicit RF-code learning.
- Native pulse, press event and image entities with stable identifiers.
- Optional independent, retriggerable motion sensor per device.
- Shared image gallery with content deduplication.
- Tested with Sonoff RF Bridge 433 running Tasmota firmware.
- DE/EN/FR documentation and manual-install ZIP.
- 35 local tests and native validation on Home Assistant Core 2026.12.3.

Existing settings and entity IDs remain unchanged. This publication does not
require reinstalling an already working 0.1.3 installation.
