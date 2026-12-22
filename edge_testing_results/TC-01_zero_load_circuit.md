# TC-01: Zero-load 36-circuit bus

- **Test ID:** `TC-01`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**

## Initial Conditions
36 energized single-phase circuits (230 V) with 0 connected appliances.

## Action
Run simulation for 20 ticks across all 36 circuits.

## Expected Result
Voltage stays at 230.0 V; branch current and active power remain 0.0 across all 36 circuits.

## Actual Result
All 36 unloaded circuits stayed energized at 230.00 V across 20 ticks with 0.0000 A and 0.0000 W.

## Evidence
```text
Energized circuits: 36/36 (all_energized=True) across 20 ticks
Supply L1 voltage: 230.0000 V (nominal 230.0 V, error=0.0000%)
Max branch current: 0.000000 A | Max branch active power: 0.000000 W
```
