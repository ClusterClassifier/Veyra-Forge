# TC-20: Unexpected worker or subsystem failure

- **Test ID:** `TC-20`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**
- **Execution Time:** `154.78 ms`

## Initial Conditions
Running background orchestrator thread.

## Action
Force controlled RuntimeError inside electrical solver during execution.

## Expected Result
Failure detected rapidly; engine enters ERROR state and shuts down cleanly.

## Actual Result
Subsystem failure detected in 25.4 ms; engine safely entered ERROR state and shut down cleanly.

## Evidence
```text
Failure detected in: 25.4 ms
Simulation state transitioned to: ERROR
Recorded last_error: {'error_type': 'RuntimeError', 'error_category': 'ELECTRICAL_SOLVER', 'message': 'Simulated controlled subsystem failure', 'tick': 2, 'sim_time_ms': 100, 'wall_time_iso': '2026-12-22T15:17:58.737095+00:00'}
```
