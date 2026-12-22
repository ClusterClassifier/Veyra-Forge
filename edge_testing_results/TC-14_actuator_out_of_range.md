# TC-14: Extreme out-of-range actuator commands (+/-1e6)

- **Test ID:** `TC-14`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**

## Initial Conditions
Heating element actuator with permitted range [0.0, 1.0].

## Action
Submit extreme commands -1e6, -5.0, 99.0, and +1e6.

## Expected Result
All 4 invalid commands rejected; actuator state remains unchanged.

## Actual Result
All 4 extreme out-of-range values ((-1000000.0, -5.0, 99.0, 1000000.0)) rejected; actuator remained at 1.0.

## Evidence
```text
Actuator permitted range: [0.0, 1.0]
validate_target(-1000000.0): valid=False, errors=('OUT_OF_RANGE: -1000000.0 < min_value 0.0 on R01-C01-A01-X01',)
validate_target(-5.0): valid=False, errors=('OUT_OF_RANGE: -5.0 < min_value 0.0 on R01-C01-A01-X01',)
validate_target(99.0): valid=False, errors=('OUT_OF_RANGE: 99.0 > max_value 1.0 on R01-C01-A01-X01',)
validate_target(1000000.0): valid=False, errors=('OUT_OF_RANGE: 1000000.0 > max_value 1.0 on R01-C01-A01-X01',)
State before=1.0 -> after rejected commands=1.0
```
