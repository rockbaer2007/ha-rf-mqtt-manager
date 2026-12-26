# Changelog

## 0.1.7

- Delayed cross-receiver copies no longer create a second pulse after the original pulse ended.
- Copies extend active pulse/motion timers; finished timers stay off. Same-source debounce remains separate.
- Includes configurable duplicate/learning windows from 0.1.6. 65 Python tests and Node panel tests.

## 0.1.6

- Per-device cross-receiver duplicate window, 0–10 seconds; legacy default 0.5 s, 0 disables it.
- Saved per-source learning duration, 1–600 seconds; manual learning capped at 10 minutes.
- Live remaining time and explicit stop; no permanent learning across restarts.
- 62 Python tests and Node panel tests, including delayed replicas and automatic expiry.

## 0.1.5

- Opt-in multi-source reception with explicit additional receiver/topic selection.
- Cross-receiver duplicate filtering for button events and latched contacts (0.5 s).
- Pulse and motion timers still extend with matching receptions.
- Device/receiver collision validation and stable existing IDs.
- 53 Python tests plus panel regression tests.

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
