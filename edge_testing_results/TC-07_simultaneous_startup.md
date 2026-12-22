# TC-07: Simultaneous startup of 108 appliances

- **Test ID:** `TC-07`
- **Category:** 2. Appliance & Load
- **Pass/Fail:** **PASS**

## Initial Conditions
108 heaters (1.5 kW each) across 36 rooms, all starting OFF.

## Action
Submit all 108 startup commands in the same tick and step 12 ticks.

## Expected Result
All 108 commands accepted and combined building load (>140 kW) solved accurately.

## Actual Result
All 108 simultaneous startup commands applied cleanly; combined building load=160.33 kW.

## Evidence
```text
Simultaneous startup commands in same tick: 108 (all accepted=True)
Appliances energized >1 kW: 108/108
Applied tick: 13 | Total building active power: 160.33 kW
```
