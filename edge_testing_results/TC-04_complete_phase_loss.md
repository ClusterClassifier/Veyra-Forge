# TC-04: Complete phase loss under 108-appliance load

- **Test ID:** `TC-04`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**

## Initial Conditions
Three-phase 108-appliance building (36 appliances per phase) operating under full load.

## Action
Inject supply phase_loss fault on L2.

## Expected Result
L2 voltage/current drop to 0 in 1 tick (all 36 L2 appliances off) while all 72 L1/L3 appliances stay live.

## Actual Result
L2 dropped to 0 V / 0 A in 1 tick (all 36 L2 appliances off; all 72 L1/L3 appliances stayed live).

## Evidence
```text
Active fleet: 108 appliances (36 per phase)
Inject tick=1, Detect tick=2, Latency=1 tick
Phase voltages: L1=230.00 V, L2=0.00 V, L3=230.00 V
Phase currents: L1=155.65 A, L2=0.00 A, L3=155.65 A
L2 de-energized appliances: 36/36 | L1+L3 still powered: 72/72
```
