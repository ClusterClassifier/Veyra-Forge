# TC-18: Live command injection during threaded 108-appliance run

- **Test ID:** `TC-18`
- **Category:** 4. Engine & Reliability
- **Pass/Fail:** **PASS**

## Initial Conditions
Running background orchestrator thread with 108 appliances at 50 ms/tick.

## Action
Submit actuator ON command while simulation ticks are actively executing.

## Expected Result
Command acknowledged cleanly and applied at tick boundary with zero errors.

## Actual Result
Mid-run command in 108-appliance threaded run acknowledged in 163.82 ms and applied at tick 4.

## Evidence
```text
Active threaded fleet: 108 appliances
Submitted mid-execution: ok=True, status=APPLIED, latency=163.82 ms
Applied tick=4, current=0.15000000000000002, target=1.0
Simulation state=RUNNING, tick=3, last_error=None
```
