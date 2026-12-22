# TC-19: Save & restore 108-appliance fleet with multi-fault .fhr archive

- **Test ID:** `TC-19`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**

## Initial Conditions
36-room / 108-appliance multi-plugin fleet with 2 active faults (voltage_sag + sensor stuck_at).

## Action
Save verified .fhr archive, shut down, and restore into fresh world.

## Expected Result
All persistent fields (tick, counts, room temp, 2 active faults) match 100%.

## Actual Result
All 6/6 fields (108 appliances, 36 rooms, 2 active faults) restored identically (100.0%).

## Evidence
```text
Archive verified: complex_fleet_108.fhr (1939877 bytes)
Pre-save fields : {'tick': 12, 'sim_time_ms': 1200, 'room_count': 36, 'appliance_count': 108, 'room_temp_c': 20.6, 'active_faults': 2}
Post-restore    : {'tick': 12, 'sim_time_ms': 1200, 'room_count': 36, 'appliance_count': 108, 'room_temp_c': 20.6, 'active_faults': 2}
State recovery accuracy: 6/6 (100.0%)
```
