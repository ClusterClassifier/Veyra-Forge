# Veyra Forge — Master Documented Edge-Case Test Report

- **Result:** **20/20 PASSED (100.0%)**
- **Fleet Stress Scale:** `36` rooms / `108` appliances
- **Isolation:** Executed in isolated temporary environments; zero modifications to project files.

## Engineering Verification Metrics

| Metric | Measured Result | How Calculated |
| :--- | :---: | :--- |
| **Edge-case coverage** | **100.0%** (20/20) | Passed tests / total executed tests × 100 |
| **Deterministic replay success** | **100.0%** (3/3) | Identical 108-appliance replay runs / total replay runs × 100 (TC-16) |
| **Electrical calculation error** | **0.0000%** | Mean % difference from analytical reference (TC-01, TC-05) |
| **Fault detection latency** | **1 tick** | Detection tick minus injection tick under 108-appliance load (TC-04) |
| **Command processing latency** | **163.82 ms** | Live command ack latency in 108-appliance threaded run (TC-18) |
| **State recovery accuracy** | **100.0%** | Matching restored state fields / total compared fields (TC-19) |
| **Sensor measurement error** | **0.0046** | Difference between reference+bias and mean over 1,000 samples (TC-12) |
| **Simulation throughput (108 appliances)** | **6.8 ticks/s** | 100 completed ticks on 108-appliance fleet / 14.726 s |

## All 20 Documented Edge Cases

| Test ID | Category | Edge Case | Status | Actual Result | Report File |
| :---: | :--- | :--- | :---: | :--- | :--- |
| `TC-01` | 1. Electrical System | Zero-load 36-circuit bus | **PASS** | All 36 unloaded circuits stayed energized at 230.00 V across 20 ticks with 0.0000 A and 0.0000 W. | [TC-01_zero_load_circuit.md](TC-01_zero_load_circuit.md) |
| `TC-02` | 1. Electrical System | Extreme circuit overload (>400% MCB rating) | **PASS** | Extreme overload reached 41.48 A (414.8% rating); MCB tripped (THERMAL_OVERLOAD) at tick 2. | [TC-02_max_circuit_loading.md](TC-02_max_circuit_loading.md) |
| `TC-03` | 1. Electrical System | Extreme 3-phase imbalance (108 appliances) | **PASS** | 108-appliance 3-phase fleet: L1=46.9 A, L2=140.2 A, L3=461.8 A (imbalance 113.52%). | [TC-03_single_phase_imbalance.md](TC-03_single_phase_imbalance.md) |
| `TC-04` | 1. Electrical System | Complete phase loss under 108-appliance load | **PASS** | L2 dropped to 0 V / 0 A in 1 tick (all 36 L2 appliances off; all 72 L1/L3 appliances stayed live). | [TC-04_complete_phase_loss.md](TC-04_complete_phase_loss.md) |
| `TC-05` | 1. Electrical System | Extreme voltage drop (6.0 ohm cable) | **PASS** | Severe 66.29 V drop (230.00 V -> 163.71 V at 10.83 A; analytical error 0.0000%). | [TC-05_extreme_voltage_drop.md](TC-05_extreme_voltage_drop.md) |
| `TC-06` | 2. Appliance & Load | Extreme 2.8x motor startup surge | **PASS** | 2.8x surge motor started cleanly: peak=5.61 A, steady-state=5.61 A over 0 elevated ticks. | [TC-06_appliance_startup_surge.md](TC-06_appliance_startup_surge.md) |
| `TC-07` | 2. Appliance & Load | Simultaneous startup of 108 appliances | **PASS** | All 108 simultaneous startup commands applied cleanly; combined building load=160.33 kW. | [TC-07_simultaneous_startup.md](TC-07_simultaneous_startup.md) |
| `TC-08` | 2. Appliance & Load | Appliance parameter boundary & extreme invalid inputs | **PASS** | Boundary value 50.0 W accepted; all 3 extreme invalid values (-500.0, 0.0, 1.0 W) rejected cleanly. | [TC-08_boundary_conditions.md](TC-08_boundary_conditions.md) |
| `TC-09` | 2. Appliance & Load | Live cascade disconnection in 108-appliance fleet | **PASS** | Removed R01-C01-A01 live from 108-appliance fleet (108->107); load dropped 1952.9 W with valid registry integrity. | [TC-09_appliance_disconnection.md](TC-09_appliance_disconnection.md) |
| `TC-10` | 2. Appliance & Load | Rapid 20-command conflicting burst | **PASS** | 20 rapid conflicting commands processed deterministically; final target matched last command (1.0). | [TC-10_conflicting_commands.md](TC-10_conflicting_commands.md) |
| `TC-11` | 3. Sensor & Actuator | Extreme sensor saturation (+/-10,000) | **PASS** | Extreme out-of-range inputs (-10000.0, +10000.0) clipped cleanly to (0.0, 100.0). | [TC-11_sensor_saturation.md](TC-11_sensor_saturation.md) |
| `TC-12` | 3. Sensor & Actuator | High-sample sensor noise & bias calibration (N=1,000) | **PASS** | Over 1000 samples: mean error=1.4954 (bias 1.5), std dev=0.2549 (noise 0.25). | [TC-12_sensor_noise_calibration.md](TC-12_sensor_noise_calibration.md) |
| `TC-13` | 3. Sensor & Actuator | Sensor sampling-rate mismatch across 108-appliance fleet | **PASS** | Across 368 fleet sensors: fast sampled 30/30 ticks; slow (interval 10) sampled 3 times with zero duplicates. | [TC-13_sensor_sampling_mismatch.md](TC-13_sensor_sampling_mismatch.md) |
| `TC-14` | 3. Sensor & Actuator | Extreme out-of-range actuator commands (+/-1e6) | **PASS** | All 4 extreme out-of-range values ((-1000000.0, -5.0, 99.0, 1000000.0)) rejected; actuator remained at 1.0. | [TC-14_actuator_out_of_range.md](TC-14_actuator_out_of_range.md) |
| `TC-15` | 3. Sensor & Actuator | 5 simultaneous sensor faults in 108-appliance fleet | **PASS** | 5 simultaneous sensor faults froze at 777.0 while remaining 363 sensors and 108-appliance load ran normally. | [TC-15_sensor_failure_during_op.md](TC-15_sensor_failure_during_op.md) |
| `TC-16` | 4. Engine & Reliability | Deterministic replay of 108-appliance fleet | **PASS** | 3/3 independent 20-tick runs of the 108-appliance fleet produced identical SHA-256 hash (cfe27932bb14ba1e...). | [TC-16_deterministic_replay.md](TC-16_deterministic_replay.md) |
| `TC-17` | 4. Engine & Reliability | Pause & resume mid-ramp under active voltage sag | **PASS** | Paused cleanly mid-ramp under active voltage sag at tick 6 (0.25) and resumed to 1.00. | [TC-17_pause_resume_transition.md](TC-17_pause_resume_transition.md) |
| `TC-18` | 4. Engine & Reliability | Live command injection during threaded 108-appliance run | **PASS** | Mid-run command in 108-appliance threaded run acknowledged in 163.82 ms and applied at tick 4. | [TC-18_command_during_execution.md](TC-18_command_during_execution.md) |
| `TC-19` | 4. Engine & Reliability | Save & restore 108-appliance fleet with multi-fault .fhr archive | **PASS** | All 6/6 fields (108 appliances, 36 rooms, 2 active faults) restored identically (100.0%). | [TC-19_save_restore_complex.md](TC-19_save_restore_complex.md) |
| `TC-20` | 4. Engine & Reliability | Solver crash isolation in threaded 108-appliance run | **PASS** | Subsystem crash in 108-appliance run detected in 82.8 ms; engine safely entered ERROR state. | [TC-20_worker_subsystem_failure.md](TC-20_worker_subsystem_failure.md) |
