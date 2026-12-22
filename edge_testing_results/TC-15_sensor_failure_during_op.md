# TC-15: 5 simultaneous sensor faults in 108-appliance fleet

- **Test ID:** `TC-15`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**

## Initial Conditions
Operating 108-appliance fleet with hundreds of active sensors.

## Action
Inject 5 simultaneous stuck_at (777.0) sensor faults during active execution.

## Expected Result
All 5 faulted sensors freeze at 777.0 while remaining sensors and building power stay unaffected.

## Actual Result
5 simultaneous sensor faults froze at 777.0 while remaining 363 sensors and 108-appliance load ran normally.

## Evidence
```text
Active fleet: 108 appliances, 368 sensors
Simultaneous stuck_at (777.0) faults injected: 5/5 matched 777.0
Healthy control sensor R01-C01-A02-S02: value=7.84, quality=GOOD
Total building power unaffected: 157.53 kW
```
