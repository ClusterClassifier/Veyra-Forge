# TC-09: Live cascade disconnection in 108-appliance fleet

- **Test ID:** `TC-09`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**

## Initial Conditions
108 active 2 kW heaters running across 36 rooms.

## Action
Remove R01-C01-A01 live via 'infra remove R01-C01-A01 --cascade'.

## Expected Result
Fleet drops cleanly to 107 appliances with proportional load drop and valid registry integrity.

## Actual Result
Removed R01-C01-A01 live from 108-appliance fleet (108->107); load dropped 1952.9 W with valid registry integrity.

## Evidence
```text
Fleet appliances before=108 -> after=107
Building load before=213.04 kW -> after=211.08 kW (delta=-1952.9 W)
Remove command ok=True (Controlled restart complete for infra.remove (new run_id=RUN-097317A3))
Registry integrity valid=True
```
