# TC-01: Zero-load electrical circuit

- **Test ID:** `TC-01`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**
- **Execution Time:** `39.38 ms`

## Initial Conditions
Energised single-phase circuit (230 V) with 0 connected appliances.

## Action
Run simulation for 10 ticks.

## Expected Result
Voltage stays consistent with 230 V supply; current and power remain 0.

## Actual Result
Circuit energized at 230.00 V across 10 ticks with 0.0000 A and 0.0000 W.

## Evidence
```text
Ticks executed: 10
Supply L1 voltage: 230.0000 V (nominal 230.0 V, error=0.0000%)
Circuit R01-C01 energized=True, current=0.000000 A, active_power=0.000000 W
```
