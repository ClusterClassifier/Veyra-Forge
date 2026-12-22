# TC-12: High-sample sensor noise & bias calibration (N=1,000)

- **Test ID:** `TC-12`
- **Category:** 3. Sensor & Actuator
- **Pass/Fail:** **PASS**

## Initial Conditions
BaseSensor with static_bias=+1.5 and noise_std_dev=0.25.

## Action
Sample constant physical value 25.0 across 1,000 ticks.

## Expected Result
Mean error converges tightly to +1.5 bias (<0.05) and std dev matches ~0.25.

## Actual Result
Over 1000 samples: mean error=1.4954 (bias 1.5), std dev=0.2549 (noise 0.25).

## Evidence
```text
Reference constant: 25.0 | Configured bias=+1.5, noise_std_dev=0.25 | N=1000 samples
Measured mean error: 1.4954 (expected ~1.5000)
Measured std dev: 0.2549 (expected ~0.2500)
```
