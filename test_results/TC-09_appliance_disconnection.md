# TC-09: Appliance disconnection during operation

- **Test ID:** `TC-09`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**
- **Execution Time:** `161.09 ms`

## Initial Conditions
Active 2 kW heater running on R01-C01.

## Action
Remove appliance via 'infra remove R01-C01-A01 --cascade'.

## Expected Result
Load drops to 0 W with zero stale references and valid registry integrity.

## Actual Result
Appliance removed cleanly: load dropped 1979.8 W -> 0.0 W; registry integrity valid.

## Evidence
```text
Load before removal: 1979.8 W | Load after removal: 0.0 W
Remove command ok=True (Controlled restart complete for infra.remove (new run_id=RUN-6CBE0683))
Remaining appliances: 0 | Registry integrity valid=True
```
