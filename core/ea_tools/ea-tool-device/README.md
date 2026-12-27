# Device

Queries device and system information through one unified tool.

## What it does

A single `device` tool with an `action` parameter selecting the operation:

- **info** — hardware info (CPU, RAM, disk, GPU) with an optional detail mode.
- **battery** — battery state (charge %, AC status, time remaining).
- **location** — geographic location and timezone.
- **network** — network interfaces (IPs, MACs, link state).
- **sensor** — hardware sensor readings (accelerometer, gyroscope, etc.).

## How to use

The agent calls `device` with `action` (and `detail` for info). Use it to answer "what kind of machine am I on", to size workloads, to decide whether to defer work on battery, or to diagnose connectivity.

## Configuration

None required. Each category is gated by Settings > Device Permissions (`info` needs one of `system` / `hardware` / `gpu`); a disabled category returns a "Permission denied" message.

## Requirements

Bundled with Encre Agent; reads the local system, no external dependencies.
