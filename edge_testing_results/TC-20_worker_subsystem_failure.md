# TC-20: Solver crash isolation in threaded 108-appliance run

- **Test ID:** `TC-20`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**

## Initial Conditions
Running background orchestrator thread executing 108-appliance fleet.

## Action
Force controlled RuntimeError inside electrical solver during live execution.

## Expected Result
Failure detected rapidly; engine enters ERROR state and shuts down cleanly.

## Actual Result
Subsystem crash in 108-appliance run detected in 82.8 ms; engine safely entered ERROR state.

## Evidence
```text
Active threaded fleet: 108 appliances
Failure detected in: 82.8 ms
Simulation state transitioned to: ERROR
Recorded last_error: {'error_type': 'RuntimeError', 'error_category': 'ELECTRICAL_SOLVER', 'message': 'Simulated controlled subsystem failure', 'tick': 1, 'sim_time_ms': 50}
```
