# TC-08: Appliance parameter boundary & extreme invalid inputs

- **Test ID:** `TC-08`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**

## Initial Conditions
Heater plugin with schema minimum rated_power_w = 50.0 W.

## Action
Instantiate at 50.0 W (boundary) and at extreme invalid values (-500.0, 0.0, 1.0 W).

## Expected Result
Valid 50.0 W accepted; all 3 invalid values rejected with validation errors.

## Actual Result
Boundary value 50.0 W accepted; all 3 extreme invalid values (-500.0, 0.0, 1.0 W) rejected cleanly.

## Evidence
```text
Valid lower boundary (rated_power_w=50.0 W): accepted=True
Invalid value (rated_power_w=-500.0 W): rejected=True (Parameter 'rated_power_w'=-500.0 < min 50.0 for plugin 'heater')
Invalid value (rated_power_w=0.0 W): rejected=True (Parameter 'rated_power_w'=0.0 < min 50.0 for plugin 'heater')
Invalid value (rated_power_w=1.0 W): rejected=True (Parameter 'rated_power_w'=1.0 < min 50.0 for plugin 'heater')
```
