# Veyra Forge Backend Simulation Engine

Veyra Forge is a deterministic, tick-driven electrical and building-appliance simulation backend implementing the FHR Simulator Architecture Baseline v1.0.

## Architecture Overview

- **`core/`**: Master clock, integer-tick scheduler, isolated deterministic RNG streams (`MT19937`), immutable-UUID object registry with non-reused hierarchical IDs, thread-safe event bus, and the 17-stage `SimulationOrchestrator`.
- **`configuration/`**: Dataclass schemas, multi-source JSON/YAML loader, cross-reference validation, and `defaults.json`.
- **`infrastructure/`**: Power supplies, distribution boards, MCBs, circuits, rooms, connection edges, and validated electrical topology graph.
- **`electrical/`**: Nodal steady-state RMS solver (single-phase and 3-phase `L1`/`L2`/`L3`), load admittance/power/current models, power aggregation, and thermal/magnetic MCB protection curves.
- **`appliances/`**: Isolated appliance plugins (`heater`, `air_conditioner`, `refrigerator`, `lighting`) and plugin registry.
- **`sensors/` & `actuators/`**: Decoupled measurement noise/bias/drift profiles, physical-vs-sensor fault separation, and rate-limited actuator ramping.
- **`faults/`**: Tick-scheduled, O(1)-indexed fault injection across `supply`, `circuit`, `appliance`, and `sensor` domains.
- **`communication/`**: MQTT topic/envelope schemas, command deduplication, outbound telemetry publisher, and `paho-mqtt` client with automatic offline/mock fallback.
- **`persistence/`**: Atomic `.fhr` ZIP archives with SHA-256 checksums, full state snapshots, sequenced JSONL event journals, checkpoint retention, and validated restore.
- **`terminal/`**: Live operator CLI and JSON-envelope control plane (`human` and `json` modes) routed strictly through the event bus.
- **`logs/`**: Structured rotating JSONL and console logging setup.

## Requirements

- Python 3.10+
- `numpy>=1.24`
- Optional: `paho-mqtt>=2.0` (for live MQTT broker connectivity; offline fallback is built in) and `pyyaml>=6.0` (for YAML config files).

## Quick Start

Run from the parent directory containing `veyra_forge/`:

```bash
python3 -m veyra_forge.main --help
python3 -m veyra_forge.main --terminal-mode human
python3 -m veyra_forge.main --config path/to/config.json --auto-start --seed 42
```

Or run directly:

```bash
python3 veyra_forge/main.py --terminal-mode json
```

## Running Tests

```bash
python3 -m unittest discover -s veyra_forge/tests -v
```
