# TC-17: Pause & resume mid-ramp under active voltage sag

- **Test ID:** `TC-17`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**

## Initial Conditions
Air conditioner compressor ramping from 0.0 to 1.0 with an active 20% supply voltage_sag.

## Action
Pause mid-ramp at tick 6, verify frozen state, then resume 20 ticks.

## Expected Result
Resumes cleanly from exact paused value to 1.00 without skipping or repeating.

## Actual Result
Paused cleanly mid-ramp under active voltage sag at tick 6 (0.25) and resumed to 1.00.

## Evidence
```text
Mid-transition pause under active 20% voltage_sag at tick 6: compressor=0.250
While paused: tick=6, compressor=0.250
After resume (+20 ticks) at tick 26: compressor=1.000
```
