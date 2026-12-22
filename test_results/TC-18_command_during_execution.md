# TC-18: Command received during simulation execution

- **Test ID:** `TC-18`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**
- **Execution Time:** `456.07 ms`

## Initial Conditions
Running background orchestrator thread at 50 ms/tick.

## Action
Submit actuator ON command while simulation ticks are actively executing.

## Expected Result
Command acknowledged cleanly and applied at tick boundary without error.

## Actual Result
Mid-run command acknowledged in 13.65 ms and applied cleanly at tick 8.

## Evidence
```text
Submitted mid-execution: ok=True, status=APPLIED, latency=13.65 ms
Applied tick=8, current=0.3, target=1.0
Simulation state=RUNNING, tick=8, last_error=None
```
