# TC-16: Deterministic replay

- **Test ID:** `TC-16`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**
- **Execution Time:** `103.39 ms`

## Initial Conditions
Fixed seed (42), identical defaults config, and active heater.

## Action
Run 3 completely independent 25-tick simulations and hash final state.

## Expected Result
All 3 runs produce identical SHA-256 state hashes and tick counts.

## Actual Result
3/3 independent 25-tick runs produced identical SHA-256 hash (d60d790da40f5be9...).

## Evidence
```text
3 independent runs (seed=42, 25 ticks): ticks=[25, 25, 25]
State hashes: ['d60d790da40f5be99280557bf57d4eae1e2c0356d9f33c3847ad61aabeb658e5', 'd60d790da40f5be99280557bf57d4eae1e2c0356d9f33c3847ad61aabeb658e5', 'd60d790da40f5be99280557bf57d4eae1e2c0356d9f33c3847ad61aabeb658e5']
Replay consistency: 3/3 (100.0%)
```
