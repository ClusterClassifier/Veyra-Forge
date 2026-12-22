# TC-15: Sensor or actuator failure during operation

- **Test ID:** `TC-15`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**
- **Execution Time:** `24.42 ms`

## Initial Conditions
Operating heater with multiple attached sensors.

## Action
Inject stuck_at (777.0) sensor fault on first sensor during active run.

## Expected Result
Faulted sensor reports 777.0 while unrelated sensors and load run normally.

## Actual Result
Sensor R01-C01-A01-S01 froze at 777.0 while unrelated sensor R01-C01-A01-S02 (22.0) and electrical load continued normally.

## Evidence
```text
Faulted sensor R01-C01-A01-S01: value=777.0 (expected 777.0)
Unrelated sensor R01-C01-A01-S02: value=22.0, quality=GOOD
Supply power unaffected: 1979.8 W
```
