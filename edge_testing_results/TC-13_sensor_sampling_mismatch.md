# TC-13: Sensor sampling-rate mismatch across 108-appliance fleet

- **Test ID:** `TC-13`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**

## Initial Conditions
108-appliance multi-plugin fleet with fast (1-tick) and slow (multi-tick) sensors.

## Action
Run simulation for 30 ticks and verify sampling cadences.

## Expected Result
Fast and slow sensors sample at configured intervals with zero duplicate timestamps.

## Actual Result
Across 368 fleet sensors: fast sampled 30/30 ticks; slow (interval 10) sampled 3 times with zero duplicates.

## Evidence
```text
Total sensors monitored in 108-appliance fleet: 368
Fast sensor (R01-C01-A01-S03, interval=1): expected=30, actual=30
Slow sensor (R01-C01-A01-S01, interval=10): expected~=3, actual=3, ticks=[10, 20, 30]
```
