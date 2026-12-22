# TC-05: Extreme voltage drop (6.0 ohm cable)

- **Test ID:** `TC-05`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**

## Initial Conditions
Circuit with severe 6.0 ohm cable resistance feeding a 3.5 kW resistive load.

## Action
Energize load and compare terminal voltage against analytical Ohm's law voltage divider.

## Expected Result
Severe voltage drop (>55 V) matches analytical reference within <0.5% error.

## Actual Result
Severe 66.29 V drop (230.00 V -> 163.71 V at 10.83 A; analytical error 0.0000%).

## Evidence
```text
Source voltage: 230.00 V | Total series resistance: 6.12 ohm (6.0 ohm cable)
Measured current: 10.8315 A (analytical: 10.8315 A)
Measured load-side voltage: 163.7110 V (analytical: 163.7110 V, drop=66.29 V)
Analytical error: 0.0000%
```
