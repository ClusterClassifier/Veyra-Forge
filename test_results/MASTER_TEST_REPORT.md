# Veyra Forge — Master Documented Edge-Case Test Report

- **Run Timestamp:** `20261222_204757`
- **Result:** **20/20 PASSED (100.0%)**
- **Total Suite Time:** `1539.5 ms`
- **Isolation:** Executed in temporary directories; zero modifications to running system or project files.

## Resume Engineering Metrics

| Metric | Measured Result | How Calculated |
| :--- | :---: | :--- |
| **Edge-case coverage** | **100.0%** (20/20) | Passed tests / total executed tests × 100 |
| **Deterministic replay success** | **100.0%** (3/3) | Identical replay runs / total replay runs × 100 (TC-16) |
| **Electrical calculation error** | **0.0000%** | Mean % difference from analytical reference (TC-01, TC-05) |
| **Fault detection latency** | **1 tick** | Detection tick minus injection tick (TC-04) |
| **Command processing latency** | **13.65 ms** | Application/ack time minus submission time (TC-18) |
| **State recovery accuracy** | **100.0%** | Matching restored state fields / total compared fields (TC-19) |
| **Sensor measurement error** | **0.0290** | Difference between reference+bias and mean reported measurement (TC-12) |
| **Simulation throughput** | **995.2 ticks/s** | 200 completed ticks / 0.201 s |

## All 20 Documented Edge Cases

| Test ID | Category | Edge Case | Status | Time (ms) | Actual Result | Report File |
| :---: | :--- | :--- | :---: | :---: | :--- | :--- |
| `TC-01` | 1. Electrical System | Zero-load electrical circuit | **PASS** | 39.4 | Circuit energized at 230.00 V across 10 ticks with 0.0000 A and 0.0000 W. | `TC-01_zero_load_circuit.md` |
| `TC-02` | 1. Electrical System | Maximum circuit loading | **PASS** | 25.7 | Peak current reached 19.14 A (191.4% rating); MCB tripped (THERMAL_OVERLOAD) at tick 8. | `TC-02_max_circuit_loading.md` |
| `TC-03` | 1. Electrical System | Single-phase load imbalance | **PASS** | 29.3 | L1=4.33 A, L2=8.61 A, L3=21.20 A -> calculated imbalance 86.32%. | `TC-03_single_phase_imbalance.md` |
| `TC-04` | 1. Electrical System | Complete phase loss | **PASS** | 16.4 | L2 dropped to 0 V / 0 A (L2 appliance de-energized), while L1 (230.0 V) and L3 (230.0 V) continued operating. | `TC-04_complete_phase_loss.md` |
| `TC-05` | 1. Electrical System | Extreme voltage drop | **PASS** | 11.5 | Voltage dropped from 230.00 V to 200.25 V at 11.36 A (analytical error 0.0000%). | `TC-05_extreme_voltage_drop.md` |
| `TC-06` | 2. Appliance & Load | Appliance startup surge | **PASS** | 40.8 | Motor started cleanly: peak=5.61 A, steady-state=5.61 A over 0 elevated ticks. | `TC-06_appliance_startup_surge.md` |
| `TC-07` | 2. Appliance & Load | Simultaneous appliance startup | **PASS** | 54.1 | All 4 simultaneous commands applied at tick 13; combined load=5667.4 W. | `TC-07_simultaneous_startup.md` |
| `TC-08` | 2. Appliance & Load | Appliance operating at boundary condition | **PASS** | 1.5 | Boundary value 50.0 W accepted; out-of-bounds 1.0 W rejected (Parameter 'rated_power_w'=1.0 < min 50.0 for plugin 'heater'). | `TC-08_boundary_conditions.md` |
| `TC-09` | 2. Appliance & Load | Appliance disconnection during operation | **PASS** | 161.1 | Appliance removed cleanly: load dropped 1979.8 W -> 0.0 W; registry integrity valid. | `TC-09_appliance_disconnection.md` |
| `TC-10` | 2. Appliance & Load | Conflicting appliance commands | **PASS** | 16.0 | 3 contradictory commands processed in order; final state matched last command (target=1.0). | `TC-10_conflicting_commands.md` |
| `TC-11` | 3. Sensor & Actuator | Sensor measurement saturation | **PASS** | 0.1 | Out-of-range inputs (-25.0, 175.0) clipped cleanly to (0.0, 100.0). | `TC-11_sensor_saturation.md` |
| `TC-12` | 3. Sensor & Actuator | Sensor noise and calibration error | **PASS** | 1.4 | Over 200 samples: mean error=1.5290 (bias 1.5), std dev=0.2310 (noise 0.25). | `TC-12_sensor_noise_calibration.md` |
| `TC-13` | 3. Sensor & Actuator | Sensor sampling-rate mismatch | **PASS** | 30.1 | Fast sensor sampled 20/20 ticks; slow sensor (interval 10) sampled 2 times with zero duplicates. | `TC-13_sensor_sampling_mismatch.md` |
| `TC-14` | 3. Sensor & Actuator | Actuator command outside permitted range | **PASS** | 13.8 | Out-of-range values (-5.0, 99.0) rejected by validation; actuator stayed at 1.0. | `TC-14_actuator_out_of_range.md` |
| `TC-15` | 3. Sensor & Actuator | Sensor or actuator failure during operation | **PASS** | 24.4 | Sensor R01-C01-A01-S01 froze at 777.0 while unrelated sensor R01-C01-A01-S02 (22.0) and electrical load continued normally. | `TC-15_sensor_failure_during_op.md` |
| `TC-16` | 4. Engine & Reliability | Deterministic replay | **PASS** | 103.4 | 3/3 independent 25-tick runs produced identical SHA-256 hash (d60d790da40f5be9...). | `TC-16_deterministic_replay.md` |
| `TC-17` | 4. Engine & Reliability | Pause and resume at critical transition | **PASS** | 85.2 | Paused cleanly mid-ramp at tick 6 (0.25) and resumed to full 1.00 without skipping or repeating. | `TC-17_pause_resume_transition.md` |
| `TC-18` | 4. Engine & Reliability | Command received during simulation execution | **PASS** | 456.1 | Mid-run command acknowledged in 13.65 ms and applied cleanly at tick 8. | `TC-18_command_during_execution.md` |
| `TC-19` | 4. Engine & Reliability | Save and restore during complex simulation | **PASS** | 55.1 | All 6/6 persistent fields (100.0%) restored identically from .fhr archive. | `TC-19_save_restore_complex.md` |
| `TC-20` | 4. Engine & Reliability | Unexpected worker or subsystem failure | **PASS** | 154.8 | Subsystem failure detected in 25.4 ms; engine safely entered ERROR state and shut down cleanly. | `TC-20_worker_subsystem_failure.md` |
