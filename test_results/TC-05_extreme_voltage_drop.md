# TC-05: Extreme voltage drop

- **Test ID:** `TC-05`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**
- **Execution Time:** `11.50 ms`

## Initial Conditions
Circuit with high cable resistance (2.5 ohm) feeding a 3 kW resistive load.

## Action
Energize load and measure terminal voltage vs analytical voltage divider.

## Expected Result
Voltage drop matches Ohm's law within <0.5% error.

## Actual Result
Voltage dropped from 230.00 V to 200.25 V at 11.36 A (analytical error 0.0000%).

## Evidence
```text
Source voltage: 230.00 V | Total series resistance: 2.62 ohm
Measured current: 11.3562 A (analytical: 11.3562 A)
Measured load-side voltage: 200.2469 V (analytical: 200.2469 V, drop=29.75 V)
Analytical error: 0.0000%
```
