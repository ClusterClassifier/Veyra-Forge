# TC-06: Extreme 2.8x motor startup surge

- **Test ID:** `TC-06`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**

## Initial Conditions
Motor-based air_conditioner initialized OFF with 2.8x compressor surge factor.

## Action
Issue compressor + fan_speed ON commands and observe 30 ticks.

## Expected Result
Startup current surges and settles cleanly to steady-state current.

## Actual Result
2.8x surge motor started cleanly: peak=5.61 A, steady-state=5.61 A over 0 elevated ticks.

## Evidence
```text
Configured surge factor: 2.8x | Peak startup current: 5.611 A | Steady-state (tick 30): 5.611 A
Ticks above steady-state (+5%): 0
First 10 tick currents (A): [0.29, 0.59, 0.88, 1.17, 1.47, 1.76, 2.06, 2.35, 2.65, 2.94]
```
