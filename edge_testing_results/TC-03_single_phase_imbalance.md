# TC-03: Extreme 3-phase imbalance (108 appliances)

- **Test ID:** `TC-03`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**

## Initial Conditions
Three-phase 36-room / 108-appliance fleet with 10:1 phase load ratio (L1=300 W, L2=900 W, L3=3000 W per appliance).

## Action
Energize all 108 appliances and step simulation.

## Expected Result
Phase currents solve cleanly with L3 > L2 > L1 and calculated imbalance >80%.

## Actual Result
108-appliance 3-phase fleet: L1=46.9 A, L2=140.2 A, L3=461.8 A (imbalance 113.52%).

## Evidence
```text
Active fleet: 108 appliances across 36 rooms (3-phase)
Phase currents: L1=46.88 A, L2=140.16 A, L3=461.81 A
Mean phase current: 216.28 A | Max deviation: 245.53 A | Imbalance: 113.52%
```
