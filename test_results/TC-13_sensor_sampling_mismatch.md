# TC-13: Sensor sampling-rate mismatch

- **Test ID:** `TC-13`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**
- **Execution Time:** `30.15 ms`

## Initial Conditions
Appliance with fast (1-tick) and slow (multi-tick) sensors.

## Action
Run simulation for 20 ticks and record sampling timestamps.

## Expected Result
Each sensor samples at its configured interval with zero duplicate timestamps.

## Actual Result
Fast sensor sampled 20/20 ticks; slow sensor (interval 10) sampled 2 times with zero duplicates.

## Evidence
```text
Fast sensor (R01-C01-A01-S03, interval=1): expected=20, actual=20
Slow sensor (R01-C01-A01-S01, interval=10): expected~=2, actual=2, ticks=[10, 20]
```
