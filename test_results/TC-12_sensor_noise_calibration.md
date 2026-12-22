# TC-12: Sensor noise and calibration error

- **Test ID:** `TC-12`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**
- **Execution Time:** `1.37 ms`

## Initial Conditions
BaseSensor with static_bias=+1.5 and noise_std_dev=0.25.

## Action
Sample constant physical value 25.0 across 200 ticks.

## Expected Result
Mean error matches +1.5 bias and standard deviation matches ~0.25.

## Actual Result
Over 200 samples: mean error=1.5290 (bias 1.5), std dev=0.2310 (noise 0.25).

## Evidence
```text
Reference constant: 25.0 | Configured bias=+1.5, noise_std_dev=0.25 | N=200 samples
Measured mean error: 1.5290 (expected ~1.5000)
Measured std dev: 0.2310 (expected ~0.2500)
```
