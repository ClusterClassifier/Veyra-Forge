# TC-08: Appliance operating at boundary condition

- **Test ID:** `TC-08`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**
- **Execution Time:** `1.53 ms`

## Initial Conditions
Heater plugin with schema minimum rated_power_w = 50.0 W.

## Action
Instantiate at 50.0 W (boundary) and at 1.0 W (below minimum).

## Expected Result
Valid 50.0 W accepted; out-of-bounds 1.0 W rejected with validation error.

## Actual Result
Boundary value 50.0 W accepted; out-of-bounds 1.0 W rejected (Parameter 'rated_power_w'=1.0 < min 50.0 for plugin 'heater').

## Evidence
```text
Valid boundary (rated_power_w=50.0): accepted=True
Beyond boundary (rated_power_w=1.0): rejected=True (Parameter 'rated_power_w'=1.0 < min 50.0 for plugin 'heater')
```
