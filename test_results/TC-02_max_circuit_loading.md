# TC-02: Maximum circuit loading

- **Test ID:** `TC-02`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**
- **Execution Time:** `25.69 ms`

## Initial Conditions
10 A MCB circuit (thermal tau=2 s) with two heaters totaling 4.5 kW (~19.5 A).

## Action
Energize both heaters beyond rated capacity and step up to 40 ticks.

## Expected Result
Increased current calculated accurately; MCB trips thermally and isolates circuit.

## Actual Result
Peak current reached 19.14 A (191.4% rating); MCB tripped (THERMAL_OVERLOAD) at tick 8.

## Evidence
```text
MCB rated current: 10.0 A | Peak circuit current: 19.14 A (191.4% of rating)
Protection response: state=TRIPPED, reason=THERMAL_OVERLOAD, thermal_load=101.36%
Detection tick: 8
```
