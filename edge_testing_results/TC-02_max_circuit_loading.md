# TC-02: Extreme circuit overload (>400% MCB rating)

- **Test ID:** `TC-02`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**

## Initial Conditions
10 A MCB circuit (thermal tau=1 s) with four 2.5 kW heaters totaling 10 kW (~43 A).

## Action
Energize all four heaters simultaneously and step up to 30 ticks.

## Expected Result
Overload current exceeds 350% rating; MCB trips thermally and isolates circuit.

## Actual Result
Extreme overload reached 41.48 A (414.8% rating); MCB tripped (THERMAL_OVERLOAD) at tick 2.

## Evidence
```text
MCB rated current: 10.0 A | Applied load: 10,000 W across 4 heaters
Peak circuit current: 41.48 A (414.8% of rating)
Protection response: state=TRIPPED, reason=THERMAL_OVERLOAD, thermal_load=104.49%
Trip tick: 2
```
