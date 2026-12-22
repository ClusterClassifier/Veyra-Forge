# TC-10: Rapid 20-command conflicting burst

- **Test ID:** `TC-10`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**

## Initial Conditions
Single heater initialized OFF.

## Action
Send 20 alternating ON/OFF/ON actuator commands in rapid succession.

## Expected Result
All 20 commands execute deterministically; final target matches last command (ON).

## Actual Result
20 rapid conflicting commands processed deterministically; final target matched last command (1.0).

## Evidence
```text
Rapid contradictory burst submitted: 20 commands (all accepted=True)
Expected final target=1.0 | Actual target=1.0, current=0.30000000000000004
Last updated tick=4
```
