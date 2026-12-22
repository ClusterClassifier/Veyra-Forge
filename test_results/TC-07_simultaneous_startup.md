# TC-07: Simultaneous appliance startup

- **Test ID:** `TC-07`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**
- **Execution Time:** `54.13 ms`

## Initial Conditions
Four 1.5 kW heaters on a 63 A circuit, all starting OFF.

## Action
Submit 4 startup commands within the same tick.

## Expected Result
All 4 commands accepted and combined load (~6 kW) calculated accurately.

## Actual Result
All 4 simultaneous commands applied at tick 13; combined load=5667.4 W.

## Evidence
```text
Commands issued in same tick: 4 (all accepted=True)
Applied tick: 13 | Combined circuit active power: 5667.4 W
```
