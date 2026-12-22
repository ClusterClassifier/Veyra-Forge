# TC-17: Pause and resume at critical transition

- **Test ID:** `TC-17`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**
- **Execution Time:** `85.25 ms`

## Initial Conditions
Air conditioner compressor ramping from 0.0 to 1.0.

## Action
Pause mid-ramp at tick 6, verify frozen state, then resume 20 ticks.

## Expected Result
Resumes cleanly from exact paused state without skipping or repeating.

## Actual Result
Paused cleanly mid-ramp at tick 6 (0.25) and resumed to full 1.00 without skipping or repeating.

## Evidence
```text
Mid-transition pause at tick 6: compressor=0.250
While paused: tick=6, compressor=0.250
After resume (+20 ticks) at tick 26: compressor=1.000
```
