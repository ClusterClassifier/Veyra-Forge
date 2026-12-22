# TC-16: Deterministic replay of 108-appliance fleet

- **Test ID:** `TC-16`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**

## Initial Conditions
Fixed seed (42), identical 36-room / 108-appliance multi-plugin configuration.

## Action
Run 3 completely independent 20-tick simulations and SHA-256 hash full building state.

## Expected Result
All 3 runs produce bit-for-bit identical SHA-256 hashes.

## Actual Result
3/3 independent 20-tick runs of the 108-appliance fleet produced identical SHA-256 hash (cfe27932bb14ba1e...).

## Evidence
```text
3 independent runs of 108-appliance fleet (seed=42, 20 ticks): ticks=[20, 20, 20]
State SHA-256 hashes: ['cfe27932bb14ba1ea6a73822228a777c536f54a1003d324a2dacda6d11834a4f', 'cfe27932bb14ba1ea6a73822228a777c536f54a1003d324a2dacda6d11834a4f', 'cfe27932bb14ba1ea6a73822228a777c536f54a1003d324a2dacda6d11834a4f']
Replay consistency: 3/3 (100.0%)
```
