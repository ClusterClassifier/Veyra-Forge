# TC-03: Single-phase load imbalance

- **Test ID:** `TC-03`
- **Category:** 1. Electrical System
- **Pass/Fail:** **PASS**
- **Execution Time:** `29.26 ms`

## Initial Conditions
Three-phase supply (L1/L2/L3) with unequal heater loads (1 kW, 2 kW, 5 kW).

## Action
Energize all three phases and step simulation.

## Expected Result
Phase currents and calculated imbalance reflect unequal loading (L3 > L2 > L1).

## Actual Result
L1=4.33 A, L2=8.61 A, L3=21.20 A -> calculated imbalance 86.32%.

## Evidence
```text
Phase currents: L1=4.326 A, L2=8.608 A, L3=21.198 A
Mean phase current: 11.377 A | Max deviation: 9.821 A | Imbalance: 86.32%
```
