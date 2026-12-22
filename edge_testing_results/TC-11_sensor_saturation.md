# TC-11: Extreme sensor saturation (+/-10,000)

- **Test ID:** `TC-11`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**

## Initial Conditions
BaseSensor configured with restricted range [0.0, 100.0].

## Action
Feed extreme physical values -10000.0 and +10000.0 beyond limits.

## Expected Result
Reported values saturate cleanly at 0.0 and 100.0.

## Actual Result
Extreme out-of-range inputs (-10000.0, +10000.0) clipped cleanly to (0.0, 100.0).

## Evidence
```text
Configured range: [0.0, 100.0]
Actual=-10000.0 -> Reported=0.0 (quality=OUT_OF_RANGE)
Actual=+10000.0 -> Reported=100.0 (quality=OUT_OF_RANGE)
```
