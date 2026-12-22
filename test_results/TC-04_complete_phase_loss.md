# TC-04: Complete phase loss

- **Test ID:** `TC-04`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**
- **Execution Time:** `16.41 ms`

## Initial Conditions
Three-phase supply feeding active heaters on L1, L2, and L3.

## Action
Inject supply phase_loss fault on L2.

## Expected Result
L2 voltage/current drop to 0 and L2 appliance de-energizes while L1/L3 stay live.

## Actual Result
L2 dropped to 0 V / 0 A (L2 appliance de-energized), while L1 (230.0 V) and L3 (230.0 V) continued operating.

## Evidence
```text
Inject tick=1, Detect tick=2, Latency=1 tick
Phase voltages: L1=230.0 V, L2=0.0 V, L3=230.0 V
Phase currents: L1=4.326 A, L2=0.0 A, L3=12.847 A
L2 appliance energized=False (P=0.0 W)
L1 appliance energized=True (P=989.8696835417296 W)
```
