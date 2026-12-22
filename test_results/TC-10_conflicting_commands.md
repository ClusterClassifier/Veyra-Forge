# TC-10: Conflicting appliance commands

- **Test ID:** `TC-10`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**
- **Execution Time:** `15.96 ms`

## Initial Conditions
Single heater initialized OFF.

## Action
Send ON -> OFF -> ON actuator commands in rapid succession.

## Expected Result
Commands execute in order; final state matches last applied command (ON).

## Actual Result
3 contradictory commands processed in order; final state matched last command (target=1.0).

## Evidence
```text
Cmd 1 (ON)  req_id=1a99e3bc-6934-4ed3-bfb4-6412c4c590cc ok=True
Cmd 2 (OFF) req_id=b7d250c1-7ee5-4344-8a7d-52093deeced3 ok=True
Cmd 3 (ON)  req_id=33dffd1b-7ce1-4ed5-9a38-288c4fc2a7c8 ok=True
Final actuator target=1.0, current=0.30000000000000004, last_updated_tick=4
```
