# TC-11: Sensor measurement saturation

- **Test ID:** `TC-11`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**
- **Execution Time:** `0.07 ms`

## Initial Conditions
BaseSensor configured with restricted range [0.0, 100.0].

## Action
Feed physical values -25.0 and 175.0 beyond lower/upper limits.

## Expected Result
Reported values clip/saturate cleanly at 0.0 and 100.0.

## Actual Result
Out-of-range inputs (-25.0, 175.0) clipped cleanly to (0.0, 100.0).

## Evidence
```text
Configured range: [0.0, 100.0]
Actual=-25.0 -> Reported=0.0 (quality=OUT_OF_RANGE)
Actual=175.0 -> Reported=100.0 (quality=OUT_OF_RANGE)
```
