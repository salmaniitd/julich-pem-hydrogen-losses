# S15B-G1 V1.1 — Guerrero et al. (2026): forensic investigation and high-fidelity reproduction

Script JULICH3_S15B_GUERRERO_REPRODUCTION_V1_1.py v1.1.0; configuration `71944c002a12`; created 2026-11-28T08:31:29.318629+00:00; runtime 13.8 min; device cuda.

**No experimental reproduction is claimed until this package has been independently reviewed by Claude and ChatGPT. A numerical match within tolerance is not proof of row-by-row identity.**

## 1. Labels

- G1_POPULATION = **MATCHES_PUBLISHED_DESCRIPTORS** (row-level identity: NOT_VERIFIABLE (authors' row lists unavailable))
- G1_DETERMINISTIC = **REPRODUCED_WITHIN_TOLERANCE**
- G1_STOCHASTIC = **CONSISTENT**
- PROTOCOL_IDENTIFICATION = **IDENTIFIED_POST_HOC_BY_COUNTS** (start rule `H1a_ELAPSED_GE_100S`; aliases ['H1b_FIRST_48_DATA_ROWS'])
- PHOEBUS = IDENTIFIED_BY_COUNT_RULE; 2018 set = IDENTIFIED_FROM_FIGURE_10A_LABELS
- DETERMINISTIC_GATE = **PASS**; hard tests = **PASS**
- S15B-G2 gate = **ELIGIBLE_PENDING_INDEPENDENT_REVIEW**

Wording allowed by these labels: *independent PyTorch reimplementation; published population descriptors matched (counts exact; not a row-level identity proof); deterministic components reproduced within pre-registered tolerances; stochastic results consistent with the published values within pre-registered tolerances*. Never claimed: exact (row-by-row or numerical) reproduction of Guerrero's MATLAB results.

## 2. Root cause of the V1.0 discrepancies (deterministic evidence)

- **Adopted rule:** `H1a_ELAPSED_GE_100S` — exclude rows whose recorded elapsed time ('Zeit fortlaufend') is < 100 s; excluded rows are not usable as window history. Status IDENTIFIED_POST_HOC_BY_COUNTS. Count-equivalent aliases cannot be distinguished on CS1-CS4/PHOEBUS (identical row sets); the physical mechanism (elapsed-time cut vs fixed import offset) is NOT VERIFIABLE without the authors' code.

- **Counts (D1, discovery):** V1.0 [13827, 13985, 13915, 3276] -> V1.1 [13784, 13942, 13871, 3233]; published [13784, 13942, 13871, 3233].

- **PHOEBUS common targets (D7, confirmation):** V1.0 14021 -> V1.1 13978; published 13978 (OOD 4167 vs 4167). The excluded rows must not serve as window history (hypothesis H6 fails).

- **Table A1/A2 (D2, discovery):** cells rounding exactly to the published value V1.0 82/120 -> V1.1 118/120; cells within the pre-registered tolerance V1.0 107/120 -> V1.1 120/120. The low V1.0 temperature and pressure minima were the cold, unpressurised start-up rows.

- **beta_I (D4, confirmation):** V1.0 0.011144 -> V1.1 0.011178 (published 0.011178); fold range V1.1 0.011161-0.011187 (published 0.011161-0.011187).

- **MLR (D6, confirmation):** S1 0.3224 -> 0.2642 (0.264); S4 0.2859 -> 0.2458 (0.246). On temporal common targets MLR-S4 would be 0.2451: static models were evaluated on their own eligible rows.

- **PSB PHOEBUS OOD (D8):** 0.2466 -> 0.2372 (0.237). **PSB 2018, Figure 10(a) set (D9):** 0.5487 -> 0.5469 (0.547).

- **Cut-time interval:** any elapsed-time cut in (98.168, 100.004] s gives identical populations; 100 s is the round value inside it (not fitted).

- **Sampling tolerance (unreported):** the published PHOEBUS count holds for tolerances in [0.2450, 0.2675) of the median step; V1.0/V1.1 use 0.25 (inside the interval: True).

- **Identification versus calibration:** the rule was selected by integer counts only (D1, D7). No RMSE entered the selection. D4, D6, D8 and D9 were not used to formulate it.

## 3. Hypothesis register (all hypotheses, including the rejected ones)

| hypothesis | status | N_CS1 | N_CS2 | N_CS3 | N_CS4 | common_PHOEBUS-1 | OOD_PHOEBUS-1 | D2_cells_rounding_exact | D2_cells_within_tolerance | beta_full | beta_fold_min | beta_fold_max | PSB_LOEO_common | PSB_LOEO_rows | MLR_S1_rows | MLR_S4_rows | MLR_S4_common | PSB_OOD_identified | PSB_2018_published_set | accepted_by_count_rule |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| NONE_V1_0 | REJECTED | 13827 | 13985 | 13915 | 3276 | 14021 | 4167 | 82/120 | 107/120 | 0.0111439 | 0.0111157 | 0.0111567 | 0.267981 | 0.32459 | 0.322375 | 0.285929 | 0.268563 | 0.246598 | 0.548659 | False |
| H1a_ELAPSED_GE_100S | ADOPTED | 13784 | 13942 | 13871 | 3233 | 13978 | 4167 | 118/120 | 120/120 | 0.011178 | 0.011161 | 0.0111867 | 0.266215 | 0.266439 | 0.264238 | 0.245819 | 0.245073 | 0.237231 | 0.546937 | True |
| H1b_FIRST_48_DATA_ROWS | ACCEPTED_ALIAS | 13784 | 13942 | 13871 | 3233 | 13978 | 4167 | 118/120 | 120/120 | 0.011178 | 0.011161 | 0.0111867 | 0.266215 | 0.266439 | 0.264238 | 0.245819 | 0.245073 | 0.237231 | 0.546915 | True |
| H1c_RELATIVE_100S | REJECTED | 13783 | 13941 | 13870 | 3232 | 13977 | 4167 | 101/120 | 120/120 | 0.0111777 | 0.0111606 | 0.0111864 | 0.266227 | 0.266324 | 0.26412 | 0.24559 | 0.245106 | 0.237303 | 0.54693 | False |
| H2_FIRST_43_ELIGIBLE | REJECTED | 13784 | 13942 | 13872 | 3233 | 13978 | 4167 | 115/120 | 120/120 | 0.0111781 | 0.011161 | 0.0111868 | 0.266213 | 0.266455 | 0.264254 | 0.245859 | 0.245075 | 0.237213 | 0.518035 | False |
| H3_MEAN_PRESSURE_GE_2P4BAR | REJECTED | 13800 | 13957 | 13886 | 3249 | 13994 | 4167 | 92/120 | 110/120 | 0.0111798 | 0.0111633 | 0.0111882 | 0.266 | 0.26895 | 0.266785 | 0.251478 | 0.246455 | 0.236847 | 0.540015 | False |
| H5_86S_AFTER_SWITCH_ON | REJECTED | 13783 | 13941 | 13871 | 3232 | 13978 | 4167 | 104/120 | 120/120 | 0.0111778 | 0.0111606 | 0.0111865 | 0.266225 | 0.266339 | 0.264135 | 0.245623 | 0.245103 | 0.237284 | 0.517983 | False |
| H6_TARGETS_ONLY_AFTER_100S | REJECTED | 13784 | 13942 | 13871 | 3233 | 14008 | 4167 | 118/120 | 120/120 | 0.011178 | 0.011161 | 0.0111867 | 0.266439 | 0.266439 | 0.264238 | 0.245819 | 0.245819 | 0.237231 | 0.546937 | False |


Hypothesis descriptions:

- `NONE_V1_0`: no start-up exclusion (V1.0 population)
- `H1a_ELAPSED_GE_100S`: exclude rows whose recorded elapsed time ('Zeit fortlaufend') is < 100 s; excluded rows are not usable as window history
- `H1b_FIRST_48_DATA_ROWS`: exclude the first 48 data rows of each worksheet (fixed import offset)
- `H1c_RELATIVE_100S`: exclude rows recorded < 100 s after the first data row of the worksheet
- `H2_FIRST_43_ELIGIBLE`: exclude the first 43 model-eligible rows (pure count match)
- `H3_MEAN_PRESSURE_GE_2P4BAR`: exclude rows whose mean S4 pressure is < 2.4 bar (pressurisation)
- `H5_86S_AFTER_SWITCH_ON`: exclude rows < 86 s after the first model-eligible row (stabilisation after start)
- `H6_TARGETS_ONLY_AFTER_100S`: exclude rows with elapsed time < 100 s as TARGETS only; they remain usable as window history

## 4. Population accounting per campaign

| campaign | part_id | date | L1_raw_workbook_data_rows | L2_v2_rows | L3_native_eligible_E1_target_current | L4_model_eligible_E4_S4_finite_V10 | L5_start_rule | L5_rows_removed_by_start_rule | L6_model_eligible_V11 | L7_hybrid_window_ends_V10 | L7_hybrid_window_ends_V11 | L8_direct_window_ends_V10 | L8_direct_window_ends_V11 | L9_common_targets_V10 | L9_common_targets_V11 | L10_psb_mlr_fit_rows_when_training_V11 | L11_static_model_eval_rows_V11 | sampling_breaks_dt_rule | published_N | published_common_targets |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CS1 | 64b32677fe7b_S0 | 2020-11-16 | 13832 | 13832 | 13827 | 13827 | H1a_ELAPSED_GE_100S | 43 | 13784 | 13812 | 13769 | 13797 | 13754 | 13797 | 13754 | 13784 | 13784 | 1 | 1.378e+04 |  |
| CS2 | 89c7c86a0216_S0 | 2020-11-18 | 13990 | 13990 | 13985 | 13985 | H1a_ELAPSED_GE_100S | 43 | 13942 | 13970 | 13927 | 13955 | 13912 | 13955 | 13912 | 13942 | 13942 | 1 | 1.394e+04 |  |
| CS3 | 749469483123_S0 | 2020-11-19 | 13919 | 13919 | 13915 | 13915 | H1a_ELAPSED_GE_100S | 44 | 13871 | 13900 | 13856 | 13885 | 13841 | 13885 | 13841 | 13871 | 13871 | 1 | 1.387e+04 |  |
| CS4 | 5a376eb4ca61_S0 | 2020-11-23 | 13323 | 13323 | 3276 | 3276 | H1a_ELAPSED_GE_100S | 43 | 3233 | 3261 | 3218 | 3246 | 3203 | 3246 | 3203 | 3233 | 3233 | 1 | 3233 |  |
| PHOEBUS-1 | 8aa8f2ae37e8_S0 | 2020-11-03 | 14086 | 14086 | 14081 | 14081 | H1a_ELAPSED_GE_100S | 43 | 14038 | 14051 | 14008 | 14021 | 13978 | 14021 | 13978 | 14038 | 14038 | 2 |  | 1.398e+04 |
| PHOEBUS-2 | 5abbe5cf763e_S0 | 2020-11-05 | 15389 | 15389 | 15385 | 15385 | H1a_ELAPSED_GE_100S | 44 | 15341 | 15370 | 15326 | 15355 | 15311 | 15355 | 15311 | 15341 | 15341 | 1 |  |  |
| Y18_2018-02-07_5c2559 | 5c25592c7909_S0 | 2018-02-07 | 2198 | 2198 | 1777 | 1777 | H1a_ELAPSED_GE_100S | 0 | 1777 | 1762 | 1762 | 1747 | 1747 | 1747 | 1747 | 1777 | 1777 | 1 |  |  |
| Y18_2018-02-16_4cc7bd | 4cc7bdab8534_S0 | 2018-02-16 | 6252 | 6252 | 5578 | 5578 | H1a_ELAPSED_GE_100S | 0 | 5578 | 5533 | 5533 | 5488 | 5488 | 5488 | 5488 | 5578 | 5578 | 0 |  |  |
| Y18_2018-02-19_551ae1 | 551ae1f6fa13_S0 | 2018-02-19 | 12938 | 12938 | 2670 | 2670 | H1a_ELAPSED_GE_100S | 0 | 2670 | 2655 | 2655 | 2640 | 2640 | 2640 | 2640 | 2670 | 2670 | 1 |  |  |
| Y18_2018-02-22_cb54a0 | cb54a039cc21_S0 | 2018-02-22 | 10054 | 10054 | 4212 | 4212 | H1a_ELAPSED_GE_100S | 0 | 4212 | 4197 | 4197 | 4182 | 4182 | 4182 | 4182 | 4212 | 4212 | 1 |  |  |
| Y18_2018-02-20_d4b68d | d4b68d79c0d2_S0 | 2018-02-20 | 10740 | 10740 | 8706 | 8706 | H1a_ELAPSED_GE_100S | 0 | 8706 | 8691 | 8691 | 8676 | 8676 | 8676 | 8676 | 8706 | 8706 | 12 |  |  |
| Y18_2018-02-21_04f5da | 04f5dac1f21c_S0 | 2018-02-21 | 6561 | 6561 | 4797 | 4797 | H1a_ELAPSED_GE_100S | 0 | 4797 | 4767 | 4767 | 4737 | 4737 | 4737 | 4737 | 4797 | 4797 | 1 |  |  |
| Y18_2018-02-23_db583a | db583ad8bff3_S0 | 2018-02-23 | 6384 | 6384 | 3787 | 3787 | H1a_ELAPSED_GE_100S | 0 | 3787 | 3772 | 3772 | 3757 | 3757 | 3757 | 3757 | 3787 | 3787 | 3 |  |  |
| Y18_2018-02-26_2d4374 | 2d4374f794a6_S0 | 2018-02-26 | 2582 | 2582 | 1367 | 1367 | H1a_ELAPSED_GE_100S | 0 | 1367 | 1352 | 1352 | 1337 | 1337 | 1337 | 1337 | 1367 | 1367 | 7 |  |  |
| Y18_2018-02-27_a539e7 | a539e7736071_S0 | 2018-02-27 | 2986 | 2986 | 636 | 636 | H1a_ELAPSED_GE_100S | 0 | 636 | 621 | 621 | 606 | 606 | 606 | 606 | 636 | 636 | 2 |  |  |
| Y18_2018-02-28_894587 | 8945870fb2f4_S0 | 2018-02-28 | 16958 | 16958 | 2509 | 2509 | H1a_ELAPSED_GE_100S | 0 | 2509 | 2479 | 2479 | 2449 | 2449 | 2449 | 2449 | 2509 | 2509 | 12 |  |  |
| Y18_2018-03-07_8c65b9 | 8c65b970778d_S0 | 2018-03-07 | 4705 | 4705 | 4010 | 4010 | H1a_ELAPSED_GE_100S | 0 | 4010 | 3995 | 3995 | 3980 | 3980 | 3980 | 3980 | 4010 | 4010 | 1 |  |  |


Row-level evidence: F_EXCLUDED_ROWS_EVIDENCE.csv (260 rows; all with elapsed time < 100 s; the current is already at start-up level while H2 flow, pressure and temperature are still ramping).

## 5. Table A1/A2: published versus V1.1 (V1.0 cells in the register file)

| campaign | variable | statistic | published | reproduced | status | rounds_to_published |
|---|---|---|---|---|---|---|
| CS1 | total_current_A | min | 37.35 | 37.354 | PASS | True |
| CS1 | total_current_A | p5 | 38.23 | 38.233 | PASS | True |
| CS1 | total_current_A | median | 67.46 | 67.457 | PASS | True |
| CS1 | total_current_A | p95 | 560.33 | 560.33 | PASS | True |
| CS1 | total_current_A | max | 762.19 | 762.19 | PASS | True |
| CS1 | mean_stack_voltage_V | min | 41.37 | 41.366 | PASS | True |
| CS1 | mean_stack_voltage_V | p5 | 41.38 | 41.381 | PASS | True |
| CS1 | mean_stack_voltage_V | median | 42.16 | 42.16 | PASS | True |
| CS1 | mean_stack_voltage_V | p95 | 49.59 | 49.591 | PASS | True |
| CS1 | mean_stack_voltage_V | max | 49.71 | 49.707 | PASS | True |
| CS1 | mean_temperature_C | min | 26.13 | 26.131 | PASS | True |
| CS1 | mean_temperature_C | p5 | 50.06 | 50.062 | PASS | True |
| CS1 | mean_temperature_C | median | 65.08 | 65.082 | PASS | True |
| CS1 | mean_temperature_C | p95 | 65.3 | 65.303 | PASS | True |
| CS1 | mean_temperature_C | max | 65.69 | 65.693 | PASS | True |
| CS1 | mean_pressure_bar | min | 2.42 | 2.4165 | PASS | True |
| CS1 | mean_pressure_bar | p5 | 4.45 | 4.4475 | PASS | True |
| CS1 | mean_pressure_bar | median | 4.46 | 4.4645 | PASS | True |
| CS1 | mean_pressure_bar | p95 | 4.48 | 4.4772 | PASS | True |
| CS1 | mean_pressure_bar | max | 4.78 | 4.7782 | PASS | True |
| CS1 | total_water_flow_lpm | min | -0.0017 | -0.00171 | PASS | True |
| CS1 | total_water_flow_lpm | p5 | 0.0028 | 0.00275 | PASS | True |
| CS1 | total_water_flow_lpm | median | 0.0054 | 0.00538 | PASS | True |
| CS1 | total_water_flow_lpm | p95 | 1.1958 | 1.1958 | PASS | True |
| CS1 | total_water_flow_lpm | max | 3.5236 | 3.5236 | PASS | True |
| CS1 | h2_flow_m3h | min | 0 | 0 | PASS | True |
| CS1 | h2_flow_m3h | p5 | 0.388 | 0.3883 | PASS | True |
| CS1 | h2_flow_m3h | median | 0.73 | 0.72998 | PASS | True |
| CS1 | h2_flow_m3h | p95 | 6.429 | 6.4289 | PASS | True |
| CS1 | h2_flow_m3h | max | 8.547 | 8.5466 | PASS | True |
| CS2 | total_current_A | min | 65.92 | 65.919 | PASS | True |
| CS2 | total_current_A | p5 | 66.8 | 66.798 | PASS | True |
| CS2 | total_current_A | median | 67.68 | 67.677 | PASS | True |
| CS2 | total_current_A | p95 | 583.71 | 583.71 | PASS | True |
| CS2 | total_current_A | max | 745.49 | 745.49 | PASS | True |
| CS2 | mean_stack_voltage_V | min | 42.01 | 42.012 | PASS | True |
| CS2 | mean_stack_voltage_V | p5 | 42.09 | 42.092 | PASS | True |
| CS2 | mean_stack_voltage_V | median | 42.3 | 42.296 | PASS | True |
| CS2 | mean_stack_voltage_V | p95 | 49.6 | 49.595 | PASS | False |
| CS2 | mean_stack_voltage_V | max | 49.77 | 49.774 | PASS | True |
| CS2 | mean_temperature_C | min | 25.28 | 25.279 | PASS | True |
| CS2 | mean_temperature_C | p5 | 48.96 | 48.962 | PASS | True |
| CS2 | mean_temperature_C | median | 64.76 | 64.762 | PASS | True |
| CS2 | mean_temperature_C | p95 | 65.4 | 65.396 | PASS | True |
| CS2 | mean_temperature_C | max | 65.85 | 65.849 | PASS | True |
| CS2 | mean_pressure_bar | min | 2.53 | 2.5278 | PASS | True |
| CS2 | mean_pressure_bar | p5 | 4.45 | 4.4479 | PASS | True |
| CS2 | mean_pressure_bar | median | 4.46 | 4.4645 | PASS | True |
| CS2 | mean_pressure_bar | p95 | 4.48 | 4.4753 | PASS | True |
| CS2 | mean_pressure_bar | max | 4.77 | 4.774 | PASS | True |
| CS2 | total_water_flow_lpm | min | -0.0021 | -0.0021 | PASS | True |
| CS2 | total_water_flow_lpm | p5 | 0.002 | 0.00199 | PASS | True |
| CS2 | total_water_flow_lpm | median | 0.3473 | 0.3473 | PASS | True |
| CS2 | total_water_flow_lpm | p95 | 1.2145 | 1.2145 | PASS | True |
| CS2 | total_water_flow_lpm | max | 2.9579 | 2.9579 | PASS | True |
| CS2 | h2_flow_m3h | min | 0 | 0 | PASS | True |
| CS2 | h2_flow_m3h | p5 | 0.634 | 0.634 | PASS | True |
| CS2 | h2_flow_m3h | median | 0.761 | 0.76138 | PASS | True |
| CS2 | h2_flow_m3h | p95 | 6.584 | 6.5839 | PASS | True |
| CS2 | h2_flow_m3h | max | 8.457 | 8.4572 | PASS | True |
| CS3 | total_current_A | min | 66.14 | 66.138 | PASS | True |
| CS3 | total_current_A | p5 | 66.8 | 66.798 | PASS | True |
| CS3 | total_current_A | median | 67.68 | 67.677 | PASS | True |
| CS3 | total_current_A | p95 | 574.91 | 574.91 | PASS | True |
| CS3 | total_current_A | max | 740.43 | 740.43 | PASS | True |
| CS3 | mean_stack_voltage_V | min | 42.02 | 42.018 | PASS | True |
| CS3 | mean_stack_voltage_V | p5 | 42.1 | 42.101 | PASS | True |
| CS3 | mean_stack_voltage_V | median | 42.25 | 42.249 | PASS | True |
| CS3 | mean_stack_voltage_V | p95 | 49.56 | 49.557 | PASS | True |
| CS3 | mean_stack_voltage_V | max | 49.79 | 49.794 | PASS | True |
| CS3 | mean_temperature_C | min | 26.85 | 26.851 | PASS | True |
| CS3 | mean_temperature_C | p5 | 50.22 | 50.219 | PASS | True |
| CS3 | mean_temperature_C | median | 64.44 | 64.437 | PASS | True |
| CS3 | mean_temperature_C | p95 | 65.44 | 65.442 | PASS | True |
| CS3 | mean_temperature_C | max | 65.76 | 65.758 | PASS | True |
| CS3 | mean_pressure_bar | min | 2.42 | 2.4189 | PASS | True |
| CS3 | mean_pressure_bar | p5 | 4.44 | 4.44 | PASS | True |
| CS3 | mean_pressure_bar | median | 4.46 | 4.4645 | PASS | True |
| CS3 | mean_pressure_bar | p95 | 4.48 | 4.4758 | PASS | True |
| CS3 | mean_pressure_bar | max | 4.94 | 4.9438 | PASS | True |
| CS3 | total_water_flow_lpm | min | -0.001 | -0.00098 | PASS | True |
| CS3 | total_water_flow_lpm | p5 | 0.0031 | 0.00306 | PASS | True |
| CS3 | total_water_flow_lpm | median | 0.4504 | 0.45041 | PASS | True |
| CS3 | total_water_flow_lpm | p95 | 1.4095 | 1.4095 | PASS | True |
| CS3 | total_water_flow_lpm | max | 2.5747 | 2.5747 | PASS | True |
| CS3 | h2_flow_m3h | min | 0 | 0 | PASS | True |
| CS3 | h2_flow_m3h | p5 | 0.637 | 0.63652 | PASS | True |
| CS3 | h2_flow_m3h | median | 0.767 | 0.76661 | PASS | True |
| CS3 | h2_flow_m3h | p95 | 6.591 | 6.5907 | PASS | True |
| CS3 | h2_flow_m3h | max | 8.366 | 8.3664 | PASS | True |
| CS4 | total_current_A | min | 66.14 | 66.138 | PASS | True |
| CS4 | total_current_A | p5 | 66.58 | 66.578 | PASS | True |
| CS4 | total_current_A | median | 67.24 | 67.237 | PASS | True |
| CS4 | total_current_A | p95 | 736.67 | 736.67 | PASS | True |
| CS4 | total_current_A | max | 748.56 | 748.56 | PASS | True |
| CS4 | mean_stack_voltage_V | min | 41.99 | 41.985 | PASS | False |
| CS4 | mean_stack_voltage_V | p5 | 42.05 | 42.046 | PASS | True |
| CS4 | mean_stack_voltage_V | median | 42.13 | 42.126 | PASS | True |
| CS4 | mean_stack_voltage_V | p95 | 49.76 | 49.759 | PASS | True |
| CS4 | mean_stack_voltage_V | max | 49.83 | 49.83 | PASS | True |
| CS4 | mean_temperature_C | min | 24.06 | 24.064 | PASS | True |
| CS4 | mean_temperature_C | p5 | 30.37 | 30.369 | PASS | True |
| CS4 | mean_temperature_C | median | 64 | 64.003 | PASS | True |
| CS4 | mean_temperature_C | p95 | 65.48 | 65.484 | PASS | True |
| CS4 | mean_temperature_C | max | 65.64 | 65.639 | PASS | True |
| CS4 | mean_pressure_bar | min | 2.4 | 2.4025 | PASS | True |
| CS4 | mean_pressure_bar | p5 | 3.59 | 3.5946 | PASS | True |
| CS4 | mean_pressure_bar | median | 4.46 | 4.4645 | PASS | True |
| CS4 | mean_pressure_bar | p95 | 4.48 | 4.4795 | PASS | True |
| CS4 | mean_pressure_bar | max | 4.73 | 4.7312 | PASS | True |
| CS4 | total_water_flow_lpm | min | -0.0009 | -0.00086 | PASS | True |
| CS4 | total_water_flow_lpm | p5 | 0.0016 | 0.00163 | PASS | True |
| CS4 | total_water_flow_lpm | median | 0.4087 | 0.40866 | PASS | True |
| CS4 | total_water_flow_lpm | p95 | 1.7933 | 1.7933 | PASS | True |
| CS4 | total_water_flow_lpm | max | 3.0555 | 3.0555 | PASS | True |
| CS4 | h2_flow_m3h | min | 0.001 | 0.0012 | PASS | True |
| CS4 | h2_flow_m3h | p5 | 0.63 | 0.63043 | PASS | True |
| CS4 | h2_flow_m3h | median | 0.752 | 0.75196 | PASS | True |
| CS4 | h2_flow_m3h | p95 | 8.247 | 8.2466 | PASS | True |
| CS4 | h2_flow_m3h | max | 8.513 | 8.5126 | PASS | True |

## 6. PSB and MLR population sensitivity (V1.0 vs V1.1 populations)

| hypothesis | status | beta_full | beta_fold_min | beta_fold_max | PSB_LOEO_common | PSB_LOEO_rows | MLR_S1_rows | MLR_S1_common | MLR_S4_rows | MLR_S4_common | PSB_OOD_identified | PSB_2018_published_set |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| NONE_V1_0 | REJECTED | 0.0111439 | 0.0111157 | 0.0111567 | 0.267981 | 0.32459 | 0.322375 | 0.266076 | 0.285929 | 0.268563 | 0.246598 | 0.548659 |
| H1a_ELAPSED_GE_100S | ADOPTED | 0.011178 | 0.011161 | 0.0111867 | 0.266215 | 0.266439 | 0.264238 | 0.263996 | 0.245819 | 0.245073 | 0.237231 | 0.546937 |
| H1b_FIRST_48_DATA_ROWS | ACCEPTED_ALIAS | 0.011178 | 0.011161 | 0.0111867 | 0.266215 | 0.266439 | 0.264238 | 0.263996 | 0.245819 | 0.245073 | 0.237231 | 0.546915 |

## 7. PHOEBUS verification

| candidate | part_id | date | common_targets | published_common_targets | ood_targets_above_I_max | published_ood_targets | common_ok | ood_ok | exact | rows | E4_rows_V11 | common_targets_V10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHOEBUS-1 | 8aa8f2ae37e8_S0 | 2020-11-03 | 13978 | 13978 | 4167 | 4167 | True | True | True | 14086 | 14038 | 14021 |
| PHOEBUS-2 | 5abbe5cf763e_S0 | 2020-11-05 | 15311 | 13978 | 3722 | 4167 | False | False | False | 15389 | 15341 | 15355 |

## 8. Locked 2018 campaigns

Published (Figure 10a) set resolved to V2 parts:

| figure10a_label | date | family | status | campaign | part_id | rel_path |
|---|---|---|---|---|---|---|
| 07Feb | 2018-02-07 | Manual | RESOLVED | Y18_2018-02-07_5c2559 | 5c25592c7909_S0 | OFFICIAL_FEKKSS/2018-02-07_Startup-phase/2018-02-07_Data_startup-phase_manual-mode.xlsx |
| 16Feb | 2018-02-16 | Manual | RESOLVED | Y18_2018-02-16_4cc7bd | 4cc7bdab8534_S0 | OFFICIAL_FEKKSS/2018-02-16_Startup-phase/2018-02-16_Data_startup-phase_manual-mode.xlsx |
| 19Feb | 2018-02-19 | Manual | RESOLVED | Y18_2018-02-19_551ae1 | 551ae1f6fa13_S0 | OFFICIAL_FEKKSS/2018-02-19_Startup-phase/2018-02-19_Data_startup-phase_manual-mode.xlsx |
| 22Feb | 2018-02-22 | Manual | RESOLVED | Y18_2018-02-22_cb54a0 | cb54a039cc21_S0 | OFFICIAL_FEKKSS/2018-02-22_Startup-phase/2018-02-22_Data_startup-phase_manual-mode.xlsx |
| 20Feb | 2018-02-20 | High-current | RESOLVED | Y18_2018-02-20_d4b68d | d4b68d79c0d2_S0 | OFFICIAL_FEKKSS/2018-02-20_Startup-phase_upto_2A-cm2/2018-02-20_Data_startup-phase_maunal-mode_high-current.xlsx |
| 21Feb | 2018-02-21 | High-current | RESOLVED | Y18_2018-02-21_04f5da | 04f5dac1f21c_S0 | OFFICIAL_FEKKSS/2018-02-21_Startup-phase_upto_2A-cm2/2018-02-21_Data_startup-phase_manual-mode_high-current.xlsx |
| 23Feb | 2018-02-23 | Pressure-control | RESOLVED | Y18_2018-02-23_db583a | db583ad8bff3_S0 | OFFICIAL_FEKKSS/2018-02-23_Startup-phase_pressure-control-loop/2018-02-23_Data_startup-phase_manual-mode_pressure-control-loop.xlsx |
| 26Feb | 2018-02-26 | Pressure-control | RESOLVED | Y18_2018-02-26_2d4374 | 2d4374f794a6_S0 | OFFICIAL_FEKKSS/2018-02-26_Startup-phase_pressure-control-loop/2018-02-26_Data_startup-phase_manual-mode_pressure-control-loop.xlsx |
| 27Feb | 2018-02-27 | Pressure-control | RESOLVED | Y18_2018-02-27_a539e7 | a539e7736071_S0 | OFFICIAL_FEKKSS/2018-02-27_Startup-phase_ pressure-control-loop/2018-02-27_Data_startup-phase_manual-mode_pressure-control-loop.xlsx |
| 28Feb | 2018-02-28 | Pressure-control | RESOLVED | Y18_2018-02-28_894587 | 8945870fb2f4_S0 | OFFICIAL_FEKKSS/2018-02-28_Startup-phase_ pressure-control-loop/2018-02-28_Data_startup-phase_manual-mode_pressure-control-loop.xlsx |
| 07Mar | 2018-03-07 | Pressure-control | RESOLVED | Y18_2018-03-07_8c65b9 | 8c65b970778d_S0 | OFFICIAL_FEKKSS/2018-03-07_Startup-phase_ pressure-control-loop/2018-03-07_Data_startup-phase_manual-mode_pressure-control-loop.xlsx |


Deterministic per-campaign PSB check against the digitised Figure 10(a) markers (non-binding):

| date | campaign | fig10a_digitised_psb | marker_clipped_at_axis | psb_V10_population | psb_V11_population | dev_V10_pct | dev_V11_pct | V10_within_digitisation | V11_within_digitisation |
|---|---|---|---|---|---|---|---|---|---|
| 2018-02-07 | Y18_2018-02-07_5c2559 | 0.2887 | False | 0.2884 | 0.2886 | -0.1147 | -0.0272 | True | True |
| 2018-02-16 | Y18_2018-02-16_4cc7bd | 0.1961 | False | 0.2001 | 0.1965 | 2.0401 | 0.2225 | False | True |
| 2018-02-19 | Y18_2018-02-19_551ae1 | 0.4837 | False | 0.4840 | 0.4839 | 0.0557 | 0.0446 | True | True |
| 2018-02-22 | Y18_2018-02-22_cb54a0 | 0.0996 | True | 0.1042 | 0.0991 | 4.6110 | -0.5480 | False | True |
| 2018-02-20 | Y18_2018-02-20_d4b68d | 0.2436 | False | 0.2487 | 0.2436 | 2.0932 | -0.0158 | False | True |
| 2018-02-21 | Y18_2018-02-21_04f5da | 0.2492 | False | 0.2495 | 0.2493 | 0.1056 | 0.0491 | True | True |
| 2018-02-23 | Y18_2018-02-23_db583a | 0.5971 | False | 0.5988 | 0.5973 | 0.2873 | 0.0290 | True | True |
| 2018-02-26 | Y18_2018-02-26_2d4374 | 0.5323 | False | 0.5335 | 0.5325 | 0.2334 | 0.0455 | True | True |
| 2018-02-27 | Y18_2018-02-27_a539e7 | 1.8223 | False | 1.8203 | 1.8200 | -0.1124 | -0.1256 | True | True |
| 2018-02-28 | Y18_2018-02-28_894587 | 0.8132 | False | 0.8132 | 0.8125 | 0.0010 | -0.0898 | True | True |
| 2018-03-07 | Y18_2018-03-07_8c65b9 | 0.6927 | False | 0.6946 | 0.6930 | 0.2798 | 0.0435 | True | True |


All 2018 parts (published set versus rule-based eligibility; unexplained cases flagged):

| campaign | date | family | in_published_figure10a_set | eligible_rule_based | restricted_pool_V10 | model_eligible_rows_V11 | note |
|---|---|---|---|---|---|---|---|
| Y18_2018-02-06_be8b8a | 2018-02-06 | Manual | False | False | True | 0 |  |
| Y18_2018-02-07_5c2559 | 2018-02-07 | Manual | True | True | True | 1777 |  |
| Y18_2018-02-16_4cc7bd | 2018-02-16 | Manual | True | True | True | 5578 |  |
| Y18_2018-02-19_551ae1 | 2018-02-19 | Manual | True | True | True | 2670 |  |
| Y18_2018-02-20_d4b68d | 2018-02-20 | High-current | True | True | True | 8706 |  |
| Y18_2018-02-21_04f5da | 2018-02-21 | High-current | True | True | True | 4797 |  |
| Y18_2018-02-22_cb54a0 | 2018-02-22 | Manual | True | True | True | 4212 |  |
| Y18_2018-02-23_db583a | 2018-02-23 | Pressure-control | True | True | True | 3787 |  |
| Y18_2018-02-26_2d4374 | 2018-02-26 | Pressure-control | True | True | True | 1367 |  |
| Y18_2018-02-27_a539e7 | 2018-02-27 | Pressure-control | True | True | True | 636 |  |
| Y18_2018-02-28_894587 | 2018-02-28 | Pressure-control | True | True | True | 2509 |  |
| Y18_2018-03-06_769573 | 2018-03-06 | Pressure-control | False | True | True | 7862 | eligible under all four published criteria and inside the published date window, but absent from Figure 10(a): reason NOT VERIFIABLE |
| Y18_2018-03-07_8c65b9 | 2018-03-07 | Pressure-control | True | True | True | 4010 |  |
| Y18_2018-03-07_4149f9 | 2018-03-07 | Heating-up (not in Guerrero families) | False | False | False | 0 |  |
| Y18_2018-03-08_e41c8c | 2018-03-08 | Pressure-control | False | True | True | 8335 |  |
| Y18_2018-03-14_2c0150 | 2018-03-14 | Pressure-control | False | True | True | 6880 |  |
| Y18_2018-03-22_66c783 | 2018-03-22 | Pressure-control | False | True | True | 1607 |  |
| Y18_2018-03-28_aab74d | 2018-03-28 | Pressure-control | False | True | True | 4302 |  |
| Y18_2018-04-16_a36e21 | 2018-04-16 | Emergency-stop (not in Guerrero families) | False | True | False | 3832 |  |
| Y18_2018-04-20_7c0b03 | 2018-04-20 | Heating-up (not in Guerrero families) | False | False | False | 0 |  |
| Y18_2018-05-22_9039e8 | 2018-05-22 | Pressure-control | False | True | False | 2015 |  |
| Y18_2018-05-23_4cc209 | 2018-05-23 | Pressure-control | False | True | False | 4273 |  |
| Y18_2018-06-04_9457a5 | 2018-06-04 | Pressure-control | False | True | False | 2278 |  |
| Y18_2018-06-05_10a2ac | 2018-06-05 | Pressure-control | False | True | False | 6059 |  |
| Y18_2018-06-06_789685 | 2018-06-06 | Pressure-control | False | True | False | 10148 |  |
| Y18_2018-06-11_382536 | 2018-06-11 | Pressure-control | False | True | False | 10831 |  |
| Y18_2018-06-12_759a23 | 2018-06-12 | Pressure-control | False | True | False | 9773 |  |
| Y18_2018-06-13_f77107 | 2018-06-13 | Pressure-control | False | True | False | 11121 |  |
| Y18_2018-06-14_31d4a3 | 2018-06-14 | Pressure-control | False | True | False | 966 |  |
| Y18_2018-08-02_5054f4 | 2018-08-02 | Pressure-control | False | True | False | 727 |  |
| Y18_2018-08-15_155846 | 2018-08-15 | Pressure-control | False | True | False | 4190 |  |
| Y18_2018-08-28_853ac5 | 2018-08-28 | Pressure-control | False | True | False | 2127 |  |
| Y18_2018-08-30_8dce8b | 2018-08-30 | Temperature-control (not in Guerrero families) | False | True | False | 3138 |  |
| Y18_2018-09-24_003c28 | 2018-09-24 | Temperature-control (not in Guerrero families) | False | True | False | 503 |  |
| Y18_2018-10-01_3b967c | 2018-10-01 | Temperature-control (not in Guerrero families) | False | True | False | 3612 |  |
| Y18_2018-10-02_504234 | 2018-10-02 | Temperature-control (not in Guerrero families) | False | True | False | 7060 |  |
| Y18_2018-10-08_6ac849 | 2018-10-08 | Temperature-control (not in Guerrero families) | False | True | False | 8300 |  |
| Y18_2018-12-07_101abf | 2018-12-07 | Temperature-control (not in Guerrero families) | False | True | False | 9559 |  |

## 9. Anchors (published versus V1.1; pre-registered V1.0 tolerances unchanged)

| anchor | published | reproduced | tolerance | status | kind | binding | role_in_v11_rule_identification | note |
|---|---|---|---|---|---|---|---|---|
| D1_CS1 | 13784 | 13784 | <= max(5, 0.1%) | PASS | deterministic | True | DISCOVERY (used to formulate the rule) | exact |
| D1_CS2 | 13942 | 13942 | <= max(5, 0.1%) | PASS | deterministic | True | DISCOVERY (used to formulate the rule) | exact |
| D1_CS3 | 13871 | 13871 | <= max(5, 0.1%) | PASS | deterministic | True | DISCOVERY (used to formulate the rule) | exact |
| D1_CS4 | 3233 | 3233 | <= max(5, 0.1%) | PASS | deterministic | True | DISCOVERY (used to formulate the rule) | exact |
| D2_total_current_A | Tables A1/A2 | 0.02 | worst /diff//tolerance <= 1 | PASS | deterministic | True | DISCOVERY (temperature/pressure minima suggested a common start-up interval) | reproduced = worst /difference//tolerance; cells rounding exactly to the published value: 20/20 |
| D2_mean_stack_voltage_V | Tables A1/A2 | 0.024 | worst /diff//tolerance <= 1 | PASS | deterministic | True | DISCOVERY (temperature/pressure minima suggested a common start-up interval) | reproduced = worst /difference//tolerance; cells rounding exactly to the published value: 18/20 |
| D2_mean_temperature_C | Tables A1/A2 | 0.034 | worst /diff//tolerance <= 1 | PASS | deterministic | True | DISCOVERY (temperature/pressure minima suggested a common start-up interval) | reproduced = worst /difference//tolerance; cells rounding exactly to the published value: 20/20 |
| D2_mean_pressure_bar | Tables A1/A2 | 0.29 | worst /diff//tolerance <= 1 | PASS | deterministic | True | DISCOVERY (temperature/pressure minima suggested a common start-up interval) | reproduced = worst /difference//tolerance; cells rounding exactly to the published value: 20/20 |
| D2_total_water_flow_lpm | Tables A1/A2 | 0.05 | worst /diff//tolerance <= 1 | PASS | deterministic | True | DISCOVERY (temperature/pressure minima suggested a common start-up interval) | reproduced = worst /difference//tolerance; cells rounding exactly to the published value: 20/20 |
| D2_h2_flow_m3h | Tables A1/A2 | 0.152 | worst /diff//tolerance <= 1 | PASS | deterministic | True | DISCOVERY (temperature/pressure minima suggested a common start-up interval) | reproduced = worst /difference//tolerance; cells rounding exactly to the published value: 20/20 |
| D3_guard_Imax | 762.2 | 762.2 | +/-0.01 A | PASS | deterministic | True |  |  |
| D4_beta_full | 0.01118 | 0.01118 | +/-1e-05 (full and fold range 0.011161-0.011187) | PASS | deterministic | True | CONFIRMATION (not used to formulate the rule) | fold values: CS1 0.011187, CS2 0.011182, CS3 0.011161, CS4 0.011177 |
| D5_PSB_LOEO | 0.2668 | 0.2662 | +/-2% | PASS | deterministic | True |  | published value derived as 0.547/2.05 (rounding interval 0.2659-0.2677; common targets inside: True); PSB on its own eligible rows = 0.2664 |
| D6_MLR_S1 | 0.264 | 0.2642 | +/-2% | PASS | deterministic | True | CONFIRMATION (not used to formulate the rule) | diagnostic: on temporal common targets 0.2640 |
| D6_MLR_S4 | 0.246 | 0.2458 | +/-2% | PASS | deterministic | True | CONFIRMATION (not used to formulate the rule) | diagnostic: on temporal common targets 0.2451 |
| D7_PHOEBUS_identification | 13978 common / 4167 OOD targets | PHOEBUS-1 (13978 common / 4167 OOD) | exactly one candidate within +/-1 % / +/-2 % | PASS | deterministic | True | CONFIRMATION (predicted by the rule, not used to formulate it) | exact |
| D8_PSB_PHOEBUS_OOD | 0.237 | 0.2372 | +/-2% | PASS | deterministic | True | CONFIRMATION (not used to formulate the rule) | Guerrero report 0.237 for PSB-ResLSTM-G; the guard makes it identical to PSB above I_max |
| D9_PSB_2018 | 0.547 | 0.5469 | +/-2% | PASS | deterministic | True | CONFIRMATION (not used to formulate the rule) | campaign set IDENTIFIED_FROM_FIGURE_10A_LABELS; V2 Faraday-verified target; binding from V1.1 (stricter than V1.0, where it was reported only); rule-based 35-campaign value 0.6163 reported as sensitivity |
| S1_hybrid_LOEO | 0.156 | 0.1571 | +/-15% | PASS | stochastic | True |  | SD over seeds 0.0022 |
| S2_direct_LOEO | 0.172 | 0.172 | +/-15% | PASS | stochastic | True |  | SD over seeds 0.0013 |
| S3_hybrid_dynamic | 0.317 | 0.3165 | +/-20% | PASS | stochastic | True |  |  |
| S4_pairs | 20/20 | 20/20 | >= 18/20 | PASS | stochastic | True |  | mean pairwise reduction 9.5 % (published 10.4 %) |
| S5_transition_0_10s | Direct 0.706 < hybrid 0.794 | Direct 0.719 vs hybrid 0.724 | direction reproduced | PASS | stochastic | True |  |  |
| S6_PHOEBUS | 0.361 / 0.931 | 0.352 / 0.812 | +/-20% / +/-30%, hybrid < Direct | PASS | stochastic | False |  |  |
| S7_PHOEBUS_OOD_direct | 1.559 | 1.328 | +/-30% | PASS | stochastic | False |  |  |
| S8_2018_ordering | 0.547 < 1.344 < 3.257 | 0.547 / 1.376 / 3.189 | ordering | PASS | stochastic | False |  |  |
| S9_2018_values | 1.344 / 3.257 | 1.376 / 3.189 | reported only (no pre-registered tolerance) | REPORTED | stochastic | False |  |  |

## 10. Published versus V1.0 versus V1.1

| item | published | V1_0 | V1_1 | dev_V1_0_pct | dev_V1_1_pct | closer_to_published | note |
|---|---|---|---|---|---|---|---|
| N CS1 | 13784 | 13827 | 13784 | 0.311956 | 0 | V1.1 closer |  |
| N CS2 | 13942 | 13985 | 13942 | 0.308421 | 0 | V1.1 closer |  |
| N CS3 | 13871 | 13915 | 13871 | 0.317209 | 0 | V1.1 closer |  |
| N CS4 | 3233 | 3276 | 3233 | 1.33003 | 0 | V1.1 closer |  |
| PHOEBUS common targets | 13978 | 14021 | 13978 | 0.307626 | 0 | V1.1 closer |  |
| PHOEBUS OOD targets | 4167 | 4167 | 4167 | 0 | 0 | equal |  |
| Table A cells rounding exactly | 120/120 | 83/120 | 118/120 |  |  |  |  |
| guard I_max (A) | 762.188 | 762.188 | 762.188 | -3.80484e-05 | -3.80484e-05 | equal |  |
| beta_I full family | 0.011178 | 0.0111439 | 0.011178 | -0.305247 | 0.000300858 | V1.1 closer |  |
| beta_I fold minimum | 0.011161 | 0.0111157 | 0.011161 | -0.405674 | 0.000356262 | V1.1 closer |  |
| beta_I fold maximum | 0.011187 | 0.0111567 | 0.0111867 | -0.271054 | -0.00251051 | V1.1 closer |  |
| PSB LOEO (common targets) | 0.2668 | 0.267981 | 0.266215 | 0.442684 | -0.219284 | V1.1 closer | published value derived (0.547/2.05) |
| PSB LOEO (own eligible rows) | 0.2668 | 0.32459 | 0.266439 | 21.6605 | -0.135455 | V1.1 closer | diagnostic population |
| MLR-S1 LOEO | 0.264 | 0.322375 | 0.264238 | 22.1117 | 0.0899811 | V1.1 closer |  |
| MLR-S4 LOEO | 0.246 | 0.285929 | 0.245819 | 16.2313 | -0.0734559 | V1.1 closer |  |
| PSB PHOEBUS OOD | 0.237 | 0.246598 | 0.237231 | 4.04958 | 0.0976431 | V1.1 closer |  |
| PSB 2018 (Figure 10a set) | 0.547 | 0.548659 | 0.546937 | 0.303293 | -0.0114873 | V1.1 closer |  |
| PSB 2018 (rule-based set) | 0.547 | 0.619371 | 0.61633 | 13.2305 | 12.6747 | V1.1 closer | sensitivity set (not Guerrero's) |
| PSB-ResLSTM-G LOEO | 0.156 | 0.159039 | 0.157146 | 1.94796 | 0.734686 | V1.1 closer |  |
| Direct LSTM LOEO | 0.172 | 0.172644 | 0.171976 | 0.374453 | -0.013722 | V1.1 closer |  |
| PSB-ResLSTM-G dynamic | 0.317 | 0.319471 | 0.316489 | 0.77953 | -0.161197 | V1.1 closer |  |
| pairs hybrid better | 20 | 19 | 20 | -5 | 0 | V1.1 closer |  |
| mean pairwise reduction (%) | 10.4 | 7.51119 | 9.48931 | -27.777 | -8.75665 | V1.1 closer |  |
| Direct 0-10 s after transitions | 0.706 | 0.721488 | 0.719198 | 2.19377 | 1.86947 | V1.1 closer |  |
| hybrid 0-10 s after transitions | 0.794 | 0.740577 | 0.72394 | -6.72834 | -8.82373 | V1.0 closer |  |
| PHOEBUS hybrid overall | 0.361 | 0.339226 | 0.352157 | -6.0316 | -2.44964 | V1.1 closer |  |
| PHOEBUS Direct overall | 0.931 | 0.732154 | 0.811947 | -21.3583 | -12.7877 | V1.1 closer |  |
| PHOEBUS Direct OOD | 1.559 | 1.18287 | 1.32836 | -24.1267 | -14.7944 | V1.1 closer |  |
| 2018 hybrid (Figure 10a set) | 1.344 | 1.02442 | 1.3761 | -23.778 | 2.38842 | V1.1 closer |  |
| 2018 Direct (Figure 10a set) | 3.257 | 3.08274 | 3.18908 | -5.35041 | -2.08542 | V1.1 closer |  |


Evaluation-population decomposition (V1.0 5-seed ensemble means evaluated on the V1.1 targets):

| campaign | V1_0_targets | V1_1_targets | V1_1_targets_found_in_V1_0 | PSB_V10_models_V10_targets | PSB_V10_models_V11_targets | PSB_V11_models_V11_targets | hybrid_V10_models_V10_targets | hybrid_V10_models_V11_targets | hybrid_V11_models_V11_targets | direct_V10_models_V10_targets | direct_V10_models_V11_targets | direct_V11_models_V11_targets |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CS1 | 13797.00000 | 13754.00000 | 13754.00000 | 0.19175 | 0.18992 | 0.19022 | 0.08539 | 0.08538 | 0.08434 | 0.09477 | 0.09472 | 0.09587 |
| CS2 | 13955.00000 | 13912.00000 | 13912.00000 | 0.20189 | 0.20033 | 0.20032 | 0.10567 | 0.10570 | 0.10117 | 0.10913 | 0.10910 | 0.11254 |
| CS3 | 13885.00000 | 13841.00000 | 13841.00000 | 0.30985 | 0.30916 | 0.30808 | 0.23919 | 0.23944 | 0.24201 | 0.24864 | 0.24893 | 0.24785 |
| CS4 | 3246.00000 | 3203.00000 | 3203.00000 | 0.36843 | 0.36654 | 0.36624 | 0.17592 | 0.17571 | 0.17495 | 0.20208 | 0.20262 | 0.19801 |
| MACRO | 11220.75000 | 11177.50000 | 11177.50000 | 0.26798 | 0.26649 | 0.26621 | 0.15154 | 0.15156 | 0.15062 | 0.16366 | 0.16385 | 0.16357 |

## 11. LOEO stochastic summary (macro over 4 held-out campaigns; mean ± SD over 5 seeds)

| variant | model | subset | macro_rmse_mean | macro_rmse_sd_over_seeds | n_seeds |
|---|---|---|---|---|---|
| primary | PSB | after_transition_0-10s | 1.329 |  | 1 |
| primary | PSB | dynamic | 0.5741 |  | 1 |
| primary | PSB | moderate | 0.249 |  | 1 |
| primary | PSB | overall | 0.2662 |  | 1 |
| primary | PSB | stable | 0.05858 |  | 1 |
| primary | direct | after_transition_0-10s | 0.7192 | 0.005672 | 5 |
| primary | direct | dynamic | 0.351 | 0.004998 | 5 |
| primary | direct | moderate | 0.1859 | 0.002701 | 5 |
| primary | direct | overall | 0.172 | 0.001267 | 5 |
| primary | direct | stable | 0.02921 | 0.001985 | 5 |
| primary | hybrid | after_transition_0-10s | 0.7239 | 0.02772 | 5 |
| primary | hybrid | dynamic | 0.3165 | 0.00712 | 5 |
| primary | hybrid | moderate | 0.1673 | 0.00292 | 5 |
| primary | hybrid | overall | 0.1571 | 0.002181 | 5 |
| primary | hybrid | stable | 0.02772 | 0.001588 | 5 |


Paired fold-seed comparison:

| variant | fold_heldout | seed | direct | hybrid | hybrid_better | reduction_pct |
|---|---|---|---|---|---|---|
| primary | CS1 | 2.026e+07 | 0.09726 | 0.08567 | True | 11.92 |
| primary | CS1 | 2.026e+07 | 0.09988 | 0.09376 | True | 6.12 |
| primary | CS1 | 2.026e+07 | 0.1208 | 0.08652 | True | 28.35 |
| primary | CS1 | 2.026e+07 | 0.09645 | 0.08879 | True | 7.947 |
| primary | CS1 | 2.026e+07 | 0.1012 | 0.09083 | True | 10.22 |
| primary | CS2 | 2.026e+07 | 0.1266 | 0.1146 | True | 9.496 |
| primary | CS2 | 2.026e+07 | 0.1202 | 0.1018 | True | 15.29 |
| primary | CS2 | 2.026e+07 | 0.1188 | 0.1095 | True | 7.842 |
| primary | CS2 | 2.026e+07 | 0.1171 | 0.1036 | True | 11.57 |
| primary | CS2 | 2.026e+07 | 0.1192 | 0.1117 | True | 6.354 |
| primary | CS3 | 2.026e+07 | 0.2511 | 0.2452 | True | 2.324 |
| primary | CS3 | 2.026e+07 | 0.2531 | 0.2447 | True | 3.32 |
| primary | CS3 | 2.026e+07 | 0.248 | 0.244 | True | 1.639 |
| primary | CS3 | 2.026e+07 | 0.2501 | 0.2468 | True | 1.316 |
| primary | CS3 | 2.026e+07 | 0.251 | 0.2428 | True | 3.279 |
| primary | CS4 | 2.026e+07 | 0.2074 | 0.1811 | True | 12.69 |
| primary | CS4 | 2.026e+07 | 0.221 | 0.1818 | True | 17.72 |
| primary | CS4 | 2.026e+07 | 0.2034 | 0.1891 | True | 7.033 |
| primary | CS4 | 2.026e+07 | 0.2251 | 0.1828 | True | 18.8 |
| primary | CS4 | 2.026e+07 | 0.2118 | 0.1979 | True | 6.546 |


2018 macro RMSE by scope:

| scope | model | macro_rmse_mean | macro_rmse_sd_over_seeds | campaigns |
|---|---|---|---|---|
| published_figure10a_set | PSB | 0.5469 |  | 11 |
| published_figure10a_set | direct | 3.189 | 0.2164 | 11 |
| published_figure10a_set | hybrid | 1.376 | 0.1864 | 11 |
| published_set_family:High-current | PSB | 0.2464 |  | 2 |
| published_set_family:High-current | direct | 6.3 | 0.4112 | 2 |
| published_set_family:High-current | hybrid | 0.9253 | 0.1138 | 2 |
| published_set_family:Manual | PSB | 0.267 |  | 4 |
| published_set_family:Manual | direct | 3.069 | 0.2452 | 4 |
| published_set_family:Manual | hybrid | 1.674 | 0.3372 | 4 |
| published_set_family:Pressure-control | PSB | 0.8911 |  | 5 |
| published_set_family:Pressure-control | direct | 2.041 | 0.1701 | 5 |
| published_set_family:Pressure-control | hybrid | 1.318 | 0.1093 | 5 |
| all_eligible_rule_based | PSB | 0.6163 |  | 35 |
| all_eligible_rule_based | direct | 3.297 | 0.1736 | 35 |
| all_eligible_rule_based | hybrid | 1.258 | 0.2099 | 35 |
| family:Emergency-stop (not in Guerrero families) | PSB | 0.7924 |  | 1 |
| family:Emergency-stop (not in Guerrero families) | direct | 5.023 | 0.4158 | 1 |
| family:Emergency-stop (not in Guerrero families) | hybrid | 1.15 | 0.1972 | 1 |
| family:High-current | PSB | 0.2464 |  | 2 |
| family:High-current | direct | 6.3 | 0.4112 | 2 |
| family:High-current | hybrid | 0.9253 | 0.1138 | 2 |
| family:Manual | PSB | 0.267 |  | 4 |
| family:Manual | direct | 3.069 | 0.2452 | 4 |
| family:Manual | hybrid | 1.674 | 0.3372 | 4 |
| family:Pressure-control | PSB | 0.6995 |  | 22 |
| family:Pressure-control | direct | 2.894 | 0.1627 | 22 |
| family:Pressure-control | hybrid | 1.321 | 0.2236 | 22 |
| family:Temperature-control (not in Guerrero families) | PSB | 0.6383 |  | 6 |
| family:Temperature-control (not in Guerrero families) | direct | 3.636 | 0.1252 | 6 |
| family:Temperature-control (not in Guerrero families) | hybrid | 0.8764 | 0.1473 | 6 |
| restricted_pool | PSB | 0.6115 |  | 16 |
| restricted_pool | direct | 2.787 | 0.1855 | 16 |
| restricted_pool | hybrid | 1.243 | 0.1525 | 16 |


ALT-1: ALT-1 not run (policy if_primary_fails; primary stochastic label CONSISTENT).

_(no rows)_

## 12. Deterministic gate

```
{
  "status": "PASS",
  "reasons": [],
  "policy": "require_pass",
  "forced_training": false,
  "training_allowed": true,
  "anchors_checked": {
    "D1_CS1": "PASS",
    "D1_CS2": "PASS",
    "D1_CS3": "PASS",
    "D1_CS4": "PASS",
    "D3_guard_Imax": "PASS",
    "D4_beta_full": "PASS",
    "D5_PSB_LOEO": "PASS",
    "D6_MLR_S1": "PASS",
    "D6_MLR_S4": "PASS",
    "D7_PHOEBUS_identification": "PASS",
    "D8_PSB_PHOEBUS_OOD": "PASS",
    "D9_PSB_2018": "PASS"
  }
}
```

## 13. Integrity, provenance and environment

- Supplementary dataset: V1.0 dataset SUPP_6d5c58999044 REUSED after 13/13 checks (SHA-256 5599675a1d4a4384ab639e4cc1483a9b81dd96a18b9b183f748480bd32051a14; 558 alignment comparisons identical; no workbook re-read)

- V1.0 baseline: V1.0 run folder (read-only) cross-checked against the embedded reviewed values; provenance OK = True; cross-check {'D1_CS1': True, 'D1_CS2': True, 'D1_CS3': True, 'D1_CS4': True, 'D4_beta_full': True, 'S1_hybrid_LOEO': True, 'S2_direct_LOEO': True, 'D6_MLR_S1': True, 'D6_MLR_S4': True}

- Protected files outside the V1.1 output folder unchanged: **True** (1370 files; this includes the V1.0 results and the reused supplement). Frozen S15/S15A hashes identical: **True**.

- Environment notes: MKL_THREADING_LAYER=SEQUENTIAL already set; MKL_NUM_THREADS=1 already set; OMP_NUM_THREADS=1 already set. Preflight: PASS.

- Run lock: no stale lock found.


Hard software tests:

| name | status | detail |
|---|---|---|
| frozen_input_pins | PASS | V2 tables and reports match pins |
| raw_release_fingerprint | PASS | 264 files; 186 V2 sources verified |
| supplement_reused_and_verified | PASS | 13/13 checks; SHA 5599675a1d4a4384; alignment {'checked': 558, 'skipped': 0, 'mismatches': 0}; 1798497 rows keyed identically to V2 |
| v10_baseline_provenance | PASS | found=True, provenance_ok=True, crosscheck_ok=True |
| campaign_identity_cs_phoebus | PASS | {"CS1": "64b32677fe7b_S0", "CS2": "89c7c86a0216_S0", "CS3": "749469483123_S0", "CS4": "5a376eb4ca61_S0", "PHOEBUS-1": "8aa8f2ae37e8_S0", "PHOEBUS-2": "5abbe5cf763e_S0"} |
| guerrero_target_equals_v2_target_cs_phoebus | PASS | Eq. 1 (recorded label) and V2 conversion identical on every CS/PHOEBUS row |
| window_rows_all_eligible_and_contiguous | PASS | 484336 windows checked, 0 invalid |
| start_rule_removes_only_startup_rows_and_no_history_leak | PASS | removed rows at/after the cut: 0; windows using a removed row: 0 |
| causality_probe_hybrid | PASS | {"model": "hybrid", "windows": 16, "future_rows_perturbed_prediction_unchanged": true, "present_row_perturbed_prediction_changed": true, "status": "PASS"} |
| causality_probe_direct | PASS | {"model": "direct", "windows": 16, "future_rows_perturbed_prediction_unchanged": true, "present_row_perturbed_prediction_changed": true, "status": "PASS"} |
| guard_hybrid_equals_psb_outside_support | PASS | 0 rows differ |
| protected_files_unchanged_incl_v10_results_and_supplement | PASS | created 0, modified 0, deleted 0 |
| frozen_s15_s15a_hashes_unchanged | PASS | {"JULICH3_S15_UNIFIED_DIGITAL_TWIN.py": "05aa7255b122", "results/unified_twin/S15_RECEIPT.json": "4582258e09e1", "results/unified_twin/SCENARIO_PLANT_RULES_P2.json": "49f99b378600", "checks/S15A_TURBULENCE_ROBUSTNESS_2026-11-27.md": "c8ff464719fa"} |

## 14. Assumptions

| item | status |
|---|---|
| Start-up population rule (exclude elapsed time < 100 s before sequence construction) | IDENTIFIED POST HOC by the pre-declared count test; not described in the paper; mechanism (time cut vs fixed 48-row import offset) NOT VERIFIABLE; native-reproduction rule only (not a G2 exclusion) |
| One LSTM layer; sequence-to-one ('last') output | ASSUMPTION (screening architecture; layer count of the final model not restated) |
| Loss = half mean squared error (MATLAB regressionLayer) | ASSUMPTION (MATLAB default) |
| L2 regularisation 1e-4 on weights only, added to the gradient before clipping | ASSUMPTION (MATLAB default) |
| Shuffle 'once' before training; incomplete final mini-batch discarded every epoch | ASSUMPTION (MATLAB default) |
| Initialisation Glorot / orthogonal / unit-forget-gate; FC Glorot, bias 0 | ASSUMPTION (MATLAB default) |
| Gradient clipping: L2 norm per learnable parameter, threshold 1 | PUBLISHED threshold; per-learnable method = MATLAB default |
| Response (residual) not standardised | ASSUMPTION (MATLAB default) |
| All 40 epochs run, no validation, no early stopping | ASSUMPTION (LOEO has no validation set) |
| Predictor z-score from training eligible rows, ddof = 1 | AMBIGUOUS in the paper; reading chosen |
| History rule R1: /dt - median/ <= 0.25 median | UNREPORTED tolerance; the published PHOEBUS count bounds it (see F_CUT_AND_TOLERANCE_INTERVALS.json) |
| Static models (PSB-in-backbone excepted) evaluated on their own eligible rows; LSTMs on common targets | SUPPORTED by MLR-S4 (0.246 on own rows vs 0.245 on common targets) |
| Sensor mapping (system temperatures, make-up water flows) and eligibility reading | IDENTIFIED by the R0 rule (target-free) |
| PyTorch random streams differ from MATLAB | exact LSTM reproduction IMPOSSIBLE |
| 2018 campaign set | IDENTIFIED from the Figure 10(a) labels (dates + family separators); the 14-candidate pool is NOT VERIFIABLE |
| 2018 target unit | V2 Faraday-verified conversion (Guerrero's per-campaign PSB values are only reproduced with it; literal Eq. 1 would mis-scale label-conflict files) |

## 15. Limitations and recommended interpretation

- The start-up exclusion is not described in Guerrero et al.; it is inferred from their published counts and statistics. Report it as an identified, undocumented preprocessing step of the original study.
- Elapsed-time cut and fixed 48-row offset are indistinguishable on all campaigns used; on 2018-02-16 they differ by 48 rows and change PSB RMSE by about 0.1 % (below what Figure 10a resolves).
- One Table A cell (CS4 minimum mean stack voltage) does not round to the published value (difference about 0.005 V; the next-lowest observation rounds correctly). Unresolved; immaterial to every model anchor.
- The composition of Guerrero's 14 audited 2018 candidates and the absence of eligible files (e.g. 2018-03-06) from Figure 10(a) cannot be explained from the paper.
- PyTorch reimplementation of a MATLAB model: LSTM numbers can only be consistent within tolerance.
- Guerrero's development campaigns lie in our P2/P4 test folds. The start-up exclusion is a NATIVE REPRODUCTION rule; it must not become a G2 evaluation exclusion without a separate pre-registered decision (see G1_FROZEN_SPEC_FOR_G2.json).
- G5 is not part of this stage; no statement about G5 (offline or causal) is made here.


HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA
