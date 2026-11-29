# S15B-G1 — Guerrero et al. (2026) PSB-ResLSTM-G: independent reproduction

Script JULICH3_S15B_GUERRERO_REPRODUCTION.py v1.0.0; configuration `5a8c8a36b567`; created 2026-11-28T07:04:15.571857+00:00; runtime 14.5 min; device cuda.

**No experimental reproduction is claimed until this package has been independently reviewed.**

## Labels

- G1_DATA = **NOT_IDENTICAL**
- G1_DETERMINISTIC = **NOT_REPRODUCED**
- G1_STOCHASTIC = **CONSISTENT**
- Hard software tests = **PASS**
- PHOEBUS = IDENTIFIED; 2018 campaign set = NOT_VERIFIABLE (rule-based re-creation)
- S15B-G2 gate = **NOT_ELIGIBLE**

Wording allowed by these labels: *independent PyTorch reimplementation; data population NOT reproduced exactly; deterministic components NOT reproduced; stochastic results consistent with the published values within pre-registered tolerances*. Never claimed: exact reproduction of the published LSTM numbers (different framework and RNG).

## Anchors (published versus reproduced)

| anchor | description | published | reproduced | tolerance | status | kind | binding | note |
|---|---|---|---|---|---|---|---|---|
| D1_CS1 | Eligible observations CS1 | 13784 | 13827 | <= max(5, 0.1%) | WARN | deterministic | True |  |
| D1_CS2 | Eligible observations CS2 | 13942 | 13985 | <= max(5, 0.1%) | WARN | deterministic | True |  |
| D1_CS3 | Eligible observations CS3 | 13871 | 13915 | <= max(5, 0.1%) | WARN | deterministic | True |  |
| D1_CS4 | Eligible observations CS4 | 3233 | 3276 | <= max(5, 0.1%) | FAIL | deterministic | True |  |
| D2_total_current_A | Table A1/A2 total_current_A (5 statistics x 4 campaigns) | Tables A1/A2 | 0.693 | worst /diff//tolerance <= 1 | PASS | deterministic | True | reproduced = worst ratio of /difference/ to tolerance |
| D2_mean_stack_voltage_V | Table A1/A2 mean_stack_voltage_V (5 statistics x 4 campaigns) | Tables A1/A2 | 0.061 | worst /diff//tolerance <= 1 | PASS | deterministic | True | reproduced = worst ratio of /difference/ to tolerance |
| D2_mean_temperature_C | Table A1/A2 mean_temperature_C (5 statistics x 4 campaigns) | Tables A1/A2 | 18.96 | worst /diff//tolerance <= 1 | FAIL | deterministic | True | reproduced = worst ratio of /difference/ to tolerance |
| D2_mean_pressure_bar | Table A1/A2 mean_pressure_bar (5 statistics x 4 campaigns) | Tables A1/A2 | 190.9 | worst /diff//tolerance <= 1 | FAIL | deterministic | True | reproduced = worst ratio of /difference/ to tolerance |
| D2_total_water_flow_lpm | Table A1/A2 total_water_flow_lpm (5 statistics x 4 campaigns) | Tables A1/A2 | 0.901 | worst /diff//tolerance <= 1 | PASS | deterministic | True | reproduced = worst ratio of /difference/ to tolerance |
| D2_h2_flow_m3h | Table A1/A2 h2_flow_m3h (5 statistics x 4 campaigns) | Tables A1/A2 | 0.481 | worst /diff//tolerance <= 1 | PASS | deterministic | True | reproduced = worst ratio of /difference/ to tolerance |
| D3_guard_Imax | Guard upper current limit, full CS family (A) | 762.2 | 762.2 | +/-0.01 A | PASS | deterministic | True |  |
| D4_beta_full | PSB beta_I full family (E4 rows) | 0.01118 | 0.01114 | +/-1e-05 | FAIL | deterministic | True | fold values: CS1 0.011157, CS2 0.011147, CS3 0.011116, CS4 0.011146 |
| D5_PSB_LOEO | PSB LOEO macro RMSE on common targets (m3/h) | 0.2668 | 0.268 | +/-2% | PASS | deterministic | True | published value derived as 0.547 / 2.05 (Guerrero Section 3.7) |
| D6_MLR_S1 | MLR_S1 LOEO macro RMSE (m3/h) | 0.264 | 0.3224 | +/-2% | FAIL | deterministic | True |  |
| D6_MLR_S4 | MLR_S4 LOEO macro RMSE (m3/h) | 0.246 | 0.2859 | +/-2% | FAIL | deterministic | True |  |
| D7_PHOEBUS_identification | PHOEBUS campaign identified by the count rule | 13978 common / 4167 OOD targets | PHOEBUS-1 | exactly one candidate within +/-1 % / +/-2 % | PASS | deterministic | True |  |
| D8_PSB_PHOEBUS_OOD | PSB RMSE, PHOEBUS high-current OOD subset (m3/h) | 0.237 | 0.2466 | +/-2% | FAIL | deterministic | True |  |
| D9_PSB_2018 | PSB locked-2018 macro RMSE (rule-based campaign set) | 0.547 | 0.6194 | reported only | REPORTED | deterministic | False | 2018 campaign set NOT VERIFIABLE; V2 Faraday-verified target |
| S1_hybrid_LOEO | PSB-ResLSTM-G LOEO macro RMSE, mean over 5 seeds (m3/h) | 0.156 | 0.159 | +/-15% | PASS | stochastic | True | SD over seeds 0.0025 |
| S2_direct_LOEO | Direct LSTM-S4 LOEO macro RMSE, mean over 5 seeds (m3/h) | 0.172 | 0.1726 | +/-15% | PASS | stochastic | True | SD over seeds 0.0045 |
| S3_hybrid_dynamic | PSB-ResLSTM-G dynamic-regime macro RMSE (m3/h) | 0.317 | 0.3195 | +/-20% | PASS | stochastic | True |  |
| S4_pairs | Fold-seed pairs with hybrid RMSE < Direct RMSE | 20/20 | 19/20 | >= 18/20 | PASS | stochastic | True | mean pairwise reduction 7.5 % (published 10.4 %) |
| S5_transition_0_10s | 0-10 s after transitions: Direct < hybrid (direction) | Direct 0.706 < hybrid 0.794 | Direct 0.721 vs hybrid 0.741 | direction reproduced | PASS | stochastic | True |  |
| S6_PHOEBUS | PHOEBUS overall RMSE hybrid / Direct, mean over seeds (m3/h) | 0.361 / 0.931 | 0.339 / 0.732 | +/-20% / +/-30%, hybrid < Direct | PASS | stochastic | False |  |
| S7_PHOEBUS_OOD_direct | PHOEBUS OOD Direct RMSE (m3/h) | 1.559 | 1.183 | +/-30% | PASS | stochastic | False |  |
| S8_2018_ordering | Locked 2018 ordering PSB < hybrid < Direct | 0.547 < 1.344 < 3.257 | 0.619 / 1.172 / 3.102 | ordering | PASS | stochastic | False | rule-based 2018 set (NOT VERIFIABLE) |

## R0 identification (pre-registered order; no model output used)

Selected: temperature set **SYSTEM**, water set **VE_MAKEUP**, eligibility reading **A_published**, PSB population **E4**. Rule: NO combination reproduced the published counts; primary mapping kept (flagged).

| temp_set | water_set | reading | N_CS1 | N_CS1_status | N_CS2 | N_CS2_status | N_CS3 | N_CS3_status | N_CS4 | N_CS4_status | D1_counts | D2_total_current_A | D2_mean_stack_voltage_V | D2_mean_temperature_C | D2_mean_pressure_bar | D2_total_water_flow_lpm | D2_h2_flow_m3h |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SYSTEM | VE_MAKEUP | A_published | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| SYSTEM | VE_MAKEUP | B_current_ge | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| SYSTEM | VE_MAKEUP | C_S1_population | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| SYSTEM | VE_MAKEUP | D_no_target_floor | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| ALT_A_T | VE_MAKEUP | A_published | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| ALT_A_T | VE_MAKEUP | B_current_ge | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| ALT_A_T | VE_MAKEUP | C_S1_population | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| ALT_A_T | VE_MAKEUP | D_no_target_floor | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| SYSTEM | CIRCULATION_STACK1 | A_published | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | FAIL | PASS |
| SYSTEM | CIRCULATION_STACK1 | B_current_ge | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | FAIL | PASS |
| SYSTEM | CIRCULATION_STACK1 | C_S1_population | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | FAIL | PASS |
| SYSTEM | CIRCULATION_STACK1 | D_no_target_floor | 13827 | WARN | 13985 | WARN | 13915 | WARN | 3276 | FAIL | FAIL | PASS | PASS | FAIL | FAIL | FAIL | PASS |


Candidate sensor mappings (same reading):

| temp_set | water_set | D1_counts | D2_mean_temperature_C | D2_total_water_flow_lpm |
|---|---|---|---|---|
| SYSTEM | VE_MAKEUP | FAIL | FAIL | PASS |
| ALT_A_T | VE_MAKEUP | FAIL | FAIL | PASS |
| SYSTEM | CIRCULATION_STACK1 | FAIL | FAIL | FAIL |
| ALT_A_T | CIRCULATION_STACK1 | FAIL | FAIL | FAIL |
| SYSTEM | CIRCULATION_BOTH | FAIL | FAIL | FAIL |
| ALT_A_T | CIRCULATION_BOTH | FAIL | FAIL | FAIL |
| SYSTEM | CONTROLLER_TOTAL | FAIL | FAIL | FAIL |
| ALT_A_T | CONTROLLER_TOTAL | FAIL | FAIL | FAIL |


Voltage channel diagnostic:

| campaign | channel | min | p5 | median | p95 | max | published_min | published_p5 | published_median | published_p95 | published_max |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CS1 | Stackspannung (U-Stack, used) | 41.37 | 41.38 | 42.16 | 49.59 | 49.71 | 41.37 | 41.38 | 42.16 | 49.59 | 49.71 |
| CS1 | Spannung Netzteil (U_Netz, diagnostic) | 40.85 | 40.97 | 41.8 | 49.45 | 49.83 | 41.37 | 41.38 | 42.16 | 49.59 | 49.71 |
| CS2 | Stackspannung (U-Stack, used) | 42.01 | 42.09 | 42.3 | 49.61 | 49.77 | 42.01 | 42.09 | 42.3 | 49.6 | 49.77 |
| CS2 | Spannung Netzteil (U_Netz, diagnostic) | 41.6 | 41.72 | 42 | 49.46 | 49.78 | 42.01 | 42.09 | 42.3 | 49.6 | 49.77 |
| CS3 | Stackspannung (U-Stack, used) | 42.02 | 42.1 | 42.25 | 49.57 | 49.79 | 42.02 | 42.1 | 42.25 | 49.56 | 49.79 |
| CS3 | Spannung Netzteil (U_Netz, diagnostic) | 41.64 | 41.72 | 41.96 | 49.48 | 49.79 | 42.02 | 42.1 | 42.25 | 49.56 | 49.79 |
| CS4 | Stackspannung (U-Stack, used) | 41.98 | 42.05 | 42.13 | 49.78 | 49.83 | 41.99 | 42.05 | 42.13 | 49.76 | 49.83 |
| CS4 | Spannung Netzteil (U_Netz, diagnostic) | 41.6 | 41.65 | 41.82 | 49.6 | 49.79 | 41.99 | 42.05 | 42.13 | 49.76 | 49.83 |


Guerrero target (Eq. 1, recorded label) versus V2 Faraday-verified target:

| campaign | part_id | date | recorded_unit | guerrero_c_u | v2_unit_status | rows_both_finite | identical_rows_fraction | median_ratio_guerrero_over_v2 |
|---|---|---|---|---|---|---|---|---|
| CS1 | 64b32677fe7b_S0 | 2020-11-16 | m³/h | 1 | RECORDED_UNIT_FARADAY_CONSISTENT | 13832 | 1 | 1 |
| CS2 | 89c7c86a0216_S0 | 2020-11-18 | m³/h | 1 | RECORDED_UNIT_FARADAY_CONSISTENT | 13990 | 1 | 1 |
| CS3 | 749469483123_S0 | 2020-11-19 | m³/h | 1 | RECORDED_UNIT_FARADAY_CONSISTENT | 13919 | 1 | 1 |
| CS4 | 5a376eb4ca61_S0 | 2020-11-23 | m³/h | 1 | RECORDED_UNIT_FARADAY_CONSISTENT | 13323 | 1 | 1 |
| PHOEBUS-1 | 8aa8f2ae37e8_S0 | 2020-11-03 | m³/h | 1 | RECORDED_UNIT_FARADAY_CONSISTENT | 14086 | 1 | 1 |
| PHOEBUS-2 | 5abbe5cf763e_S0 | 2020-11-05 | m³/h | 1 | RECORDED_UNIT_FARADAY_CONSISTENT | 15389 | 1 | 1 |
| Y18_2018-02-06_be8b8a | be8b8a15b6a5_S0 | 2018-02-06 | l/min | 0.06 | UNDETERMINED_NEITHER_UNIT_CONSISTENT | 0 |  |  |
| Y18_2018-02-07_5c2559 | 5c25592c7909_S0 | 2018-02-07 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2198 | 0.007734 | 0.06 |
| Y18_2018-02-16_4cc7bd | 4cc7bdab8534_S0 | 2018-02-16 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 6252 | 0.002879 | 0.06 |
| Y18_2018-02-19_551ae1 | 551ae1f6fa13_S0 | 2018-02-19 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 12938 | 0.0001546 | 0.06 |
| Y18_2018-02-20_d4b68d | d4b68d79c0d2_S0 | 2018-02-20 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 10740 | 0.003445 | 0.06 |
| Y18_2018-02-21_04f5da | 04f5dac1f21c_S0 | 2018-02-21 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 6561 | 0.0009145 | 0.06 |
| Y18_2018-02-22_cb54a0 | cb54a039cc21_S0 | 2018-02-22 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 10054 | 0 | 0.06 |
| Y18_2018-02-23_db583a | db583ad8bff3_S0 | 2018-02-23 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 6384 | 0.0001566 | 0.06 |
| Y18_2018-02-26_2d4374 | 2d4374f794a6_S0 | 2018-02-26 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2582 | 0 | 0.06 |
| Y18_2018-02-27_a539e7 | a539e7736071_S0 | 2018-02-27 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2986 | 0.001005 | 0.06 |
| Y18_2018-02-28_894587 | 8945870fb2f4_S0 | 2018-02-28 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 16958 | 0.00112 | 0.06 |
| Y18_2018-03-06_769573 | 7695733ac6f5_S0 | 2018-03-06 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 12766 | 0.0005483 | 0.06 |
| Y18_2018-03-07_8c65b9 | 8c65b970778d_S0 | 2018-03-07 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 4705 | 0.0002125 | 0.06 |
| Y18_2018-03-07_4149f9 | 4149f9b5b6c1_S0 | 2018-03-07 | l/min | 0.06 | UNDETERMINED_INSUFFICIENT_LOAD | 0 |  |  |
| Y18_2018-03-08_e41c8c | e41c8c06fd7a_S0 | 2018-03-08 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 14469 | 0 | 0.06 |
| Y18_2018-03-14_2c0150 | 2c015054d892_S0 | 2018-03-14 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 18125 | 0 | 0.06 |
| Y18_2018-03-22_66c783 | 66c7833accaa_S0 | 2018-03-22 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 16202 | 0.5151 | 0.06 |
| Y18_2018-03-28_aab74d | aab74d3a5101_S0 | 2018-03-28 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 7281 | 0.001785 | 0.06 |
| Y18_2018-04-16_a36e21 | a36e21e35d19_S0 | 2018-04-16 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 8516 | 0.0002349 | 0.06 |
| Y18_2018-04-20_7c0b03 | 7c0b0335a1e6_S0 | 2018-04-20 | l/min | 0.06 | UNDETERMINED_INSUFFICIENT_LOAD | 0 |  |  |
| Y18_2018-05-22_9039e8 | 9039e8d87124_S0 | 2018-05-22 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 7687 | 0.1483 | 0.06 |
| Y18_2018-05-23_4cc209 | 4cc20918fd47_S0 | 2018-05-23 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 4739 | 0.1675 | 0.06 |
| Y18_2018-06-04_9457a5 | 9457a5589c2c_S0 | 2018-06-04 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 4429 | 0.3125 | 0.06 |
| Y18_2018-06-05_10a2ac | 10a2ac059597_S0 | 2018-06-05 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 8114 | 0.2397 | 0.06 |
| Y18_2018-06-06_789685 | 789685c9b531_S0 | 2018-06-06 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 13749 | 0.1686 | 0.06 |
| Y18_2018-06-11_382536 | 382536bf5c41_S0 | 2018-06-11 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 16495 | 0.3285 | 0.06 |
| Y18_2018-06-12_759a23 | 759a23badd7b_S0 | 2018-06-12 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 11471 | 0.1205 | 0.06 |
| Y18_2018-06-13_f77107 | f77107ecf740_S0 | 2018-06-13 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 12036 | 0.04752 | 0.06 |
| Y18_2018-06-14_31d4a3 | 31d4a3aa3e85_S0 | 2018-06-14 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 5676 | 0.5675 | 0.06 |
| Y18_2018-08-02_5054f4 | 5054f47a6fab_S0 | 2018-08-02 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1301 | 0.2091 | 0.06 |
| Y18_2018-08-15_155846 | 1558466f2913_S0 | 2018-08-15 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 14841 | 0.4744 | 0.06 |
| Y18_2018-08-28_853ac5 | 853ac58a0afe_S0 | 2018-08-28 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 10338 | 0.7911 | 0.06 |
| Y18_2018-08-30_8dce8b | 8dce8b20213c_S0 | 2018-08-30 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 16892 | 0.8072 | 0.06 |
| Y18_2018-09-24_003c28 | 003c28195e03_S0 | 2018-09-24 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 13211 | 0.8178 | 0.06 |
| Y18_2018-10-01_3b967c | 3b967cae5c37_S0 | 2018-10-01 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 10713 | 0.3612 | 0.06 |
| Y18_2018-10-02_504234 | 504234037617_S0 | 2018-10-02 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 14887 | 0.3819 | 0.06 |
| Y18_2018-10-08_6ac849 | 6ac84968d6f7_S0 | 2018-10-08 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 16008 | 0.3284 | 0.06 |
| Y18_2018-12-07_101abf | 101abf65d06c_S0 | 2018-12-07 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 10783 | 0.06594 | 0.06 |

## LOEO summary (macro over 4 held-out campaigns; mean ± SD over 5 seeds)

| variant | model | subset | macro_rmse_mean | macro_rmse_sd_over_seeds | n_seeds |
|---|---|---|---|---|---|
| primary | PSB | dynamic | 0.5763 |  | 1 |
| primary | PSB | moderate | 0.2537 |  | 1 |
| primary | PSB | overall | 0.268 |  | 1 |
| primary | PSB | stable | 0.05729 |  | 1 |
| primary | direct | dynamic | 0.3503 | 0.01645 | 5 |
| primary | direct | moderate | 0.1864 | 0.003674 | 5 |
| primary | direct | overall | 0.1726 | 0.004498 | 5 |
| primary | direct | stable | 0.02766 | 0.001147 | 5 |
| primary | hybrid | dynamic | 0.3195 | 0.004555 | 5 |
| primary | hybrid | moderate | 0.171 | 0.005535 | 5 |
| primary | hybrid | overall | 0.159 | 0.002487 | 5 |
| primary | hybrid | stable | 0.02779 | 0.00136 | 5 |


PSB and MLR deterministic anchors (per fold):

| fold_heldout | model | population | n | rmse | mae | r2 | nrmse_pct | bias_pct | mean_error |
|---|---|---|---|---|---|---|---|---|---|
| CS1 | PSB | common_targets | 13797 | 0.1918 | 0.06334 | 0.9873 | 2.244 | 2.049 | 0.02943 |
| CS1 | PSB | E4_rows | 13827 | 0.2441 | 0.06994 | 0.9795 | 2.856 | 2.514 | 0.03611 |
| CS1 | PSB | E1_rows | 13827 | 0.2441 | 0.06994 | 0.9795 | 2.856 | 2.514 | 0.03611 |
| CS1 | MLR_S1 | E1_rows | 13827 | 0.2413 | 0.06349 | 0.9799 | 2.823 | -0.006431 | -9.236e-05 |
| CS1 | MLR_S4 | E4_rows | 13827 | 0.2046 | 0.05668 | 0.9856 | 2.394 | -0.5514 | -0.007919 |
| CS2 | PSB | common_targets | 13955 | 0.2019 | 0.07131 | 0.9893 | 2.387 | 0.5739 | 0.01326 |
| CS2 | PSB | E4_rows | 13985 | 0.2467 | 0.07754 | 0.984 | 2.917 | 0.8494 | 0.0196 |
| CS2 | PSB | E1_rows | 13985 | 0.2467 | 0.07754 | 0.984 | 2.917 | 0.8494 | 0.0196 |
| CS2 | MLR_S1 | E1_rows | 13985 | 0.245 | 0.07387 | 0.9842 | 2.897 | -0.1709 | -0.003945 |
| CS2 | MLR_S4 | E4_rows | 13985 | 0.2092 | 0.06364 | 0.9885 | 2.473 | 0.1277 | 0.002948 |
| CS3 | PSB | common_targets | 13885 | 0.3099 | 0.1516 | 0.985 | 3.704 | -0.1891 | -0.005797 |
| CS3 | PSB | E4_rows | 13915 | 0.3439 | 0.158 | 0.9815 | 4.111 | 0.03148 | 0.000964 |
| CS3 | PSB | E1_rows | 13915 | 0.3439 | 0.158 | 0.9815 | 4.111 | 0.03148 | 0.000964 |
| CS3 | MLR_S1 | E1_rows | 13915 | 0.3416 | 0.1535 | 0.9817 | 4.083 | 0.005955 | 0.0001824 |
| CS3 | MLR_S4 | E4_rows | 13915 | 0.3268 | 0.1531 | 0.9833 | 3.906 | 0.8264 | 0.0253 |
| CS4 | PSB | common_targets | 3246 | 0.3684 | 0.1402 | 0.9854 | 4.329 | 0.3043 | 0.01006 |
| CS4 | PSB | E4_rows | 3276 | 0.4637 | 0.1652 | 0.9767 | 5.448 | 1.103 | 0.03627 |
| CS4 | PSB | E1_rows | 3276 | 0.4637 | 0.1652 | 0.9767 | 5.448 | 1.103 | 0.03627 |
| CS4 | MLR_S1 | E1_rows | 3276 | 0.4616 | 0.1622 | 0.9769 | 5.423 | 0.3877 | 0.01275 |
| CS4 | MLR_S4 | E4_rows | 3276 | 0.4032 | 0.168 | 0.9824 | 4.737 | -0.5551 | -0.01825 |


Paired fold–seed comparison:

| variant | fold_heldout | seed | direct | hybrid | hybrid_better | reduction_pct |
|---|---|---|---|---|---|---|
| primary | CS1 | 2.026e+07 | 0.1073 | 0.09089 | True | 15.31 |
| primary | CS1 | 2.026e+07 | 0.09548 | 0.08923 | True | 6.551 |
| primary | CS1 | 2.026e+07 | 0.1002 | 0.09483 | True | 5.381 |
| primary | CS1 | 2.026e+07 | 0.1045 | 0.09221 | True | 11.75 |
| primary | CS1 | 2.026e+07 | 0.09844 | 0.09112 | True | 7.428 |
| primary | CS2 | 2.026e+07 | 0.1183 | 0.1115 | True | 5.757 |
| primary | CS2 | 2.026e+07 | 0.1229 | 0.1161 | True | 5.538 |
| primary | CS2 | 2.026e+07 | 0.1133 | 0.1108 | True | 2.21 |
| primary | CS2 | 2.026e+07 | 0.1143 | 0.1262 | False | -10.44 |
| primary | CS2 | 2.026e+07 | 0.1175 | 0.1062 | True | 9.615 |
| primary | CS3 | 2.026e+07 | 0.263 | 0.2414 | True | 8.219 |
| primary | CS3 | 2.026e+07 | 0.2495 | 0.2422 | True | 2.918 |
| primary | CS3 | 2.026e+07 | 0.2508 | 0.2414 | True | 3.725 |
| primary | CS3 | 2.026e+07 | 0.2543 | 0.2411 | True | 5.183 |
| primary | CS3 | 2.026e+07 | 0.25 | 0.2418 | True | 3.283 |
| primary | CS4 | 2.026e+07 | 0.2304 | 0.1844 | True | 19.98 |
| primary | CS4 | 2.026e+07 | 0.2099 | 0.1846 | True | 12.06 |
| primary | CS4 | 2.026e+07 | 0.2093 | 0.1869 | True | 10.66 |
| primary | CS4 | 2.026e+07 | 0.2219 | 0.1939 | True | 12.59 |
| primary | CS4 | 2.026e+07 | 0.2217 | 0.194 | True | 12.51 |

## PHOEBUS identification and transfer

| candidate | part_id | date | common_targets | published_common_targets | ood_targets_above_I_max | published_ood_targets | common_ok | ood_ok | rows | E4_rows | R2_lenient_hybrid_window_ends |
|---|---|---|---|---|---|---|---|---|---|---|---|
| PHOEBUS-1 | 8aa8f2ae37e8_S0 | 2020-11-03 | 14021 | 13978 | 4167 | 4167 | True | True | 14086 | 14081 | 14055 |
| PHOEBUS-2 | 5abbe5cf763e_S0 | 2020-11-05 | 15355 | 13978 | 3722 | 4167 | False | False | 15389 | 15385 | 15373 |



| campaign | identified_as_published_PHOEBUS | model | subset | mean | std | count |
|---|---|---|---|---|---|---|
| PHOEBUS-1 | True | PSB | below_support | 0.05638 |  | 1 |
| PHOEBUS-1 | True | PSB | current_supported | 0.4156 |  | 1 |
| PHOEBUS-1 | True | PSB | dynamic | 0.5211 |  | 1 |
| PHOEBUS-1 | True | PSB | high_current_OOD | 0.2466 |  | 1 |
| PHOEBUS-1 | True | PSB | overall | 0.3729 |  | 1 |
| PHOEBUS-1 | True | direct | below_support | 0.06606 | 0.01699 | 5 |
| PHOEBUS-1 | True | direct | current_supported | 0.4129 | 0.02394 | 5 |
| PHOEBUS-1 | True | direct | dynamic | 1.283 | 0.06022 | 5 |
| PHOEBUS-1 | True | direct | high_current_OOD | 1.183 | 0.06377 | 5 |
| PHOEBUS-1 | True | direct | overall | 0.7322 | 0.02583 | 5 |
| PHOEBUS-1 | True | hybrid | below_support | 0.05638 | 0 | 5 |
| PHOEBUS-1 | True | hybrid | current_supported | 0.372 | 0.02258 | 5 |
| PHOEBUS-1 | True | hybrid | dynamic | 0.4405 | 0.03187 | 5 |
| PHOEBUS-1 | True | hybrid | high_current_OOD | 0.2466 | 0 | 5 |
| PHOEBUS-1 | True | hybrid | overall | 0.3392 | 0.01737 | 5 |
| PHOEBUS-2 | False | PSB | below_support |  |  | 0 |
| PHOEBUS-2 | False | PSB | current_supported | 0.4519 |  | 1 |
| PHOEBUS-2 | False | PSB | dynamic | 0.6486 |  | 1 |
| PHOEBUS-2 | False | PSB | high_current_OOD | 0.2284 |  | 1 |
| PHOEBUS-2 | False | PSB | overall | 0.4091 |  | 1 |
| PHOEBUS-2 | False | direct | below_support |  |  | 0 |
| PHOEBUS-2 | False | direct | current_supported | 0.458 | 0.02443 | 5 |
| PHOEBUS-2 | False | direct | dynamic | 0.8541 | 0.01874 | 5 |
| PHOEBUS-2 | False | direct | high_current_OOD | 0.7982 | 0.04588 | 5 |
| PHOEBUS-2 | False | direct | overall | 0.5603 | 0.01726 | 5 |
| PHOEBUS-2 | False | hybrid | below_support |  |  | 0 |
| PHOEBUS-2 | False | hybrid | current_supported | 0.4218 | 0.01559 | 5 |
| PHOEBUS-2 | False | hybrid | dynamic | 0.565 | 0.0372 | 5 |
| PHOEBUS-2 | False | hybrid | high_current_OOD | 0.2284 | 0 | 5 |
| PHOEBUS-2 | False | hybrid | overall | 0.384 | 0.01298 | 5 |

## Locked 2018 re-creation (campaign set NOT VERIFIABLE)

| campaign | date | family | s4_and_target_available | recorded_unit | v2_unit_status | median_dt_s | operating_rows_E4 | eligible | restricted_pool |
|---|---|---|---|---|---|---|---|---|---|
| Y18_2018-02-06_be8b8a | 2018-02-06 | Manual | False | l/min | UNDETERMINED_NEITHER_UNIT_CONSISTENT | 2 | 0 | False | True |
| Y18_2018-02-07_5c2559 | 2018-02-07 | Manual | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2.001 | 1777 | True | True |
| Y18_2018-02-16_4cc7bd | 2018-02-16 | Manual | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 5578 | True | True |
| Y18_2018-02-19_551ae1 | 2018-02-19 | Manual | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 2670 | True | True |
| Y18_2018-02-20_d4b68d | 2018-02-20 | High-current | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 8706 | True | True |
| Y18_2018-02-21_04f5da | 2018-02-21 | High-current | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 4797 | True | True |
| Y18_2018-02-22_cb54a0 | 2018-02-22 | Manual | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 4212 | True | True |
| Y18_2018-02-23_db583a | 2018-02-23 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 3787 | True | True |
| Y18_2018-02-26_2d4374 | 2018-02-26 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 1367 | True | True |
| Y18_2018-02-27_a539e7 | 2018-02-27 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 636 | True | True |
| Y18_2018-02-28_894587 | 2018-02-28 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 2509 | True | True |
| Y18_2018-03-06_769573 | 2018-03-06 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 7862 | True | True |
| Y18_2018-03-07_8c65b9 | 2018-03-07 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 4010 | True | True |
| Y18_2018-03-07_4149f9 | 2018-03-07 | Heating-up (not in Guerrero families) | False | l/min | UNDETERMINED_INSUFFICIENT_LOAD | 2 | 0 | False | False |
| Y18_2018-03-08_e41c8c | 2018-03-08 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 8335 | True | True |
| Y18_2018-03-14_2c0150 | 2018-03-14 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 6880 | True | True |
| Y18_2018-03-22_66c783 | 2018-03-22 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1.999 | 1607 | True | True |
| Y18_2018-03-28_aab74d | 2018-03-28 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 4302 | True | True |
| Y18_2018-04-16_a36e21 | 2018-04-16 | Emergency-stop (not in Guerrero families) | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 3832 | True | False |
| Y18_2018-04-20_7c0b03 | 2018-04-20 | Heating-up (not in Guerrero families) | False | l/min | UNDETERMINED_INSUFFICIENT_LOAD | 2 | 0 | False | False |
| Y18_2018-05-22_9039e8 | 2018-05-22 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 2015 | True | False |
| Y18_2018-05-23_4cc209 | 2018-05-23 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 4321 | True | False |
| Y18_2018-06-04_9457a5 | 2018-06-04 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 2278 | True | False |
| Y18_2018-06-05_10a2ac | 2018-06-05 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 6059 | True | False |
| Y18_2018-06-06_789685 | 2018-06-06 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 10148 | True | False |
| Y18_2018-06-11_382536 | 2018-06-11 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1.999 | 10831 | True | False |
| Y18_2018-06-12_759a23 | 2018-06-12 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 9773 | True | False |
| Y18_2018-06-13_f77107 | 2018-06-13 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1.999 | 11121 | True | False |
| Y18_2018-06-14_31d4a3 | 2018-06-14 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1.999 | 966 | True | False |
| Y18_2018-08-02_5054f4 | 2018-08-02 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 775 | True | False |
| Y18_2018-08-15_155846 | 2018-08-15 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 4190 | True | False |
| Y18_2018-08-28_853ac5 | 2018-08-28 | Pressure-control | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2.003 | 2127 | True | False |
| Y18_2018-08-30_8dce8b | 2018-08-30 | Temperature-control (not in Guerrero families) | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 3138 | True | False |
| Y18_2018-09-24_003c28 | 2018-09-24 | Temperature-control (not in Guerrero families) | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 503 | True | False |
| Y18_2018-10-01_3b967c | 2018-10-01 | Temperature-control (not in Guerrero families) | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 3612 | True | False |
| Y18_2018-10-02_504234 | 2018-10-02 | Temperature-control (not in Guerrero families) | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 7060 | True | False |
| Y18_2018-10-08_6ac849 | 2018-10-08 | Temperature-control (not in Guerrero families) | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 8300 | True | False |
| Y18_2018-12-07_101abf | 2018-12-07 | Temperature-control (not in Guerrero families) | True | l/min | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2 | 9559 | True | False |


Eligible campaigns: 35 (published: 11; families {'Manual': 4, 'High-current': 2, 'Pressure-control': 5}).

| scope | model | macro_rmse_mean | macro_rmse_sd_over_seeds | campaigns |
|---|---|---|---|---|
| all_eligible | PSB | 0.6194 |  | 35 |
| all_eligible | direct | 3.102 | 0.236 | 35 |
| all_eligible | hybrid | 1.172 | 0.3083 | 35 |
| family:Emergency-stop (not in Guerrero families) | PSB | 0.7912 |  | 1 |
| family:Emergency-stop (not in Guerrero families) | direct | 5.004 | 0.5109 | 1 |
| family:Emergency-stop (not in Guerrero families) | hybrid | 1.105 | 0.3256 | 1 |
| family:High-current | PSB | 0.2491 |  | 2 |
| family:High-current | direct | 6.133 | 0.4792 | 2 |
| family:High-current | hybrid | 0.5503 | 0.1093 | 2 |
| family:Manual | PSB | 0.2692 |  | 4 |
| family:Manual | direct | 2.906 | 0.3465 | 4 |
| family:Manual | hybrid | 1.082 | 0.3293 | 4 |
| family:Pressure-control | PSB | 0.7009 |  | 22 |
| family:Pressure-control | direct | 2.708 | 0.1881 | 22 |
| family:Pressure-control | hybrid | 1.315 | 0.3594 | 22 |
| family:Temperature-control (not in Guerrero families) | PSB | 0.6488 |  | 6 |
| family:Temperature-control (not in Guerrero families) | direct | 3.352 | 0.275 | 6 |
| family:Temperature-control (not in Guerrero families) | hybrid | 0.9297 | 0.2221 | 6 |
| restricted_pool | PSB | 0.6131 |  | 16 |
| restricted_pool | direct | 2.668 | 0.2461 | 16 |
| restricted_pool | hybrid | 0.997 | 0.1651 | 16 |


Literal Eq. 1 target diagnostic (PSB only):

| campaign | recorded_unit | c_u | v2_unit_status | common_targets | n | rmse | mae | r2 | nrmse_pct | bias_pct | mean_error |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Y18_2018-02-07_5c2559 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1747 | 1747 | 5.119 | 4.958 | -3678 | 1474 | 1567 | 4.958 |
| Y18_2018-02-16_4cc7bd | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 5488 | 5488 | 4.434 | 4.102 | -1720 | 1010 | 1541 | 4.102 |
| Y18_2018-02-19_551ae1 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2640 | 2640 | 7.03 | 6.849 | -4687 | 1388 | 1562 | 6.849 |
| Y18_2018-02-20_d4b68d | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 8676 | 8676 | 7.231 | 6.616 | -1531 | 907.8 | 1547 | 6.616 |
| Y18_2018-02-21_04f5da | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 4737 | 4737 | 9.811 | 9.289 | -2321 | 1253 | 1565 | 9.289 |
| Y18_2018-02-22_cb54a0 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 4182 | 4182 | 2.012 | 2.012 | -5.432e+05 | 3320 | 1504 | 2.012 |
| Y18_2018-02-23_db583a | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 3757 | 3757 | 4.52 | 4.372 | -3138 | 416 | 1540 | 4.372 |
| Y18_2018-02-26_2d4374 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1337 | 1337 | 3.438 | 3.3 | -2438 | 812.3 | 1542 | 3.3 |
| Y18_2018-02-27_a539e7 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 606 | 606 | 2.015 | 2.012 | -339.7 | 188.5 | 1514 | 2.012 |
| Y18_2018-02-28_894587 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2449 | 2449 | 4.781 | 4.319 | -1176 | 621.5 | 1547 | 4.319 |
| Y18_2018-03-06_769573 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 7772 | 7772 | 5.935 | 5.621 | -1493 | 343 | 1557 | 5.621 |
| Y18_2018-03-07_8c65b9 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 3980 | 3980 | 6.382 | 6.149 | -2744 | 712.5 | 1556 | 6.149 |
| Y18_2018-03-08_e41c8c | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 8305 | 8305 | 5.704 | 5.259 | -1572 | 886.2 | 1542 | 5.259 |
| Y18_2018-03-14_2c0150 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 6820 | 6820 | 4.031 | 3.698 | -1410 | 773.4 | 1543 | 3.698 |
| Y18_2018-03-22_66c783 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1546 | 1546 | 5.012 | 4.167 | -721.3 | 720.4 | 1555 | 4.167 |
| Y18_2018-03-28_aab74d | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 4190 | 4190 | 6.241 | 5.642 | -1199 | 717.1 | 1571 | 5.642 |
| Y18_2018-04-16_a36e21 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 3742 | 3742 | 7.369 | 6.649 | -1196 | 700.5 | 1583 | 6.649 |
| Y18_2018-05-22_9039e8 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1955 | 1955 | 9.303 | 8.573 | -1342 | 1033 | 1591 | 8.573 |
| Y18_2018-05-23_4cc209 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 4230 | 4230 | 1.08 | 0.6312 | -291.1 | 365.3 | 2160 | 0.6312 |
| Y18_2018-06-04_9457a5 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2083 | 2083 | 2.496 | 2.323 | -1020 | 622.2 | 1636 | 2.322 |
| Y18_2018-06-05_10a2ac | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 5999 | 5999 | 6.131 | 6.084 | -7099 | 354.3 | 1545 | 6.084 |
| Y18_2018-06-06_789685 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1.009e+04 | 1.009e+04 | 6.579 | 5.847 | -1105 | 1025 | 1556 | 5.847 |
| Y18_2018-06-11_382536 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1.08e+04 | 1.08e+04 | 5.761 | 5.621 | -4322 | 1244 | 1551 | 5.621 |
| Y18_2018-06-12_759a23 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 9713 | 9713 | 6.789 | 6.147 | -1252 | 902.9 | 1566 | 6.147 |
| Y18_2018-06-13_f77107 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 1.109e+04 | 1.109e+04 | 6.971 | 6.245 | -1180 | 995.6 | 1557 | 6.245 |
| Y18_2018-06-14_31d4a3 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 905 | 905 | 2.144 | 2.143 | -3998 | 976.1 | 1641 | 2.143 |
| Y18_2018-08-02_5054f4 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 714 | 714 | 7.692 | 6.671 | -943.8 | 1238 | 1518 | 6.671 |
| Y18_2018-08-15_155846 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 4160 | 4160 | 5.625 | 4.278 | -550.6 | 609.4 | 1526 | 4.278 |
| Y18_2018-08-28_853ac5 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 2037 | 2037 | 6.333 | 5.413 | -807.8 | 562.5 | 1580 | 5.413 |
| Y18_2018-08-30_8dce8b | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 3108 | 3108 | 7.43 | 6.541 | -936.4 | 464.9 | 1544 | 6.541 |
| Y18_2018-09-24_003c28 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 473 | 473 | 7 | 5.957 | -795 | 813.4 | 1507 | 5.957 |
| Y18_2018-10-01_3b967c | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 3582 | 3582 | 9.112 | 8.98 | -7234 | 879.4 | 1533 | 8.98 |
| Y18_2018-10-02_504234 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 7030 | 7030 | 9.315 | 9.269 | -2.57e+04 | 1090 | 1531 | 9.269 |
| Y18_2018-10-08_6ac849 | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 8270 | 8270 | 6.245 | 6.24 | -3.488e+04 | 463.2 | 1505 | 6.24 |
| Y18_2018-12-07_101abf | l/min | 0.06 | LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT | 9529 | 9529 | 9.874 | 9.025 | -1395 | 1161 | 1534 | 9.025 |
| MACRO (literal Eq. 1 target, PSB) |  |  |  |  |  | 5.913 |  |  |  |  |  |

## ALT-1 diagnostic

ALT-1 not run (primary stochastic anchors consistent).

_(no rows)_

## Hard software tests

| name | status | detail |
|---|---|---|
| frozen_input_pins | PASS | V2 tables and reports match pins |
| raw_release_fingerprint | PASS | 264 files; 186 V2 sources verified |
| g0_alignment_identical_to_v2 | PASS | {} |
| campaign_identity_cs_phoebus | PASS | {"CS1": "64b32677fe7b_S0", "CS2": "89c7c86a0216_S0", "CS3": "749469483123_S0", "CS4": "5a376eb4ca61_S0", "PHOEBUS-1": "8aa8f2ae37e8_S0", "PHOEBUS-2": "5abbe5cf763e_S0"} |
| guerrero_target_equals_v2_target_cs_phoebus | PASS | Eq. 1 (recorded label) and V2 conversion identical on every CS/PHOEBUS row |
| window_rows_all_eligible_and_contiguous | PASS | 485044 windows checked, 0 invalid |
| causality_probe_hybrid | PASS | {"model": "hybrid", "windows": 16, "future_rows_perturbed_prediction_unchanged": true, "present_row_perturbed_prediction_changed": true, "status": "PASS"} |
| causality_probe_direct | PASS | {"model": "direct", "windows": 16, "future_rows_perturbed_prediction_unchanged": true, "present_row_perturbed_prediction_changed": true, "status": "PASS"} |
| guard_hybrid_equals_psb_outside_support | PASS | 0 rows differ |
| protected_files_unchanged | PASS | created 0, modified 0, deleted 0 |
| frozen_s15_s15a_hashes_unchanged | PASS | {"JULICH3_S15_UNIFIED_DIGITAL_TWIN.py": "05aa7255b122", "results/unified_twin/S15_RECEIPT.json": "4582258e09e1", "results/unified_twin/SCENARIO_PLANT_RULES_P2.json": "49f99b378600", "checks/S15A_TURBULENCE_ROBUSTNESS_2026-11-27.md": "c8ff464719fa"} |

## Protected files

Files outside the two output folders unchanged: **True** (1223 files checked; created 0, modified 0, deleted 0). Frozen S15/S15A file hashes identical before/after: **True**.

## Assumptions (Guerrero details not reported; MATLAB defaults emulated)

| item | status |
|---|---|
| One LSTM layer; sequence-to-one ('last') output | ASSUMPTION (screening architecture; layer count of the final model not restated) |
| Loss = half mean squared error (MATLAB regressionLayer) | ASSUMPTION (MATLAB default) |
| L2 regularisation 1e-4 on weights only, added to the gradient before clipping | ASSUMPTION (MATLAB default) |
| Shuffle 'once' before training; incomplete final mini-batch discarded every epoch | ASSUMPTION (MATLAB default) |
| Initialisation Glorot / orthogonal / unit-forget-gate; FC Glorot, bias 0 | ASSUMPTION (MATLAB default) |
| Gradient clipping: L2 norm per learnable parameter, threshold 1 | PUBLISHED threshold; per-learnable method = MATLAB default |
| Response (residual) not standardised | ASSUMPTION (MATLAB default) |
| All 40 epochs run, no validation, no early stopping | ASSUMPTION (LOEO has no validation set) |
| Predictor z-score from training eligible rows, ddof = 1 | AMBIGUOUS in the paper; reading chosen |
| History rule R1: K contiguous eligible rows; /dt - median/ <= 0.25 median | AMBIGUOUS / UNREPORTED tolerance |
| Sensor mapping and eligibility reading | IDENTIFIED by the pre-registered R0 rule (target-free) |
| PyTorch random streams differ from MATLAB | exact LSTM reproduction IMPOSSIBLE |
| 2018 campaign set | NOT VERIFIABLE; re-created by the published eligibility rules |
| 2018 target unit | V2 Faraday-verified conversion used (literal Eq. 1 would mis-scale label-conflict files); diagnostic reported |

## Limitations

- PyTorch reimplementation of a MATLAB model; LSTM numbers cannot match exactly.
- Guerrero's development campaigns (2020-11-16/18/19/23) lie in our P2/P4 test folds; nothing here is used to select or tune anything for S15B-G2 (ALT-1 is never selected).
- The 2018 campaign list and Guerrero's handling of 2018 unit-label conflicts are not reported.
- Table A1/A2 statistics are assumed to be: mean of the two stack voltages, mean of the four S3 temperatures, mean of the four S4 pressures, sum of the two water flows.
- G5 is not part of this stage; no statement about G5 (offline or causal) is made here.


HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA
