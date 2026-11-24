# Step 15 - forensic audit and controlled improvement of the unified digital twin  |  JULICH3_S15_UNIFIED_DIGITAL_TWIN.py v1.0.0

Config `28205fc36190`, device cuda, runtime 1261.3 s, wind manifest `1d46d0d756b3`, P2 fold fingerprint `b5a489241400`.

**FULLY VALIDATED SCENARIO results for this plant with the unified twin (power -> current by its voltage module); twin inputs outside training start-window range FLAGGED: ['rccd1', 'rccd2', 'jsum_dev60']**

## Executive scientific assessment (generated from this run's numbers)
- Acceptance: FULLY_VALIDATED; failed mandatory gates: none (thresholds unchanged from S14).
- Primary voltage module = C1_TWIN_BOUNDARY (chosen on P2 validation days; hybrid in the P2 fold). Open-loop P2 RMSE 9.92 mV on all on-load rows, 8.82 mV in start windows (S14: 13.69 / 11.36 mV); gate V PASS.
- P2, identical rows: physics 14.06, S14-type C0 13.69, +boundary C1 9.92, +capacity C2 13.78, V4.8-information D1 (diagnostic) 7.13 mV.
- Lane A (V4.8 date split, S15 rows): physics 10.67, C0 8.58, D1 3.58 mV (steady rows: D1 3.52 mV) vs the V4.8 report 4.3561 mV (different model and rows; same dates).
- Unseen years P4 (row-pooled): physics 21.17, C0 23.25, primary 21.36, D1 17.93 mV.
- Day offsets: 63 % of the primary module's P2 MSE and 72 % of its P4 MSE (mean over folds) are constant per stack-day offsets.
- Synchronised monitoring twin (P2, primary, later rows of each day): 9.83 mV vs open loop 10.30 mV on the same 298,073 rows (not the gate).
- Power boundary: gate U is a CONDITIONAL replay; current error equals voltage error at the solved point (max |difference| 1.1e-04); stack-voltage channel: IDENTICAL_WITHIN_10mV - most likely derived from the same cell voltages (not an independent power signal).
- Gate U PASS: H2 deficit R2 0.706, ratio 1.024 on 33 starts (measured-current twin on the same starts: R2 0.702).
- Hold saving (TIMER_900, g H2/start) S15 vs S14 vs S12: NASA 3.807 / 3.807 / 3.81; DWD 3.506 / 3.506 / 3.51; NASA_QM 3.570 / 3.570 / 3.57.
- HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.

## Acceptance status (corrected logic: FULLY_VALIDATED only if V, E, U and T all PASS)
```
{
 "status": "FULLY_VALIDATED",
 "mandatory_gates": {
  "V_voltage_module": "PASS",
  "E_energy": "PASS",
  "U_conditional_replay": "PASS",
  "T_twin_reproduction": "PASS"
 },
 "failed": [],
 "rule": "FULLY_VALIDATED only if V, E, U and T all PASS (thresholds unchanged from S14); T or U FAIL -> no scenarios; otherwise scenarios are labelled CONDITIONAL with the failed gate(s) named",
 "S14_note": "S14 required only T and U for its 'validated' label; its gate V had FAILED (13.69 mV). That label is corrected here."
}
```
## Stage A - comparability audit: V4.8 (4.356 mV) vs S14 vs S15 on identical rows
```
{
 "question": "why does V4.8 report 4.356 mV while the S14 voltage module reports 13.69 mV?",
 "V48_reference": {
  "rmse_mV": 4.3561,
  "r2": 0.99809,
  "test_rows": 253148,
  "test_dates": 18,
  "validation_rmse_mV": 5.85,
  "physics_only_test_rmse_mV": 11.01,
  "split": "V4.8/V4.9 83-date split 53/12/18, test dates interleaved in time with training dates (= Lane A)",
  "population": "canonical stack rows of the 83 dates (1,258,361 rows in total)",
  "inputs": [
   "operating_time_h",
   "cycle_time_min",
   "j",
   "dj/dt",
   "T",
   "p_cat",
   "p_an",
   "flow_cat",
   "flow_an",
   "cond_cat",
   "cond_an",
   "stack_label",
   "bias"
  ],
  "physics": "per stack bounded Huber-IRLS: a + b log10 j + c (j-1) + d (j^2-1) + e (T-70)",
  "network": "6x32 Mish/SiLU, physics value as input + residual; Adam 1e-4, batch 16, patience 3, seed 42",
  "status": "retrospective (test dates examined repeatedly in V3.0-V4.6)"
 },
 "step5_reference": {
  "model": "M4 hybrid + operating time (Steps 3-5 inputs)",
  "population": "settled on-load rows, stride 2",
  "lane_A_mV": 4.21,
  "P2_mV": 6.79,
  "P4_mV": 16.96,
  "P1_random_rows_mV": 1.5
 },
 "S14_reference": {
  "voltage_P2_all_mV": 13.687803,
  "voltage_P2_start_mV": 11.35623,
  "voltage_P2_physics_mV": 14.055931
 },
 "lane_A_partition": {
  "table_sha256": "08acce198520d9bfba992324886833ee7a2f8ec533c75883b7c39e4f3f854632",
  "dates_in_table": 83,
  "dates_found_in_S15_population": 83,
  "test_dates_found": 18,
  "v49_exact_test_rows_reference": 253148
 },
 "lane_A_test_rows_in_S15_population": 252876,
 "population_S15": {
  "rows_per_step": {
   "on_load": 2033680,
   "no_time_j_T_defects": 2033416,
   "voltage_valid": 2028667,
   "S14_population_twin_inputs_finite": 2028661,
   "S15_common_population_all_candidate_inputs_finite": 2013011
  },
  "sessions": 154,
  "rows_dropped_vs_S14_population": 15650,
  "start_window_rows": 69143,
  "inputs_all_candidates": [
   "stack_label",
   "j",
   "T",
   "p_cat_sys",
   "p_an_sys",
   "rccd",
   "t_on_capped_s",
   "j_lpf30",
   "j_lpf300",
   "j_dev60",
   "flow_an",
   "flow_cat",
   "cond_an",
   "cond_cat",
   "op_time_h",
   "h_in_session",
   "j_set",
   "cycle_time_s"
  ]
 },
 "comparability": {
  "same_partition_as_V48": "Lane A uses the identical 83-date roles (SHA-verified table)",
  "same_model_as_V48": "NO - the V4.8 model, checkpoint and row population are not available to this script; D1 carries the same INFORMATION (inputs) on the S15 population",
  "same_rows_as_V48": "NO - S15 scores every on-load row with valid inputs (start-ups included); V4.8 scored its canonical rows. Row counts are reported; numbers are comparable in kind, not identical",
  "apples_to_apples_inside_S15": "YES - within each partition every model is scored on identical rows"
 },
 "attribution_by_partition": {
  "A_v49_historical": {
   "rmse_all_on_load_mV": {
    "M0_physics": 10.667472033201896,
    "M0_physics_OLS": 10.689556236687697,
    "C0_S14_TWIN_hybrid": 8.584871153913952,
    "C1_TWIN_BOUNDARY_hybrid": 6.442055736131884,
    "C2_TWIN_CAPACITY_hybrid": 10.07145236092487,
    "D1_S5_INFORMATION_hybrid": 3.580647125095536,
    "VT_selected": 6.442055736131884
   },
   "rmse_steady_mV": {
    "M0_physics": 10.72133724021638,
    "C0_S14_TWIN_hybrid": 8.655485708581867,
    "D1_S5_INFORMATION_hybrid": 3.5161777595865704
   },
   "effect_residual_dnn_C0_minus_M0_mV": -2.082600879287945,
   "effect_boundary_conditions_C1_minus_C0_mV": -2.1428154177820673,
   "effect_capacity_C2_minus_C0_mV": 1.486581207010918,
   "effect_V48_information_D1_minus_C0_mV": -5.004224028818415,
   "effect_session_weighting_OLS_minus_WLS_mV": 0.022084203485800202,
   "effect_including_start_transients_C0_all_minus_steady_mV": -0.070614554667916,
   "effect_including_start_transients_D1_all_minus_steady_mV": 0.06446936550896565
  },
  "P2_session_holdout": {
   "rmse_all_on_load_mV": {
    "M0_physics": 14.05593057586427,
    "M0_physics_OLS": 13.901267875329722,
    "C0_S14_TWIN_hybrid": 13.687803009909153,
    "C1_TWIN_BOUNDARY_hybrid": 9.920067258286585,
    "C2_TWIN_CAPACITY_hybrid": 13.77905111464666,
    "D1_S5_INFORMATION_hybrid": 7.133722273098689,
    "VT_selected": 9.920067258286585
   },
   "rmse_steady_mV": {
    "M0_physics": 13.98774608323643,
    "C0_S14_TWIN_hybrid": 13.756029745229517,
    "D1_S5_INFORMATION_hybrid": 7.066424358710322
   },
   "effect_residual_dnn_C0_minus_M0_mV": -0.36812756595511686,
   "effect_boundary_conditions_C1_minus_C0_mV": -3.7677357516225687,
   "effect_capacity_C2_minus_C0_mV": 0.091248104737506,
   "effect_V48_information_D1_minus_C0_mV": -6.554080736810464,
   "effect_session_weighting_OLS_minus_WLS_mV": -0.15466270053454778,
   "effect_including_start_transients_C0_all_minus_steady_mV": -0.06822673532036383,
   "effect_including_start_transients_D1_all_minus_steady_mV": 0.06729791438836674
  },
  "P4_leave_year_out": {
   "rmse_all_on_load_mV": {
    "M0_physics": 21.16800236111383,
    "M0_physics_OLS": 21.196842267571,
    "C0_S14_TWIN_hybrid": 23.245464642261688,
    "C1_TWIN_BOUNDARY_hybrid": 21.24361335673042,
    "C2_TWIN_CAPACITY_hybrid": 24.04728421344729,
    "D1_S5_INFORMATION_hybrid": 17.92978216093536,
    "VT_selected": 21.362900103889928
   },
   "rmse_steady_mV": {
    "M0_physics": 21.248217499556606,
    "C0_S14_TWIN_hybrid": 23.430366485235204,
    "D1_S5_INFORMATION_hybrid": 17.8525628843713
   },
   "effect_residual_dnn_C0_minus_M0_mV": 2.077462281147856,
   "effect_boundary_conditions_C1_minus_C0_mV": -2.0018512855312665,
   "effect_capacity_C2_minus_C0_mV": 0.8018195711856038,
   "effect_V48_information_D1_minus_C0_mV": -5.315682481326327,
   "effect_session_weighting_OLS_minus_WLS_mV": 0.028839906457168496,
   "effect_including_start_transients_C0_all_minus_steady_mV": -0.18490184297351675,
   "effect_including_start_transients_D1_all_minus_steady_mV": 0.0772192765640618
  }
 },
 "error_decomposition_summary": {
  "A_v49_historical|M0_physics": {
   "folds": 1,
   "between_share_of_mse_mean": 0.5935593133241224,
   "rmse_between_session_mV_mean": 8.218519213796567,
   "rmse_within_session_mV_mean": 6.800801534495862,
   "mean_mse_mV2": 113.7949595791446
  },
  "A_v49_historical|C0_S14_TWIN_hybrid": {
   "folds": 1,
   "between_share_of_mse_mean": 0.394109504193694,
   "rmse_between_session_mV_mean": 5.389422554951029,
   "rmse_within_session_mV_mean": 6.682375120680443,
   "mean_mse_mV2": 73.70001272930386
  },
  "A_v49_historical|VT_selected": {
   "folds": 1,
   "between_share_of_mse_mean": 0.43375799878093246,
   "rmse_between_session_mV_mean": 4.242757660315175,
   "rmse_within_session_mV_mean": 4.8475859500649,
   "mean_mse_mV2": 41.50008210742971
  },
  "A_v49_historical|D1_S5_INFORMATION_hybrid": {
   "folds": 1,
   "between_share_of_mse_mean": 0.4461237636858208,
   "rmse_between_session_mV_mean": 2.3916036186145653,
   "rmse_within_session_mV_mean": 2.664820062571701,
   "mean_mse_mV2": 12.821033834454928
  },
  "P2_session_holdout|M0_physics": {
   "folds": 1,
   "between_share_of_mse_mean": 0.6020099037993656,
   "rmse_between_session_mV_mean": 10.905897746924795,
   "rmse_within_session_mV_mean": 8.867388493076005,
   "mean_mse_mV2": 197.56918435351608
  },
  "P2_session_holdout|C0_S14_TWIN_hybrid": {
   "folds": 1,
   "between_share_of_mse_mean": 0.6293791925553933,
   "rmse_between_session_mV_mean": 10.859002592810688,
   "rmse_within_session_mV_mean": 8.33294749337885,
   "mean_mse_mV2": 187.35595123807806
  },
  "P2_session_holdout|VT_selected": {
   "folds": 1,
   "between_share_of_mse_mean": 0.6281666404563173,
   "rmse_between_session_mV_mean": 7.862344174517852,
   "rmse_within_session_mV_mean": 6.049072531417913,
   "mean_mse_mV2": 98.40773440892951
  },
  "P2_session_holdout|D1_S5_INFORMATION_hybrid": {
   "folds": 1,
   "between_share_of_mse_mean": 0.6327686068377576,
   "rmse_between_session_mV_mean": 5.6746445060292,
   "rmse_within_session_mV_mean": 4.3230085819828,
   "mean_mse_mV2": 50.88999346970433
  },
  "P4_leave_year_out|M0_physics": {
   "folds": 5,
   "between_share_of_mse_mean": 0.6875768425770681,
   "rmse_between_session_mV_mean": 18.053249535998226,
   "rmse_within_session_mV_mean": 11.355448493723639,
   "mean_mse_mV2": 508.08359834926944
  },
  "P4_leave_year_out|C0_S14_TWIN_hybrid": {
   "folds": 5,
   "between_share_of_mse_mean": 0.6833699508865279,
   "rmse_between_session_mV_mean": 19.113556670045703,
   "rmse_within_session_mV_mean": 12.640226949477157,
   "mean_mse_mV2": 622.1319392685621
  },
  "P4_leave_year_out|VT_selected": {
   "folds": 5,
   "between_share_of_mse_mean": 0.7165644899150191,
   "rmse_between_session_mV_mean": 17.843676082307542,
   "rmse_within_session_mV_mean": 10.925367595806794,
   "mean_mse_mV2": 516.9857362889485
  },
  "P4_leave_year_out|D1_S5_INFORMATION_hybrid": {
   "folds": 5,
   "between_share_of_mse_mean": 0.5644887244102837,
   "rmse_between_session_mV_mean": 13.533940654294295,
   "rmse_within_session_mV_mean": 10.613505010050464,
   "mean_mse_mV2": 387.5274464991338
  }
 },
 "how_to_read": [
  "split effect = same model across Lane A (interleaved dates) vs P2 (random unseen days) vs P4 (unseen years)",
  "input effect = D1 (V4.8 information) minus C0 (S14 twin inputs) on the same rows",
  "transient effect = all on-load rows minus steady rows (start windows are included since S14)",
  "between-session share = part of the MSE that is a constant offset per stack-day; no input that is constant within a day and absent from the model can be learnt by more network capacity"
 ]
}
```
## Stage B/C - voltage candidates (all scored on identical held-out rows; primary chosen on P2 validation)
| protocol | fold | subset | model | rows | sessions | rmse | mae | r2 | bias |
|---|---|---|---|---|---|---|---|---|---|
| A_v49_historical | v49 | all_on_load | M0_physics | 252876 | 18 | 10.67 | 7.181 | 0.9885 | -1.41 |
| A_v49_historical | v49 | all_on_load | M0_physics_OLS | 252876 | 18 | 10.69 | 7.512 | 0.9885 | 0.2321 |
| A_v49_historical | v49 | all_on_load | C0_S14_TWIN_hybrid | 252876 | 18 | 8.585 | 5.204 | 0.9926 | -1.132 |
| A_v49_historical | v49 | all_on_load | C1_TWIN_BOUNDARY_hybrid | 252876 | 18 | 6.442 | 4.218 | 0.9958 | 0.5491 |
| A_v49_historical | v49 | all_on_load | C2_TWIN_CAPACITY_hybrid | 252876 | 18 | 10.07 | 5.379 | 0.9898 | -1.135 |
| A_v49_historical | v49 | all_on_load | D1_S5_INFORMATION_hybrid | 252876 | 18 | 3.581 | 2.558 | 0.9987 | -0.5007 |
| A_v49_historical | v49 | all_on_load | VT_selected | 252876 | 18 | 6.442 | 4.218 | 0.9958 | 0.5491 |
| A_v49_historical | v49 | start_window | M0_physics | 8260 | 13 | 8.926 | 7.267 | 0.9883 | -3.836 |
| A_v49_historical | v49 | start_window | M0_physics_OLS | 8260 | 13 | 8.542 | 6.851 | 0.9893 | -3.158 |
| A_v49_historical | v49 | start_window | C0_S14_TWIN_hybrid | 8260 | 13 | 6.136 | 4.023 | 0.9945 | -2.583 |
| A_v49_historical | v49 | start_window | C1_TWIN_BOUNDARY_hybrid | 8260 | 13 | 6.758 | 4.85 | 0.9933 | -0.09179 |
| A_v49_historical | v49 | start_window | C2_TWIN_CAPACITY_hybrid | 8260 | 13 | 6.966 | 4.87 | 0.9929 | -3.761 |
| A_v49_historical | v49 | start_window | D1_S5_INFORMATION_hybrid | 8260 | 13 | 5.135 | 3.779 | 0.9961 | -1.875 |
| A_v49_historical | v49 | start_window | VT_selected | 8260 | 13 | 6.758 | 4.85 | 0.9933 | -0.09179 |
| A_v49_historical | v49 | steady | M0_physics | 244616 | 18 | 10.72 | 7.178 | 0.9885 | -1.328 |
| A_v49_historical | v49 | steady | M0_physics_OLS | 244616 | 18 | 10.75 | 7.534 | 0.9884 | 0.3466 |
| A_v49_historical | v49 | steady | C0_S14_TWIN_hybrid | 244616 | 18 | 8.655 | 5.243 | 0.9925 | -1.083 |
| A_v49_historical | v49 | steady | C1_TWIN_BOUNDARY_hybrid | 244616 | 18 | 6.431 | 4.197 | 0.9959 | 0.5708 |
| A_v49_historical | v49 | steady | C2_TWIN_CAPACITY_hybrid | 244616 | 18 | 10.16 | 5.396 | 0.9897 | -1.046 |
| A_v49_historical | v49 | steady | D1_S5_INFORMATION_hybrid | 244616 | 18 | 3.516 | 2.517 | 0.9988 | -0.4543 |
| A_v49_historical | v49 | steady | VT_selected | 244616 | 18 | 6.431 | 4.197 | 0.9959 | 0.5708 |
| P2_session_holdout | all | all_on_load | M0_physics | 343388 | 23 | 14.06 | 10.43 | 0.9832 | -0.7124 |
| P2_session_holdout | all | all_on_load | M0_physics_OLS | 343388 | 23 | 13.9 | 10.18 | 0.9836 | -0.7362 |
| P2_session_holdout | all | all_on_load | C0_S14_TWIN_hybrid | 343388 | 23 | 13.69 | 9.349 | 0.9841 | -1.225 |
| P2_session_holdout | all | all_on_load | C1_TWIN_BOUNDARY_hybrid | 343388 | 23 | 9.92 | 6.619 | 0.9916 | -1.333 |
| P2_session_holdout | all | all_on_load | C2_TWIN_CAPACITY_hybrid | 343388 | 23 | 13.78 | 9.341 | 0.9839 | -0.9938 |
| P2_session_holdout | all | all_on_load | D1_S5_INFORMATION_hybrid | 343388 | 23 | 7.134 | 4.781 | 0.9957 | 0.7629 |
| P2_session_holdout | all | all_on_load | VT_selected | 343388 | 23 | 9.92 | 6.619 | 0.9916 | -1.333 |
| P2_session_holdout | all | start_window | M0_physics | 10669 | 18 | 16.04 | 11.34 | 0.9878 | -0.9262 |
| P2_session_holdout | all | start_window | M0_physics_OLS | 10669 | 18 | 15.15 | 10.9 | 0.9891 | -0.3633 |
| P2_session_holdout | all | start_window | C0_S14_TWIN_hybrid | 10669 | 18 | 11.36 | 7.924 | 0.9939 | 0.2597 |
| P2_session_holdout | all | start_window | C1_TWIN_BOUNDARY_hybrid | 10669 | 18 | 8.819 | 6.365 | 0.9963 | 1.377 |
| P2_session_holdout | all | start_window | C2_TWIN_CAPACITY_hybrid | 10669 | 18 | 10.09 | 7.246 | 0.9952 | 0.5353 |
| P2_session_holdout | all | start_window | D1_S5_INFORMATION_hybrid | 10669 | 18 | 8.983 | 5.666 | 0.9962 | 2.897 |
| P2_session_holdout | all | start_window | VT_selected | 10669 | 18 | 8.819 | 6.365 | 0.9963 | 1.377 |
| P2_session_holdout | all | steady | M0_physics | 332719 | 23 | 13.99 | 10.4 | 0.9829 | -0.7055 |
| P2_session_holdout | all | steady | M0_physics_OLS | 332719 | 23 | 13.86 | 10.15 | 0.9832 | -0.7481 |
| P2_session_holdout | all | steady | C0_S14_TWIN_hybrid | 332719 | 23 | 13.76 | 9.395 | 0.9835 | -1.273 |
| P2_session_holdout | all | steady | C1_TWIN_BOUNDARY_hybrid | 332719 | 23 | 9.953 | 6.627 | 0.9913 | -1.42 |
| P2_session_holdout | all | steady | C2_TWIN_CAPACITY_hybrid | 332719 | 23 | 13.88 | 9.408 | 0.9832 | -1.043 |
| P2_session_holdout | all | steady | D1_S5_INFORMATION_hybrid | 332719 | 23 | 7.066 | 4.752 | 0.9956 | 0.6945 |
| P2_session_holdout | all | steady | VT_selected | 332719 | 23 | 9.953 | 6.627 | 0.9913 | -1.42 |
| P4_leave_year_out | test_2018 | all_on_load | M0_physics | 331213 | 36 | 32.04 | 27.85 | 0.9217 | -25.54 |
| P4_leave_year_out | test_2018 | all_on_load | M0_physics_OLS | 331213 | 36 | 29.97 | 26.07 | 0.9315 | -23.66 |
| P4_leave_year_out | test_2018 | all_on_load | C0_S14_TWIN_hybrid | 331213 | 36 | 36.44 | 30.04 | 0.8988 | -27.64 |
| P4_leave_year_out | test_2018 | all_on_load | C1_TWIN_BOUNDARY_hybrid | 331213 | 36 | 26.15 | 20.59 | 0.9478 | -15.49 |
| P4_leave_year_out | test_2018 | all_on_load | C2_TWIN_CAPACITY_hybrid | 331213 | 36 | 38.32 | 31.87 | 0.888 | -29.79 |
| P4_leave_year_out | test_2018 | all_on_load | D1_S5_INFORMATION_hybrid | 331213 | 36 | 23.4 | 19.38 | 0.9583 | -14.52 |
| P4_leave_year_out | test_2018 | all_on_load | VT_selected | 331213 | 36 | 26.15 | 20.59 | 0.9478 | -15.49 |
| P4_leave_year_out | test_2018 | start_window | M0_physics | 15928 | 36 | 18.86 | 15 | 0.9141 | 2.37 |
| P4_leave_year_out | test_2018 | start_window | M0_physics_OLS | 15928 | 36 | 18.53 | 14.8 | 0.9171 | 2.609 |
| P4_leave_year_out | test_2018 | start_window | C0_S14_TWIN_hybrid | 15928 | 36 | 18.24 | 14.42 | 0.9197 | 0.713 |
| P4_leave_year_out | test_2018 | start_window | C1_TWIN_BOUNDARY_hybrid | 15928 | 36 | 17.95 | 13.79 | 0.9222 | -0.04932 |
| P4_leave_year_out | test_2018 | start_window | C2_TWIN_CAPACITY_hybrid | 15928 | 36 | 17.36 | 13.4 | 0.9272 | -0.8145 |
| P4_leave_year_out | test_2018 | start_window | D1_S5_INFORMATION_hybrid | 15928 | 36 | 21.04 | 16.3 | 0.8931 | 5.995 |
| P4_leave_year_out | test_2018 | start_window | VT_selected | 15928 | 36 | 17.95 | 13.79 | 0.9222 | -0.04932 |
| P4_leave_year_out | test_2018 | steady | M0_physics | 315285 | 36 | 32.57 | 28.5 | 0.9159 | -26.95 |
| P4_leave_year_out | test_2018 | steady | M0_physics_OLS | 315285 | 36 | 30.44 | 26.64 | 0.9265 | -24.98 |
| P4_leave_year_out | test_2018 | steady | C0_S14_TWIN_hybrid | 315285 | 36 | 37.12 | 30.83 | 0.8907 | -29.08 |
| P4_leave_year_out | test_2018 | steady | C1_TWIN_BOUNDARY_hybrid | 315285 | 36 | 26.5 | 20.94 | 0.9443 | -16.27 |
| P4_leave_year_out | test_2018 | steady | C2_TWIN_CAPACITY_hybrid | 315285 | 36 | 39.08 | 32.8 | 0.8788 | -31.26 |
| P4_leave_year_out | test_2018 | steady | D1_S5_INFORMATION_hybrid | 315285 | 36 | 23.51 | 19.54 | 0.9562 | -15.56 |
| P4_leave_year_out | test_2018 | steady | VT_selected | 315285 | 36 | 26.5 | 20.94 | 0.9443 | -16.27 |
| P4_leave_year_out | test_2019 | all_on_load | M0_physics | 320783 | 32 | 26.78 | 20.57 | 0.9256 | 19.34 |
| P4_leave_year_out | test_2019 | all_on_load | M0_physics_OLS | 320783 | 32 | 27.75 | 21.05 | 0.9201 | 19.65 |
| P4_leave_year_out | test_2019 | all_on_load | C0_S14_TWIN_hybrid | 320783 | 32 | 31.86 | 23.68 | 0.8947 | 22.8 |
| P4_leave_year_out | test_2019 | all_on_load | C1_TWIN_BOUNDARY_hybrid | 320783 | 32 | 34.85 | 26 | 0.874 | 25.2 |
| P4_leave_year_out | test_2019 | all_on_load | C2_TWIN_CAPACITY_hybrid | 320783 | 32 | 33.62 | 25.56 | 0.8828 | 24.51 |
| P4_leave_year_out | test_2019 | all_on_load | D1_S5_INFORMATION_hybrid | 320783 | 32 | 31.08 | 23.2 | 0.8998 | 22.46 |
| P4_leave_year_out | test_2019 | all_on_load | VT_selected | 320783 | 32 | 34.85 | 26 | 0.874 | 25.2 |
| P4_leave_year_out | test_2019 | start_window | M0_physics | 17970 | 32 | 17.21 | 12.82 | 0.9484 | 4.842 |
| P4_leave_year_out | test_2019 | start_window | M0_physics_OLS | 17970 | 32 | 17.62 | 13.01 | 0.9459 | 4.389 |
| P4_leave_year_out | test_2019 | start_window | C0_S14_TWIN_hybrid | 17970 | 32 | 16.06 | 10.85 | 0.9551 | 8.024 |
| P4_leave_year_out | test_2019 | start_window | C1_TWIN_BOUNDARY_hybrid | 17970 | 32 | 22.19 | 15.22 | 0.9143 | 12.11 |
| P4_leave_year_out | test_2019 | start_window | C2_TWIN_CAPACITY_hybrid | 17970 | 32 | 17.6 | 12.65 | 0.9461 | 7.596 |
| P4_leave_year_out | test_2019 | start_window | D1_S5_INFORMATION_hybrid | 17970 | 32 | 20.49 | 13.87 | 0.9269 | 10.74 |
| P4_leave_year_out | test_2019 | start_window | VT_selected | 17970 | 32 | 22.19 | 15.22 | 0.9143 | 12.11 |
| P4_leave_year_out | test_2019 | steady | M0_physics | 302813 | 32 | 27.24 | 21.03 | 0.9234 | 20.2 |
| P4_leave_year_out | test_2019 | steady | M0_physics_OLS | 302813 | 32 | 28.24 | 21.53 | 0.9176 | 20.56 |
| P4_leave_year_out | test_2019 | steady | C0_S14_TWIN_hybrid | 302813 | 32 | 32.56 | 24.45 | 0.8905 | 23.67 |
| P4_leave_year_out | test_2019 | steady | C1_TWIN_BOUNDARY_hybrid | 302813 | 32 | 35.46 | 26.64 | 0.8701 | 25.98 |
| P4_leave_year_out | test_2019 | steady | C2_TWIN_CAPACITY_hybrid | 302813 | 32 | 34.33 | 26.33 | 0.8783 | 25.51 |
| P4_leave_year_out | test_2019 | steady | D1_S5_INFORMATION_hybrid | 302813 | 32 | 31.59 | 23.76 | 0.8969 | 23.16 |
| P4_leave_year_out | test_2019 | steady | VT_selected | 302813 | 32 | 35.46 | 26.64 | 0.8701 | 25.98 |
| P4_leave_year_out | test_2020 | all_on_load | M0_physics | 847455 | 57 | 14.47 | 12.04 | 0.9674 | 9.195 |
| P4_leave_year_out | test_2020 | all_on_load | M0_physics_OLS | 847455 | 57 | 14.65 | 12.17 | 0.9666 | 9.824 |
| P4_leave_year_out | test_2020 | all_on_load | C0_S14_TWIN_hybrid | 847455 | 57 | 14.22 | 11.35 | 0.9685 | 6.863 |
| P4_leave_year_out | test_2020 | all_on_load | C1_TWIN_BOUNDARY_hybrid | 847455 | 57 | 14.27 | 9.43 | 0.9683 | 7.978 |
| P4_leave_year_out | test_2020 | all_on_load | C2_TWIN_CAPACITY_hybrid | 847455 | 57 | 12.79 | 10.06 | 0.9745 | 7.367 |
| P4_leave_year_out | test_2020 | all_on_load | D1_S5_INFORMATION_hybrid | 847455 | 57 | 8.365 | 6.382 | 0.9891 | -2.307 |
| P4_leave_year_out | test_2020 | all_on_load | VT_selected | 847455 | 57 | 14.27 | 9.43 | 0.9683 | 7.978 |
| P4_leave_year_out | test_2020 | start_window | M0_physics | 17995 | 45 | 12.28 | 9.664 | 0.9734 | 3.884 |
| P4_leave_year_out | test_2020 | start_window | M0_physics_OLS | 17995 | 45 | 12.82 | 9.803 | 0.971 | 5.988 |
| P4_leave_year_out | test_2020 | start_window | C0_S14_TWIN_hybrid | 17995 | 45 | 8.797 | 6.164 | 0.9863 | 0.4027 |
| P4_leave_year_out | test_2020 | start_window | C1_TWIN_BOUNDARY_hybrid | 17995 | 45 | 10.29 | 7.513 | 0.9813 | 3.463 |
| P4_leave_year_out | test_2020 | start_window | C2_TWIN_CAPACITY_hybrid | 17995 | 45 | 10.27 | 7.32 | 0.9814 | -3.302 |
| P4_leave_year_out | test_2020 | start_window | D1_S5_INFORMATION_hybrid | 17995 | 45 | 9.631 | 7.425 | 0.9836 | -3.587 |
| P4_leave_year_out | test_2020 | start_window | VT_selected | 17995 | 45 | 10.29 | 7.513 | 0.9813 | 3.463 |
| P4_leave_year_out | test_2020 | steady | M0_physics | 829460 | 57 | 14.51 | 12.09 | 0.9673 | 9.31 |
| P4_leave_year_out | test_2020 | steady | M0_physics_OLS | 829460 | 57 | 14.69 | 12.22 | 0.9665 | 9.907 |
| P4_leave_year_out | test_2020 | steady | C0_S14_TWIN_hybrid | 829460 | 57 | 14.32 | 11.47 | 0.9681 | 7.003 |
| P4_leave_year_out | test_2020 | steady | C1_TWIN_BOUNDARY_hybrid | 829460 | 57 | 14.35 | 9.471 | 0.968 | 8.076 |
| P4_leave_year_out | test_2020 | steady | C2_TWIN_CAPACITY_hybrid | 829460 | 57 | 12.84 | 10.12 | 0.9744 | 7.598 |
| P4_leave_year_out | test_2020 | steady | D1_S5_INFORMATION_hybrid | 829460 | 57 | 8.336 | 6.359 | 0.9892 | -2.279 |
| P4_leave_year_out | test_2020 | steady | VT_selected | 829460 | 57 | 14.35 | 9.471 | 0.968 | 8.076 |
| P4_leave_year_out | test_2021 | all_on_load | M0_physics | 236302 | 14 | 14.28 | 10.49 | 0.9717 | -6.331 |
| P4_leave_year_out | test_2021 | all_on_load | M0_physics_OLS | 236302 | 14 | 14.97 | 10.81 | 0.9689 | -6.855 |
| P4_leave_year_out | test_2021 | all_on_load | C0_S14_TWIN_hybrid | 236302 | 14 | 12.11 | 9.957 | 0.9797 | -8.548 |
| P4_leave_year_out | test_2021 | all_on_load | C1_TWIN_BOUNDARY_hybrid | 236302 | 14 | 9.953 | 7.847 | 0.9863 | -6.842 |
| P4_leave_year_out | test_2021 | all_on_load | C2_TWIN_CAPACITY_hybrid | 236302 | 14 | 11.28 | 9.09 | 0.9824 | -7.61 |
| P4_leave_year_out | test_2021 | all_on_load | D1_S5_INFORMATION_hybrid | 236302 | 14 | 6.184 | 4.7 | 0.9947 | 1.452 |
| P4_leave_year_out | test_2021 | all_on_load | VT_selected | 236302 | 14 | 9.953 | 7.847 | 0.9863 | -6.842 |
| P4_leave_year_out | test_2021 | start_window | M0_physics | 4658 | 6 | 11.71 | 7.929 | 0.9739 | -4.897 |
| P4_leave_year_out | test_2021 | start_window | M0_physics_OLS | 4658 | 6 | 12.41 | 8.14 | 0.9707 | -5.768 |
| P4_leave_year_out | test_2021 | start_window | C0_S14_TWIN_hybrid | 4658 | 6 | 9.391 | 6.929 | 0.9833 | -0.2553 |
| P4_leave_year_out | test_2021 | start_window | C1_TWIN_BOUNDARY_hybrid | 4658 | 6 | 7.765 | 5.921 | 0.9885 | -5.354 |
| P4_leave_year_out | test_2021 | start_window | C2_TWIN_CAPACITY_hybrid | 4658 | 6 | 8.886 | 6.143 | 0.985 | -1.161 |
| P4_leave_year_out | test_2021 | start_window | D1_S5_INFORMATION_hybrid | 4658 | 6 | 6.257 | 3.752 | 0.9926 | 2.279 |
| P4_leave_year_out | test_2021 | start_window | VT_selected | 4658 | 6 | 7.765 | 5.921 | 0.9885 | -5.354 |
| P4_leave_year_out | test_2021 | steady | M0_physics | 231644 | 14 | 14.33 | 10.54 | 0.9715 | -6.36 |
| P4_leave_year_out | test_2021 | steady | M0_physics_OLS | 231644 | 14 | 15.02 | 10.87 | 0.9687 | -6.876 |
| P4_leave_year_out | test_2021 | steady | C0_S14_TWIN_hybrid | 231644 | 14 | 12.16 | 10.02 | 0.9795 | -8.715 |
| P4_leave_year_out | test_2021 | steady | C1_TWIN_BOUNDARY_hybrid | 231644 | 14 | 9.992 | 7.886 | 0.9861 | -6.872 |
| P4_leave_year_out | test_2021 | steady | C2_TWIN_CAPACITY_hybrid | 231644 | 14 | 11.32 | 9.149 | 0.9822 | -7.74 |
| P4_leave_year_out | test_2021 | steady | D1_S5_INFORMATION_hybrid | 231644 | 14 | 6.182 | 4.719 | 0.9947 | 1.436 |
| P4_leave_year_out | test_2021 | steady | VT_selected | 231644 | 14 | 9.992 | 7.886 | 0.9861 | -6.872 |
| P4_leave_year_out | test_2023 | all_on_load | M0_physics | 276084 | 14 | 19.58 | 13.08 | 0.9626 | -8.004 |
| P4_leave_year_out | test_2023 | all_on_load | M0_physics_OLS | 276084 | 14 | 21.23 | 14.18 | 0.9561 | -11.75 |
| P4_leave_year_out | test_2023 | all_on_load | C0_S14_TWIN_hybrid | 276084 | 14 | 20.47 | 13.82 | 0.9591 | -6.902 |
| P4_leave_year_out | test_2023 | all_on_load | C1_TWIN_BOUNDARY_hybrid | 276084 | 14 | 18.61 | 13.13 | 0.9662 | -6.019 |
| P4_leave_year_out | test_2023 | all_on_load | C2_TWIN_CAPACITY_hybrid | 276084 | 14 | 22.99 | 15.7 | 0.9485 | -9.741 |
| P4_leave_year_out | test_2023 | all_on_load | D1_S5_INFORMATION_hybrid | 276084 | 14 | 17.78 | 13.42 | 0.9692 | -9.53 |
| P4_leave_year_out | test_2023 | all_on_load | VT_selected | 276084 | 14 | 19.58 | 13.08 | 0.9626 | -8.004 |
| P4_leave_year_out | test_2023 | start_window | M0_physics | 11418 | 14 | 28.85 | 19.98 | 0.9603 | -14.49 |
| P4_leave_year_out | test_2023 | start_window | M0_physics_OLS | 11418 | 14 | 28.58 | 19.9 | 0.961 | -15.79 |
| P4_leave_year_out | test_2023 | start_window | C0_S14_TWIN_hybrid | 11418 | 14 | 26.82 | 18.63 | 0.9656 | -9.494 |
| P4_leave_year_out | test_2023 | start_window | C1_TWIN_BOUNDARY_hybrid | 11418 | 14 | 20.13 | 14.91 | 0.9807 | 0.4998 |
| P4_leave_year_out | test_2023 | start_window | C2_TWIN_CAPACITY_hybrid | 11418 | 14 | 31.08 | 21.51 | 0.9539 | -13.2 |
| P4_leave_year_out | test_2023 | start_window | D1_S5_INFORMATION_hybrid | 11418 | 14 | 30.72 | 24.95 | 0.9549 | -20.64 |
| P4_leave_year_out | test_2023 | start_window | VT_selected | 11418 | 14 | 28.85 | 19.98 | 0.9603 | -14.49 |
| P4_leave_year_out | test_2023 | steady | M0_physics | 264666 | 14 | 19.08 | 12.79 | 0.9622 | -7.725 |
| P4_leave_year_out | test_2023 | steady | M0_physics_OLS | 264666 | 14 | 20.85 | 13.93 | 0.9548 | -11.57 |
| P4_leave_year_out | test_2023 | steady | C0_S14_TWIN_hybrid | 264666 | 14 | 20.15 | 13.61 | 0.9578 | -6.79 |
| P4_leave_year_out | test_2023 | steady | C1_TWIN_BOUNDARY_hybrid | 264666 | 14 | 18.54 | 13.05 | 0.9643 | -6.3 |
| P4_leave_year_out | test_2023 | steady | C2_TWIN_CAPACITY_hybrid | 264666 | 14 | 22.58 | 15.45 | 0.947 | -9.592 |
| P4_leave_year_out | test_2023 | steady | D1_S5_INFORMATION_hybrid | 264666 | 14 | 17.01 | 12.92 | 0.9699 | -9.05 |
| P4_leave_year_out | test_2023 | steady | VT_selected | 264666 | 14 | 19.08 | 12.79 | 0.9622 | -7.725 |

## Error decomposition (between-session offsets vs within-session error)
| protocol | fold | model | rmse_total_mV | rmse_between_session_mV | rmse_within_session_mV | between_share_of_mse | stack_sessions | median_abs_session_offset_mV | max_abs_session_offset_mV |
|---|---|---|---|---|---|---|---|---|---|
| P2_session_holdout | all | M0_physics | 14.06 | 10.91 | 8.867 | 0.602 | 46 | 8.175 | 31.56 |
| P2_session_holdout | all | M0_physics_OLS | 13.9 | 10.71 | 8.861 | 0.5937 | 46 | 7.004 | 31.76 |
| P2_session_holdout | all | C0_S14_TWIN_hybrid | 13.69 | 10.86 | 8.333 | 0.6294 | 46 | 6.823 | 31.77 |
| P2_session_holdout | all | VT_selected | 9.92 | 7.862 | 6.049 | 0.6282 | 46 | 3.684 | 25.35 |
| P2_session_holdout | all | D1_S5_INFORMATION_hybrid | 7.134 | 5.675 | 4.323 | 0.6328 | 46 | 2.447 | 21.93 |
| P4_leave_year_out | test_2018 | M0_physics | 32.04 | 28.33 | 14.98 | 0.7815 | 69 | 22.56 | 43.22 |
| P4_leave_year_out | test_2018 | M0_physics_OLS | 29.97 | 26.46 | 14.08 | 0.7792 | 69 | 20.9 | 40.58 |
| P4_leave_year_out | test_2018 | C0_S14_TWIN_hybrid | 36.44 | 31.18 | 18.84 | 0.7325 | 69 | 24.27 | 50.16 |
| P4_leave_year_out | test_2018 | VT_selected | 26.15 | 22.34 | 13.59 | 0.7299 | 69 | 15.67 | 42.44 |
| P4_leave_year_out | test_2018 | D1_S5_INFORMATION_hybrid | 23.4 | 18.73 | 14.02 | 0.6408 | 69 | 15.62 | 35.36 |
| P4_leave_year_out | test_2019 | M0_physics | 26.78 | 23.92 | 12.04 | 0.7979 | 64 | 14.54 | 63.4 |
| P4_leave_year_out | test_2019 | M0_physics_OLS | 27.75 | 24.69 | 12.68 | 0.7914 | 64 | 13.93 | 69.23 |
| P4_leave_year_out | test_2019 | C0_S14_TWIN_hybrid | 31.86 | 27.64 | 15.85 | 0.7526 | 64 | 17.11 | 62.4 |
| P4_leave_year_out | test_2019 | VT_selected | 34.85 | 30.77 | 16.37 | 0.7793 | 64 | 17.92 | 89.99 |
| P4_leave_year_out | test_2019 | D1_S5_INFORMATION_hybrid | 31.08 | 27.07 | 15.25 | 0.7591 | 64 | 16.69 | 77.54 |
| P4_leave_year_out | test_2020 | M0_physics | 14.47 | 11.87 | 8.27 | 0.6732 | 114 | 9.724 | 25.3 |
| P4_leave_year_out | test_2020 | M0_physics_OLS | 14.65 | 12.34 | 7.895 | 0.7097 | 114 | 9.89 | 27.09 |
| P4_leave_year_out | test_2020 | C0_S14_TWIN_hybrid | 14.22 | 11.37 | 8.543 | 0.6392 | 114 | 9.831 | 25.11 |
| P4_leave_year_out | test_2020 | VT_selected | 14.27 | 12.31 | 7.22 | 0.7442 | 114 | 5.094 | 37.31 |
| P4_leave_year_out | test_2020 | D1_S5_INFORMATION_hybrid | 8.365 | 5.813 | 6.016 | 0.4829 | 114 | 4.131 | 21.29 |
| P4_leave_year_out | test_2021 | M0_physics | 14.28 | 10.75 | 9.403 | 0.5665 | 27 | 7.87 | 23.75 |
| P4_leave_year_out | test_2021 | M0_physics_OLS | 14.97 | 11.52 | 9.562 | 0.592 | 27 | 7.211 | 26.42 |
| P4_leave_year_out | test_2021 | C0_S14_TWIN_hybrid | 12.11 | 10.67 | 5.719 | 0.7769 | 27 | 8.765 | 18.6 |
| P4_leave_year_out | test_2021 | VT_selected | 9.953 | 8.39 | 5.355 | 0.7106 | 27 | 6.933 | 15.67 |
| P4_leave_year_out | test_2021 | D1_S5_INFORMATION_hybrid | 6.184 | 4.426 | 4.318 | 0.5123 | 27 | 3.311 | 8.924 |
| P4_leave_year_out | test_2023 | M0_physics | 19.58 | 15.4 | 12.09 | 0.6189 | 28 | 8.211 | 36.78 |
| P4_leave_year_out | test_2023 | M0_physics_OLS | 21.23 | 17.27 | 12.34 | 0.6619 | 28 | 9.113 | 40.01 |
| P4_leave_year_out | test_2023 | C0_S14_TWIN_hybrid | 20.47 | 14.7 | 14.25 | 0.5157 | 28 | 8.703 | 33.61 |
| P4_leave_year_out | test_2023 | VT_selected | 19.58 | 15.4 | 12.09 | 0.6189 | 28 | 8.211 | 36.78 |
| P4_leave_year_out | test_2023 | D1_S5_INFORMATION_hybrid | 17.78 | 11.63 | 13.46 | 0.4274 | 28 | 9.746 | 21.24 |
| A_v49_historical | v49 | M0_physics | 10.67 | 8.219 | 6.801 | 0.5936 | 36 | 3.729 | 27.14 |
| A_v49_historical | v49 | M0_physics_OLS | 10.69 | 7.951 | 7.144 | 0.5533 | 36 | 4.084 | 23.74 |
| A_v49_historical | v49 | C0_S14_TWIN_hybrid | 8.585 | 5.389 | 6.682 | 0.3941 | 36 | 2.1 | 12.41 |
| A_v49_historical | v49 | VT_selected | 6.442 | 4.243 | 4.848 | 0.4338 | 36 | 1.935 | 15.07 |
| A_v49_historical | v49 | D1_S5_INFORMATION_hybrid | 3.581 | 2.392 | 2.665 | 0.4461 | 36 | 1.514 | 6.958 |

## Synchronised twin (monitoring use; first 1800 s of steady load of each test day calibrate an offset; later rows scored) - NOT the open-loop gate
| protocol | fold | model | status | calib_s | sessions_synchronised | scored_rows | open_loop_rmse_mV | open_loop_r2 | synchronised_rmse_mV | synchronised_r2 | synchronised_bias_mV |
|---|---|---|---|---|---|---|---|---|---|---|---|
| P2_session_holdout | all | M0_physics | RUN | 1800 | 44 | 298073 | 14.25 | 0.9834 | 11.52 | 0.9891 | -1.381 |
| P2_session_holdout | all | M0_physics_OLS | RUN | 1800 | 44 | 298073 | 14.05 | 0.9838 | 11.64 | 0.9889 | -1.357 |
| P2_session_holdout | all | C0_S14_TWIN_hybrid | RUN | 1800 | 44 | 298073 | 13.82 | 0.9843 | 11.6 | 0.989 | -4.382 |
| P2_session_holdout | all | VT_selected | RUN | 1800 | 44 | 298073 | 10.3 | 0.9913 | 9.83 | 0.9921 | -3.595 |
| P2_session_holdout | all | D1_S5_INFORMATION_hybrid | RUN | 1800 | 44 | 298073 | 7.28 | 0.9957 | 5.971 | 0.9971 | -1.682 |
| P4_leave_year_out | test_2018 | M0_physics | RUN | 1800 | 62 | 264877 | 33.95 | 0.9047 | 23.93 | 0.9526 | -10.93 |
| P4_leave_year_out | test_2018 | M0_physics_OLS | RUN | 1800 | 62 | 264877 | 31.72 | 0.9168 | 22.48 | 0.9582 | -10.26 |
| P4_leave_year_out | test_2018 | C0_S14_TWIN_hybrid | RUN | 1800 | 62 | 264877 | 38.8 | 0.8755 | 28.51 | 0.9328 | -11.23 |
| P4_leave_year_out | test_2018 | VT_selected | RUN | 1800 | 62 | 264877 | 26.92 | 0.9401 | 20.56 | 0.965 | -2.508 |
| P4_leave_year_out | test_2018 | D1_S5_INFORMATION_hybrid | RUN | 1800 | 62 | 264877 | 23.97 | 0.9525 | 21.53 | 0.9616 | -8.715 |
| P4_leave_year_out | test_2019 | M0_physics | RUN | 1800 | 56 | 261665 | 28.37 | 0.9182 | 20.65 | 0.9567 | 8.816 |
| P4_leave_year_out | test_2019 | M0_physics_OLS | RUN | 1800 | 56 | 261665 | 29.42 | 0.9121 | 21.9 | 0.9513 | 9.159 |
| P4_leave_year_out | test_2019 | C0_S14_TWIN_hybrid | RUN | 1800 | 56 | 261665 | 34.17 | 0.8814 | 25.77 | 0.9325 | 13.12 |
| P4_leave_year_out | test_2019 | VT_selected | RUN | 1800 | 56 | 261665 | 36.58 | 0.8641 | 28.76 | 0.916 | 11.99 |
| P4_leave_year_out | test_2019 | D1_S5_INFORMATION_hybrid | RUN | 1800 | 56 | 261665 | 32.55 | 0.8923 | 26.51 | 0.9286 | 12.97 |
| P4_leave_year_out | test_2020 | M0_physics | RUN | 1800 | 112 | 738732 | 14.52 | 0.9659 | 11.75 | 0.9776 | 0.5491 |
| P4_leave_year_out | test_2020 | M0_physics_OLS | RUN | 1800 | 112 | 738732 | 14.6 | 0.9655 | 11.61 | 0.9782 | -1.463 |
| P4_leave_year_out | test_2020 | C0_S14_TWIN_hybrid | RUN | 1800 | 112 | 738732 | 14.29 | 0.967 | 11.78 | 0.9775 | -2.566 |
| P4_leave_year_out | test_2020 | VT_selected | RUN | 1800 | 112 | 738732 | 14.26 | 0.9671 | 10.32 | 0.9828 | -2.051 |
| P4_leave_year_out | test_2020 | D1_S5_INFORMATION_hybrid | RUN | 1800 | 112 | 738732 | 8.362 | 0.9887 | 10.02 | 0.9838 | 3.091 |
| P4_leave_year_out | test_2021 | M0_physics | RUN | 1800 | 27 | 214654 | 13.93 | 0.9737 | 14.03 | 0.9733 | 7.106 |
| P4_leave_year_out | test_2021 | M0_physics_OLS | RUN | 1800 | 27 | 214654 | 14.49 | 0.9716 | 14.61 | 0.9711 | 7.493 |
| P4_leave_year_out | test_2021 | C0_S14_TWIN_hybrid | RUN | 1800 | 27 | 214654 | 12.34 | 0.9794 | 9.003 | 0.989 | -3.74 |
| P4_leave_year_out | test_2021 | VT_selected | RUN | 1800 | 27 | 214654 | 10.23 | 0.9858 | 8.613 | 0.99 | -4.936 |
| P4_leave_year_out | test_2021 | D1_S5_INFORMATION_hybrid | RUN | 1800 | 27 | 214654 | 5.997 | 0.9951 | 6.729 | 0.9939 | -1.622 |
| P4_leave_year_out | test_2023 | M0_physics | RUN | 1800 | 28 | 238982 | 20.36 | 0.9618 | 14.13 | 0.9816 | -5.871 |
| P4_leave_year_out | test_2023 | M0_physics_OLS | RUN | 1800 | 28 | 238982 | 22.15 | 0.9548 | 13.78 | 0.9825 | -4.199 |
| P4_leave_year_out | test_2023 | C0_S14_TWIN_hybrid | RUN | 1800 | 28 | 238982 | 21.2 | 0.9586 | 19.79 | 0.9639 | -11.85 |
| P4_leave_year_out | test_2023 | VT_selected | RUN | 1800 | 28 | 238982 | 20.36 | 0.9618 | 14.13 | 0.9816 | -5.871 |
| P4_leave_year_out | test_2023 | D1_S5_INFORMATION_hybrid | RUN | 1800 | 28 | 238982 | 18.17 | 0.9696 | 15.03 | 0.9792 | 4.355 |
| A_v49_historical | v49 | M0_physics | RUN | 1800 | 34 | 214304 | 10.69 | 0.9887 | 9.376 | 0.9913 | -0.6846 |
| A_v49_historical | v49 | M0_physics_OLS | RUN | 1800 | 34 | 214304 | 10.77 | 0.9885 | 9.861 | 0.9904 | -0.7765 |
| A_v49_historical | v49 | C0_S14_TWIN_hybrid | RUN | 1800 | 34 | 214304 | 8.823 | 0.9923 | 8.605 | 0.9927 | -1.501 |
| A_v49_historical | v49 | VT_selected | RUN | 1800 | 34 | 214304 | 5.889 | 0.9966 | 6.335 | 0.996 | -0.251 |
| A_v49_historical | v49 | D1_S5_INFORMATION_hybrid | RUN | 1800 | 34 | 214304 | 3.526 | 0.9988 | 3.526 | 0.9988 | 0.1133 |

## Gate V - voltage module (E), open loop, on unseen days (P2 gate; P4 and Lane A reported)
```
{
 "status": "PASS",
 "thresholds_unchanged_from_S14": {
  "all_on_load_mV": 10.0,
  "start_window_mV": 15.0
 },
 "primary": {
  "candidate": "C1_TWIN_BOUNDARY",
  "chosen_on": "P2 validation days (V4.9 date-voting RMSE)",
  "validation_rmse_mV": {
   "M0_physics": 15.066671851396565,
   "C0_S14_TWIN_hybrid": 14.331927442019715,
   "C1_TWIN_BOUNDARY_hybrid": 9.536257606585828,
   "C2_TWIN_CAPACITY_hybrid": 15.689727057749
  },
  "diagnostic_not_eligible": {
   "D1_S5_INFORMATION_hybrid": 5.548218891418615
  }
 },
 "P2_all_on_load": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "subset": "all_on_load",
  "model": "VT_selected",
  "rows": 343388,
  "sessions": 23,
  "n": 343388,
  "rmse": 9.920067258286585,
  "mae": 6.61850006873626,
  "r2": 0.9916305987322345,
  "bias": -1.3326038328995589
 },
 "P2_start_window": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "subset": "start_window",
  "model": "VT_selected",
  "rows": 10669,
  "sessions": 18,
  "n": 10669,
  "rmse": 8.818904500584269,
  "mae": 6.3650684166264595,
  "r2": 0.9963107084836778,
  "bias": 1.3773659316981182
 },
 "P2_physics_only_all": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "subset": "all_on_load",
  "model": "M0_physics",
  "rows": 343388,
  "sessions": 23,
  "n": 343388,
  "rmse": 14.05593057586427,
  "mae": 10.428950364861143,
  "r2": 0.9831970953103287,
  "bias": -0.7123625185629682
 },
 "P2_C0_S14_refit_all": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "subset": "all_on_load",
  "model": "C0_S14_TWIN_hybrid",
  "rows": 343388,
  "sessions": 23,
  "n": 343388,
  "rmse": 13.687803009909153,
  "mae": 9.349332824886718,
  "r2": 0.9840657124642318,
  "bias": -1.2250652644739688
 },
 "P4_by_fold": [
  {
   "fold": "test_2018",
   "subset": "all_on_load",
   "rmse": 26.15327576512002,
   "r2": 0.9478479181553853,
   "bias": -15.486110349862852
  },
  {
   "fold": "test_2018",
   "subset": "start_window",
   "rmse": 17.951997412745097,
   "r2": 0.922207804611483,
   "bias": -0.04931629914791671
  },
  {
   "fold": "test_2018",
   "subset": "steady",
   "rmse": 26.500333604812194,
   "r2": 0.9442908964630546,
   "bias": -16.265967481156085
  },
  {
   "fold": "test_2019",
   "subset": "all_on_load",
   "rmse": 34.85426887810608,
   "r2": 0.8739655474956279,
   "bias": 25.20366806195995
  },
  {
   "fold": "test_2019",
   "subset": "start_window",
   "rmse": 22.185287198723827,
   "r2": 0.9142738925923263,
   "bias": 12.10835414474744
  },
  {
   "fold": "test_2019",
   "subset": "steady",
   "rmse": 35.46411814488809,
   "r2": 0.8700979377673137,
   "bias": 25.980790547098664
  },
  {
   "fold": "test_2020",
   "subset": "all_on_load",
   "rmse": 14.274522395615776,
   "r2": 0.9682678029122669,
   "bias": 7.977602040288396
  },
  {
   "fold": "test_2020",
   "subset": "start_window",
   "rmse": 10.28870914167367,
   "r2": 0.9813166281365082,
   "bias": 3.4627122042604443
  },
  {
   "fold": "test_2020",
   "subset": "steady",
   "rmse": 14.348728544697169,
   "r2": 0.9679985742178208,
   "bias": 8.07555184208634
  },
  {
   "fold": "test_2021",
   "subset": "all_on_load",
   "rmse": 9.953368835965959,
   "r2": 0.9862586330515974,
   "bias": -6.841641449470692
  },
  {
   "fold": "test_2021",
   "subset": "start_window",
   "rmse": 7.765285749901155,
   "r2": 0.9885483258441532,
   "bias": -5.3536883310322345
  },
  {
   "fold": "test_2021",
   "subset": "steady",
   "rmse": 9.992454815881262,
   "r2": 0.9861191881997892,
   "bias": -6.871561868845623
  },
  {
   "fold": "test_2023",
   "subset": "all_on_load",
   "rmse": 19.57762111093427,
   "r2": 0.9626253809496543,
   "bias": -8.004197679443724
  },
  {
   "fold": "test_2023",
   "subset": "start_window",
   "rmse": 28.84599001669578,
   "r2": 0.9602650202684516,
   "bias": -14.485501857424419
  },
  {
   "fold": "test_2023",
   "subset": "steady",
   "rmse": 19.076717546156733,
   "r2": 0.9621729433852287,
   "bias": -7.724586656100401
  }
 ],
 "selected": "hybrid"
}
```
## Gate E - electrical energy for a given current (P2)
```
{
 "status": "PASS",
 "P2": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "model": "VT_selected",
  "sessions": 23,
  "pooled_bias": -0.0009716565555860646,
  "median_session_bias": -0.0006064967092945794,
  "median_abs_session_bias": 0.0023095377966513286,
  "p90_abs_session_bias": 0.005549760579139873,
  "max_abs_session_bias": 0.015204659307840651,
  "pooled_abs_row_error": 0.004615049326466462
 },
 "absolute_errors_reported": "median/p90/max |session bias| and pooled |row error| (a small signed bias can hide cancelling errors)",
 "P4": [
  {
   "protocol": "P4_leave_year_out",
   "fold": "test_2018",
   "model": "VT_selected",
   "sessions": 36,
   "pooled_bias": -0.011493258253394978,
   "median_session_bias": -0.009648895390761192,
   "median_abs_session_bias": 0.009648895390761192,
   "p90_abs_session_bias": 0.022172400270387693,
   "max_abs_session_bias": 0.024989019747894137,
   "pooled_abs_row_error": 0.014185849555880245
  },
  {
   "protocol": "P4_leave_year_out",
   "fold": "test_2019",
   "model": "VT_selected",
   "sessions": 32,
   "pooled_bias": 0.018070026909589032,
   "median_session_bias": 0.0138907959233463,
   "median_abs_session_bias": 0.0138907959233463,
   "p90_abs_session_bias": 0.024634487600977042,
   "max_abs_session_bias": 0.03469849224185961,
   "pooled_abs_row_error": 0.018477485215695182
  },
  {
   "protocol": "P4_leave_year_out",
   "fold": "test_2020",
   "model": "VT_selected",
   "sessions": 57,
   "pooled_bias": 0.006197522402544786,
   "median_session_bias": 0.0032126359828883455,
   "median_abs_session_bias": 0.003346877981130758,
   "p90_abs_session_bias": 0.01434168653061758,
   "max_abs_session_bias": 0.018644701666936214,
   "pooled_abs_row_error": 0.006785175952881885
  },
  {
   "protocol": "P4_leave_year_out",
   "fold": "test_2021",
   "model": "VT_selected",
   "sessions": 14,
   "pooled_bias": -0.004564748281544073,
   "median_session_bias": -0.004160868988702271,
   "median_abs_session_bias": 0.004160868988702271,
   "p90_abs_session_bias": 0.006505140495345041,
   "max_abs_session_bias": 0.00797260407605016,
   "pooled_abs_row_error": 0.0049892561434304716
  },
  {
   "protocol": "P4_leave_year_out",
   "fold": "test_2023",
   "model": "VT_selected",
   "sessions": 14,
   "pooled_bias": -0.005350331246426365,
   "median_session_bias": -0.00291651542778526,
   "median_abs_session_bias": 0.003380668326708247,
   "p90_abs_session_bias": 0.01228806375876882,
   "max_abs_session_bias": 0.013085607369513474,
   "pooled_abs_row_error": 0.00821563580907749
  }
 ],
 "lane_A": [
  {
   "protocol": "A_v49_historical",
   "fold": "v49",
   "model": "VT_selected",
   "sessions": 18,
   "pooled_bias": 0.0002658578833394376,
   "median_session_bias": 0.0004492084451083178,
   "median_abs_session_bias": 0.0014587899131732196,
   "p90_abs_session_bias": 0.0032619295683829824,
   "max_abs_session_bias": 0.008880577620148378,
   "pooled_abs_row_error": 0.002898978998291181
  }
 ]
}
```
## Gate U - CONDITIONAL historical replay: recorded power in, current/T/p/gas simulated (P2 gate; P4 reported; see power_boundary)
```
{
 "status": "PASS",
 "unified_h2": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "target": "h2",
  "subset": "starts_with_setpoint",
  "variant": "UNIFIED",
  "starts": 33,
  "r2": 0.706261510544288,
  "total_ratio": 1.0237335192187416,
  "median_abs_rel_error": 0.19107795444305353,
  "current_median_abs_rel_error": 0.002178368565968425,
  "current_median_rel_bias": -0.0007531465459953424
 },
 "paired_setpoint_physics_measured_current_h2": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "target": "h2",
  "subset": "starts_with_setpoint",
  "variant": "SETPOINT_PHYSICS",
  "starts": 33,
  "r2": 0.7016586584233538,
  "total_ratio": 1.0119239695393347,
  "median_abs_rel_error": 0.19460735095106085,
  "current_median_abs_rel_error": null,
  "current_median_rel_bias": null
 },
 "paired_unified_map_h2": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "target": "h2",
  "subset": "starts_with_setpoint",
  "variant": "UNIFIED_MAP",
  "starts": 33,
  "r2": 0.7037786439573506,
  "total_ratio": 1.0171997818698078,
  "median_abs_rel_error": 0.1868671984231203,
  "current_median_abs_rel_error": 0.018553555267691202,
  "current_median_rel_bias": -0.010416022918952939
 },
 "unified_o2_reported": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "target": "o2",
  "subset": "starts_with_setpoint",
  "variant": "UNIFIED",
  "starts": 33,
  "r2": 0.8780002501308142,
  "total_ratio": 0.9654555299328301,
  "median_abs_rel_error": 0.13514597846842516,
  "current_median_abs_rel_error": 0.002178368565968425,
  "current_median_rel_bias": -0.0007531465459953424
 },
 "P4_unified_h2_by_fold": [
  {
   "fold": "test_2018",
   "starts": 36,
   "r2": 0.3619496854843931,
   "total_ratio": 1.3959937137618872,
   "current_median_abs_rel_error": 0.00545697344863455
  },
  {
   "fold": "test_2019",
   "starts": 54,
   "r2": 0.8416411904062518,
   "total_ratio": 1.0979074879947497,
   "current_median_abs_rel_error": 0.00401262757041182
  },
  {
   "fold": "test_2020",
   "starts": 48,
   "r2": 0.5594407392876649,
   "total_ratio": 0.9146774373970187,
   "current_median_abs_rel_error": 0.0028394564196789207
  },
  {
   "fold": "test_2021",
   "starts": 14,
   "r2": 0.9381377588443228,
   "total_ratio": 1.0108080889051867,
   "current_median_abs_rel_error": 0.0024056136754814217
  },
  {
   "fold": "test_2023",
   "starts": 33,
   "r2": -0.3898591316736164,
   "total_ratio": 0.35683343762734354,
   "current_median_abs_rel_error": 0.002372159982325872
  }
 ],
 "solver_P2_h2": [
  {
   "protocol": "P2_session_holdout",
   "fold": "all",
   "target": "h2",
   "variant": "UNIFIED",
   "mode": "unified",
   "rows": 4875,
   "events": 33,
   "iterations": 3,
   "max_rel_change_per_iteration": [
    0.26950284323968826,
    0.003086234761965396,
    0.00036838788399011876
   ],
   "converged": true,
   "power_closure_median_abs_rel": 6.2189545797319174e-09,
   "power_closure_p95_abs_rel": 1.0213895547899274e-05,
   "stack1_clipped_high_fraction": 0.0,
   "stack1_clipped_low_fraction": 0.0,
   "stack2_clipped_high_fraction": 0.0,
   "stack2_clipped_low_fraction": 0.0,
   "current_error_minus_voltage_error_max_abs": 0.00011254156032891593,
   "current_rel_error_median_abs": 0.0023290837706848033,
   "voltage_rel_error_median_abs_at_solution": 0.0023285865788182925,
   "voltage_abs_error_rmse_mV_at_solution": 12.551384666379779
  },
  {
   "protocol": "P2_session_holdout",
   "fold": "all",
   "target": "h2",
   "variant": "UNIFIED_MAP",
   "mode": "map",
   "rows": 4875,
   "events": 33,
   "iterations": 0,
   "max_rel_change_per_iteration": [],
   "converged": true,
   "power_closure_median_abs_rel": 0.022216250340791117,
   "power_closure_p95_abs_rel": 0.06071121068070649
  },
  {
   "protocol": "P2_session_holdout",
   "fold": "all",
   "target": "h2",
   "variant": "UNIFIED_STACKV",
   "mode": "unified_stackV",
   "rows": 4875,
   "events": 33,
   "iterations": 3,
   "max_rel_change_per_iteration": [
    0.2695072662395462,
    0.0030867379003464137,
    0.00036847631844591635
   ],
   "converged": true,
   "power_closure_median_abs_rel": 6.147413644156522e-09,
   "power_closure_p95_abs_rel": 1.0223207566392427e-05,
   "stack1_clipped_high_fraction": 0.0,
   "stack1_clipped_low_fraction": 0.0,
   "stack2_clipped_high_fraction": 0.0,
   "stack2_clipped_low_fraction": 0.0,
   "current_error_minus_voltage_error_max_abs": 0.00011256093614220308,
   "current_rel_error_median_abs": 0.002328986328566096,
   "voltage_rel_error_median_abs_at_solution": 0.002328014094903408,
   "voltage_abs_error_rmse_mV_at_solution": 12.551414193280678
  }
 ],
 "inputs": "measured stack power, pressure set point, state at the start (p0, T0, history)",
 "not_inputs": "measured current, temperature, pressures",
 "kind": "CONDITIONAL_HISTORICAL_REPLAY",
 "paired_unified_stack_voltage_channel_h2": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "target": "h2",
  "subset": "starts_with_setpoint",
  "variant": "UNIFIED_STACKV",
  "starts": 33,
  "r2": 0.7062615399550243,
  "total_ratio": 1.0237334950083905,
  "median_abs_rel_error": 0.19107791833810375,
  "current_median_abs_rel_error": 0.0021786131174250656,
  "current_median_rel_bias": -0.0007530896867362635
 },
 "power_boundary": {
  "replay_power": "P_k = N_cells * U_k,meas * I_k,meas (measured mean cell voltage x measured current)",
  "identity": "the twin solves N U_twin(I) I = P_k exactly, so I_twin/I_meas - 1 = U_meas/U_twin - 1: the current error IS the voltage error at the solved point",
  "identity_check_max_abs_difference": 0.00011254156032891593,
  "current_rel_error_median_abs": 0.0023290837706848033,
  "voltage_rel_error_median_abs_at_solution": 0.0023285865788182925,
  "classification": {
   "1_conditional_historical_replay": "THIS gate U (defensible as conditional replay)",
   "2_independent_measured_power": "NOT AVAILABLE (no separate power meter; see stack-voltage channel check)",
   "3_autonomous_power_commanded_simulation": "wind scenarios only; no historical ground truth (plant was current-controlled)",
   "4_power_to_current_inverse": "current criterion = electrical consistency, NOT independent evidence"
  },
  "defensible_claims": [
   "gas start deficit reproduced when the twin chooses its own current, temperature and pressure from the recorded electrical power (conditional on that power)",
   "power balance closes numerically; solver converges"
  ],
  "not_defensible": [
   "the current accuracy as independent validation of the voltage module",
   "validation of an autonomous power-commanded operation"
  ],
  "stack_voltage_channel": {
   "status": "IDENTICAL_WITHIN_10mV - most likely derived from the same cell voltages (not an independent power signal)",
   "stack1": {
    "rows": 1006267,
    "median_diff_V": 0.0,
    "p95_abs_diff_V": 0.0001299999999986312,
    "fraction_abs_diff_le_10mV_stack": 0.9952974707508047,
    "correlation": 0.6471666406150866
   },
   "stack2": {
    "rows": 1006267,
    "median_diff_V": 0.0,
    "p95_abs_diff_V": 0.0001299999999986312,
    "fraction_abs_diff_le_10mV_stack": 0.9952974707508047,
    "correlation": -0.6924395847191978
   }
  }
 }
}
```
## Gate T - Step-10 twin reproduction with the measured current (P2 unseen days)
```
{
 "coupled_replay_h2": {
  "protocol": "P2_session_holdout",
  "fold": "all",
  "target": "h2",
  "subset": "starts_with_setpoint",
  "variant": "SETPOINT_PHYSICS",
  "starts": 33,
  "r2": 0.7016586584233538,
  "total_ratio": 1.0119239695393347,
  "median_abs_rel_error": 0.19460735095106085,
  "median_measured_Nm3": 0.04181631139541847
 },
 "pressure": "PASS",
 "temperature": "PASS",
 "status": "PASS",
 "selected_k": {
  "cat": 0.65,
  "an": 0.6000000000000001
 },
 "temperature_model": "T2"
}
```
## W1 data / W2 downscaling
```
{
 "W1": {
  "nasa_hourly_coverage_2024_2025": 1.0,
  "nasa_years_loaded": [
   2018,
   2019,
   2020,
   2021,
   2022,
   2023,
   2024,
   2025
  ],
  "dwd_station": {
   "station_id": 3321,
   "name": "M\u00f6nchengladbach-Hilderath",
   "dist_km": 25.416999525666476,
   "zip_files": [
    "10minutenwerte_wind_03321_20100101_20191231_hist.zip",
    "10minutenwerte_wind_03321_20200101_20251231_hist.zip"
   ],
   "coverage_2018_2023": 0.9837910137430904,
   "lat": 51.1313,
   "lon": 6.3608,
   "height_m": 76.0
  },
  "manifest_sha256": "1d46d0d756b3e6e1a608bcefaf56f72d540d313ca1bc4b40226d896ac010f061",
  "files": 12,
  "dwd_10min_coverage_2018_2023": 0.9835665576596446,
  "dwd_10min_coverage_2024_2025": 0.9934735522115823,
  "status": "PASS"
 },
 "W2_status": "DOWNSCALING_VALIDATED_10MIN",
 "W2_ratios": {
  "residual_std": 0.9917368541182037,
  "upcrossings_per_day": 1.0339511235033623,
  "median_spell_10min_steps": 1.0
 }
}
```
## D - measured retention while holding (training stops; held-out check)
```
{
 "status": "IDENTIFIED",
 "gas_T_mode": {
  "cat": "stack_outlet",
  "an": "stack_outlet"
 },
 "fit_cat_h2_side": {
  "status": "IDENTIFIED",
  "events": 42,
  "a": 0.0343844899766574,
  "tau_s": 291746.43421140435,
  "tau_at_upper_bound": false,
  "a_at_bound": false,
  "weighted_rmse": 0.06234163664691703,
  "max_observed_hold_s": 8183.981,
  "fraction_f_above_1": 0.09523809523809523
 },
 "fit_an_o2_side": {
  "status": "IDENTIFIED",
  "events": 42,
  "a": 0.01662440475228448,
  "tau_s": 2424854.999648794,
  "tau_at_upper_bound": false,
  "a_at_bound": false,
  "weighted_rmse": 0.056099103577982014,
  "max_observed_hold_s": 8183.981,
  "fraction_f_above_1": 0.30952380952380953
 },
 "f_300s": 0.9646230873914007,
 "f_900s": 0.9626413010011216,
 "f_3600s": 0.9537735266303233,
 "f_14400s": 0.919111830852707,
 "f_900s_ci95": [
  0.9526221571911813,
  0.9731722364999249
 ],
 "f_3600s_ci95": [
  0.938828766726607,
  0.970665895111754
 ],
 "held_out_validation": {
  "held_out_held_stops": 12,
  "cat": {
   "n": 12,
   "rmse": 0.09209493056850125,
   "bias_pred_minus_meas": -0.0020872435061083847,
   "max_t_s": 902.0349999999999
  },
  "an": {
   "n": 12,
   "rmse": 0.10398568132004189,
   "bias_pred_minus_meas": 0.022501991153804652,
   "max_t_s": 902.0349999999999
  }
 },
 "LONG_HOLD_LOSSY": false,
 "LONG_HOLD_LOSSY_at_ci_lower_bound": false,
 "criterion": "strict",
 "criterion_definition": {
  "strict": {
   "kind": "gauge",
   "min_ratio": 0.7,
   "min_stop_pressure_bar": 2.0
  },
  "loose": {
   "kind": "absolute",
   "min_ratio": 0.5,
   "min_stop_pressure_bar": 0.5
  }
 },
 "loose_criterion_sensitivity": {
  "stops": 58,
  "fit_cat": {
   "status": "IDENTIFIED",
   "events": 58,
   "a": 0.057536880287648584,
   "tau_s": 80400.51026343691,
   "tau_at_upper_bound": false,
   "a_at_bound": false,
   "weighted_rmse": 0.19854078122872043,
   "max_observed_hold_s": 21604.028,
   "fraction_f_above_1": 0.06896551724137931
  },
  "f_900s": 0.9319720541983041,
  "f_3600s": 0.9011943625514275
 },
 "high_pressure_holds_longer_than_1h": [
  {
   "session": "2019-07-25",
   "off_duration_s": 6647.905000000001,
   "p_cat_stop_bar": 4.08203,
   "f_cat": 0.9754318784841333
  },
  {
   "session": "2018-06-14",
   "off_duration_s": 8183.981,
   "p_cat_stop_bar": 5.04557,
   "f_cat": 0.9306671189103138
  }
 ],
 "extrapolated_beyond_longest_observed_hold_s": 8183.981,
 "metered_share_of_stored_drop_during_holds": 1.135327171849135,
 "metered_share_used_in_sensitivity_column": 1.0
}
```
## WQ - wind level (NASA vs DWD; map fitted 2018-2023, checked 2024-2025)
```
{
 "check_years": [
  2024,
  2025
 ],
 "hours": 17425,
 "nasa_raw": {
  "mean_bias_ms": 1.8389635556804766,
  "mae_ms": 2.0762397593752775,
  "pearson_r": 0.7715307223356024,
  "quantile_rmse_ms": 1.8910066815942992,
  "turbine_energy_ratio_vs_dwd": 2.6167575260659546
 },
 "nasa_qm": {
  "mean_bias_ms": 0.057689783764330524,
  "mae_ms": 1.2017597140522611,
  "pearson_r": 0.77369240814431,
  "quantile_rmse_ms": 0.08067915245850978,
  "turbine_energy_ratio_vs_dwd": 1.0414067572483234
 },
 "mean_dwd_hub_ms": 3.957107281550162,
 "status": "QM_VALIDATED",
 "note": "DWD station is 25 km from the site: the map moves the reanalysis level to a MEASURED level, it does not prove which level is right at Juelich",
 "map": {
  "fit_hours": 51729,
  "fit_years": [
   2018,
   2023
  ],
  "mean_nasa_fit_ms": 5.930893994106283,
  "mean_dwd_fit_ms": 4.125965296931396
 }
}
```
## Mean hub wind per source
```
{
 "median_shear_exponent_2024_2025": 0.2301087689303799,
 "median_shear_exponent_all_years": 0.22516796148075632,
 "hub_scale_from_10m": 1.2876261396200739,
 "mean_U_hub_ms_2024_2025": {
  "NASA": 5.7888940436606475,
  "DWD": 3.957107281550162,
  "NASA_QM": 4.008539799416094
 },
 "dwd_gaps_longer_than_1h_filled_from": "NASA_QM",
 "plant_P_min_kW": 5.7384007706574005,
 "plant_P_max_kW": 61.84276408,
 "turbine_rated_kW": 64.48233436401884,
 "pressure_setpoint_bar": [
  5.0,
  3.99957
 ]
}
```
## Hold-time table - NASA
| strategy | starts_per_day | vented_fraction_of_production | vented_fraction_combined_ci95 | saved_vs_vent_g_per_start | share_of_hold_forever_benefit | saved_g_per_start_if_hold_gas_metered | saved_param_ci95 | saved_weather_ci95 | saved_combined_ci95 | saved_vs_vent_Nm3_per_year | held_h_per_year_le_900s | held_h_per_year_beyond_900s_NOT_VERIFIED | vented_while_held_fraction_of_vented | twin_h2_penalty_per_start_g | twin_h2_delay_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALWAYS_VENT | 36.46 | 0.02759 | [0.0253, 0.0302] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 0 | 0 | 0 | 4.856 | 161.8 |
| TIMER_120 | 36.46 | 0.02759 | [0.0252, 0.03] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 443.9 | 0 | 0 | nan | nan |
| TIMER_300 | 36.46 | 0.0143 | [0.0131, 0.0156] | 2.199 | 0.5068 | 2.307 | [2.05, 2.38] | [2.16, 2.23] | [2.05, 2.36] | 325.6 | 1110 | 0 | 0.04549 | nan | nan |
| TIMER_600 | 36.46 | 0.00643 | [0.00582, 0.00716] | 3.502 | 0.8071 | 3.674 | [3.27, 3.79] | [3.47, 3.53] | [3.25, 3.78] | 518.5 | 1472 | 0 | 0.162 | nan | nan |
| TIMER_900 | 36.46 | 0.004585 | [0.00407, 0.0051] | 3.807 | 0.8774 | 3.995 | [3.55, 4.12] | [3.78, 3.83] | [3.56, 4.12] | 563.8 | 1650 | 0 | 0.2478 | 0.8534 | 44.43 |
| TIMER_1200 | 36.46 | 0.00373 | [0.00322, 0.00416] | 3.949 | 0.91 | 4.144 | [3.68, 4.27] | [3.93, 3.97] | [3.68, 4.27] | 584.7 | 1650 | 120.7 | 0.3166 | nan | nan |
| TIMER_1800 | 36.46 | 0.002853 | [0.00239, 0.00328] | 4.094 | 0.9435 | 4.297 | [3.82, 4.43] | [4.08, 4.11] | [3.82, 4.44] | 606.2 | 1650 | 284.6 | 0.4308 | nan | nan |
| TIMER_3600 | 36.46 | 0.002055 | [0.0017, 0.00244] | 4.226 | 0.9739 | 4.437 | [3.94, 4.57] | [4.22, 4.23] | [3.94, 4.58] | 625.7 | 1650 | 548.9 | 0.6212 | nan | nan |
| ALWAYS_HOLD | 36.46 | 0.001371 | [0.000977, 0.00174] | 4.339 | 1 | 4.566 | [4.06, 4.7] | [4.33, 4.34] | [4.06, 4.71] | 642.5 | 1650 | 2104 | 1 | 0.3431 | 25.03 |

## Hold-time table - DWD
| strategy | starts_per_day | vented_fraction_of_production | vented_fraction_combined_ci95 | saved_vs_vent_g_per_start | share_of_hold_forever_benefit | saved_g_per_start_if_hold_gas_metered | saved_param_ci95 | saved_weather_ci95 | saved_combined_ci95 | saved_vs_vent_Nm3_per_year | held_h_per_year_le_900s | held_h_per_year_beyond_900s_NOT_VERIFIED | vented_while_held_fraction_of_vented | twin_h2_penalty_per_start_g | twin_h2_delay_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALWAYS_VENT | 28.1 | 0.0523 | [0.047, 0.0575] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 0 | 0 | 0 | 4.841 | 170 |
| TIMER_120 | 28.1 | 0.0523 | [0.0477, 0.0574] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 342.1 | 0 | 0 | nan | nan |
| TIMER_300 | 28.1 | 0.03165 | [0.0287, 0.0349] | 1.812 | 0.4173 | 1.901 | [1.69, 1.96] | [1.78, 1.85] | [1.68, 1.97] | 206.8 | 855.3 | 0 | 0.03194 | nan | nan |
| TIMER_600 | 28.1 | 0.01624 | [0.0149, 0.0178] | 3.165 | 0.7289 | 3.321 | [2.95, 3.42] | [3.14, 3.2] | [2.94, 3.41] | 361.2 | 1210 | 0 | 0.1094 | nan | nan |
| TIMER_900 | 28.1 | 0.01236 | [0.0108, 0.0136] | 3.506 | 0.8073 | 3.679 | [3.27, 3.79] | [3.48, 3.53] | [3.26, 3.8] | 400.1 | 1414 | 0 | 0.1598 | 1.254 | 59.89 |
| TIMER_1200 | 28.1 | 0.01042 | [0.00919, 0.0116] | 3.676 | 0.8465 | 3.858 | [3.43, 3.98] | [3.65, 3.7] | [3.43, 3.97] | 419.5 | 1414 | 153.8 | 0.1994 | nan | nan |
| TIMER_1800 | 28.1 | 0.00838 | [0.00742, 0.00942] | 3.855 | 0.8877 | 4.047 | [3.6, 4.17] | [3.84, 3.87] | [3.6, 4.17] | 439.9 | 1414 | 389 | 0.2612 | nan | nan |
| TIMER_3600 | 28.1 | 0.006142 | [0.00525, 0.00689] | 4.051 | 0.9329 | 4.255 | [3.78, 4.38] | [4.04, 4.06] | [3.78, 4.39] | 462.4 | 1414 | 857.5 | 0.3782 | nan | nan |
| ALWAYS_HOLD | 28.1 | 0.002823 | [0.00205, 0.00347] | 4.342 | 1 | 4.59 | [4.07, 4.73] | [4.34, 4.35] | [4.07, 4.73] | 495.6 | 1414 | 4511 | 1 | 0.3665 | 26.04 |

## Hold-time table - NASA_QM
| strategy | starts_per_day | vented_fraction_of_production | vented_fraction_combined_ci95 | saved_vs_vent_g_per_start | share_of_hold_forever_benefit | saved_g_per_start_if_hold_gas_metered | saved_param_ci95 | saved_weather_ci95 | saved_combined_ci95 | saved_vs_vent_Nm3_per_year | held_h_per_year_le_900s | held_h_per_year_beyond_900s_NOT_VERIFIED | vented_while_held_fraction_of_vented | twin_h2_penalty_per_start_g | twin_h2_delay_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALWAYS_VENT | 28.85 | 0.05218 | [0.0472, 0.0575] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 0 | 0 | 0 | 4.836 | 170.9 |
| TIMER_120 | 28.85 | 0.05218 | [0.047, 0.0574] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 351.3 | 0 | 0 | nan | nan |
| TIMER_300 | 28.85 | 0.03175 | [0.0284, 0.0345] | 1.797 | 0.4135 | 1.885 | [1.67, 1.94] | [1.76, 1.84] | [1.67, 1.94] | 210.5 | 878.2 | 0 | 0.03153 | nan | nan |
| TIMER_600 | 28.85 | 0.01579 | [0.0142, 0.0172] | 3.2 | 0.7366 | 3.358 | [2.98, 3.46] | [3.16, 3.24] | [2.98, 3.46] | 375 | 1240 | 0 | 0.1136 | nan | nan |
| TIMER_900 | 28.85 | 0.01158 | [0.0103, 0.0129] | 3.57 | 0.8218 | 3.747 | [3.33, 3.86] | [3.54, 3.6] | [3.32, 3.86] | 418.4 | 1440 | 0 | 0.1735 | 1.133 | 56.06 |
| TIMER_1200 | 28.85 | 0.009395 | [0.00824, 0.0105] | 3.762 | 0.866 | 3.949 | [3.51, 4.07] | [3.74, 3.79] | [3.52, 4.07] | 440.9 | 1440 | 142.6 | 0.2261 | nan | nan |
| TIMER_1800 | 28.85 | 0.007125 | [0.00601, 0.00805] | 3.962 | 0.912 | 4.159 | [3.7, 4.29] | [3.94, 3.98] | [3.7, 4.28] | 464.3 | 1440 | 343.8 | 0.3155 | nan | nan |
| TIMER_3600 | 28.85 | 0.004865 | [0.00406, 0.00567] | 4.16 | 0.9577 | 4.37 | [3.88, 4.5] | [4.15, 4.17] | [3.89, 4.5] | 487.5 | 1440 | 685.6 | 0.4898 | nan | nan |
| ALWAYS_HOLD | 28.85 | 0.002776 | [0.00194, 0.00339] | 4.344 | 1 | 4.588 | [4.07, 4.73] | [4.34, 4.35] | [4.07, 4.73] | 509.1 | 1440 | 4444 | 1 | 0.3526 | 25.8 |

## Hold-time table - DWD_MIN_ONOFF_SHORT
| strategy | starts_per_day | vented_fraction_of_production | vented_fraction_combined_ci95 | saved_vs_vent_g_per_start | share_of_hold_forever_benefit | saved_g_per_start_if_hold_gas_metered | saved_param_ci95 | saved_weather_ci95 | saved_combined_ci95 | saved_vs_vent_Nm3_per_year | held_h_per_year_le_900s | held_h_per_year_beyond_900s_NOT_VERIFIED | vented_while_held_fraction_of_vented | twin_h2_penalty_per_start_g | twin_h2_delay_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALWAYS_VENT | 41 | 0.07865 | [0.0696, 0.0896] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 0 | 0 | 0 | 4.803 | 170.2 |
| TIMER_120 | 41 | 0.07865 | [0.0691, 0.0899] | 0.0001311 | 3.004e-05 | 0.0001381 | [0.000115, 0.000146] | [0, 0.000405] | [-1.07e-05, 0.000404] | 0.02183 | 499.1 | 0 | 1.52e-06 | nan | nan |
| TIMER_300 | 41 | 0.03054 | [0.0267, 0.035] | 2.815 | 0.6449 | 2.952 | [2.62, 3.04] | [2.76, 2.87] | [2.61, 3.05] | 468.7 | 999.5 | 0 | 0.07643 | nan | nan |
| TIMER_600 | 41 | 0.01864 | [0.0159, 0.0216] | 3.511 | 0.8045 | 3.683 | [3.27, 3.79] | [3.47, 3.55] | [3.27, 3.77] | 584.7 | 1345 | 0 | 0.157 | nan | nan |
| TIMER_900 | 41 | 0.01453 | [0.0127, 0.0167] | 3.752 | 0.8595 | 3.935 | [3.5, 4.06] | [3.72, 3.79] | [3.49, 4.07] | 624.7 | 1560 | 0 | 0.2157 | 0.9586 | 49.07 |
| TIMER_1200 | 41 | 0.0122 | [0.0104, 0.0143] | 3.888 | 0.8908 | 4.079 | [3.63, 4.2] | [3.86, 3.91] | [3.62, 4.21] | 647.4 | 1560 | 162.4 | 0.2671 | nan | nan |
| TIMER_1800 | 41 | 0.009918 | [0.00802, 0.0114] | 4.022 | 0.9213 | 4.219 | [3.75, 4.35] | [4, 4.04] | [3.75, 4.34] | 669.6 | 1560 | 404.8 | 0.341 | nan | nan |
| TIMER_3600 | 41 | 0.007522 | [0.00619, 0.00908] | 4.162 | 0.9535 | 4.368 | [3.88, 4.5] | [4.14, 4.18] | [3.89, 4.5] | 692.9 | 1560 | 880.2 | 0.4688 | nan | nan |
| ALWAYS_HOLD | 41 | 0.00405 | [0.00287, 0.00506] | 4.365 | 1 | 4.602 | [4.09, 4.74] | [4.36, 4.37] | [4.09, 4.74] | 726.8 | 1560 | 4598 | 1 | 0.3363 | 25.44 |

## Hold-time table - DWD_MIN_ONOFF_LONG
| strategy | starts_per_day | vented_fraction_of_production | vented_fraction_combined_ci95 | saved_vs_vent_g_per_start | share_of_hold_forever_benefit | saved_g_per_start_if_hold_gas_metered | saved_param_ci95 | saved_weather_ci95 | saved_combined_ci95 | saved_vs_vent_Nm3_per_year | held_h_per_year_le_900s | held_h_per_year_beyond_900s_NOT_VERIFIED | vented_while_held_fraction_of_vented | twin_h2_penalty_per_start_g | twin_h2_delay_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALWAYS_VENT | 13.09 | 0.02373 | [0.0212, 0.0265] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 0 | 0 | 0 | 4.927 | 170.7 |
| TIMER_120 | 13.09 | 0.02373 | [0.0208, 0.0262] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 159.3 | 0 | 0 | nan | nan |
| TIMER_300 | 13.09 | 0.02373 | [0.0212, 0.0263] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 398.3 | 0 | 0 | nan | nan |
| TIMER_600 | 13.09 | 0.02373 | [0.0211, 0.0267] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 796.6 | 0 | 0 | nan | nan |
| TIMER_900 | 13.09 | 0.01488 | [0.0133, 0.017] | 1.705 | 0.3979 | 1.794 | [1.59, 1.85] | [1.63, 1.78] | [1.57, 1.84] | 90.65 | 1195 | 0 | 0.03083 | 3.068 | 123.5 |
| TIMER_1200 | 13.09 | 0.00905 | [0.008, 0.0102] | 2.829 | 0.66 | 2.976 | [2.65, 3.07] | [2.75, 2.89] | [2.62, 3.06] | 150.4 | 1195 | 184.7 | 0.08453 | nan | nan |
| TIMER_1800 | 13.09 | 0.006505 | [0.00563, 0.00745] | 3.319 | 0.7744 | 3.493 | [3.1, 3.6] | [3.26, 3.38] | [3.08, 3.6] | 176.4 | 1195 | 413.4 | 0.139 | nan | nan |
| TIMER_3600 | 13.09 | 0.00447 | [0.00389, 0.0051] | 3.711 | 0.8659 | 3.909 | [3.47, 4.03] | [3.67, 3.76] | [3.47, 4] | 197.3 | 1195 | 848.9 | 0.2296 | nan | nan |
| ALWAYS_HOLD | 13.09 | 0.001489 | [0.000884, 0.00201] | 4.286 | 1 | 4.573 | [4, 4.71] | [4.27, 4.3] | [4, 4.71] | 227.8 | 1195 | 4402 | 1 | 0.4439 | 28.84 |

## Hold-time table - DWD_NO_SUB10MIN_TURBULENCE
| strategy | starts_per_day | vented_fraction_of_production | vented_fraction_combined_ci95 | saved_vs_vent_g_per_start | share_of_hold_forever_benefit | saved_g_per_start_if_hold_gas_metered | saved_param_ci95 | saved_weather_ci95 | saved_combined_ci95 | saved_vs_vent_Nm3_per_year | held_h_per_year_le_900s | held_h_per_year_beyond_900s_NOT_VERIFIED | vented_while_held_fraction_of_vented | twin_h2_penalty_per_start_g | twin_h2_delay_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALWAYS_VENT | 4.245 | 0.009525 | [0.00819, 0.0107] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 0 | 0 | 0 | 4.965 | 169.1 |
| TIMER_120 | 4.245 | 0.009525 | [0.00824, 0.0109] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 51.65 | 0 | 0 | nan | nan |
| TIMER_300 | 4.245 | 0.009525 | [0.00804, 0.0109] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 129.1 | 0 | 0 | nan | nan |
| TIMER_600 | 4.245 | 0.006486 | [0.00562, 0.00744] | 1.463 | 0.355 | 1.537 | [1.37, 1.58] | [1.39, 1.53] | [1.32, 1.6] | 25.23 | 257.8 | 0 | 0.02356 | nan | nan |
| TIMER_900 | 4.245 | 0.006486 | [0.00559, 0.00743] | 1.463 | 0.355 | 1.537 | [1.37, 1.58] | [1.39, 1.53] | [1.35, 1.6] | 25.23 | 343.8 | 0 | 0.02356 | 3.361 | 120 |
| TIMER_1200 | 4.245 | 0.005211 | [0.00439, 0.0061] | 2.077 | 0.5038 | 2.183 | [1.94, 2.25] | [1.99, 2.16] | [1.91, 2.26] | 35.8 | 343.8 | 85.88 | 0.0424 | nan | nan |
| TIMER_1800 | 4.245 | 0.004506 | [0.00385, 0.00515] | 2.416 | 0.5862 | 2.542 | [2.26, 2.62] | [2.33, 2.5] | [2.25, 2.6] | 41.66 | 343.8 | 221.4 | 0.05783 | nan | nan |
| TIMER_3600 | 4.245 | 0.003394 | [0.00286, 0.00387] | 2.952 | 0.716 | 3.11 | [2.76, 3.21] | [2.87, 3.03] | [2.74, 3.22] | 50.89 | 343.8 | 529.8 | 0.0969 | nan | nan |
| ALWAYS_HOLD | 4.245 | 0.0009627 | [0.000333, 0.0015] | 4.122 | 1 | 4.586 | [3.72, 4.65] | [4.09, 4.16] | [3.75, 4.64] | 71.07 | 343.8 | 6424 | 1 | 0.6774 | 35.58 |

## Hold-time table - DWD_RETENTION_LOOSE_CRITERION
| strategy | starts_per_day | vented_fraction_of_production | vented_fraction_combined_ci95 | saved_vs_vent_g_per_start | share_of_hold_forever_benefit | saved_g_per_start_if_hold_gas_metered | saved_param_ci95 | saved_weather_ci95 | saved_combined_ci95 | saved_vs_vent_Nm3_per_year | held_h_per_year_le_900s | held_h_per_year_beyond_900s_NOT_VERIFIED | vented_while_held_fraction_of_vented | twin_h2_penalty_per_start_g | twin_h2_delay_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALWAYS_VENT | 28 | 0.05217 | [0.0463, 0.0582] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 0 | 0 | 0 | 4.854 | 169.6 |
| TIMER_120 | 28 | 0.05217 | [0.0458, 0.058] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 340.9 | 0 | 0 | nan | nan |
| TIMER_300 | 28 | 0.03226 | [0.0286, 0.0376] | 1.752 | 0.4251 | 1.906 | [1.49, 1.86] | [1.69, 1.81] | [1.49, 1.87] | 199.3 | 852.2 | 0 | 0.05407 | nan | nan |
| TIMER_600 | 28 | 0.01753 | [0.0157, 0.0235] | 3.05 | 0.7397 | 3.32 | [2.54, 3.24] | [3, 3.1] | [2.56, 3.23] | 346.8 | 1205 | 0 | 0.1752 | nan | nan |
| TIMER_900 | 28 | 0.01386 | [0.0121, 0.0203] | 3.373 | 0.8181 | 3.674 | [2.77, 3.58] | [3.33, 3.41] | [2.79, 3.6] | 383.5 | 1409 | 0 | 0.247 | 1.292 | 63.24 |
| TIMER_1200 | 28 | 0.01198 | [0.0102, 0.0196] | 3.538 | 0.8583 | 3.857 | [2.86, 3.76] | [3.5, 3.58] | [2.89, 3.75] | 402.3 | 1409 | 153.9 | 0.3018 | nan | nan |
| TIMER_1800 | 28 | 0.009957 | [0.00811, 0.0186] | 3.716 | 0.9015 | 4.054 | [2.93, 3.95] | [3.69, 3.74] | [2.96, 3.96] | 422.6 | 1409 | 387 | 0.3853 | nan | nan |
| TIMER_3600 | 28 | 0.007951 | [0.00626, 0.0179] | 3.893 | 0.9443 | 4.254 | [3.07, 4.14] | [3.87, 3.91] | [3.07, 4.14] | 442.7 | 1409 | 853.6 | 0.5153 | nan | nan |
| ALWAYS_HOLD | 28 | 0.005343 | [0.00345, 0.0146] | 4.123 | 1 | 4.593 | [3.26, 4.42] | [4.11, 4.13] | [3.26, 4.41] | 468.8 | 1409 | 4523 | 1 | 0.5726 | 35.22 |

## Hold-time table - DWD_CURRENT_FROM_MAP
| strategy | starts_per_day | vented_fraction_of_production | vented_fraction_combined_ci95 | saved_vs_vent_g_per_start | share_of_hold_forever_benefit | saved_g_per_start_if_hold_gas_metered | saved_param_ci95 | saved_weather_ci95 | saved_combined_ci95 | saved_vs_vent_Nm3_per_year | held_h_per_year_le_900s | held_h_per_year_beyond_900s_NOT_VERIFIED | vented_while_held_fraction_of_vented | twin_h2_penalty_per_start_g | twin_h2_delay_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALWAYS_VENT | 28.16 | 0.0526 | [0.0463, 0.0596] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 0 | 0 | 0 | 4.839 | 170.3 |
| TIMER_120 | 28.16 | 0.0526 | [0.0469, 0.0587] | 0 | 0 | 0 | [0, 0] | [0, 0] | [0, 0] | 0 | 342.8 | 0 | 0 | nan | nan |
| TIMER_300 | 28.16 | 0.03191 | [0.028, 0.0364] | 1.807 | 0.4159 | 1.896 | [1.68, 1.95] | [1.74, 1.86] | [1.66, 1.97] | 206.7 | 857.1 | 0 | 0.03177 | nan | nan |
| TIMER_600 | 28.16 | 0.01632 | [0.0143, 0.0184] | 3.168 | 0.7291 | 3.324 | [2.95, 3.43] | [3.12, 3.22] | [2.95, 3.4] | 362.3 | 1212 | 0 | 0.1094 | nan | nan |
| TIMER_900 | 28.16 | 0.01247 | [0.0109, 0.0144] | 3.504 | 0.8064 | 3.677 | [3.27, 3.79] | [3.46, 3.55] | [3.25, 3.78] | 400.7 | 1417 | 0 | 0.159 | 1.208 | 57.71 |
| TIMER_1200 | 28.16 | 0.01056 | [0.00898, 0.0122] | 3.671 | 0.8448 | 3.853 | [3.42, 3.97] | [3.63, 3.71] | [3.43, 3.97] | 419.8 | 1417 | 155.1 | 0.1973 | nan | nan |
| TIMER_1800 | 28.16 | 0.008472 | [0.00742, 0.00972] | 3.853 | 0.8868 | 4.045 | [3.59, 4.17] | [3.82, 3.89] | [3.6, 4.16] | 440.7 | 1417 | 392.5 | 0.2595 | nan | nan |
| TIMER_3600 | 28.16 | 0.006219 | [0.00513, 0.0072] | 4.05 | 0.9321 | 4.254 | [3.78, 4.38] | [4.03, 4.07] | [3.79, 4.38] | 463.2 | 1417 | 867.3 | 0.3752 | nan | nan |
| ALWAYS_HOLD | 28.16 | 0.002838 | [0.00201, 0.00352] | 4.345 | 1 | 4.593 | [4.07, 4.73] | [4.34, 4.35] | [4.07, 4.74] | 496.9 | 1417 | 4509 | 1 | 0.365 | 25.99 |

## Scenario comparison S12 / S14 / S15 (stack energies only; not plant efficiency)
| source | strategy | S15_production_Nm3_per_year | S15_delivered_Nm3_per_year | S15_saved_g_per_start | S14_saved_g_per_start | S12_saved_g_per_start | S15_stack_energy_MWh_per_year | S14_stack_energy_MWh_per_year | S15_specific_energy_kWh_per_kg_produced | S15_specific_energy_kWh_per_kg_delivered | S14_specific_energy_kWh_per_kg_delivered | S14_production_Nm3_per_year |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| NASA | ALWAYS_VENT | 2.45e+04 | 2.383e+04 | 0 | 0 | 0 | 105.6 | 105.6 | 47.92 | 49.28 | 49.48 | 2.44e+04 |
| NASA | TIMER_900 | 2.45e+04 | 2.439e+04 | 3.807 | 3.807 | 3.81 | 105.6 | 105.6 | 47.92 | 48.14 | 48.33 | 2.44e+04 |
| NASA | ALWAYS_HOLD | 2.45e+04 | 2.447e+04 | 4.339 | 4.339 | nan | 105.6 | 105.6 | 47.92 | 47.98 | 48.18 | 2.44e+04 |
| DWD | ALWAYS_VENT | 1.002e+04 | 9494 | 0 | 0 | 0 | 42.06 | 42.06 | 46.69 | 49.26 | 49.37 | 9996 |
| DWD | TIMER_900 | 1.002e+04 | 9894 | 3.506 | 3.506 | 3.51 | 42.06 | 42.06 | 46.69 | 47.27 | 47.37 | 9996 |
| DWD | ALWAYS_HOLD | 1.002e+04 | 9989 | 4.342 | 4.342 | nan | 42.06 | 42.06 | 46.69 | 46.82 | 46.92 | 9996 |
| NASA_QM | ALWAYS_VENT | 1.03e+04 | 9767 | 0 | 0 | 0 | 43.36 | 43.36 | 46.79 | 49.36 | 49.49 | 1.028e+04 |
| NASA_QM | TIMER_900 | 1.03e+04 | 1.018e+04 | 3.57 | 3.57 | 3.57 | 43.36 | 43.36 | 46.79 | 47.33 | 47.45 | 1.028e+04 |
| NASA_QM | ALWAYS_HOLD | 1.03e+04 | 1.028e+04 | 4.344 | 4.344 | nan | 43.36 | 43.36 | 46.79 | 46.92 | 47.03 | 1.028e+04 |

## Gate C - consistency with Step 12 / Step 14 and the paired current-model check
```
{
 "by_source": {
  "NASA": {
   "S15_g_per_start": 3.80722607801225,
   "S12_reference_g_per_start": 3.81,
   "relative_change": -0.0007280635138451341,
   "S14_reference_g_per_start": 3.807304,
   "relative_change_vs_S14": -2.046644758335603e-05,
   "status": "CONSISTENT_WITH_S12"
  },
  "DWD": {
   "S15_g_per_start": 3.5055810422649865,
   "S12_reference_g_per_start": 3.51,
   "relative_change": -0.0012589623176676445,
   "S14_reference_g_per_start": 3.50563,
   "relative_change_vs_S14": -1.3965459849885065e-05,
   "status": "CONSISTENT_WITH_S12"
  },
  "NASA_QM": {
   "S15_g_per_start": 3.5701861931034804,
   "S12_reference_g_per_start": 3.57,
   "relative_change": 5.21549309469016e-05,
   "S14_reference_g_per_start": 3.570237,
   "relative_change_vs_S14": -1.4230678949234132e-05,
   "status": "CONSISTENT_WITH_S12"
  }
 },
 "tolerance": 0.1,
 "status": "CONSISTENT_WITH_S12",
 "meaning": "information only; if CHANGED, the Step-15 values supersede Step 12/14 in the paper",
 "paired_current_model": {
  "run": "DWD_CURRENT_FROM_MAP",
  "source": "DWD",
  "seed": 1,
  "starts_unified": 20585.0,
  "starts_map": 20585.0,
  "starts_identical": true,
  "production_Nm3_unified": 20065.877155410133,
  "production_Nm3_map": 19984.58547651099,
  "production_ratio_unified_over_map": 1.0040677190424936,
  "TIMER_900_saved_g_per_start_unified": 3.5039256770015914,
  "TIMER_900_saved_g_per_start_map": 3.503940045337998,
  "stack_energy_MWh_unified": 84.27141532520857,
  "stack_energy_MWh_map_current": 83.88891699941715,
  "median_block_current_unified_over_map": 1.0053189277333479
 }
}
```
## Stack electrical energy under wind (voltage module; balance of plant not modelled)
```
{
 "NASA": [
  {
   "strategy": "ALWAYS_VENT",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 49.27727225167478,
   "energy_in_vented_h2_MWh_per_year": 2.9137632018243353
  },
  {
   "strategy": "TIMER_120",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 49.27727225167478,
   "energy_in_vented_h2_MWh_per_year": 2.9137632018243353
  },
  {
   "strategy": "TIMER_300",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 48.61296221895348,
   "energy_in_vented_h2_MWh_per_year": 1.5104994246242618
  },
  {
   "strategy": "TIMER_600",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 48.2277272127672,
   "energy_in_vented_h2_MWh_per_year": 0.6790341587168855
  },
  {
   "strategy": "TIMER_900",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 48.13832381887993,
   "energy_in_vented_h2_MWh_per_year": 0.4841693147456532
  },
  {
   "strategy": "TIMER_1200",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 48.09702608860394,
   "energy_in_vented_h2_MWh_per_year": 0.3939116186399213
  },
  {
   "strategy": "TIMER_1800",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 48.0547328983881,
   "energy_in_vented_h2_MWh_per_year": 0.3013175213300036
  },
  {
   "strategy": "TIMER_3600",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 48.0163053104286,
   "energy_in_vented_h2_MWh_per_year": 0.21704510114418182
  },
  {
   "strategy": "ALWAYS_HOLD",
   "stack_energy_MWh_per_year": 105.60197446488147,
   "specific_energy_kWh_per_kg_produced": 47.91761677836771,
   "specific_energy_kWh_per_kg_delivered": 47.98342485852328,
   "energy_in_vented_h2_MWh_per_year": 0.14483049554425706
  }
 ],
 "DWD": [
  {
   "strategy": "ALWAYS_VENT",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 49.26189575624841,
   "energy_in_vented_h2_MWh_per_year": 2.1997074651410062
  },
  {
   "strategy": "TIMER_120",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 49.26189575624841,
   "energy_in_vented_h2_MWh_per_year": 2.1997074651410062
  },
  {
   "strategy": "TIMER_300",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 48.211739484228836,
   "energy_in_vented_h2_MWh_per_year": 1.3314227003740193
  },
  {
   "strategy": "TIMER_600",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 47.4561921273841,
   "energy_in_vented_h2_MWh_per_year": 0.6829552612367188
  },
  {
   "strategy": "TIMER_900",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 47.269770368909015,
   "energy_in_vented_h2_MWh_per_year": 0.5197656933625325
  },
  {
   "strategy": "TIMER_1200",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 47.17704702520319,
   "energy_in_vented_h2_MWh_per_year": 0.43811741892986145
  },
  {
   "strategy": "TIMER_1800",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 47.08017356022929,
   "energy_in_vented_h2_MWh_per_year": 0.3524711994288472
  },
  {
   "strategy": "TIMER_3600",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 46.974147746216154,
   "energy_in_vented_h2_MWh_per_year": 0.25832846182432706
  },
  {
   "strategy": "ALWAYS_HOLD",
   "stack_energy_MWh_per_year": 42.06188797334913,
   "specific_energy_kWh_per_kg_produced": 46.68565001305502,
   "specific_energy_kWh_per_kg_delivered": 46.81782887906016,
   "energy_in_vented_h2_MWh_per_year": 0.11875161209876471
  }
 ],
 "NASA_QM": [
  {
   "strategy": "ALWAYS_VENT",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 49.36115455752058,
   "energy_in_vented_h2_MWh_per_year": 2.26241519221976
  },
  {
   "strategy": "TIMER_120",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 49.36115455752058,
   "energy_in_vented_h2_MWh_per_year": 2.26241519221976
  },
  {
   "strategy": "TIMER_300",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 48.319616520811785,
   "energy_in_vented_h2_MWh_per_year": 1.3765841579320124
  },
  {
   "strategy": "TIMER_600",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 47.536107287570786,
   "energy_in_vented_h2_MWh_per_year": 0.6846232340847342
  },
  {
   "strategy": "TIMER_900",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 47.333549571887,
   "energy_in_vented_h2_MWh_per_year": 0.5020064683035417
  },
  {
   "strategy": "TIMER_1200",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 47.229244670664784,
   "energy_in_vented_h2_MWh_per_year": 0.40735895959229107
  },
  {
   "strategy": "TIMER_1800",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 47.12124482544117,
   "energy_in_vented_h2_MWh_per_year": 0.3089170742124644
  },
  {
   "strategy": "TIMER_3600",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 47.01424612413067,
   "energy_in_vented_h2_MWh_per_year": 0.21094172509500825
  },
  {
   "strategy": "ALWAYS_HOLD",
   "stack_energy_MWh_per_year": 43.3583851620475,
   "specific_energy_kWh_per_kg_produced": 46.785518367218124,
   "specific_energy_kWh_per_kg_delivered": 46.91574958788801,
   "energy_in_vented_h2_MWh_per_year": 0.12035650022707914
  }
 ]
}
```
## Scenario current solver (power -> current by the voltage module)
```
{
 "converged_all": true,
 "max_iterations": 2,
 "max_clipped_high_fraction": 0.0,
 "max_clipped_low_fraction": 0.0,
 "max_nonmonotone_fraction": 0.0,
 "median_unified_over_map_current": 1.0062213494743082,
 "median_stack_power_over_command": 0.9731355924079093
}
```
## Gates H (curve flattens), L (per-start law), forecast ceiling
```
{
 "H_curve_flattens_after_900s": {
  "NASA": {
   "saved_900s_g": 3.80722607801225,
   "saved_infinite_hold_g": 4.338977334309184,
   "extra_fraction": 0.13966894673472102,
   "status": "PASS"
  },
  "DWD": {
   "saved_900s_g": 3.5055810422649865,
   "saved_infinite_hold_g": 4.342388236761577,
   "extra_fraction": 0.23870713140208058,
   "status": "PASS"
  },
  "NASA_QM": {
   "saved_900s_g": 3.5701861931034804,
   "saved_infinite_hold_g": 4.344189086927936,
   "extra_fraction": 0.21679622629194945,
   "status": "PASS"
  },
  "overall": "PASS"
 },
 "L_per_start_law": {
  "NASA": {
   "saved_900s_g_per_start": 3.80722607801225,
   "combined_ci95": [
    3.5588261660139073,
    4.11689074726281
   ],
   "status": "PASS"
  },
  "DWD": {
   "saved_900s_g_per_start": 3.5055810422649865,
   "combined_ci95": [
    3.2595585634447817,
    3.7965323402871487
   ],
   "status": "PASS"
  },
  "NASA_QM": {
   "saved_900s_g_per_start": 3.5701861931034804,
   "combined_ci95": [
    3.319875580668814,
    3.8560955313401486
   ],
   "status": "PASS"
  },
  "overall": "PASS"
 },
 "forecast_ceiling_pct_of_production": {
  "NASA": {
   "timer_900_vented_pct": 0.45848509670306065,
   "combined_ci95_pct": [
    0.4067574759410546,
    0.510251796608214
   ],
   "meaning": "upper bound of what ANY forecast-informed stop policy could still recover (Step 11: oracle = timer)"
  },
  "DWD": {
   "timer_900_vented_pct": 1.2357165082362964,
   "combined_ci95_pct": [
    1.0798794262086269,
    1.3604534885160982
   ],
   "meaning": "upper bound of what ANY forecast-informed stop policy could still recover (Step 11: oracle = timer)"
  },
  "NASA_QM": {
   "timer_900_vented_pct": 1.1578071148806495,
   "combined_ci95_pct": [
    1.0252416941912472,
    1.2859869875535033
   ],
   "meaning": "upper bound of what ANY forecast-informed stop policy could still recover (Step 11: oracle = timer)"
  }
 }
}
```
## Gate LC - twin at low current
```
{
 "wind_start_median_j_Acm2": 0.2529406963785489,
 "P2_session_holdout__low_current": {
  "starts": 2,
  "r2": null,
  "total_ratio": null,
  "median_abs_rel_error": null,
  "delay_measured_median_s": 128.94549999999958,
  "delay_twin_median_s": 128.96849999999904,
  "delay_mae_s": 10.042999999999438,
  "j_mean_median_Acm2": 0.2059376168874172
 },
 "P2_session_holdout__higher_current": {
  "starts": 31,
  "r2": 0.6878589273657395,
  "total_ratio": 1.009540798017155,
  "median_abs_rel_error": 0.19938775752793847,
  "delay_measured_median_s": 64.01900000000023,
  "delay_twin_median_s": 64.02600000000007,
  "delay_mae_s": 22.633741935484032,
  "j_mean_median_Acm2": 0.6256926071428571
 },
 "P4_leave_year_out__low_current": {
  "starts": 3,
  "r2": 0.7490372976958022,
  "total_ratio": 1.2000252306171915,
  "median_abs_rel_error": 0.318918638499006,
  "delay_measured_median_s": 71.93899999999849,
  "delay_twin_median_s": 85.91999999999825,
  "delay_mae_s": 7.3496666666666215,
  "j_mean_median_Acm2": 0.20981493377483446
 },
 "P4_leave_year_out__higher_current": {
  "starts": 182,
  "r2": 0.3195250017304695,
  "total_ratio": 0.9353338986628533,
  "median_abs_rel_error": 0.29629968909442705,
  "delay_measured_median_s": 54.952499999999965,
  "delay_twin_median_s": 43.0645,
  "delay_mae_s": 17.089565934065845,
  "j_mean_median_Acm2": 0.6681517662251655
 },
 "status": "NOT_VERIFIABLE",
 "consequence": "too few low-current held-out starts: report twin delay as HYPOTHESIS; claims rest on the physics-layer vented gas"
}
```
## W3 inputs inside the twin's experience
```
{
 "status": "FLAGGED",
 "flagged_inputs": [
  "rccd1",
  "rccd2",
  "jsum_dev60"
 ],
 "reference": "training start-window rows (P2 train sessions)",
 "affects": "twin start penalty / delay only; vented gas comes from the physics layer"
}
```
## Parameter draws (session-cluster bootstrap)
```
{
 "draws": 200,
 "train_sessions": 107,
 "retention_criterion": "strict",
 "retention_table_rows": 42,
 "storage_h2": {
  "point_alpha": 0.9928474431322262,
  "point_beta": 0.013626562121297892,
  "draw0_refit_beta": 0.013626562121297809,
  "draw0_matches_point_fit": true
 },
 "k_cat": {
  "point_k": 0.65,
  "draw0_refit_k": 0.65,
  "selected": "P5"
 },
 "retention_cat": {
  "status": "IDENTIFIED",
  "events": 42,
  "a": 0.0343844899766574,
  "tau_s": 291746.43421140435,
  "tau_at_upper_bound": false,
  "a_at_bound": false,
  "weighted_rmse": 0.06234163664691703,
  "max_observed_hold_s": 8183.981,
  "fraction_f_above_1": 0.09523809523809523
 },
 "storage_o2": {
  "point_alpha": 0.9666473767704334,
  "point_beta": 0.012095466351774848,
  "draw0_refit_beta": 0.012095466351774919,
  "draw0_matches_point_fit": true
 },
 "k_an": {
  "point_k": 0.6000000000000001,
  "draw0_refit_k": 0.6000000000000001,
  "selected": "P5"
 },
 "retention_an": {
  "status": "IDENTIFIED",
  "events": 42,
  "a": 0.01662440475228448,
  "tau_s": 2424854.999648794,
  "tau_at_upper_bound": false,
  "a_at_bound": false,
  "weighted_rmse": 0.056099103577982014,
  "max_observed_hold_s": 8183.981,
  "fraction_f_above_1": 0.30952380952380953
 }
}
```

## Limitations (fixed text)
- SCENARIOS for this plant only; the number of starts per day depends on sub-10-min turbulence and the controller minimum on/off times (assumptions; sensitivity runs). Use the per-start values to transfer results.
- Gas lost while held is counted in full (conservative against holding); the metered share is reported in D.
- Holding beyond 900 s: gas retention is measured (D), SAFETY (H2 in O2) is NOT VERIFIABLE with these data.
- DWD station is 25 km from the site; NASA is a reanalysis at the site. Neither level is proven for Juelich.
- Combined intervals add parameter (session bootstrap) and weather (day blocks) variation (additive approximation); twin neural-network and temperature sub-models are not re-drawn.
- Forecasts were not re-run (Step 11): the forecast ceiling is the H2 still vented by TIMER_900.
- Step 15: the voltage module uses only twin-simulated inputs and (candidate C1) measured water-loop boundary conditions; no operating-time / ageing proxy. Unseen YEARS (P4) are reported, not gated. D1 (V4.8 information) is a diagnostic only.
- Step 15: Lane A reproduces the V4.8 date split but NOT the V4.8 model or its row population (the V4.8 model is not available to this script); it is a comparability analysis, not a re-run of V4.8.
- Step 15: P2 has been evaluated since Step 3; all P2 numbers are retrospective. The synchronised-twin numbers describe a monitoring twin that uses the first 1800 s of each day, not the open-loop simulator.
- Step 15: stack electrical energy and kWh/kg are STACK quantities; they are not plant (system) efficiency.
- Step 14: in the scenarios both stacks receive the same current density; block currents use steady voltage-module inputs at the pressure set point (identical operation for every hold policy). Energies are STACK electrical energies; balance-of-plant power is not logged.
- Step 14/15: gate U uses the historical pressure set point and the measured state at the start as inputs (as gate T); the measured current, temperature and pressures are not inputs, but the recorded power contains the measured voltage and current (conditional replay; see power_boundary).
- HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.

## Figures
- FIG_S15_1_TWIN_AND_LOW_CURRENT.png
- FIG_S15_6_VOLTAGE_MODULE_UNSEEN_DAYS.png
- FIG_S15_7_UNIFIED_REPLAY.png
- FIG_S15_9_VOLTAGE_ABLATION.png
- FIG_S15_10_ERROR_DECOMPOSITION.png
- FIG_S15_11_SYNCHRONISED_TWIN.png
- FIG_S15_12_VOLTAGE_ERROR_BY_REGIME.png
- FIG_S15_2_MEASURED_RETENTION.png
- FIG_S15_3_HOLD_TIME_CURVE.png
- FIG_S15_4_WIND_LEVEL_QQ.png
- FIG_S15_5_PER_START_LAW.png
- FIG_S15_8_UNIFIED_VS_S12_AND_ENERGY.png