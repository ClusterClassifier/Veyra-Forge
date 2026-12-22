# TC-19: Save and restore during complex simulation

- **Test ID:** `TC-19`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**
- **Execution Time:** `55.09 ms`

## Initial Conditions
Multi-appliance world (heater + fridge) with active voltage_sag fault at tick 12.

## Action
Save verified .fhr archive, shut down, and restore into fresh world.

## Expected Result
All persistent fields (tick, room temp, counts, active fault) match 100%.

## Actual Result
All 6/6 persistent fields (100.0%) restored identically from .fhr archive.

## Evidence
```text
Archive verified: complex_sim.fhr (59635 bytes)
Pre-save fields : {'tick': 12, 'sim_time_ms': 1200, 'room_count': 1, 'appliance_count': 2, 'room_temp_c': 22.0, 'active_faults': 1}
Post-restore    : {'tick': 12, 'sim_time_ms': 1200, 'room_count': 1, 'appliance_count': 2, 'room_temp_c': 22.0, 'active_faults': 1}
State recovery accuracy: 6/6 (100.0%)
```
