# TC-14: Actuator command outside permitted range

- **Test ID:** `TC-14`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**
- **Execution Time:** `13.79 ms`

## Initial Conditions
Heating element actuator with range [0.0, 1.0].

## Action
Submit commands -5.0 (below min) and 99.0 (above max).

## Expected Result
Both invalid commands rejected; actuator state remains unchanged.

## Actual Result
Out-of-range values (-5.0, 99.0) rejected by validation; actuator stayed at 1.0.

## Evidence
```text
Actuator range: [0.0, 1.0]
validate_target(-5.0): valid=False, errors=('OUT_OF_RANGE: -5.0 < min_value 0.0 on R01-C01-A01-X01',)
validate_target(99.0): valid=False, errors=('OUT_OF_RANGE: 99.0 > max_value 1.0 on R01-C01-A01-X01',)
State before=1.0 -> after rejected commands=1.0
```
