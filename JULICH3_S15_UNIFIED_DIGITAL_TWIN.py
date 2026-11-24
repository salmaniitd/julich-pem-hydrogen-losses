#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
JULICH3_S15_UNIFIED_DIGITAL_TWIN.py - Julich_3, Step 15: forensic audit and controlled improvement of the S14 unified
physics-informed hybrid digital twin of the 100 kW PEM electrolyser (power -> voltage/current -> temperature ->
pressure -> H2/O2), with corrected acceptance logic and a repeat of the hold-time study.          Version 1.0.0

WHY STEP 15 (review of the S14 real run e0e34ced183f, 2026-11-20)
  S14 passed gates T, U, E but FAILED gate V (voltage module P2 RMSE 13.69 mV > 10 mV), while the earlier separately
  validated V4.8 voltage model reported 4.356 mV. S14 nevertheless labelled its scenarios "validated" because only
  T and U were mandatory. Step 15 (1) measures WHY the two numbers differ, on ONE common population and on the SAME
  frozen partitions, (2) tests a small, pre-registered set of twin-eligible improvements, (3) separates conditional
  replay from independent validation at the power-input boundary, (4) corrects the acceptance logic, and (5) repeats
  the wind scenarios with the selected module. S14 is not modified; its outputs are not touched.

STAGE A/B - COMPARABILITY AUDIT (all candidates scored on identical rows; nothing is selected on test data)
  Partitions: Lane A = the embedded V4.8/V4.9 83-date split (53/12/18, SHA-verified table) - comparability ONLY;
  P2 = S3-S14 session hold-out (fingerprint b5a48924, re-used; repeated use reported); P4 = leave one year out.
  Voltage models on every partition:
    M0_physics      per-stack physics c0 + c1 ln j + c2 j + c3(T-70) + c4 j(T-70) + c5 ln(p_cat+p_atm), session-WLS
    M0_physics_OLS  same form, ordinary LS (diagnostic: effect of session weighting)
    C0_S14_TWIN     S14 residual DNN (64-32) on S14 twin inputs (re-fitted on the common population)
    C1_TWIN_BOUNDARY  C0 + measured water-loop boundary conditions (anode/cathode flow per stack, conductivities)
    C2_TWIN_CAPACITY  C0 inputs, residual DNN 128-64-32 (capacity check)
    D1_S5_INFORMATION C1 + operating-time clock, hours in session, current set point, cycle time = the V4.8/Step-5
                      information content. DIAGNOSTIC ONLY: never eligible for the twin (a cumulative clock lets the
                      model interpolate day offsets between neighbouring dates and cannot be known for future wind).
  Diagnostics: error decomposition MSE = between-session offset part + within-session part; metrics by stack, year,
  session, current density, temperature, pressure and regime (start window / transition / steady); twin
  synchronisation (median offset over the first 1800 s of steady load of each test day, applied to the LATER rows
  only; calibration rows never scored) = monitoring-twin accuracy, reported separately from the open-loop gate.

STAGE C - PRIMARY VOLTAGE MODULE (pre-registered rule)
  Primary candidate = lowest V4.9 date-voting RMSE on P2 VALIDATION days among {M0_physics, C0, C1, C2}. In every
  fold the primary candidate's hybrid is used if it beats physics on that fold's validation days (S14 rule).
  Scenario boundary conditions for C1 = training-day median per stack (fixed, identical for every policy).

STAGE D - POWER-INPUT BOUNDARY (gate U re-labelled CONDITIONAL HISTORICAL REPLAY)
  The replay power is P_k = N U_k,meas I_k,meas. Because the twin solves N U_k,twin(I) I = P_k exactly, the
  solved current obeys I_twin / I_meas = U_meas / U_twin(I_twin): the current error IS the voltage error at the
  solved point (checked numerically every run). The current criterion of gate U is therefore an electrical-
  consistency check, not independent evidence. The plant was current-controlled; no external power command exists,
  so a fully autonomous power-commanded validation is impossible with these data. If the recorded stack-voltage
  channel (u_stack_V) exists, a sensitivity replay uses P = u_stack_V I and its relation to 27 x mean cell voltage is
  reported (independence of that channel is NOT VERIFIABLE from data alone).

ACCEPTANCE (corrected)
  Gates and thresholds are UNCHANGED from S14: V (<= 10 mV all P2 on-load rows, <= 15 mV start windows), E (|pooled|
  and |median session| energy bias <= 2 %; absolute errors now also reported), U (H2 deficit R2 >= 0.6, ratio
  0.8-1.25, median |current error| <= 5 %), T (Step-10 replay). FULLY_VALIDATED only if V, E, U and T all PASS.
  T or U FAIL -> STOP (no scenarios). Otherwise scenarios run but are labelled CONDITIONAL_NOT_FULLY_VALIDATED with
  the failed gate(s) named. Gate C compares the hold-time savings with S12 AND S14 (information).

UNCHANGED FROM S14 v1.0.0 (code identical): release verification, input repair, gas frame, folds, G5 gas hybrid,
pressure/temperature sub-models, gate T, retention, parameter draws, frozen wind inputs (WIND_INPUT_JULICH_S12),
controller, chains, summaries, gates H/L/LC/W3.

LIMITS
  Scenario results remain SCENARIOS for this plant; both stacks receive the same current density; energies are STACK
  electrical energies (balance of plant not modelled); holds > 900 s are NOT VERIFIED for safety (no gas-purity
  evidence). P2 has been used for evaluation since Step 3 (retrospective); P4 years are the stricter evidence.
  HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.
"""
from __future__ import annotations

import os
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "2")

import argparse, datetime as dt, hashlib, json, math, platform, sys, time, traceback, zipfile
from pathlib import Path

VERSION = "1.0.0"
FARADAY = 96485.33212
R_GAS = 8.314462618
VM_STP = 0.022414          # m3/mol, 0 degC / 1 atm - the SAME molar volume as the Step-1 ideal flows
N_CELLS = 27
AREA_CM2 = 300.0
H2_KG_PER_NM3 = 2.01588e-3 / VM_STP      # 0.0899 kg/Nm3

# =============================================================================
# 1. CENTRAL CONFIGURATION
# =============================================================================
CONFIG = {
    "clean_dir_name": "FEKKSS_CLEAN_V2",
    "expected_release_config_prefix": "31ca56cffbf4",
    "out_dir_name": "S15_UNIFIED_DIGITAL_TWIN",
    "zip_name": "S15_UNIFIED_DIGITAL_TWIN_REVIEW.zip",
    "min_j_A_cm2": 0.15, "max_j_A_cm2": 3.0, "settle_after_state_change_s": 300.0,
    "voltage_stride_s3": 2, "train_stride_gas": 2,
    "setpoint_change_tol_A_cm2": 0.002, "T_ref_C": 70.0, "p_atm_bar": 1.01325,
    "input_rules": {
        "rccd_min_dt_s": 2.0, "rccd_max_abs_A_cm2_s": 1.0, "duplicate_dt_s": 0.5, "hold_limit_s": 60.0,
        "ranges": {"cond_anode_uScm": [0.0, 50.0], "cond_cathode_uScm": [0.0, 50.0],
                   "p_cathode_sys_bar": [-0.5, 40.0], "p_anode_sys_bar": [-0.5, 40.0],
                   "flow_anode_lpm": [0.0, 100.0], "flow_cathode_lpm": [0.0, 100.0], "j_set_Acm2": [0.0, 3.5]},
    },
    "baseline": {"min_off_settled_s": 600.0, "min_rows": 30, "analyser_floor_molpct": -0.034},
    "start": {"window_s": 300.0, "peak_window_s": 900.0, "sync_tolerance_s": 60.0, "cold_below_C": 40.0,
              "min_window_coverage": 0.5, "h2_alarm_info_molpct": 2.0, "coarse_file_dt_s": 5.0},
    "dynamics": {"tau_s_flow": [0, 15, 30, 60, 90, 120, 180, 300], "delay_s_flow": [0, 10, 20, 40],
                 "gap_s": 10.0, "gap_factor_of_file_dt": 3.0, "min_current_A": 90.0,
                 "history_tau_s": [30, 300], "deviation_tau_s": 60, "t_on_cap_s": 1800.0},
    "storage": {"deriv_window_s": [4, 10, 20, 30, 60], "gas_T_modes": ["stack_outlet", "constant_298K"],
                "plausible_volume_m3": [0.005, 2.0]},
    "meter_qc": {"session_flag_max_fraction": 0.05, "min_steady_rows": 60,
                 "pressure_rate_exempt_bar_s": 0.001, "rate_window_s": 30.0},
    "gas_hp": {"opt": "adamw", "lr": 5e-4, "eps": 1e-8, "weight_decay": 1e-3, "batch": 2048, "max_epochs": 60,
               "patience": 7, "lr_decay_patience": None, "min_delta": 1e-10, "loss": "smoothl1", "beta": 0.5,
               "clip": 5.0},
    "gas_dropout": {"h2": 0.05, "o2": 0.05},
    "gas_seeds": [11, 22, 33],
    "gas_targets": ["h2", "o2"],
    "gate": {"train_rows": 1000, "val_rows": 200, "test_rows": 200, "train_dates": 3, "val_dates": 1, "test_dates": 1},
    "protocols_run": ["P2_session_holdout", "P4_leave_year_out"],
    "p1_fractions": [0.8, 0.1, 0.1], "p2_fractions": [0.70, 0.15, 0.15], "val_fraction_of_train_groups": 0.15,
    "chronological_train_max_year": 2020, "years": [2018, 2019, 2020, 2021, 2023], "split_seed": 20261110,
    "policy": {"vent_max_ratio": 0.3, "hold_min_ratio": 0.7, "min_stop_pressure_bar": 0.5},
    "penalty": {"window_s": 300.0, "min_coverage": 0.6, "delivery_fraction": 0.9},
    "turbine": {"rated_power_quantile": 0.99, "cut_in_ms": 3.0, "rated_ms": 11.5, "cut_out_ms": 25.0},
    "dispatch": {"min_current_quantile": 0.01, "max_current_quantile": 0.99, "ramp_quantile": 0.99, "p_of_i_bins": 20,
                 "interval_s": 60.0, "min_on_s": 600.0, "min_off_s": 300.0},
    "wind": {
        "input_dir_name": "WIND_INPUT_JULICH_S12",
        "site": {"name": "Forschungszentrum Juelich", "lat": 50.905, "lon": 6.412},
        "period": ["2024-01-01", "2025-12-31"],
        "nasa_url": "https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=WS10M,WS50M&community=RE"
                    "&longitude={lon}&latitude={lat}&start={y}0101&end={y}1231&format=JSON&time-standard=UTC",
        "dwd_base": "https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/10_minutes/wind/historical/",
        "dwd_years": [2018, 2025], "dwd_max_km": 50.0, "dwd_min_coverage": 0.8, "nasa_min_coverage": 0.99,
        "calibration_years": [2018, 2019, 2020], "check_years": [2021, 2022, 2023],
"nasa_years": [2018, 2025], "qm_fit_years": [2018, 2023],
        "qm_quantiles": 999, "http_timeout_s": 120, "http_retries": 3,
    },
    "downscale": {"dt_s": 2.0, "hub_height_m": 30.0, "shear_clip": [0.0, 0.5], "min_ws_for_shear": 0.5,
                  "block_s": 600.0, "min_hourly_mean_for_calib": 2.0,
                  "iec_iref": 0.14, "iec_b_ms": 5.6, "iec_lambda_factor": 0.7, "kaimal_factor": 8.1, "u_ref_TL": 8.0,
                  "check_threshold_ms": 3.0, "check_std_ratio": [0.8, 1.25], "check_count_ratio": [0.7, 1.43],
                  "check_seeds": [101, 102, 103]},
    # ---- W4 plant rules ----
    "rules": {"target_from_t_s": 900.0, "fit_window_s": 900.0, "min_build_bar": 0.5, "min_heat_K": 2.0,
              "min_cool_K": 1.0, "min_events": 5, "tau_grid_s": [5.0, 5000.0], "T_amb_bounds_C": [0.0, 40.0]},
    # ---- W5 replay gate ----
    "replay": {"r2_min": 0.6, "ratio_band": [0.8, 1.25], "dense_dt_s": 1.0, "pad_s": 60.0},
    # ---- Step 9: pressure / temperature sub-models ----
    "pt": {"window_s": 900.0, "plateau_from_s": 900.0, "plateau_to_s": 3600.0, "min_rows_per_start": 10,
           "seeds": [11, 22, 33], "hp": {"opt": "adamw", "lr": 1e-3, "eps": 1e-8, "weight_decay": 1e-3, "batch": 1024,
                                         "max_epochs": 80, "patience": 8, "lr_decay_patience": None,
                                         "min_delta": 1e-10, "loss": "smoothl1", "beta": 0.5, "clip": 5.0},
           "dropout": 0.05, "eval_at_s": [60.0, 300.0, 900.0]},
    "setpoint": {"settle_rate_bar_s": 0.002, "build_window_s": 1800.0, "k_grid": [0.2, 2.0, 37]},
    "gates": {"p_r2_min": 0.8, "p_rmse_max_bar": 1.0, "T_rmse_max_K": 3.0, "replay_r2_min": 0.6,
              "replay_ratio_band": [0.8, 1.25]},
    "scenario": {"seeds": [1, 2, 3], "twin_sample_starts_per_year": 600, "held_pressure_min_bar": 0.5,
                 "evidence_hold_s": 900.0, "max_days": None, "ood_quantiles": [0.005, 0.995],
                 "hold_grid_s": [0.0, 120.0, 300.0, 600.0, 900.0, 1200.0, 1800.0, 3600.0, "inf"],
                 "twin_holds_s": [0.0, 900.0, "inf"],
                 "sources": ["NASA", "DWD", "NASA_QM"],
                 "sensitivity": [{"name": "DWD_MIN_ONOFF_SHORT", "source": "DWD", "min_on_s": 300.0, "min_off_s": 150.0},
                                 {"name": "DWD_MIN_ONOFF_LONG", "source": "DWD", "min_on_s": 1800.0, "min_off_s": 900.0},
                                 {"name": "DWD_NO_SUB10MIN_TURBULENCE", "source": "DWD", "iec_iref": 0.0},
                                 {"name": "DWD_RETENTION_LOOSE_CRITERION", "source": "DWD", "retention": "loose"},
                                 # Step 14: same wind realisation as DWD seed 1 (rng_name), current from the Step-12 table
                                 {"name": "DWD_CURRENT_FROM_MAP", "source": "DWD", "current_model": "map", "rng_name": "DWD"}]},
    "retention": {"criteria": {"strict": {"kind": "gauge", "min_ratio": 0.7, "min_stop_pressure_bar": 2.0},
                               "loose": {"kind": "absolute", "min_ratio": 0.5, "min_stop_pressure_bar": 0.5}},
                  "primary_criterion": "strict", "a_bounds": [0.0, 0.5],
                  "tau_bounds_s": [60.0, 1.0e8], "loss": "soft_l1", "f_scale": 0.02, "min_events": 5},
    "uncertainty": {"n_draws": 200, "k_fine_points": 37},
    "gates_s12": {"ood_max_fraction": 0.05, "qm_max_abs_bias_ms": 0.3, "qm_energy_ratio": [0.85, 1.15],
                  "long_hold_f3600_min": 0.8, "flat_after_900_max_extra": 0.25, "law_g_per_start": [2.0, 4.0],
                  "lc_min_starts": 8, "lc_r2_min": 0.5, "lc_ratio_band": [0.8, 1.25], "n_boot": 1000},
    "n_bootstrap": 1000, "seed": 20261110,
    # ---- Step 14: voltage module (E), unified coupling and the new pre-registered gates ----
    "volt": {"start_window_s": 300.0, "train_stride": 2, "seeds": [11, 22, 33], "dropout": 0.0,
             # Step 15 diagnostics (evaluation only)
             "sync": {"calib_s": 1800.0, "min_rows": 30},
             "bins": {"j": [0.0, 0.3, 0.6, 1.0, 1.5, 2.0, 3.5], "T": [0.0, 40.0, 50.0, 60.0, 65.0, 70.0, 75.0, 100.0],
                      "p": [-1.0, 1.0, 3.0, 5.0, 8.0, 12.0, 40.0]},
             "hp": {"opt": "adamw", "lr": 1e-3, "eps": 1e-8, "weight_decay": 1e-4, "batch": 4096, "max_epochs": 40,
                    "patience": 6, "lr_decay_patience": 3, "min_delta": 1e-10, "loss": "smoothl1", "beta": 0.5,
                    "clip": 5.0}},
    "unified": {"current_model": "unified", "block_iters": 4, "replay_iters": 4, "bisect_iters": 30, "tol_rel": 0.002,
                "j_bracket": [0.05, 3.0], "monotone_check_blocks": 2000},
    "gates_s14": {"V_rmse_all_max_mV": 10.0, "V_rmse_start_max_mV": 15.0, "E_bias_max": 0.02, "U_r2_min": 0.6,
                  "U_ratio_band": [0.8, 1.25], "U_current_mare_max": 0.05, "C_rel_tol": 0.10,
                  "s12_reference_g_per_start": {"NASA": 3.81, "DWD": 3.51, "NASA_QM": 3.57},
                  # Step 15: frozen S14 real-run values (RUN e0e34ced183f, 2026-11-19) for the comparison tables
                  "s14_reference": {
                      "run": "S14 v1.0.0 RUN_e0e34ced183f",
                      "voltage_P2_all_mV": 13.687803, "voltage_P2_start_mV": 11.356230, "voltage_P2_physics_mV": 14.055931,
                      "saved_g_per_start": {"NASA": {"TIMER_900": 3.807304, "ALWAYS_HOLD": 4.339056},
                                            "DWD": {"TIMER_900": 3.505630, "ALWAYS_HOLD": 4.342439},
                                            "NASA_QM": {"TIMER_900": 3.570237, "ALWAYS_HOLD": 4.344241}},
                      "production_Nm3_per_year": {"NASA": 24404.563501, "DWD": 9996.161639, "NASA_QM": 10279.431446},
                      "stack_energy_MWh_per_year": {"NASA": 105.595565, "DWD": 42.063259, "NASA_QM": 43.359474},
                      "specific_energy_kWh_per_kg_delivered": {
                          "NASA": {"ALWAYS_VENT": 49.480156, "TIMER_900": 48.331828, "ALWAYS_HOLD": 48.175673},
                          "DWD": {"ALWAYS_VENT": 49.374594, "TIMER_900": 47.373564, "ALWAYS_HOLD": 46.919658},
                          "NASA_QM": {"ALWAYS_VENT": 49.488180, "TIMER_900": 47.450362, "ALWAYS_HOLD": 47.030517}}}},
    # Step 15: V4.8 / V4.9 voltage reference (V4.8 review package; the model itself is NOT available to this script)
    "v48_reference": {"rmse_mV": 4.3561, "r2": 0.99809, "test_rows": 253148, "test_dates": 18, "validation_rmse_mV": 5.85,
                      "physics_only_test_rmse_mV": 11.01,
                      "split": "V4.8/V4.9 83-date split 53/12/18, test dates interleaved in time with training dates (= Lane A)",
                      "population": "canonical stack rows of the 83 dates (1,258,361 rows in total)",
                      "inputs": ["operating_time_h", "cycle_time_min", "j", "dj/dt", "T", "p_cat", "p_an", "flow_cat", "flow_an",
                                 "cond_cat", "cond_an", "stack_label", "bias"],
                      "physics": "per stack bounded Huber-IRLS: a + b log10 j + c (j-1) + d (j^2-1) + e (T-70)",
                      "network": "6x32 Mish/SiLU, physics value as input + residual; Adam 1e-4, batch 16, patience 3, seed 42",
                      "status": "retrospective (test dates examined repeatedly in V3.0-V4.6)"},
    "step5_reference": {"model": "M4 hybrid + operating time (Steps 3-5 inputs)", "population": "settled on-load rows, stride 2",
                        "lane_A_mV": 4.21, "P2_mV": 6.79, "P4_mV": 16.96, "P1_random_rows_mV": 1.50},
    "v49_split_table_sha256": "08acce198520d9bfba992324886833ee7a2f8ec533c75883b7c39e4f3f854632",
}

# -----------------------------------------------------------------------------
# 1b. EMBEDDED V4.9 ACQUISITION-DATE SPLIT (Lane A; copied verbatim from Step 5; SHA-256 checked at use)
# -----------------------------------------------------------------------------
V49_SPLIT_TABLE = """date,split,v49_voltage_rows,rows_kind
2019-09-18,train,3622,approx_2x_system_rows
2019-09-27,train,3294,approx_2x_system_rows
2019-10-09,test,988,exact_test
2019-10-29,validation,174,approx_2x_system_rows
2020-03-18,train,1126,approx_2x_system_rows
2020-03-20,train,3816,approx_2x_system_rows
2020-04-06,test,4965,exact_test
2020-04-07,train,4148,approx_2x_system_rows
2020-04-08,validation,7658,approx_2x_system_rows
2020-04-09,train,8216,approx_2x_system_rows
2020-04-20,train,7926,approx_2x_system_rows
2020-04-22,train,16930,approx_2x_system_rows
2020-05-06,test,18922,exact_test
2020-05-13,train,10832,approx_2x_system_rows
2020-05-15,train,2568,approx_2x_system_rows
2020-05-20,train,17564,approx_2x_system_rows
2020-05-25,test,23297,exact_test
2020-05-28,test,12136,exact_test
2020-06-02,test,14964,exact_test
2020-06-03,train,9194,approx_2x_system_rows
2020-06-05,train,14058,approx_2x_system_rows
2020-06-19,train,2796,approx_2x_system_rows
2020-06-24,train,7262,approx_2x_system_rows
2020-07-07,train,7116,approx_2x_system_rows
2020-07-09,train,21630,approx_2x_system_rows
2020-07-13,validation,19990,approx_2x_system_rows
2020-07-14,train,25304,approx_2x_system_rows
2020-07-23,train,29394,approx_2x_system_rows
2020-07-27,train,28328,approx_2x_system_rows
2020-08-18,validation,29566,approx_2x_system_rows
2020-08-20,train,31450,approx_2x_system_rows
2020-08-24,train,30202,approx_2x_system_rows
2020-08-25,validation,3358,approx_2x_system_rows
2020-08-26,train,27480,approx_2x_system_rows
2020-08-27,test,27290,exact_test
2020-08-28,train,27290,approx_2x_system_rows
2020-08-31,train,22790,approx_2x_system_rows
2020-10-14,train,14680,approx_2x_system_rows
2020-10-15,train,8532,approx_2x_system_rows
2020-10-16,validation,14740,approx_2x_system_rows
2020-10-20,validation,25840,approx_2x_system_rows
2020-10-21,train,22654,approx_2x_system_rows
2020-11-03,train,24502,approx_2x_system_rows
2020-11-04,validation,10768,approx_2x_system_rows
2020-11-05,test,29632,exact_test
2020-11-06,train,14046,approx_2x_system_rows
2020-11-09,train,15018,approx_2x_system_rows
2020-11-10,train,14092,approx_2x_system_rows
2020-11-11,test,14152,exact_test
2020-11-12,train,11652,approx_2x_system_rows
2020-11-13,train,12310,approx_2x_system_rows
2020-11-16,test,9656,exact_test
2020-11-18,train,13570,approx_2x_system_rows
2020-11-19,validation,13432,approx_2x_system_rows
2020-11-23,test,2952,exact_test
2020-12-08,train,14812,approx_2x_system_rows
2020-12-09,train,10934,approx_2x_system_rows
2020-12-10,test,1396,exact_test
2020-12-11,train,12634,approx_2x_system_rows
2020-12-14,test,8190,exact_test
2020-12-15,train,6808,approx_2x_system_rows
2021-01-11,train,12582,approx_2x_system_rows
2021-01-12,train,12368,approx_2x_system_rows
2021-01-13,validation,12138,approx_2x_system_rows
2021-01-14,test,13522,exact_test
2021-01-15,train,11528,approx_2x_system_rows
2021-01-18,validation,22246,approx_2x_system_rows
2021-01-19,train,27960,approx_2x_system_rows
2021-01-20,train,20952,approx_2x_system_rows
2021-01-21,test,24198,exact_test
2021-01-22,train,26068,approx_2x_system_rows
2021-01-26,train,15594,approx_2x_system_rows
2021-01-27,test,10256,exact_test
2021-01-28,train,-1,unknown_inferred_train
2021-02-10,train,18104,approx_2x_system_rows
2023-10-11,train,20292,approx_2x_system_rows
2023-10-26,train,17278,approx_2x_system_rows
2023-11-02,train,22162,approx_2x_system_rows
2023-11-03,test,13806,exact_test
2023-11-22,validation,22622,approx_2x_system_rows
2023-11-23,test,22826,exact_test
2023-11-27,train,23808,approx_2x_system_rows
2023-11-28,train,23474,approx_2x_system_rows"""
_V49_SPLIT_OVERRIDE = None          # used ONLY by the self-test (synthetic table)

# feature sets (Steps 3-7; the voltage S3 population is built ONLY to reproduce the identical session folds)
S3_BASE = ["op_time_h", "stack_label", "j", "j_set", "T", "p_an_sys", "p_cat_sys", "flow_an", "flow_cat",
           "cond_an", "cond_cat", "rccd", "cycle_time_s"]
V_S5_FEATS = sorted(set(S3_BASE + ["h_in_session"]))
V_DYN_FEATS = ["t_on_capped_s", "j_lpf30", "j_lpf300", "j_dev60"]
GAS_FEATS = {"v49": ["j1", "j2", "T", "rccd1", "rccd2"]}
GAS_FEATS["dyn"] = GAS_FEATS["v49"] + ["p_cat_sys", "p_an_sys", "cycle_time_min", "jsum_lpf30", "jsum_lpf300",
                                       "jsum_dev60"]
GAS_ALL_FEATS = GAS_FEATS["dyn"]
GAS_MODEL_SPEC = {"G5_residual_storage": ("dyn", True, "storage")}       # the Step-6 application model
GAS_TARGET_COL = {"h2": "h2_out_m3h", "o2": "o2_out_m3h"}
PRESSURE_OF = {"h2": "p_cat_sys", "o2": "p_an_sys"}
# Step 14 voltage module (E): ONLY inputs the twin simulates itself
VT_FEATS = ["stack_label", "j", "T", "p_cat_sys", "p_an_sys", "rccd", "t_on_capped_s", "j_lpf30", "j_lpf300", "j_dev60"]
STACK_COLS = ["part_id", "stack", "excel_row", "date", "abs_time", "elapsed_s", "campaign", "j_Acm2", "j_set_Acm2",
              "u_cell_mV", "T_anode_out_C", "flow_anode_lpm", "flow_cathode_lpm", "load_h_015",
              "s_since_state_change", "is_on", "starts_cum", "start_event", "stop_event",
              "f_gap_before", "f_time_nonincreasing", "f_j_unverified",
              "f_j_I_mismatch", "f_u_missing", "f_u_out_of_range_on", "f_T_out_of_range"]
OPTIONAL_STACK_COLS = ["u_stack_V"]        # recorded stack-voltage channel (Step 15 power-boundary check), if present
SYSTEM_COLS = ["part_id", "excel_row", "date", "elapsed_s", "j1_Acm2", "j2_Acm2", "I1_A", "I2_A", "ideal_h2_m3h",
               "ideal_o2_m3h", "h2_out_m3h", "o2_out_m3h", "h2_unit_status", "o2_unit_status", "h2_in_o2_molpct",
               "p_cathode_sys_bar", "p_anode_sys_bar", "cond_anode_uScm", "cond_cathode_uScm", "f_h2_dropout",
               "f_h2_zero_while_current", "f_h2_excess", "f_o2_dropout", "f_o2_zero_while_current", "f_o2_excess",
               "f_h2_o2_ratio_out_of_band"]
DEFECT_FLAGS = ["f_gap_before", "f_time_nonincreasing", "f_j_unverified", "f_j_I_mismatch", "f_T_out_of_range"]
QC_FLAGS = {"h2": ["f_h2_dropout", "f_h2_zero_while_current", "f_h2_excess", "f_h2_o2_ratio_out_of_band"],
            "o2": ["f_o2_dropout", "f_o2_zero_while_current", "f_o2_excess", "f_h2_o2_ratio_out_of_band"]}
SYSTEM_REPAIR = ["cond_anode_uScm", "cond_cathode_uScm", "p_cathode_sys_bar", "p_anode_sys_bar"]
STACK_REPAIR = ["flow_anode_lpm", "flow_cathode_lpm", "j_set_Acm2"]


def hold_grid():
    """Hold times in seconds (float, inf allowed) and their strategy names."""
    out = []
    for h in CONFIG["scenario"]["hold_grid_s"]:
        h = float("inf") if h == "inf" else float(h)
        out.append((h, "ALWAYS_HOLD" if math.isinf(h) else ("ALWAYS_VENT" if h == 0 else f"TIMER_{int(h)}")))
    return out


PT_FEATS = ["t_n", "xI", "p0", "ptgt", "dp", "jsum", "jsum_lpf300", "T0", "has_prev_stop"]
T_FEATS = ["t_n", "xI", "T0", "Ttgt", "jsum", "jsum_lpf300", "jsum_lpf30"]


def dyn_grid():
    d = CONFIG["dynamics"]
    return [(float(t), float(dl)) for t in d["tau_s_flow"] for dl in d["delay_s_flow"]]


def storage_grid():
    s = CONFIG["storage"]
    return [(float(w), m) for w in s["deriv_window_s"] for m in s["gas_T_modes"]]


STORAGE_C = 1e5 * VM_STP * 3600.0 / R_GAS     # Nm3/h per (m3 of volume x bar/K per s)
STORE_NM3 = 1e5 * VM_STP / R_GAS              # Nm3 stored per (m3 of volume x bar/K)


# =============================================================================
# 2. UTILITIES
# =============================================================================
def log(m):
    print(f"[{dt.datetime.now().strftime('%H:%M:%S')}] {m}", flush=True)


def now_utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _jd(o):
    import numpy as np
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def _clean(o):
    """Recursively replace non-finite floats by None so that JSON stays strict."""
    import numpy as np
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def write_json(p: Path, obj):
    tmp = Path(str(p) + ".tmp")
    tmp.write_text(json.dumps(_clean(obj), indent=2, default=_jd, allow_nan=False), encoding="utf-8")
    os.replace(tmp, p)


def write_csv(df, p: Path):
    tmp = Path(str(p) + ".tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, p)


def cfg_hash(cfg=None):
    payload = {"c": cfg or CONFIG, "gas": GAS_FEATS, "spec": GAS_MODEL_SPEC, "v": VERSION}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class RunLock:
    def __init__(self, path: Path, force: bool):
        self.path, self.force, self.fd = path, force, None

    def __enter__(self):
        if self.path.exists() and self.force:
            self.path.unlink()
        try:
            self.fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise SystemExit(f"Another run seems active ({self.path}). If not, rerun with --force-unlock.")
        return self

    def __exit__(self, *a):
        try:
            os.close(self.fd)
            self.path.unlink()
        except Exception:
            pass


def metrics(y, p):
    import numpy as np
    y = np.asarray(y, float); p = np.asarray(p, float)
    if len(y) == 0:
        return {"n": 0, "rmse": float("nan"), "mae": float("nan"), "bias": float("nan"), "r2": float("nan")}
    e = p - y
    ss = float(np.sum((y - y.mean()) ** 2))
    return {"n": int(len(y)), "rmse": float(np.sqrt(np.mean(e ** 2))), "mae": float(np.mean(np.abs(e))),
            "bias": float(np.mean(e)), "r2": float(1 - np.sum(e ** 2) / ss) if ss > 0 else float("nan")}


def date_rmse_soft(sessions, y, p):
    """V4.9 validation rule: each date votes; dates with < 250 rows are down-weighted."""
    import numpy as np, pandas as pd
    t = pd.DataFrame({"s": np.asarray(sessions), "e2": (np.asarray(y, float) - np.asarray(p, float)) ** 2})
    a = t.groupby("s")["e2"].agg(["mean", "size"])
    w = np.minimum(a["size"].to_numpy(float) / 250.0, 1.0)
    return float(np.sqrt(np.average(a["mean"].to_numpy(float), weights=w)))


# =============================================================================
# 3. DATA: release verification
# =============================================================================
def locate_and_verify(clean: Path, prefix: str):
    cands = sorted(p for p in clean.glob(f"RELEASE_{prefix}*") if (p / "RELEASE_COMPLETE.json").is_file())
    if len(cands) != 1:
        raise SystemExit(f"STOP: expected one complete release RELEASE_{prefix}*, found {[c.name for c in cands]}")
    rel = cands[0]
    comp = json.loads((rel / "RELEASE_COMPLETE.json").read_text(encoding="utf-8"))
    bad = [n for n, m in comp["outputs"].items() if not (rel / n).is_file() or sha256_file(rel / n) != m["sha256"]]
    if bad:
        raise SystemExit(f"STOP: release files changed or missing: {bad}")
    return rel, {"release": rel.name, "config_sha256": comp["config_sha256"], "verified": True}

def split_groups(sessions, fracs, rng, stratify=True):
    """Assign whole sessions to train/val/test, stratified by year (identical to Step 3)."""
    lab = {}
    for _, g in (sessions.groupby("year") if stratify else [(0, sessions)]):
        ss = g["session"].to_numpy().copy()
        rng.shuffle(ss)
        n = len(ss)
        nte = int(round(fracs[2] * n)); nva = int(round(fracs[1] * n))
        if n >= 3:
            nte, nva = max(nte, 1), max(nva, 1)
        for i, s in enumerate(ss):
            lab[s] = "test" if i < nte else ("val" if i < nte + nva else "train")
    return lab


def roles_for(df, lab):
    import numpy as np
    r = df["session"].map(lab)
    return r.fillna("unassigned").to_numpy(object) if r.isna().any() else r.to_numpy(object), int(r.isna().sum())


# =============================================================================
# 3b. PRE-REGISTERED INPUT RULES (inputs only; every row; before any split)

# =============================================================================
def repair_series(v, t, group, lo, hi, hold):
    """Values outside [lo, hi] are physically impossible -> invalid. An invalid value is replaced by the last VALID
    value of the same group if that value is at most `hold` seconds old; otherwise it becomes missing.
    Originally missing values are NOT filled. Data must be sorted by group and time.
    Returns (repaired values, invalid mask, repaired mask)."""
    import numpy as np, pandas as pd
    v = np.asarray(v, float); t = np.asarray(t, float)
    invalid = np.isfinite(v) & ((v < lo) | (v > hi))
    good = np.isfinite(v) & ~invalid
    g = pd.Series(group)
    ff_v = pd.Series(np.where(good, v, np.nan)).groupby(g.values).ffill().to_numpy()
    ff_t = pd.Series(np.where(good, t, np.nan)).groupby(g.values).ffill().to_numpy()
    ok = invalid & np.isfinite(ff_v) & np.isfinite(t) & ((t - ff_t) <= hold)
    out = v.copy()
    out[invalid] = np.nan
    out[ok] = ff_v[ok]
    return out, invalid, ok


def robust_rccd(j, t, group_codes, min_dt, cap):
    """Ramp rate dj/dt over a causal look-back of at least `min_dt` seconds within the same file/stack (never between
    near-duplicate rows), capped at +-cap. Returns (rccd, capped mask, naive rccd for reporting)."""
    import numpy as np
    j = np.asarray(j, float); t = np.asarray(t, float); gc = np.asarray(group_codes, np.int64)
    span = float(np.nanmax(t) - np.nanmin(t)) + 1e6 if len(t) else 1.0
    tt = (t - np.nanmin(t)) + gc.astype(np.float64) * span          # groups occupy disjoint time ranges
    idx = np.searchsorted(tt, tt - min_dt, side="right").astype(np.int64) - 1
    ok = (idx >= 0)
    idx_c = np.clip(idx, 0, len(t) - 1)
    ok &= gc[idx_c] == gc
    dtt = t - t[idx_c]
    ok &= np.isfinite(dtt) & (dtt >= min_dt)
    r = np.where(ok, (j - j[idx_c]) / np.where(ok, dtt, 1.0), np.nan)
    capped = np.isfinite(r) & (np.abs(r) > cap)
    r = np.where(capped, np.sign(r) * cap, r)
    new = np.r_[True, gc[1:] != gc[:-1]]
    d1 = np.r_[np.nan, np.diff(t)]; d1[new] = np.nan
    dj = np.r_[np.nan, np.diff(j)]; dj[new] = np.nan
    naive = np.where(np.isfinite(d1) & (d1 > 0), dj / np.where(np.isfinite(d1) & (d1 > 0), d1, 1.0), np.nan)
    return r, capped, naive

# =============================================================================
# 3c. CAUSAL DYNAMIC FILTERS (inputs only)
# =============================================================================
def time_blocks(part, t, gap, factor):
    """Contiguous blocks: same file, increasing time, and no gap larger than max(gap, factor x the file's own median
    sampling interval). (1.0.0 used a fixed 10-s gap, which split ~20-s files at every row.)
    Returns (starts, ends, per-row file median dt)."""
    import numpy as np, pandas as pd
    part = np.asarray(part); t = np.asarray(t, float)
    d = np.r_[np.nan, np.diff(t)]
    newpart = np.r_[True, part[1:] != part[:-1]]
    d[newpart] = np.nan
    dpos = np.where(np.isfinite(d) & (d > 0), d, np.nan)
    med = pd.Series(dpos).groupby(pd.Series(part).values).transform("median").to_numpy()
    thr = np.maximum(gap, factor * np.nan_to_num(med, nan=gap))
    new = newpart | ~np.isfinite(d) | (d <= 0) | (d > thr)
    s = np.flatnonzero(new)
    return s, np.r_[s[1:], len(t)], med


def lpf_delay(x, t, starts, ends, tau, delay):
    """Causal first-order lag (time constant tau) followed by dead time (delay), per block; y(0) = x(0)."""
    import numpy as np
    from scipy.signal import lfilter
    x = np.asarray(x, float); t = np.asarray(t, float)
    out = np.full(len(x), np.nan)
    for a0, b0 in zip(starts, ends):
        xb = x[a0:b0].copy()
        fin = np.isfinite(xb)
        if not fin.any():
            continue
        if not fin.all():                                   # carry the last value forward inside the block
            idx = np.where(fin, np.arange(len(xb)), 0)
            np.maximum.accumulate(idx, out=idx)
            first = int(np.argmax(fin))
            xb = xb[idx]; xb[:first] = xb[first]
        n = b0 - a0
        dt_ = float(np.median(np.diff(t[a0:b0]))) if n > 1 else 2.0
        if tau > 0 and n > 1:
            a = math.exp(-dt_ / tau)
            yb = lfilter([1.0 - a], [1.0, -a], xb, zi=[a * xb[0]])[0]
        else:
            yb = xb
        k = int(round(delay / dt_)) if dt_ > 0 else 0
        if k > 0:
            k = min(k, n)
            yb = np.r_[np.full(k, yb[0]), yb[:n - k]]
        out[a0:b0] = yb
    return out


# =============================================================================
# 3d. STACK ROWS: pre-registered input rules (Step 5, unchanged) + causal start-history inputs (NEW)
# =============================================================================
def _abs_seconds(abs_time):
    """Absolute time in seconds (same conversion as Step 5)."""
    return abs_time.to_numpy("datetime64[ms]").astype("int64") / 1000.0


def stack_frame(rel: Path):
    """All stack rows with repaired inputs and causal dynamic features. Returns (st, sy, repair report).
    Identical to Step 5 except (a) the Step-1 start/stop columns are read, (b) causal start-history inputs are added
    (time since start, low-pass current history) - inputs only, computed on the full series of every file."""
    import numpy as np, pandas as pd, pyarrow.parquet as pq
    c = CONFIG; ir = c["input_rules"]; dy = c["dynamics"]
    _names = pq.read_schema(str(rel / "STACK_ROWS.parquet")).names
    st = pq.read_table(str(rel / "STACK_ROWS.parquet"),
                       columns=STACK_COLS + [k for k in OPTIONAL_STACK_COLS if k in _names]).to_pandas()
    sy = pq.read_table(str(rel / "SYSTEM_ROWS.parquet"), columns=SYSTEM_COLS).to_pandas()
    rep = []
    sy = sy.sort_values(["part_id", "elapsed_s", "excel_row"], kind="mergesort").reset_index(drop=True)
    sy["sys_input_invalid"] = False; sy["sys_input_repaired"] = False
    for col in SYSTEM_REPAIR:
        lo, hi = ir["ranges"][col]
        new, inv, ok = repair_series(sy[col].to_numpy(float), sy["elapsed_s"].to_numpy(float),
                                     sy["part_id"].to_numpy(), lo, hi, ir["hold_limit_s"])
        rep.append({"level": "system", "input": col, "rule": f"valid range [{lo}, {hi}]; carry-forward <= "
                    f"{ir['hold_limit_s']} s", "rows_checked": int(np.isfinite(sy[col].to_numpy(float)).sum()),
                    "invalid": int(inv.sum()), "repaired": int(ok.sum()), "left_missing": int((inv & ~ok).sum()),
                    "sessions_affected": int(sy.loc[inv, "date"].nunique())})
        sy[col] = new
        sy["sys_input_invalid"] |= inv; sy["sys_input_repaired"] |= ok
    st = st.merge(sy[["part_id", "excel_row", "p_cathode_sys_bar", "p_anode_sys_bar", "cond_anode_uScm",
                      "cond_cathode_uScm", "sys_input_invalid", "sys_input_repaired"]],
                  on=["part_id", "excel_row"], how="left", validate="many_to_one")
    st = st.sort_values(["stack", "part_id", "abs_time", "excel_row"], kind="mergesort").reset_index(drop=True)
    t = _abs_seconds(st["abs_time"])
    grp = st["stack"].astype(str).to_numpy() + "|" + st["part_id"].astype(str).to_numpy()
    gcode = np.r_[0, np.cumsum(grp[1:] != grp[:-1])].astype(np.int64)
    new = np.r_[True, grp[1:] != grp[:-1]]
    st["stk_input_invalid"] = False; st["stk_input_repaired"] = False
    for col in STACK_REPAIR:
        lo, hi = ir["ranges"][col]
        newv, inv, ok = repair_series(st[col].to_numpy(float), t, gcode, lo, hi, ir["hold_limit_s"])
        rep.append({"level": "stack", "input": col, "rule": f"valid range [{lo}, {hi}]; carry-forward <= "
                    f"{ir['hold_limit_s']} s", "rows_checked": int(np.isfinite(st[col].to_numpy(float)).sum()),
                    "invalid": int(inv.sum()), "repaired": int(ok.sum()), "left_missing": int((inv & ~ok).sum()),
                    "sessions_affected": int(st.loc[inv, "date"].nunique())})
        st[col] = newv
        st["stk_input_invalid"] |= inv; st["stk_input_repaired"] |= ok
    j = st["j_Acm2"].to_numpy(float)
    r, capped, naive = robust_rccd(j, t, gcode, ir["rccd_min_dt_s"], ir["rccd_max_abs_A_cm2_s"])
    dt1 = np.r_[np.nan, np.diff(t)]; dt1[new] = np.nan
    dup = np.isfinite(dt1) & (dt1 > 0) & (dt1 < ir["duplicate_dt_s"])
    naive_bad = np.isfinite(naive) & (np.abs(naive) > ir["rccd_max_abs_A_cm2_s"])
    fixed = naive_bad | capped
    rep.append({"level": "stack", "input": "rccd (dj/dt)", "rule": f"look-back >= {ir['rccd_min_dt_s']} s; cap "
                f"+-{ir['rccd_max_abs_A_cm2_s']} A/cm2/s", "rows_checked": int(np.isfinite(r).sum()),
                "invalid": int(naive_bad.sum()), "repaired": int(fixed.sum()), "left_missing": 0,
                "capped_after_lookback": int(capped.sum()),
                "sessions_affected": int(st.loc[naive_bad, "date"].nunique()),
                "near_duplicate_timestamps": int(dup.sum())})
    st["rccd"] = r
    st["rccd_fixed"] = fixed
    js = st["j_set_Acm2"].to_numpy(float)
    chg = np.r_[True, np.abs(np.diff(np.nan_to_num(js, nan=-9))) > c["setpoint_change_tol_A_cm2"]] | new
    last_chg = pd.Series(np.where(chg, t, np.nan)).ffill().to_numpy()
    st["cycle_time_s"] = t - last_chg
    st["op_time_h"] = st["load_h_015"]
    st["stack_label"] = (st["stack"] == 2).astype(float)
    st.rename(columns={"j_Acm2": "j", "j_set_Acm2": "j_set", "T_anode_out_C": "T", "p_anode_sys_bar": "p_an_sys",
                       "p_cathode_sys_bar": "p_cat_sys", "flow_anode_lpm": "flow_an", "flow_cathode_lpm": "flow_cat",
                       "cond_anode_uScm": "cond_an", "cond_cathode_uScm": "cond_cat", "u_cell_mV": "u_mV",
                       "s_since_state_change": "s_since"}, inplace=True)
    st["session"] = st["date"]
    st["year"] = st["date"].str[:4].astype(int)
    st["cycle_time_min"] = st["cycle_time_s"] / 60.0
    st["input_repaired"] = (st["sys_input_repaired"].fillna(False).to_numpy(bool) |
                            st["stk_input_repaired"].to_numpy(bool) | fixed)
    # ---- NEW: causal start-history inputs (inputs only; full series of each stack-file) ----
    s0, e0, fdt = time_blocks(grp, t, dy["gap_s"], dy["gap_factor_of_file_dt"])
    st["file_median_dt_s"] = fdt
    st["t_abs_s"] = t
    st["j_lpf30"] = lpf_delay(j, t, s0, e0, dy["history_tau_s"][0], 0)
    st["j_lpf300"] = lpf_delay(j, t, s0, e0, dy["history_tau_s"][1], 0)
    st["j_dev60"] = j - lpf_delay(j, t, s0, e0, dy["deviation_tau_s"], 0)
    on = st["is_on"].fillna(False).to_numpy(bool)
    st["t_on_capped_s"] = np.where(on, np.minimum(st["s_since"].to_numpy(float), dy["t_on_cap_s"]), 0.0)
    for k in ("start_event", "stop_event", "is_on"):
        st[k] = st[k].fillna(False).astype(bool)
    return st, sy, pd.DataFrame(rep)


def _b(df, col):
    import numpy as np
    return df[col].fillna(False).to_numpy(bool) if col in df else np.zeros(len(df), bool)


def voltage_population(st, kind: str):
    """kind 'S3' = settled rows, stride 2 (Steps 3-5, identical row selection); 'WIDE' = all on-load rows, stride 1.
    The finite-input filter uses exactly the Step-5 feature set so that the session folds stay identical."""
    import numpy as np
    c = CONFIG
    steps = {}
    j = st["j"].to_numpy(float)
    m = _b(st, "is_on") & np.isfinite(j) & (j >= c["min_j_A_cm2"]); steps["on_load_j_ge_min"] = int(m.sum())
    if kind == "S3":
        m &= st["s_since"].to_numpy(float) >= c["settle_after_state_change_s"]; steps["settled"] = int(m.sum())
    for f in DEFECT_FLAGS:
        m &= ~_b(st, f)
    steps["no_time_or_j_defects"] = int(m.sum())
    m &= ~_b(st, "f_u_missing") & ~_b(st, "f_u_out_of_range_on") & np.isfinite(st["u_mV"].to_numpy(float))
    steps["voltage_valid"] = int(m.sum())
    d = st[m].copy()
    d["h_in_session"] = d["op_time_h"] - d.groupby(["stack", "session"])["op_time_h"].transform("min")
    fin = np.ones(len(d), bool)
    for f in V_S5_FEATS:
        fin &= np.isfinite(d[f].to_numpy(float))
    d = d[fin]
    steps["all_step5_inputs_finite"] = int(len(d))
    stride = c["voltage_stride_s3"] if kind == "S3" else 1
    d = d.iloc[::stride].reset_index(drop=True)
    steps["after_stride"] = int(len(d))
    dyn_ok = np.ones(len(d), bool)
    for f in V_DYN_FEATS:
        dyn_ok &= np.isfinite(d[f].to_numpy(float))
    steps["rows_with_nonfinite_start_history_inputs"] = int((~dyn_ok).sum())
    d["dyn_inputs_ok"] = dyn_ok
    d["steady"] = d["s_since"].to_numpy(float) >= c["settle_after_state_change_s"]
    keep = ["part_id", "excel_row", "stack", "session", "year", "campaign", "u_mV", "steady", "input_repaired",
            "starts_cum", "s_since", "dyn_inputs_ok", "file_median_dt_s"] + sorted(set(V_S5_FEATS + V_DYN_FEATS))
    d = d[keep].copy()
    d["y"] = d["u_mV"].astype("float64")                 # target kept at full precision, never modified
    for f in sorted(set(V_S5_FEATS + V_DYN_FEATS)) + ["u_mV"]:
        d[f] = d[f].astype("float32")
    return d, {"rows_per_step": steps,
               "sessions": {int(s): int(d[d["stack"] == s]["session"].nunique()) for s in (1, 2)},
               "years": {int(k): int(v) for k, v in d["year"].value_counts().sort_index().items()}}


# =============================================================================
# 6d. VOLTAGE MODULE (E) OF THE UNIFIED TWIN - Step 15: controlled candidates on ONE common population
# =============================================================================
# Candidate inputs (pre-registered before the S15 run; chosen from the S14 evidence, not from test results):
#   C0 = the S14 module (re-fitted on the common population; reproduction / baseline)
#   C1 = C0 + measured water-loop boundary conditions (anode/cathode flow per stack, anode/cathode conductivity)
#   C2 = C0 inputs with a larger residual network (capacity check)
#   D1 = C1 + operating-time clock, hours in session, current set point, cycle time = the information content of the
#        Step-5 / V4.8 voltage models. DIAGNOSTIC ONLY (an operating-time clock is a campaign/ageing proxy that the
#        twin cannot know for future operation) - never eligible for the twin.
# The twin's primary candidate is chosen ONCE on P2 VALIDATION days among the eligible candidates and physics only.
VT_BC = ["flow_an", "flow_cat", "cond_an", "cond_cat"]
VT_CLOCK = ["op_time_h", "h_in_session", "j_set", "cycle_time_s"]
VOLT_CANDIDATES = {
    "C0_S14_TWIN": {"feats": VT_FEATS, "hidden": [64, 32], "twin_eligible": True,
                    "meaning": "S14 inputs and network (re-fitted on the common population)"},
    "C1_TWIN_BOUNDARY": {"feats": VT_FEATS + VT_BC, "hidden": [64, 32], "twin_eligible": True,
                         "meaning": "S14 inputs + measured water-loop boundary conditions (flows, conductivities)"},
    "C2_TWIN_CAPACITY": {"feats": VT_FEATS, "hidden": [128, 64, 32], "twin_eligible": True,
                         "meaning": "S14 inputs, larger residual network (capacity check)"},
    "D1_S5_INFORMATION": {"feats": VT_FEATS + VT_BC + VT_CLOCK, "hidden": [64, 32], "twin_eligible": False,
                          "meaning": "diagnostic: + operating-time clock, hours in session, set point, cycle time "
                                     "(Step-5 / V4.8 information; NOT a twin input)"},
}
VT_ALL = list(dict.fromkeys(VT_FEATS + VT_BC + VT_CLOCK))


def volt_twin_population(st):
    """Stack rows for the voltage module: every on-load row (start-ups included), no time / j / T defect, valid cell
    voltage, and ALL candidate inputs finite (one common population, so every candidate is scored on identical rows).
    The rows that S14 used but that lack a boundary/clock input are counted and reported (never filled)."""
    import numpy as np
    c = CONFIG
    steps = {}
    j = st["j"].to_numpy(float)
    m = _b(st, "is_on") & np.isfinite(j) & (j >= c["min_j_A_cm2"]) & (j <= c["max_j_A_cm2"]); steps["on_load"] = int(m.sum())
    for f in DEFECT_FLAGS:
        m &= ~_b(st, f)
    steps["no_time_j_T_defects"] = int(m.sum())
    m &= ~_b(st, "f_u_missing") & ~_b(st, "f_u_out_of_range_on") & np.isfinite(st["u_mV"].to_numpy(float))
    steps["voltage_valid"] = int(m.sum())
    st = st.copy()
    st["h_in_session"] = st["op_time_h"] - st.groupby(["stack", "session"])["op_time_h"].transform("min")
    for f in VT_FEATS:
        m &= np.isfinite(st[f].to_numpy(float))
    steps["S14_population_twin_inputs_finite"] = int(m.sum())
    for f in VT_BC + VT_CLOCK:
        m &= np.isfinite(st[f].to_numpy(float))
    steps["S15_common_population_all_candidate_inputs_finite"] = int(m.sum())
    keep = ["part_id", "excel_row", "stack", "session", "year", "s_since", "u_mV", "t_abs"] + VT_ALL
    st["t_abs"] = _abs_seconds(st["abs_time"])
    d = st.loc[m, keep].copy().reset_index(drop=True)
    d["start_window"] = d["s_since"].to_numpy(float) < c["volt"]["start_window_s"]
    d["steady"] = d["s_since"].to_numpy(float) >= c["settle_after_state_change_s"]
    d["y"] = d["u_mV"].astype("float64")
    for f in VT_ALL:
        d[f] = d[f].astype("float32")
    return d, {"rows_per_step": steps, "sessions": int(d["session"].nunique()),
               "rows_dropped_vs_S14_population": steps["S14_population_twin_inputs_finite"] - steps["S15_common_population_all_candidate_inputs_finite"],
               "start_window_rows": int(d["start_window"].sum()), "inputs_all_candidates": VT_ALL}


def _col(df, k):
    import numpy as np
    return np.asarray(df[k], dtype=float)


def vphys_design(df):
    """M0 physics columns: 1, ln j, j, T - 70, j (T - 70), ln(p_cat + p_atm)  (Steps 3-6 form; unchanged)."""
    import numpy as np
    j = np.maximum(_col(df, "j"), 1e-3)
    T = _col(df, "T") - CONFIG["T_ref_C"]
    p = np.maximum(_col(df, "p_cat_sys") + CONFIG["p_atm_bar"], 0.1)
    return np.column_stack([np.ones(len(j)), np.log(j), j, T, j * T, np.log(p)])


def _stack_of(df):
    import numpy as np
    return np.where(_col(df, "stack_label") > 0.5, 2, 1)


def fit_vphys(tr, weighted=True):
    """Per-stack least squares on TRAINING rows; weighted=True: session weights 1/rows (S14), False: ordinary LS
    (diagnostic for the session-weighting question)."""
    import numpy as np
    coef = {}
    for s in (1, 2):
        d = tr[tr["stack"] == s]
        if len(d) < 50:
            raise SystemExit(f"STOP: fewer than 50 training voltage rows for stack {s}")
        X = vphys_design(d); y = d["y"].to_numpy(float)
        sw = np.sqrt(_session_w(d)) if weighted else np.ones(len(d))
        b, *_ = np.linalg.lstsq(X * sw[:, None], y * sw, rcond=None)
        coef[s] = [float(v) for v in b]
    return coef


def predict_vphys(df, coef):
    import numpy as np
    X = vphys_design(df); s = _stack_of(df)
    out = np.empty(len(X))
    for k in (1, 2):
        m = s == k
        out[m] = X[m] @ np.asarray(coef[k], float)
    return out


def bc_medians(tr):
    """Training-day median of every boundary condition per stack (the scenario boundary condition)."""
    import numpy as np
    return {f: {s: float(np.median(tr.loc[tr["stack"] == s, f].to_numpy(float))) for s in (1, 2)} for f in VT_BC}


class VoltTwin:
    """Voltage module of the unified twin: per-stack physics reference + residual-DNN ensemble.
    predict(df) -> mean cell voltage [mV]; df = DataFrame or dict of equal-length arrays. A boundary condition that
    is not supplied (wind scenarios) takes the training-day median of its stack (self.bc); any other missing input
    is an error (never filled)."""
    def __init__(self, coef, models, selected, feats=None, bc=None, name="M0_physics"):
        self.coef, self.models, self.selected = coef, models, selected
        self.feats = list(feats or VT_FEATS); self.bc = bc or {}; self.name = name
        self.bc_filled = 0

    def phys(self, df):
        return predict_vphys(df, self.coef)

    def X(self, df):
        import numpy as np
        cols = []
        keys = set(df.keys()) if isinstance(df, dict) else set(df.columns)
        for f in self.feats:
            if f in keys:
                cols.append(_col(df, f))
            elif f in self.bc:
                s = _stack_of(df)
                cols.append(np.where(s == 2, self.bc[f][2], self.bc[f][1]).astype(float))
                self.bc_filled += len(s)
            else:
                raise KeyError(f"voltage module input {f} missing")
        return np.column_stack(cols)

    def predict(self, df, force=None):
        import numpy as np
        ref = self.phys(df)
        sel = force or self.selected
        if sel == "physics" or not self.models:
            return ref
        Xm = self.X(df)
        return np.mean([m.predict(Xm, ref) for m in self.models], 0)


def net_volt(n_in, hidden, dropout):
    """Residual voltage net: (in + ref) -> hidden SiLU layers (dropout after the first) -> 1, zero-initialised output.
    hidden = [64, 32] is layer-for-layer the S14 network (GasNet)."""
    import torch, torch.nn as nn

    class VoltNet(nn.Module):
        def __init__(self):
            super().__init__()
            layers, k = [], n_in + 1
            for i, h in enumerate(hidden):
                layers += [nn.Linear(k, h), nn.SiLU()] + ([nn.Dropout(dropout)] if i == 0 else [])
                k = h
            layers.append(nn.Linear(k, 1))
            self.model = nn.Sequential(*layers)
            nn.init.zeros_(self.model[-1].weight); nn.init.zeros_(self.model[-1].bias)

        def forward(self, x, ref):
            return ref + self.model(torch.cat((x, ref[:, None]), dim=1)).flatten()
    return VoltNet()


def fit_res_hp(rtag, out, ch, Xtr, rtr, ytr, str_, Xva, rva, yva, sva, seed, device, hp, dropout, hidden=(64, 32)):
    """Residual DNN on a physical reference (trainer, resume and config-hash checks as fit_res_model); train-only
    scaling; session weights 1/sqrt(rows); validation = V4.9 date-voting RMSE."""
    import numpy as np, pandas as pd, torch
    hidden = list(hidden)
    rdir = out / "runs" / rtag
    done = rdir / "RESULT.json"
    if done.is_file() and (rdir / "MODEL.pt").is_file():
        res = json.loads(done.read_text())
        if res["config_sha256"] == ch and res.get("hidden") == hidden:
            net = net_volt(Xtr.shape[1], hidden, dropout).to(device)
            net.load_state_dict(torch.load(rdir / "MODEL.pt", map_location=device, weights_only=True))
            sc = res["scaling"]
            return ResModel(net, np.array(sc["mu"]), np.array(sc["sd"]), sc["tmu"], sc["tsd"], device)
    rdir.mkdir(parents=True, exist_ok=True)
    mu, sd = _scaler(Xtr)
    tmu, tsd = float(np.mean(ytr)), max(float(np.std(ytr)), 1e-6)
    n_s = pd.Series(str_).map(pd.Series(str_).value_counts()).to_numpy(float)
    w = 1.0 / np.sqrt(n_s); w = (w / w.mean()).astype(np.float32)
    data = {"Xtr": ((Xtr - mu) / sd).astype(np.float32), "Rtr": ((rtr - tmu) / tsd).astype(np.float32),
            "ytr": ((ytr - tmu) / tsd).astype(np.float32), "wtr": w,
            "Xva": ((Xva - mu) / sd).astype(np.float32), "Rva": ((rva - tmu) / tsd).astype(np.float32)}
    t0 = time.time()
    net, hist = train_net(lambda: net_volt(Xtr.shape[1], hidden, dropout), data, hp, seed, device, rdir, ch,
                          lambda p: date_rmse_soft(sva, yva, p * tsd + tmu))
    torch.save(net.state_dict(), rdir / "MODEL.pt")
    write_csv(pd.DataFrame(hist), rdir / "HISTORY.csv")
    secs = round(time.time() - t0, 1)
    write_json(done, {"config_sha256": ch, "tag": rtag, "epochs": len(hist), "train_seconds": secs, "hidden": hidden,
                      "train_rows": int(len(Xtr)), "rows_per_second": round(len(Xtr) * len(hist) / max(secs, 1e-3), 1),
                      "scaling": {"mu": mu.tolist(), "sd": sd.tolist(), "tmu": tmu, "tsd": tsd}})
    rp = rdir / "RESUME.pt"
    if rp.is_file():
        rp.unlink()
    log(f"   {rtag}: {len(hist)} ep, {secs:.0f} s")
    return ResModel(net, mu, sd, tmu, tsd, device)


# ---- diagnostics (evaluation only; nothing here feeds back into fitting or selection) ----
def _bins(x, edges):
    import numpy as np
    lab = [f"[{a:g},{b:g})" for a, b in zip(edges[:-1], edges[1:])]
    k = np.clip(np.searchsorted(edges, x, "right") - 1, 0, len(lab) - 1)
    return np.asarray(lab, object)[k]


def error_decomposition(te, y, p):
    """MSE = between-session part (row-weighted squared mean residual of every stack-session) + within-session part.
    A large between share = day/condition offsets that the inputs do not explain (cannot be removed by capacity)."""
    import numpy as np, pandas as pd
    r = np.asarray(p, float) - np.asarray(y, float)
    g = pd.DataFrame({"k": te["stack"].astype(str).to_numpy() + "|" + te["session"].astype(str).to_numpy(), "r": r})
    a = g.groupby("k")["r"].agg(["mean", "size"])
    mse = float(np.mean(r ** 2))
    between = float(np.sum(a["size"] * a["mean"] ** 2) / len(r))
    within = mse - between
    return {"rmse_total_mV": mse ** 0.5, "rmse_between_session_mV": between ** 0.5,
            "rmse_within_session_mV": max(within, 0.0) ** 0.5, "between_share_of_mse": between / mse if mse > 0 else float("nan"),
            "stack_sessions": int(len(a)), "median_abs_session_offset_mV": float(np.median(np.abs(a["mean"]))),
            "max_abs_session_offset_mV": float(np.max(np.abs(a["mean"])))}


def regime_metrics(te, y, p, tag, model):
    import numpy as np
    vc = CONFIG["volt"]
    keys = {"stack": te["stack"].astype(str).to_numpy(), "year": te["year"].astype(str).to_numpy(),
            "session": te["session"].astype(str).to_numpy(),
            "j_bin_Acm2": _bins(te["j"].to_numpy(float), vc["bins"]["j"]),
            "T_bin_C": _bins(te["T"].to_numpy(float), vc["bins"]["T"]),
            "p_cat_bin_bar": _bins(te["p_cat_sys"].to_numpy(float), vc["bins"]["p"]),
            "operating_regime": np.where(te["start_window"].to_numpy(bool), "start_window_300s",
                                         np.where(te["steady"].to_numpy(bool), "steady", "transition"))}
    rows = []
    for dim, k in keys.items():
        for lev in sorted(set(k)):
            m = k == lev
            if m.sum() < 30:
                continue
            rows.append({**tag, "model": model, "dimension": dim, "level": lev, "rows": int(m.sum()), **reg_metrics(y[m], p[m])})
    return rows


def sync_metrics(te, y, p, tag, model):
    """Twin synchronisation (monitoring use, NOT the open-loop gate): for every test stack-session the voltage offset
    is the median residual over the first calib_s seconds of STEADY on-load time; it is applied to the later rows of
    that session only. Open-loop and synchronised errors are scored on exactly those later rows (calibration rows are
    never scored)."""
    import numpy as np, pandas as pd
    sc = CONFIG["volt"]["sync"]
    r = np.asarray(p, float) - np.asarray(y, float)
    d = pd.DataFrame({"k": te["stack"].astype(str).to_numpy() + "|" + te["session"].astype(str).to_numpy(),
                      "t": te["t_abs"].to_numpy(float), "st": te["steady"].to_numpy(bool), "r": r, "i": np.arange(len(r))})
    pc = np.full(len(r), np.nan); score = np.zeros(len(r), bool); n_sync = 0
    for _, g in d.groupby("k", sort=False):
        s = g[g["st"]]
        if len(s) == 0:
            continue
        t0 = float(s["t"].min()); t1 = t0 + sc["calib_s"]
        cal = s[s["t"] <= t1]
        if len(cal) < sc["min_rows"]:
            continue
        later = g[g["t"] > t1]
        if len(later) == 0:
            continue
        n_sync += 1
        off = float(np.median(cal["r"]))
        pc[later["i"].to_numpy()] = np.asarray(p, float)[later["i"].to_numpy()] - off
        score[later["i"].to_numpy()] = True
    if score.sum() < 30:
        return {**tag, "model": model, "status": "NOT_ENOUGH_ROWS"}
    a = reg_metrics(y[score], np.asarray(p, float)[score]); b = reg_metrics(y[score], pc[score])
    return {**tag, "model": model, "status": "RUN", "calib_s": sc["calib_s"], "sessions_synchronised": n_sync,
            "scored_rows": int(score.sum()), "open_loop_rmse_mV": a["rmse"], "open_loop_r2": a["r2"],
            "synchronised_rmse_mV": b["rmse"], "synchronised_r2": b["r2"], "synchronised_bias_mV": b["bias"]}


def fit_volt_fold(popV, lab, protocol, fold, out, ch, device, store):
    """All voltage candidates for one fold: physics (session-weighted and OLS) on training rows, residual ensembles,
    per-fold physics-vs-hybrid choice of the PRIMARY candidate on validation days, metrics + diagnostics on the
    held-out days. The primary candidate itself is chosen once, on the P2 fold's validation days (run P2 first)."""
    import numpy as np, pandas as pd
    vc = CONFIG["volt"]
    tag = {"protocol": protocol, "fold": fold}
    roles = dict(lab)
    role = popV["session"].map(roles).fillna("none").to_numpy()
    tr = popV[role == "train"].iloc[::vc["train_stride"]]
    va = popV[role == "val"].iloc[::vc["train_stride"]]
    te = popV[role == "test"]
    if min(len(tr), len(va), len(te)) < 100:
        store["volt_tasks"].append({**tag, "status": "INSUFFICIENT_ROWS", "train": len(tr), "val": len(va), "test": len(te)})
        return None
    leak = leakage_check(tr, va, te, f"{protocol}/{fold}/voltage_module")
    coef = fit_vphys(tr); coef_ols = fit_vphys(tr, weighted=False)
    rva, rte = predict_vphys(va, coef), predict_vphys(te, coef)
    rtr = predict_vphys(tr, coef)
    yv, y = va["y"].to_numpy(float), te["y"].to_numpy(float)
    bc = bc_medians(tr)
    val = {"M0_physics": date_rmse_soft(va["session"].to_numpy(), yv, rva)}
    val_pooled = {"M0_physics": reg_metrics(yv, rva)["rmse"]}
    pte = {"M0_physics": rte, "M0_physics_OLS": predict_vphys(te, coef_ols)}
    vts = {"M0_physics": VoltTwin(coef, [], "physics", VT_FEATS, bc, "M0_physics")}
    for cn, cd in VOLT_CANDIDATES.items():
        F = cd["feats"]
        Xtr = tr[F].to_numpy(np.float64); Xva = va[F].to_numpy(np.float64)
        ms = [fit_res_hp(f"{protocol}__{fold}__VOLT_{cn}__seed{s}", out, ch, Xtr, rtr, tr["y"].to_numpy(float),
                         tr["session"].to_numpy(), Xva, rva, yv, va["session"].to_numpy(), s, device, vc["hp"], vc["dropout"],
                         cd["hidden"]) for s in vc["seeds"]]
        vt_c = VoltTwin(coef, ms, "hybrid", F, bc, cn)
        pv = vt_c.predict(va, "hybrid")
        val[f"{cn}_hybrid"] = date_rmse_soft(va["session"].to_numpy(), yv, pv)
        val_pooled[f"{cn}_hybrid"] = reg_metrics(yv, pv)["rmse"]
        pte[f"{cn}_hybrid"] = vt_c.predict(te, "hybrid")
        vts[cn] = vt_c
    if protocol == "P2_session_holdout":
        elig = ["M0_physics"] + [f"{k}_hybrid" for k, v in VOLT_CANDIDATES.items() if v["twin_eligible"]]
        best = min(elig, key=lambda k: val[k])
        store["volt_primary"] = {"candidate": best.replace("_hybrid", ""), "chosen_on": "P2 validation days (V4.9 date-voting RMSE)",
                                 "validation_rmse_mV": {k: val[k] for k in elig},
                                 "diagnostic_not_eligible": {f"{k}_hybrid": val[f"{k}_hybrid"] for k, v in VOLT_CANDIDATES.items() if not v["twin_eligible"]}}
    prim = (store.get("volt_primary") or {}).get("candidate")
    if prim is None:
        raise SystemExit("STOP: the primary voltage candidate must be chosen on the P2 fold before any other fold")
    if prim == "M0_physics":
        vt = vts["M0_physics"]; vt.selected = "physics"
    else:
        vt = vts[prim]
        vt.selected = "hybrid" if val[f"{prim}_hybrid"] < val["M0_physics"] else "physics"
    pte["VT_selected"] = pte[f"{prim}_hybrid"] if (prim != "M0_physics" and vt.selected == "hybrid") else pte["M0_physics"]
    rows = []
    for subset, m in (("all_on_load", np.ones(len(te), bool)), ("start_window", te["start_window"].to_numpy(bool)),
                      ("steady", te["steady"].to_numpy(bool))):
        for name, p in pte.items():
            rows.append({**tag, "subset": subset, "model": name, "rows": int(m.sum()), "sessions": int(te.loc[m, "session"].nunique()),
                         **reg_metrics(y[m], p[m])})
    store["volt_metrics"].append(pd.DataFrame(rows))
    diag_models = ["M0_physics", "M0_physics_OLS", "C0_S14_TWIN_hybrid", "VT_selected", "D1_S5_INFORMATION_hybrid"]
    for name in diag_models:
        store["volt_decomp"].append({**tag, "model": name, **error_decomposition(te, y, pte[name])})
        store["volt_sync"].append(sync_metrics(te, y, pte[name], tag, name))
    for name in ("C0_S14_TWIN_hybrid", "VT_selected"):
        store["volt_regime"] += regime_metrics(te, y, pte[name], tag, name)
    jj = te["j"].to_numpy(float)
    for name in ("VT_selected", "C0_S14_TWIN_hybrid"):
        e = pd.DataFrame({"session": te["session"].to_numpy(), "pm": jj * y, "pp": jj * pte[name],
                          "ad": jj * np.abs(pte[name] - y)}).groupby("session").sum()
        sb = (e["pp"] / e["pm"] - 1.0)
        store["volt_energy"].append({**tag, "model": name, "sessions": int(len(e)),
                                     "pooled_bias": float(e["pp"].sum() / e["pm"].sum() - 1.0),
                                     "median_session_bias": float(sb.median()), "median_abs_session_bias": float(sb.abs().median()),
                                     "p90_abs_session_bias": float(sb.abs().quantile(0.9)), "max_abs_session_bias": float(sb.abs().max()),
                                     "pooled_abs_row_error": float(e["ad"].sum() / e["pm"].sum())})
    store["volt_tasks"].append({**tag, "status": "RUN", "train_rows": int(len(tr)), "val_rows": int(len(va)), "test_rows": int(len(te)),
                                "test_sessions": int(te["session"].nunique()), "primary": prim, "selected": vt.selected,
                                **{f"val_dateRMSE_{k}": v for k, v in val.items()}, **{f"val_pooledRMSE_{k}": v for k, v in val_pooled.items()},
                                "physics_coef_stack1": coef[1], "physics_coef_stack2": coef[2],
                                "physics_ols_coef_stack1": coef_ols[1], "physics_ols_coef_stack2": coef_ols[2], **leak})
    if protocol == "P2_session_holdout":
        k = np.random.default_rng(7).choice(len(te), min(200000, len(te)), replace=False)
        store["volt_pred_p2"] = pd.DataFrame({"y": y[k], "pred": pte["VT_selected"][k], "phys": pte["M0_physics"][k],
                                              "c0": pte["C0_S14_TWIN_hybrid"][k],
                                              "start_window": te["start_window"].to_numpy(bool)[k], "stack": te["stack"].to_numpy()[k]})
        store["volt_pred_p2_total_rows"] = {"all": int(len(te)), "start_window": int(te["start_window"].sum())}
    return vt


def decide_volt(store):
    """Gates V (voltage module, open loop) and E (energy for a given current), P2 unseen days; P4 and Lane A reported."""
    import pandas as pd
    g = CONFIG["gates_s14"]
    M = pd.concat(store["volt_metrics"], ignore_index=True) if store["volt_metrics"] else pd.DataFrame()

    def r(subset, prot="P2_session_holdout", model="VT_selected"):
        x = M[(M["protocol"] == prot) & (M["subset"] == subset) & (M["model"] == model)] if len(M) else M
        return x.iloc[0].to_dict() if len(x) else {}
    a, s = r("all_on_load"), r("start_window")
    ok = bool(a and s and a["rmse"] <= g["V_rmse_all_max_mV"] and s["rmse"] <= g["V_rmse_start_max_mV"])
    p4 = M[(M["protocol"] == "P4_leave_year_out") & (M["model"] == "VT_selected")] if len(M) else M
    V = {"status": "PASS" if ok else "FAIL", "thresholds_unchanged_from_S14": {"all_on_load_mV": g["V_rmse_all_max_mV"], "start_window_mV": g["V_rmse_start_max_mV"]},
         "primary": store.get("volt_primary"), "P2_all_on_load": a, "P2_start_window": s,
         "P2_physics_only_all": r("all_on_load", model="M0_physics"), "P2_C0_S14_refit_all": r("all_on_load", model="C0_S14_TWIN_hybrid"),
         "P4_by_fold": p4[["fold", "subset", "rmse", "r2", "bias"]].to_dict("records") if len(p4) else [],
         "selected": next((t["selected"] for t in store["volt_tasks"] if t.get("protocol") == "P2_session_holdout" and t.get("status") == "RUN"), None)}
    E = [x for x in store["volt_energy"] if x["protocol"] == "P2_session_holdout" and x["model"] == "VT_selected"]
    e = E[0] if E else {}
    okE = bool(e) and abs(e["pooled_bias"]) <= g["E_bias_max"] and abs(e["median_session_bias"]) <= g["E_bias_max"]
    return M, V, {"status": "PASS" if okE else "FAIL", "P2": e,
                  "absolute_errors_reported": "median/p90/max |session bias| and pooled |row error| (a small signed bias can hide cancelling errors)",
                  "P4": [x for x in store["volt_energy"] if x["protocol"] == "P4_leave_year_out" and x["model"] == "VT_selected"],
                  "lane_A": [x for x in store["volt_energy"] if x["protocol"] == "A_v49_historical" and x["model"] == "VT_selected"]}


# ---- Lane A: the V4.8/V4.9 historical acquisition-date split (comparability audit only) ----
def lane_a_fold(popV):
    """Roles of the 83 V4.9 dates (embedded table, SHA-verified); dates outside the table are not used."""
    import io, pandas as pd
    text = _V49_SPLIT_OVERRIDE if _V49_SPLIT_OVERRIDE is not None else V49_SPLIT_TABLE
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if _V49_SPLIT_OVERRIDE is None and h != CONFIG["v49_split_table_sha256"]:
        raise SystemExit(f"STOP: embedded V4.9 split table altered (hash {h[:12]})")
    s = pd.read_csv(io.StringIO(text))
    rmap = {"train": "train", "validation": "val", "test": "test"}
    lab = {str(d): rmap[r] for d, r in zip(s["date"], s["split"])}
    have = set(popV["session"].astype(str))
    info = {"table_sha256": h, "dates_in_table": int(len(s)), "dates_found_in_S15_population": int(len(have & set(lab))),
            "test_dates_found": int(sum(1 for d, r in lab.items() if r == "test" and d in have)),
            "v49_exact_test_rows_reference": int(s.loc[s["split"] == "test", "v49_voltage_rows"].sum())}
    return {d: r for d, r in lab.items() if d in have}, info


# =============================================================================
# 3e. A1 - START EVENTS (stack level and system level)
# =============================================================================
def _window_slice(t, t0, a, b):
    """Index range [i0, i1) of sorted times t with a <= t - t0 < b."""
    import numpy as np
    return int(np.searchsorted(t, t0 + a, "left")), int(np.searchsorted(t, t0 + b, "left"))


def centered_rate(x, t, starts, ends, window):
    """d x / d t by a centred difference inside each block (v1.0.1, robust to time-stamp jitter): h = max(window/2,
    block median dt); end points = last row at or before t - h and first row at or after t + h, so the span is always
    >= 2h. Rows within h of a block edge and rows with a missing end point stay missing (counted; never filled)."""
    import numpy as np
    x = np.asarray(x, float); t = np.asarray(t, float)
    out = np.full(len(x), np.nan)
    for a0, b0 in zip(starts, ends):
        tb, xb = t[a0:b0], x[a0:b0]
        n = b0 - a0
        if n < 3:
            continue
        h = max(window / 2.0, float(np.median(np.diff(tb))))
        lo = np.searchsorted(tb, tb - h, "right") - 1
        hi = np.searchsorted(tb, tb + h, "left")
        ok = (lo >= 0) & (hi < n)
        lo_c, hi_c = np.clip(lo, 0, n - 1), np.clip(hi, 0, n - 1)
        span = tb[hi_c] - tb[lo_c]
        ok &= (span > 0) & np.isfinite(xb[hi_c]) & np.isfinite(xb[lo_c])
        out[a0:b0] = np.where(ok, (xb[hi_c] - xb[lo_c]) / np.where(span > 0, span, 1.0), np.nan)
    return out


# =============================================================================
# 3f. SYSTEM (GAS) FRAME, SYSTEM START EVENTS, STORAGE DRIVERS
# =============================================================================
def gas_frame(st, sy):
    """System rows joined with both stacks; dynamic signals and storage drivers computed on the FULL series of every
    file before row selection; system start events; same-day analyser baseline (for the MEASURED H2-in-O2 peaks).
    Returns (g = valid operating rows, system events, analyser baselines, info, sampling table)."""
    import numpy as np, pandas as pd
    c = CONFIG; dy = c["dynamics"]; cs = c["start"]
    keep = ["part_id", "excel_row", "T", "rccd", "cycle_time_s", "s_since", "is_on", "start_event", "input_repaired",
            "u_mV", "flow_an", "flow_cat"] + [k for k in OPTIONAL_STACK_COLS if k in st.columns] + DEFECT_FLAGS
    g = sy.copy()
    for s in (1, 2):
        x = st[st["stack"] == s][keep].rename(columns={k: f"{k}{s}" for k in keep[2:]})
        g = g.merge(x, on=["part_id", "excel_row"], how="left", validate="one_to_one")
    g = g.sort_values(["part_id", "elapsed_s", "excel_row"], kind="mergesort").reset_index(drop=True)
    g["session"] = g["date"]
    g["year"] = g["date"].str[:4].astype(int)
    g["j1"] = g["j1_Acm2"].astype(float); g["j2"] = g["j2_Acm2"].astype(float)
    I1 = np.where(np.isfinite(g["I1_A"].to_numpy(float)), g["I1_A"].to_numpy(float), AREA_CM2 * g["j1"].to_numpy(float))
    I2 = np.where(np.isfinite(g["I2_A"].to_numpy(float)), g["I2_A"].to_numpy(float), AREA_CM2 * g["j2"].to_numpy(float))
    g["I_tot"] = np.clip(I1, 0, None) + np.clip(I2, 0, None)
    # measured electrical stack power (both stacks; 27 cells each; mean cell voltage x current)
    g["P_kW"] = N_CELLS * (g["u_mV1"].to_numpy(float) / 1000.0 * np.clip(I1, 0, None) +
                           g["u_mV2"].to_numpy(float) / 1000.0 * np.clip(I2, 0, None)) / 1000.0
    g["T"] = 0.5 * (g["T1"].to_numpy(float) + g["T2"].to_numpy(float))
    g["rccd1"] = g["rccd1"].astype(float); g["rccd2"] = g["rccd2"].astype(float)
    g["cycle_time_min"] = np.minimum(g["cycle_time_s1"].to_numpy(float), g["cycle_time_s2"].to_numpy(float)) / 60.0
    g["p_cat_sys"] = g["p_cathode_sys_bar"].astype(float); g["p_an_sys"] = g["p_anode_sys_bar"].astype(float)
    g["input_repaired"] = (g["sys_input_repaired"].fillna(False).to_numpy(bool) | _b(g, "input_repaired1") |
                           _b(g, "input_repaired2"))
    t = g["elapsed_s"].to_numpy(float)
    part = g["part_id"].astype(str).to_numpy()
    s0, e0, file_dt = time_blocks(part, t, dy["gap_s"], dy["gap_factor_of_file_dt"])
    g["file_median_dt_s"] = file_dt
    SAMP = (g.assign(_dt=file_dt).groupby("session").agg(rows=("_dt", "size"), median_dt_s=("_dt", "median"),
                                                         files=("part_id", "nunique")).reset_index())
    SAMP["blocks"] = SAMP["session"].map(pd.Series(g["session"].to_numpy()[s0]).value_counts())
    jsum = np.nan_to_num(g["j1"].to_numpy(float), nan=0.0) + np.nan_to_num(g["j2"].to_numpy(float), nan=0.0)
    g["jsum_lpf30"] = lpf_delay(jsum, t, s0, e0, dy["history_tau_s"][0], 0)
    g["jsum_lpf300"] = lpf_delay(jsum, t, s0, e0, dy["history_tau_s"][1], 0)
    g["jsum_dev60"] = jsum - lpf_delay(jsum, t, s0, e0, dy["deviation_tau_s"], 0)
    ideal = np.nan_to_num(g["ideal_h2_m3h"].to_numpy(float), nan=0.0)
    for k, (tau, dl) in enumerate(dyn_grid()):
        g[f"F_{k}"] = lpf_delay(ideal, t, s0, e0, tau, dl).astype("float32")
    # ---- A3 storage drivers: D = c * d(p_abs / T_gas)/dt  (Nm3/h per m3 of gas volume) ----
    TK_stack = g["T"].to_numpy(float) + 273.15
    for gas in ("h2", "o2"):
        pabs = g[PRESSURE_OF[gas]].to_numpy(float) + c["p_atm_bar"]
        for k, (w, mode) in enumerate(storage_grid()):
            TK = TK_stack if mode == "stack_outlet" else np.full(len(g), 298.15)
            g[f"D_{gas}_{k}"] = (STORAGE_C * centered_rate(pabs / TK, t, s0, e0, w)).astype("float32")
    # ---- pressure rates for the meter-QC rule (D2) ----
    qw = c["meter_qc"]["rate_window_s"]
    g["dpdt_cat_bar_s"] = centered_rate(g["p_cat_sys"].to_numpy(float), t, s0, e0, qw)
    g["dpdt_an_bar_s"] = centered_rate(g["p_an_sys"].to_numpy(float), t, s0, e0, qw)
    # ---- validity of operating rows (Step 5) ----
    defect = np.zeros(len(g), bool)
    for s in (1, 2):
        for f in DEFECT_FLAGS:
            defect |= _b(g, f"{f}{s}")
    j1, j2, T = g["j1"].to_numpy(float), g["j2"].to_numpy(float), g["T"].to_numpy(float)
    ok = (np.isfinite(j1) & np.isfinite(j2) & (j1 >= c["min_j_A_cm2"]) & (j2 >= c["min_j_A_cm2"]) &
          (j1 <= c["max_j_A_cm2"]) & (j2 <= c["max_j_A_cm2"]) & np.isfinite(T) & (T >= 0) & (T <= 100) & ~defect)
    for f in GAS_ALL_FEATS + ["ideal_h2_m3h", "ideal_o2_m3h", "I_tot"]:
        ok &= np.isfinite(g[f].to_numpy(float))
    ok &= g["ideal_o2_m3h"].to_numpy(float) > 0
    ok_step5 = ok.copy()
    dcols = [f"D_{gas}_{k}" for gas in ("h2", "o2") for k in range(len(storage_grid()))]
    dcov = [{"column": f, "gas": f.split("_")[1], "grid_index": int(f.split("_")[2]),
             "deriv_window_s": storage_grid()[int(f.split("_")[2])][0], "gas_T_mode": storage_grid()[int(f.split("_")[2])][1],
             "step5_valid_rows": int(ok_step5.sum()),
             "missing_on_step5_valid_rows": int((ok_step5 & ~np.isfinite(g[f].to_numpy(float))).sum())} for f in dcols]
    for f in dcols:
        ok &= np.isfinite(g[f].to_numpy(float))
    g["valid_operating"] = ok
    g["steady"] = (g["s_since1"].to_numpy(float) >= c["settle_after_state_change_s"]) & \
        (g["s_since2"].to_numpy(float) >= c["settle_after_state_change_s"])
    on1, on2 = _b(g, "is_on1"), _b(g, "is_on2")
    g["both_off"] = (~on1) & (~on2) & g["is_on1"].notna().to_numpy() & g["is_on2"].notna().to_numpy()
    # ---- same-day analyser baseline (Step 5; used only to report MEASURED peaks) ----
    bc = c["baseline"]
    hx = g["h2_in_o2_molpct"].to_numpy(float)
    offs = g["both_off"].to_numpy(bool) & np.isfinite(hx) & \
        (g["s_since1"].to_numpy(float) >= bc["min_off_settled_s"]) & (g["s_since2"].to_numpy(float) >= bc["min_off_settled_s"])
    B = (pd.DataFrame({"session": g["session"].to_numpy()[offs], "x": hx[offs]}).groupby("session")["x"]
         .agg(rows="size", baseline_molpct="median").reset_index())
    B = B[B["rows"] >= bc["min_rows"]].copy()
    B["censored_at_analyser_floor"] = B["baseline_molpct"] <= bc["analyser_floor_molpct"]
    B["baseline_used_molpct"] = B["baseline_molpct"].where(~B["censored_at_analyser_floor"])
    bmap = dict(zip(B["session"], B["baseline_used_molpct"]))
    cmap = dict(zip(B["session"], B["censored_at_analyser_floor"]))
    # ---- system start events: both stacks off -> any stack on (debounced Step-1 states), per file ----
    son = on1 | on2
    prev = np.r_[False, son[:-1]]
    newpart = np.r_[True, part[1:] != part[:-1]]
    prev[newpart] = False
    sstart = son & ~prev
    sstop = (~son) & np.r_[False, son[:-1]] & ~newpart
    ev = []
    st1, st2 = _b(g, "start_event1"), _b(g, "start_event2")
    qcarr = {gas: np.any([_b(g, f) for f in QC_FLAGS[gas]], axis=0) for gas in ("h2", "o2")}
    pc_all, pa_all = g["p_cat_sys"].to_numpy(float), g["p_an_sys"].to_numpy(float)
    sess = g["session"].to_numpy(); yr = g["year"].to_numpy()
    tol = cs["sync_tolerance_s"]
    starts_by_part = pd.Series(np.flatnonzero(sstart)).groupby(part[np.flatnonzero(sstart)]) if sstart.any() else []
    for p, ii in starts_by_part:
        idx = np.flatnonzero(part == p)
        tp = t[idx]
        for i in ii.to_numpy():
            prev_stops = idx[(tp < t[i]) & sstop[idx]]
            if newpart[i]:
                kind, off = "START_AT_FILE_BEGIN", np.nan
            elif len(prev_stops):
                kind, off = "OBSERVED_IN_FILE", t[i] - t[prev_stops[-1]]
            else:
                kind, off = "PARTLY_OBSERVED", np.nan
            w0, w1 = _window_slice(tp, t[i], -tol, tol + 1e-9)
            win_tol = idx[w0:w1]
            s1_start, s2_start = bool(st1[win_tol].any()), bool(st2[win_tol].any())
            a0, a1 = _window_slice(tp, t[i], 0.0, cs["window_s"])
            win = idx[a0:a1]
            k0, k1 = _window_slice(tp, t[i], 0.0, cs["peak_window_s"])
            hxw = hx[idx[k0:k1]]
            kW = int(np.searchsorted(tp, t[i] + cs["window_s"], "left"))
            base = bmap.get(sess[i], np.nan)
            peak = float(np.nanmax(hxw)) if np.isfinite(hxw).any() else np.nan
            fd = float(file_dt[i]) if np.isfinite(file_dt[i]) else 2.0
            ev.append({
                "sys_event_id": f"SYS-{p}-{int(round(t[i]))}", "part_id": p, "session": sess[i], "year": int(yr[i]),
                "elapsed_s_start": t[i], "off_kind": kind, "off_time_s": off,
                "synchronous_start": bool(s1_start and s2_start), "stack1_started": s1_start, "stack2_started": s2_start,
                "T_start_C": float(T[i]) if np.isfinite(T[i]) else np.nan,
                "cold_start": bool(np.isfinite(T[i]) and T[i] < cs["cold_below_C"]),
                "p_cat_sys_start_bar": pc_all[i], "p_an_sys_start_bar": pa_all[i],
                "p_cat_sys_after_window_bar": pc_all[idx[kW]] if kW < len(idx) else np.nan,
                "p_an_sys_after_window_bar": pa_all[idx[kW]] if kW < len(idx) else np.nan,
                "valid_gas_rows_in_window": int(ok[win].sum()),
                "gas_window_coverage": float(min(1.0, ok[win].sum() * fd / cs["window_s"])),
                "file_median_dt_s": fd, "coarse_file": bool(fd > cs["coarse_file_dt_s"]),
                "analyser_rows_in_peak_window": int(np.isfinite(hxw).sum()),
                "h2_in_o2_peak_raw_molpct": peak, "analyser_baseline_molpct": base,
                "analyser_baseline_censored_at_floor": bool(cmap.get(sess[i], False)),
                "h2_in_o2_peak_baseline_corrected_molpct": peak - base if np.isfinite(peak) and np.isfinite(base) else np.nan,
                "h2_in_o2_peak_ge_2molpct_raw": bool(np.isfinite(peak) and peak >= cs["h2_alarm_info_molpct"]),
                "h2_qc_flag_in_window": bool(qcarr["h2"][win].any()), "o2_qc_flag_in_window": bool(qcarr["o2"][win].any())})
    SE = pd.DataFrame(ev)
    SP = _stop_events(g, part, t, file_dt, son, sstart, sstop)
    if len(SE):
        SE["start_window_eligible"] = (SE["off_kind"] != "START_AT_FILE_BEGIN") & SE["synchronous_start"] & \
            (SE["gas_window_coverage"] >= cs["min_window_coverage"])
    # ---- map every row to its latest system start (same file) ----
    g["sys_event_id"] = None
    g["t_since_sys_start_s"] = np.nan
    if len(SE):
        for p, grp_ in SE.groupby("part_id"):
            m = part == p
            tt = t[m]
            e_t = grp_["elapsed_s_start"].to_numpy(float)
            k = np.searchsorted(e_t, tt, "right") - 1
            has = k >= 0
            ids = np.full(m.sum(), None, dtype=object)
            ids[has] = grp_["sys_event_id"].to_numpy()[k[has]]
            ts = np.full(m.sum(), np.nan)
            ts[has] = tt[has] - e_t[k[has]]
            g.loc[m, "sys_event_id"] = ids
            g.loc[m, "t_since_sys_start_s"] = ts
        elig = dict(zip(SE["sys_event_id"], SE["start_window_eligible"]))
        g["sys_event_eligible"] = g["sys_event_id"].map(elig).eq(True).to_numpy(bool)
    else:
        g["sys_event_eligible"] = False
    g["in_any_start_window"] = (g["t_since_sys_start_s"].to_numpy(float) < cs["window_s"]) & son
    g["start_window"] = g["sys_event_eligible"].to_numpy(bool) & g["in_any_start_window"].to_numpy(bool)
    info = {"rows_valid_operating_step5": int(ok_step5.sum()), "rows_valid_operating": int(ok.sum()),
            "rows_excluded_storage_driver_missing_block_edge_or_pressure": int((ok_step5 & ~ok).sum()),
            "storage_driver_coverage": dcov,
            "blocks": int(len(s0)), "system_start_events": int(len(SE)), "system_stop_events": int(len(SP)),
            "grid_flow": [{"index": k, "tau_s": a, "delay_s": b} for k, (a, b) in enumerate(dyn_grid())],
            "grid_storage": [{"index": k, "window_s": a, "gas_T_mode": b} for k, (a, b) in enumerate(storage_grid())]}
    gcols = ["part_id", "excel_row", "session", "year", "elapsed_s", "steady", "start_window", "in_any_start_window",
             "sys_event_id",
             "t_since_sys_start_s", "input_repaired", "j1", "j2", "T", "rccd1", "rccd2", "cycle_time_min", "p_cat_sys",
             "p_an_sys", "I_tot", "ideal_h2_m3h", "ideal_o2_m3h", "h2_out_m3h", "o2_out_m3h", "jsum_lpf30",
             "jsum_lpf300", "jsum_dev60", "file_median_dt_s", "dpdt_cat_bar_s", "dpdt_an_bar_s", "P_kW", "u_mV1", "u_mV2", "flow_an1", "flow_an2", "flow_cat1", "flow_cat2",
             "cond_anode_uScm", "cond_cathode_uScm"] + [f"{k}{s_}" for k in OPTIONAL_STACK_COLS for s_ in (1, 2) if f"{k}{s_}" in g.columns] + \
        sorted(set(QC_FLAGS["h2"]) | set(QC_FLAGS["o2"])) + [f"F_{k}" for k in range(len(dyn_grid()))] + dcols
    G = g.loc[ok, gcols].reset_index(drop=True)
    for f in sorted(set(QC_FLAGS["h2"]) | set(QC_FLAGS["o2"])):
        G[f] = G[f].fillna(False).astype(bool)
    return G, SE, SP, B, info, SAMP


def _stop_events(g, part, t, file_dt, son, sstart, sstop):
    """B0 raw material: every system stop (any stack on -> both off) with the off period that follows it inside the
    same file (until the next system start, or the file end = incomplete). Pressures / temperatures at the stop and
    at the end of the off period, and the gas the meters actually registered while both stacks were off."""
    import numpy as np, pandas as pd
    pc, pa = g["p_cat_sys"].to_numpy(float), g["p_an_sys"].to_numpy(float)
    T = g["T"].to_numpy(float)
    yh, yo = g["h2_out_m3h"].to_numpy(float), g["o2_out_m3h"].to_numpy(float)
    ih = np.nan_to_num(g["ideal_h2_m3h"].to_numpy(float), nan=0.0)
    io = np.nan_to_num(g["ideal_o2_m3h"].to_numpy(float), nan=0.0)
    sess = g["session"].to_numpy(); yr = g["year"].to_numpy()
    rows = []
    stops = np.flatnonzero(sstop)
    starts = np.flatnonzero(sstart)
    part_end = {p: i for i, p in enumerate(part)}           # last index of every part
    for i in stops:
        k = i - 1                                           # last on row
        p = part[i]
        nxt = starts[(starts > i) & (part[starts] == p)] if len(starts) else np.array([], int)
        complete = len(nxt) > 0
        end = int(nxt[0]) if complete else part_end[p]      # next start row (excluded) or last row (included)
        off = np.arange(i, end if complete else end + 1)
        if len(off) == 0:
            continue
        fd = float(file_dt[i]) if np.isfinite(file_dt[i]) else 2.0
        dt_ = np.diff(np.r_[t[off], t[off[-1]] + fd])
        dt_ = np.clip(dt_, 0, 3 * fd)
        fin_h, fin_o = np.isfinite(yh[off]), np.isfinite(yo[off])
        e_row = end if complete else end
        rows.append({
            "stop_id": f"STOP-{p}-{int(round(t[i]))}", "part_id": p, "session": sess[i], "year": int(yr[i]),
            "elapsed_s_stop": t[i], "off_period_complete_in_file": complete,
            "off_duration_s": float(t[e_row] - t[k]), "off_rows": int(len(off)), "file_median_dt_s": fd,
            "p_cat_stop_bar": pc[k], "p_an_stop_bar": pa[k], "T_stop_C": T[k],
            "p_cat_end_bar": pc[e_row], "p_an_end_bar": pa[e_row], "T_end_C": T[e_row],
            "p_cat_min_off_bar": float(np.nanmin(pc[off])) if np.isfinite(pc[off]).any() else np.nan,
            "h2_meter_coverage_off": float(fin_h.mean()), "o2_meter_coverage_off": float(fin_o.mean()),
            "h2_metered_off_Nm3": float(np.nansum(yh[off] * dt_) / 3600.0),
            "o2_metered_off_Nm3": float(np.nansum(yo[off] * dt_) / 3600.0),
            "h2_ideal_off_Nm3": float(np.sum(ih[off] * dt_) / 3600.0),
            "o2_ideal_off_Nm3": float(np.sum(io[off] * dt_) / 3600.0),
            "h2_meter_median_off_m3h": float(np.nanmedian(yh[off])) if fin_h.any() else np.nan,
            "o2_meter_median_off_m3h": float(np.nanmedian(yo[off])) if fin_o.any() else np.nan})
    return pd.DataFrame(rows)


def gas_target_population(G, target):
    """Rows usable for one gas target (finite label >= 0) with two meter-QC rules:
    qc_valid       (v1.0.1, used): session meter health from steady rows outside start windows with constant pressure
                   (flagged fraction <= 5 %); inside start windows or while pressure changes, row flags of healthy
                   sessions are ignored (they are Faraday-relative and fire when gas is stored); elsewhere they apply.
    qc_valid_step5 (Step-5 rule, sensitivity only): no row flag.
    Returns (population, report, session meter-health table)."""
    import numpy as np, pandas as pd
    q = CONFIG["meter_qc"]
    y = G[GAS_TARGET_COL[target]].to_numpy(float)
    lab = np.isfinite(y) & (y >= 0)
    flag = np.zeros(len(G), bool)
    for f in QC_FLAGS[target]:
        flag |= G[f].to_numpy(bool)
    d = G[lab].copy()
    d["y"] = y[lab]
    fl = flag[lab]
    rate = np.fmax(np.abs(d["dpdt_cat_bar_s"].to_numpy(float)), np.abs(d["dpdt_an_bar_s"].to_numpy(float)))
    p_changing = ~(rate <= q["pressure_rate_exempt_bar_s"])            # unknown rate counts as changing (no flag use)
    sw_any = d["in_any_start_window"].to_numpy(bool) | p_changing      # rows where Faraday-relative flags are not valid
    st_rows = d["steady"].to_numpy(bool) & ~sw_any
    st_any = d["steady"].to_numpy(bool) & ~d["in_any_start_window"].to_numpy(bool)
    sess = d["session"].to_numpy()
    HA = pd.DataFrame({"session": sess[st_rows], "f": fl[st_rows]}).groupby("session")["f"].agg(["size", "mean"])
    HB = pd.DataFrame({"session": sess[st_any], "f": fl[st_any]}).groupby("session")["f"].agg(["size", "mean"])
    allS = pd.DataFrame({"session": sorted(d["session"].unique())})
    nA = allS["session"].map(HA["size"]).fillna(0).astype(int); fA = allS["session"].map(HA["mean"])
    nB = allS["session"].map(HB["size"]).fillna(0).astype(int); fB = allS["session"].map(HB["mean"])
    useA = nA >= q["min_steady_rows"]
    # basis A: steady, outside start windows, constant pressure; fallback B (pressure noisy): steady outside windows
    allS["health_basis"] = np.where(useA, "steady_outside_windows_constant_pressure", "steady_outside_windows_fallback")
    allS["steady_rows_outside_start_windows"] = np.where(useA, nA, nB)
    allS["flagged_fraction"] = np.where(useA, fA, fB)
    allS["meter_healthy"] = (allS["steady_rows_outside_start_windows"] >= q["min_steady_rows"]) & \
        (allS["flagged_fraction"].fillna(1.0) <= q["session_flag_max_fraction"])
    allS["target"] = target
    healthy = d["session"].map(dict(zip(allS["session"], allS["meter_healthy"]))).fillna(False).to_numpy(bool)
    d["session_meter_healthy"] = healthy
    d["qc_valid"] = healthy & (sw_any | ~fl)
    d["qc_valid_step5"] = ~fl
    d["pressure_changing"] = p_changing
    rep_ = {"valid_operating_rows": int(len(G)), "label_rows": int(lab.sum()), "row_flagged": int(fl.sum()),
            "rows_pressure_changing": int(p_changing.sum()),
            "row_flagged_inside_start_windows_or_pressure_change": int((fl & sw_any).sum()),
            "sessions": int(d["session"].nunique()), "sessions_meter_healthy": int(allS["meter_healthy"].sum()),
            "rows_qc_valid": int(d["qc_valid"].sum()), "rows_qc_valid_step5_rule": int(d["qc_valid_step5"].sum()),
            "start_window_rows": int(d["start_window"].sum()),
            "start_window_rows_qc_valid": int((d["start_window"] & d["qc_valid"]).sum()),
            "start_window_rows_qc_valid_step5_rule": int((d["start_window"] & d["qc_valid_step5"]).sum())}
    return d.reset_index(drop=True), rep_, allS


# =============================================================================
# 4. SPLITS
# =============================================================================
def lane_b_folds(d_s3, rng):
    """Date-level folds generated exactly as in Steps 3-5 (same seed, same session list -> same folds)."""
    c = CONFIG
    sess = d_s3.groupby("session")["year"].first().reset_index().sort_values("session").reset_index(drop=True)
    u = rng.random(len(d_s3))                   # Step 3's P1 draw (also keeps P2-P4 identical to Step 3)
    folds = [("P1_random_rows", "all", None)]
    lab = split_groups(sess, c["p2_fractions"], rng)
    folds.append(("P2_session_holdout", "all", lab))
    tr = sess[sess["year"] <= c["chronological_train_max_year"]].sort_values("session")
    nval = max(1, int(round(c["val_fraction_of_train_groups"] * len(tr))))
    lab = {s: ("val" if i >= len(tr) - nval else "train") for i, s in enumerate(tr["session"])}
    lab.update({s: "test" for s in sess[sess["year"] > c["chronological_train_max_year"]]["session"]})
    folds.append(("P3_chronological", "all", lab))
    for y in c["years"]:
        if (sess["year"] == y).sum() == 0:
            continue
        rest = sess[sess["year"] != y]
        lab = split_groups(rest, [1 - c["val_fraction_of_train_groups"], c["val_fraction_of_train_groups"], 0.0], rng)
        lab = {k: ("val" if v == "val" else "train") for k, v in lab.items()}
        lab.update({s: "test" for s in sess[sess["year"] == y]["session"]})
        folds.append(("P4_leave_year_out", f"test_{y}", lab))
    # all folds are GENERATED (identical random sequence to Steps 3-5); only protocols_run are used
    return [f for f in folds if f[0] in c["protocols_run"]], u


def leakage_check(tr, va, te, tag, grouped=True):
    a, b, c_ = set(tr["session"]), set(va["session"]), set(te["session"])
    if grouped and ((a & c_) or (b & c_) or (a & b)):
        raise SystemExit(f"STOP: leakage - sessions shared between roles in {tag}")
    return {"train_sessions": len(a), "val_sessions": len(b), "test_sessions": len(c_),
            "session_overlap_train_test": len(a & c_), "grouped": grouped}

# =============================================================================
# 6. NETWORKS AND A RESUMABLE TRAINER
# =============================================================================
def make_mlp(n_in):
    import torch.nn as nn
    acts = {"mish": nn.Mish, "silu": nn.SiLU}
    layers, prev = [], n_in
    for h, a in zip(CONFIG["s3_hp"]["hidden"], CONFIG["s3_hp"]["activations"]):
        layers += [nn.Linear(prev, h), acts[a]()]
        prev = h
    layers.append(nn.Linear(prev, 1))
    return nn.Sequential(*layers)


def net_gas(n_in, residual, dropout):
    """V4.9 GasNet: (in [+ref]) -> 64 SiLU -> dropout -> 32 SiLU -> 1; residual output = ref + r (zero-init)."""
    import torch, torch.nn as nn

    class GasNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.residual = residual
            self.model = nn.Sequential(nn.Linear(n_in + (1 if residual else 0), 64), nn.SiLU(), nn.Dropout(dropout),
                                       nn.Linear(64, 32), nn.SiLU(), nn.Linear(32, 1))
            if residual:
                nn.init.zeros_(self.model[-1].weight); nn.init.zeros_(self.model[-1].bias)

        def forward(self, x, ref):
            if self.residual:
                return ref + self.model(torch.cat((x, ref[:, None]), dim=1)).flatten()
            return self.model(x).flatten()
    return GasNet()


class _Interrupt(Exception):
    """Raised only by the self-test to simulate a crash after a given epoch."""


def predict_std(net, X, R, bs=65536):
    import torch
    out = []
    net.eval()
    with torch.no_grad():
        for k in range(0, len(X), bs):
            out.append(net(X[k:k + bs], R[k:k + bs]).detach().cpu())
    return torch.cat(out).numpy().astype(float)


def train_net(factory, data, hp, seed, device, ckpt_dir: Path, run_hash: str, val_score, interrupt_after=None):
    """Mini-batch training with early stopping on a validation score. A RESUME.pt is written after every epoch
    (model, optimiser, scheduler, RNG states); it is reused only if its run hash matches."""
    import numpy as np, torch
    torch.manual_seed(seed); np.random.seed(seed)
    net = factory().to(device)
    if hp["opt"] == "adamw":
        opt = torch.optim.AdamW(net.parameters(), lr=hp["lr"], weight_decay=hp["weight_decay"])
    else:
        opt = torch.optim.Adam(net.parameters(), lr=hp["lr"], eps=hp.get("eps", 1e-8), weight_decay=hp["weight_decay"])
    sched = (torch.optim.lr_scheduler.ReduceLROnPlateau(opt, factor=0.5, patience=hp["lr_decay_patience"])
             if hp.get("lr_decay_patience") else None)
    Xt = torch.as_tensor(data["Xtr"], device=device); Rt = torch.as_tensor(data["Rtr"], device=device)
    yt = torch.as_tensor(data["ytr"], device=device)
    wt = torch.as_tensor(data["wtr"], device=device) if data.get("wtr") is not None else None
    Xv = torch.as_tensor(data["Xva"], device=device); Rv = torch.as_tensor(data["Rva"], device=device)
    g = torch.Generator(device="cpu").manual_seed(seed)
    ep0, best, best_state, bad, hist = 0, float("inf"), None, 0, []
    resume = ckpt_dir / "RESUME.pt"
    if resume.is_file():
        s = torch.load(resume, map_location="cpu", weights_only=True)
        if s.get("run_hash") != run_hash:
            raise SystemExit(f"STOP: incompatible resume checkpoint {resume} (delete it or use a new run folder)")
        net.load_state_dict(s["net"]); opt.load_state_dict(s["opt"])
        if sched is not None and s.get("sched") is not None:
            sched.load_state_dict(s["sched"])
        g.set_state(s["gen"]); torch.set_rng_state(s["rng"])
        if device.type == "cuda" and s.get("cuda_rng") is not None:
            torch.cuda.set_rng_state(s["cuda_rng"])
        ep0, best, best_state, bad, hist = s["epoch"], s["best"], s["best_state"], s["bad"], s["hist"]
    n, bs = len(Xt), hp["batch"]
    for ep in range(ep0, hp["max_epochs"]):
        if bad >= hp["patience"]:
            break
        net.train()
        perm = torch.randperm(n, generator=g).to(device)
        tot_t = torch.zeros((), device=device)          # accumulated on device: no GPU sync per mini-batch
        for k in range(0, n, bs):
            ii = perm[k:k + bs]
            opt.zero_grad()
            out = net(Xt[ii], Rt[ii])
            if hp["loss"] == "smoothl1":
                l = torch.nn.functional.smooth_l1_loss(out, yt[ii], beta=hp["beta"], reduction="none")
                loss = (l * wt[ii]).mean() if wt is not None else l.mean()
            else:
                loss = torch.mean((out - yt[ii]) ** 2)
            loss.backward()
            if hp.get("clip"):
                torch.nn.utils.clip_grad_norm_(net.parameters(), hp["clip"])
            opt.step()
            tot_t += loss.detach() * len(ii)
        tot = float(tot_t)
        vl = float(val_score(predict_std(net, Xv, Rv)))
        if not math.isfinite(vl) or not math.isfinite(tot):
            raise SystemExit(f"STOP: non-finite loss in {ckpt_dir.name}")
        if sched is not None:
            sched.step(vl)
        hist.append({"epoch": ep + 1, "train_loss": tot / n, "val_score": vl, "lr": float(opt.param_groups[0]["lr"])})
        if vl < best - hp["min_delta"]:
            best, bad = vl, 0
            best_state = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
        st = {"run_hash": run_hash, "net": net.state_dict(), "opt": opt.state_dict(),
              "sched": sched.state_dict() if sched is not None else None, "gen": g.get_state(),
              "rng": torch.get_rng_state(), "cuda_rng": torch.cuda.get_rng_state() if device.type == "cuda" else None,
              "epoch": ep + 1, "best": best, "best_state": best_state, "bad": bad, "hist": hist}
        torch.save(st, str(resume) + ".tmp"); os.replace(str(resume) + ".tmp", resume)
        if interrupt_after is not None and ep + 1 == interrupt_after:
            raise _Interrupt()
    if best_state is None:
        raise SystemExit(f"STOP: no completed epoch in {ckpt_dir.name}")
    net.load_state_dict(best_state)
    return net, hist


# =============================================================================


# =============================================================================
# 6c. GAS REFERENCES (train rows only) AND THE GAS HYBRID G5 (Step 6, unchanged)
# =============================================================================
def _scaler(X):
    import numpy as np
    mu = X.mean(0); sd = X.std(0); sd[sd < 1e-9] = 1.0
    return mu, sd


def _session_w(tr):
    import numpy as np
    w = 1.0 / tr.groupby("session")["session"].transform("size").to_numpy(float)
    return w / w.mean()


def _wrmse(y, p, w):
    import numpy as np
    return float(np.sqrt(np.sum(w * (y - p) ** 2) / np.sum(w)))


def _meter_factor(tr, y, base):
    import numpy as np, pandas as pd
    ok = np.isfinite(base) & (base > 1e-6)
    r = pd.DataFrame({"s": tr["session"].to_numpy()[ok], "r": y[ok] / base[ok]})
    return float(r.groupby("s")["r"].median().median()) if len(r) else float("nan")


def fit_gas_reference(tr, target, kind):
    """Train-only physical references for H2 / O2 meter readings (system level, both stacks).
    static : y = alpha * F                     (alpha = median of session medians; NOT a Faradaic efficiency)
    dynamic: y = alpha * lag(F; tau, delay)    (Step 5; grid on train rows)
    storage: y = alpha * F - beta * D_k        (A3 ideal-gas storage; alpha, beta >= 0 by session-weighted least
             squares; V = beta / alpha = effective gas volume in m3; derivative window and gas-temperature
             assumption k chosen by train RMSE)."""
    import numpy as np
    from scipy.optimize import lsq_linear
    y = tr["y"].to_numpy(float); w = _session_w(tr)
    cfac = 1.0 if target == "h2" else 0.5
    F = tr[f"ideal_{target}_m3h"].to_numpy(float)
    if kind == "static":
        a = _meter_factor(tr, y, F)
        if not (np.isfinite(a) and 0 < a < 100):
            raise SystemExit(f"STOP: invalid train-only meter factor for {target}: {a}")
        return {"kind": "faraday_static", "alpha": a, "is_NOT_faradaic_efficiency": True}
    if kind == "dynamic":
        best, scores = None, []
        for k, (tau, dl) in enumerate(dyn_grid()):
            base = tr[f"F_{k}"].to_numpy(float) * cfac
            a = _meter_factor(tr, y, base)
            if not np.isfinite(a):
                continue
            r = _wrmse(y, a * base, w)
            scores.append({"index": k, "tau_s": tau, "delay_s": dl, "alpha": a, "train_rmse": r})
            if best is None or r < best["train_rmse"] - 1e-12:
                best = scores[-1]
        return {"kind": "faraday_dynamic", **best, "grid_scores": scores, "is_NOT_faradaic_efficiency": True}
    if kind == "storage":
        lo_v, hi_v = CONFIG["storage"]["plausible_volume_m3"]
        sw = np.sqrt(w)
        best, scores = None, []
        for k, (win, mode) in enumerate(storage_grid()):
            D = tr[f"D_{target}_{k}"].to_numpy(float)
            A = np.column_stack([F, -D]) * sw[:, None]
            fit = lsq_linear(A, y * sw, bounds=([1e-6, 0.0], [100.0, np.inf]))
            a, b = float(fit.x[0]), float(fit.x[1])
            r = _wrmse(y, a * F - b * D, w)
            V = b / a
            scores.append({"index": k, "deriv_window_s": win, "gas_T_mode": mode, "alpha": a, "beta": b,
                           "V_m3": V, "V_plausible": bool(lo_v <= V <= hi_v), "train_rmse": r,
                           "D_train_sd": float(np.std(D)), "D_train_abs_p99": float(np.quantile(np.abs(D), 0.99))})
            if best is None or r < best["train_rmse"] - 1e-12:
                best = scores[-1]
        return {"kind": "faraday_storage", **best, "grid_scores": scores, "is_NOT_faradaic_efficiency": True,
                "volume_is_effective_not_measured": True}
    raise ValueError(kind)


def predict_gas_reference(df, target, ref):
    import numpy as np
    cfac = 1.0 if target == "h2" else 0.5
    k = ref["kind"]
    if k == "faraday_static":
        return df[f"ideal_{target}_m3h"].to_numpy(float) * ref["alpha"]
    if k == "faraday_dynamic":
        return df[f"F_{ref['index']}"].to_numpy(float) * cfac * ref["alpha"]
    if k == "faraday_storage":
        return ref["alpha"] * df[f"ideal_{target}_m3h"].to_numpy(float) - \
            ref["beta"] * df[f"D_{target}_{ref['index']}"].to_numpy(float)
    raise ValueError(k)


class GasModel:
    def __init__(self, name, net, mu, sd, feats, ref, target, tmu, tsd, device):
        self.name, self.net, self.mu, self.sd, self.feats, self.ref, self.target = name, net, mu, sd, feats, ref, target
        self.tmu, self.tsd, self.device = tmu, tsd, device

    def ref_std(self, df):
        import numpy as np
        return ((predict_gas_reference(df, self.target, self.ref) - self.tmu) / self.tsd).astype(np.float32)

    def predict(self, df):
        import numpy as np, torch
        X = ((df[self.feats].to_numpy(np.float64) - self.mu) / self.sd).astype(np.float32)
        z = predict_std(self.net, torch.as_tensor(X, device=self.device),
                        torch.as_tensor(self.ref_std(df), device=self.device))
        return np.maximum(z * self.tsd + self.tmu, 0.0)


def fit_gas(name, target, tr, va, refs, seed, device, rdir, ch):
    """Step-5 GasNet residual model on a physical reference (identity target transform for production)."""
    import numpy as np
    fset, residual, rkind = GAS_MODEL_SPEC[name]
    feats = GAS_FEATS[fset]
    ref = refs[rkind]
    Xtr = tr[feats].to_numpy(np.float64); Xva = va[feats].to_numpy(np.float64)
    mu, sd = _scaler(Xtr)
    ztr = tr["y"].to_numpy(float)
    tmu, tsd = float(ztr.mean()), max(float(ztr.std()), 1e-6)
    m = GasModel(name, None, mu, sd, feats, ref, target, tmu, tsd, device)
    n_s = tr.groupby("session")["session"].transform("size").to_numpy(float)
    w = 1.0 / np.sqrt(n_s); w = (w / w.mean()).astype(np.float32)
    data = {"Xtr": ((Xtr - mu) / sd).astype(np.float32), "Rtr": m.ref_std(tr), "ytr": ((ztr - tmu) / tsd).astype(np.float32),
            "wtr": w, "Xva": ((Xva - mu) / sd).astype(np.float32), "Rva": m.ref_std(va)}
    yva = va["y"].to_numpy(float); sva = va["session"].to_numpy()
    net, hist = train_net(lambda: net_gas(len(feats), residual, CONFIG["gas_dropout"][target]), data, CONFIG["gas_hp"],
                          seed, device, rdir, ch, lambda p: date_rmse_soft(sva, yva, np.maximum(p * tsd + tmu, 0.0)))
    m.net = net
    return m, hist, {"mu": mu.tolist(), "sd": sd.tolist(), "target_mean": tmu, "target_sd": tsd, "reference": rkind}


# =============================================================================
# 7. SESSION-PAIRED BOOTSTRAP (Step 5)
# =============================================================================
def paired_session_ci(sessions, y, pa, pb, mask, rng, nb):
    """RMSE(a) - RMSE(b) with sessions as resampling units (pooled RMSE in each replicate)."""
    import numpy as np, pandas as pd
    if mask.sum() == 0:
        return None
    d = pd.DataFrame({"s": np.asarray(sessions)[mask], "ea": (pa - y)[mask] ** 2, "eb": (pb - y)[mask] ** 2})
    g = d.groupby("s").agg(n=("ea", "size"), sa=("ea", "sum"), sb=("eb", "sum"))
    n, sa, sb = g["n"].to_numpy(float), g["sa"].to_numpy(float), g["sb"].to_numpy(float)
    obs = math.sqrt(sa.sum() / n.sum()) - math.sqrt(sb.sum() / n.sum())
    k = len(n)
    if k < 2:
        return {"diff": obs, "ci95": [float("nan"), float("nan")], "sessions": k, "frac_sessions_a_better": float("nan")}
    idx = rng.integers(0, k, size=(nb, k))
    N = n[idx].sum(1)
    bs = np.sqrt(sa[idx].sum(1) / N) - np.sqrt(sb[idx].sum(1) / N)
    return {"diff": float(obs), "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], "sessions": int(k),
            "frac_sessions_a_better": float(np.mean(sa / n < sb / n))}


def _run_model(rtag, out, ch, fit_fn, sets):
    """Train (or reuse a finished run with the same config hash) and return predictions on the named sets."""
    import numpy as np, pandas as pd, torch
    rdir = out / "runs" / rtag
    done = rdir / "RESULT.json"
    if done.is_file() and json.loads(done.read_text())["config_sha256"] == ch and \
            all((rdir / f"PRED_{k}.npy").is_file() for k in sets):
        log(f"   reuse {rtag}")
        return {k: np.load(rdir / f"PRED_{k}.npy").astype(float) for k in sets}, json.loads(done.read_text())
    rdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    model, hist, scal = fit_fn(rdir)
    preds = {}
    for k, df in sets.items():
        p = model.predict(df)
        if not np.isfinite(p).all():
            raise SystemExit(f"STOP: non-finite predictions in {rtag} ({k})")
        preds[k] = p
        np.save(rdir / f"PRED_{k}.npy", p.astype(np.float32))
    torch.save(model.net.state_dict(), rdir / "MODEL.pt")
    write_csv(pd.DataFrame(hist), rdir / "HISTORY.csv")
    res = {"config_sha256": ch, "tag": rtag, "epochs": len(hist), "train_seconds": round(time.time() - t0, 1),
           "scaling_train_only": scal}
    write_json(done, res)
    rp = rdir / "RESUME.pt"
    if rp.is_file():
        rp.unlink()
    log(f"   {rtag}: {res['epochs']} ep, {res['train_seconds']} s")
    return {k: v.astype(np.float32).astype(float) for k, v in preds.items()}, res


def _ensembles(P, names):
    import numpy as np
    for name in names:
        ks = [k for k in P if k.startswith(name + "__seed")]
        if len(ks) > 1:
            P[f"{name}__ens"] = np.mean([P[k] for k in ks], 0)


def _split_name(k):
    if "__seed" in k:
        return k.split("__seed")[0], int(k.split("__seed")[1])
    if k.endswith("__ens"):
        return k[:-5], -1
    return k, 0


def conformal_q(abs_err, level):
    """Split-conformal quantile: the ceil((n+1) level)-th smallest calibration error (inf if n is too small)."""
    import numpy as np
    a = np.sort(np.asarray(abs_err, float)[np.isfinite(abs_err)])
    n = len(a)
    k = int(math.ceil((n + 1) * level))
    return float(a[k - 1]) if 1 <= k <= n else float("inf")


# =============================================================================
# 8. PHYSICS HELPERS (Steps 6-7, unchanged) AND WINDOW PENALTIES
# =============================================================================
def gas_T_kelvin(T_C, mode):
    import numpy as np
    return np.asarray(T_C, float) + 273.15 if mode == "stack_outlet" else np.full(np.shape(T_C), 298.15)


def stored_Nm3(V, p_bar, T_K, p_atm):
    """Gas (Faraday-equivalent Nm3) held in an effective volume V [m3] at gauge pressure p [bar] and gas T [K]."""
    import numpy as np
    return V * STORE_NM3 * (np.asarray(p_bar, float) + p_atm) / np.asarray(T_K, float)


def classify_stop_policy(stops):
    """Step 7 v1.0.1: observed stop policy from the MEASURED pressure ratio r = p_end / p_stop (cathode = H2 side,
    anode = O2 side). VENT (r <= 0.3) | HOLD (r >= 0.7) | PARTIAL | NOT_CLASSIFIABLE."""
    import numpy as np
    c = CONFIG["policy"]
    d = stops.copy()
    for side, (ps, pe) in {"cat": ("p_cat_stop_bar", "p_cat_end_bar"), "an": ("p_an_stop_bar", "p_an_end_bar")}.items():
        with np.errstate(all="ignore"):
            r = d[pe].to_numpy(float) / d[ps].to_numpy(float)
        ok = d["off_period_complete_in_file"].astype(bool).to_numpy() & (d[ps].to_numpy(float) >= c["min_stop_pressure_bar"]) & np.isfinite(r)
        cls = np.where(r <= c["vent_max_ratio"], "VENT", np.where(r >= c["hold_min_ratio"], "HOLD", "PARTIAL"))
        d[f"pressure_ratio_{side}"] = r
        d[f"policy_{side}"] = np.where(ok, cls, "NOT_CLASSIFIABLE")
    return d


def counterfactual_frame(d, target, ref_storage, cyc_settled_min):
    """Step 7 'no-start' inputs at the same j, T, p: storage driver = 0, settled load history, no ramp,
    cycle time >= median of the training steady rows."""
    import numpy as np
    x = d.copy()
    x[f"D_{target}_{ref_storage['index']}"] = 0.0
    js = x["j1"].to_numpy(float) + x["j2"].to_numpy(float)
    x["jsum_lpf30"] = js; x["jsum_lpf300"] = js; x["jsum_dev60"] = 0.0
    x["rccd1"] = 0.0; x["rccd2"] = 0.0
    x["cycle_time_min"] = np.maximum(x["cycle_time_min"].to_numpy(float), cyc_settled_min)
    return x


def agreement(meas, pred, sessions, rng, nb):
    """R2, total ratio, slope through origin, bias with session-bootstrap CI, median relative error."""
    import numpy as np
    y, p, s = np.asarray(meas, float), np.asarray(pred, float), np.asarray(sessions)
    ok = np.isfinite(y) & np.isfinite(p)
    y, p, s = y[ok], p[ok], s[ok]
    if len(y) < 3:
        return {"events": int(len(y)), "status": "INSUFFICIENT_EVENTS"}
    ss = float(np.sum((y - y.mean()) ** 2))
    us = np.unique(s); idx = {u: np.flatnonzero(s == u) for u in us}
    bs = []
    for _ in range(nb):
        pick = np.concatenate([idx[u] for u in rng.choice(us, len(us), replace=True)])
        bs.append(np.mean(p[pick] - y[pick]))
    with np.errstate(all="ignore"):
        rel = (p - y) / np.where(np.abs(y) > 1e-9, np.abs(y), np.nan)
    mre = float(np.nanmedian(np.abs(rel))) if np.isfinite(rel).any() else float("nan")
    return {"events": int(len(y)), "sessions": int(len(us)),
            "r2": float(1 - np.sum((y - p) ** 2) / ss) if ss > 0 else float("nan"),
            "total_ratio_pred_over_meas": float(np.sum(p) / np.sum(y)) if abs(np.sum(y)) > 1e-12 else float("nan"),
            "slope_measured_on_predicted": float(np.sum(p * y) / np.sum(p * p)) if np.sum(p * p) > 0 else float("nan"),
            "bias_pred_minus_meas": float(np.mean(p - y)),
            "bias_ci95": [float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))],
            "median_abs_rel_error": mre, "median_measured": float(np.median(y)),
            "median_predicted": float(np.median(p))}


def window_penalties(eid, ts, dt_s, cf, series, W, frac):
    """Per event over 0 <= t < W: penalty = sum(cf - series) dt [Nm3]; first time series >= frac * cf [s];
    covered time [s]. Rows must be valid model rows (the same rule as the measured data)."""
    import numpy as np, pandas as pd
    m = (ts < W) & np.isfinite(cf) & np.isfinite(series)
    if not m.any():
        return pd.DataFrame(columns=["event_id", "penalty_Nm3", "t_delivery_s", "covered_s"])
    d = pd.DataFrame({"e": np.asarray(eid)[m], "t": ts[m], "dt": dt_s[m], "cf": cf[m], "s": series[m]})
    d["pen"] = (d["cf"] - d["s"]) * d["dt"] / 3600.0
    d["tc"] = np.where(d["s"] >= frac * d["cf"], d["t"], np.inf)
    g = d.groupby("e", sort=False).agg(penalty_Nm3=("pen", "sum"), t_delivery_s=("tc", "min"), covered_s=("dt", "sum"))
    g["t_delivery_s"] = g["t_delivery_s"].replace(np.inf, np.nan)
    return g.reset_index().rename(columns={"e": "event_id"})


# =============================================================================
# 9. W4 - PLANT RULES FROM TRAINING SESSIONS ONLY
# =============================================================================
def _fit_first_order(groups, model):
    """groups: list of dicts with t, x (driving variable: time or integral of I/I_ref), y, y0, yt.
    Model y = yt - (yt - y0) exp(-x / tau); every event weighted equally. Returns (tau, rmse) by grid + refinement."""
    import numpy as np
    lo, hi = CONFIG["rules"]["tau_grid_s"]

    def sse(tau):
        s = 0.0
        for g in groups:
            pr = g["yt"] - (g["yt"] - g["y0"]) * np.exp(-g[model] / tau)
            s += float(np.mean((pr - g["y"]) ** 2))
        return s / len(groups)
    grid = np.geomspace(lo, hi, 160)
    v = np.array([sse(t) for t in grid])
    k = int(np.argmin(v))
    a, b = grid[max(k - 1, 0)], grid[min(k + 1, len(grid) - 1)]
    fine = np.geomspace(a, b, 60)
    vf = np.array([sse(t) for t in fine])
    kk = int(np.argmin(vf))
    return float(fine[kk]), float(np.sqrt(vf[kk])), bool(k in (0, len(grid) - 1))


def _start_groups(Gtr, SEtr, col, min_delta, I_ref):
    """Per eligible TRAINING start: rows 0..fit_window s; y0 = value at the start row (event table for pressure,
    first row for T); yt = median of the same file's steady rows after the start (fallback: session median)."""
    import numpy as np
    r = CONFIG["rules"]
    out = []
    if len(SEtr) == 0:
        return out
    t_s = Gtr["t_since_sys_start_s"].to_numpy(float)
    eid = Gtr["sys_event_id"].to_numpy(object)
    steady = Gtr["steady"].to_numpy(bool)
    part = Gtr["part_id"].to_numpy(object); sess = Gtr["session"].to_numpy(object)
    v = Gtr[col].to_numpy(float); I = Gtr["I_tot"].to_numpy(float)
    sess_med = {s_: float(np.nanmedian(v[(sess == s_) & steady])) for s_ in np.unique(sess[steady])}
    order = np.argsort(eid.astype(str), kind="mergesort")
    eids_sorted = eid.astype(str)[order]
    for _, e in SEtr.iterrows():
        if not bool(e.get("start_window_eligible", False)):
            continue
        a, b = np.searchsorted(eids_sorted, e["sys_event_id"], "left"), np.searchsorted(eids_sorted, e["sys_event_id"], "right")
        k = order[a:b]
        if len(k) < 5:
            continue
        k = k[np.argsort(t_s[k])]
        win = k[t_s[k] < r["fit_window_s"]]
        after = k[(t_s[k] >= r["target_from_t_s"]) & steady[k]]
        if len(win) < 5:
            continue
        yt = float(np.nanmedian(v[after])) if len(after) >= 10 else sess_med.get(sess[k[0]], np.nan)
        if col in ("p_cat_sys", "p_an_sys"):
            y0 = float(e["p_cat_sys_start_bar"] if col == "p_cat_sys" else e["p_an_sys_start_bar"])
        else:
            y0 = float(v[win[0]])
        if not (np.isfinite(yt) and np.isfinite(y0)) or abs(yt - y0) < min_delta:
            continue
        tt = t_s[win]
        ii = np.nan_to_num(I[win], nan=0.0)
        xi = np.r_[0.0, np.cumsum(0.5 * (ii[1:] + ii[:-1]) * np.diff(tt))] / I_ref + tt[0] * ii[0] / I_ref
        out.append({"event_id": e["sys_event_id"], "session": e["session"], "part": part[k[0]], "t": tt, "x_I": xi,
                    "y": v[win], "y0": y0, "yt": yt})
    return out


def fit_plant_rules(Gtr, SEtr, SPtr):
    """All plant rules for the scenarios and the replay, from TRAINING sessions only (no held-out data)."""
    import numpy as np
    c = CONFIG; r = c["rules"]; dsp = c["dispatch"]
    R = {"training_sessions": int(Gtr["session"].nunique())}
    st = Gtr[Gtr["steady"].to_numpy(bool)]
    rate = np.fmax(np.abs(st["dpdt_cat_bar_s"].to_numpy(float)), np.abs(st["dpdt_an_bar_s"].to_numpy(float)))
    stc = st[rate <= c["meter_qc"]["pressure_rate_exempt_bar_s"]]
    # ---- power -> current map, limits, ramp ----
    I = st["I_tot"].to_numpy(float); P = st["P_kW"].to_numpy(float)
    ok = np.isfinite(I) & np.isfinite(P) & (I > 0) & (P > 0)
    I, P = I[ok], P[ok]
    if len(I) < 100:
        raise SystemExit("STOP: fewer than 100 steady training rows with measured stack power")
    qs = np.quantile(I, np.linspace(0, 1, dsp["p_of_i_bins"] + 1))
    Ig, Pg = [], []
    for a, b in zip(qs[:-1], qs[1:]):
        m = (I >= a) & (I <= b)
        if m.sum() >= 5:
            Ig.append(float(np.median(I[m]))); Pg.append(float(np.median(P[m])))
    Ig, Pg = np.array(Ig), np.maximum.accumulate(np.array(Pg))
    Pg = Pg + np.arange(len(Pg)) * 1e-6                     # strictly increasing for inversion
    I_min = max(float(np.quantile(I, dsp["min_current_quantile"])), 2 * AREA_CM2 * c["min_j_A_cm2"])
    I_max = float(np.quantile(I, dsp["max_current_quantile"]))
    R.update({"I_grid_A": Ig.tolist(), "P_grid_kW": Pg.tolist(), "I_min_A": I_min, "I_max_A": I_max,
              "P_min_kW": float(np.interp(I_min, Ig, Pg)), "P_max_kW": float(np.interp(I_max, Ig, Pg)),
              "P_rated_turbine_kW": float(np.quantile(P, c["turbine"]["rated_power_quantile"]))})
    rc = np.abs(Gtr["rccd1"].to_numpy(float))
    rc = rc[np.isfinite(rc) & (rc > 1e-4)]
    R["ramp_Acm2_s"] = float(np.quantile(rc, dsp["ramp_quantile"])) if len(rc) >= 20 else float(c["input_rules"]["rccd_max_abs_A_cm2_s"])
    cyc = Gtr["cycle_time_min"].to_numpy(float); cyc = cyc[np.isfinite(cyc)]
    R["cycle_time_min_training_q05_q50_q95"] = [float(np.quantile(cyc, q)) for q in (0.05, 0.5, 0.95)] if len(cyc) else []
    sty = Gtr[Gtr["steady"].to_numpy(bool)]
    R["cycle_time_settled_min"] = float(np.median(sty["cycle_time_min"])) if len(sty) else 30.0
    # ---- operating pressure and the build-up time constant (both gas sides) ----
    I_ref = float(np.median(I))
    R["I_ref_A"] = I_ref
    for side, col in (("cat", "p_cat_sys"), ("an", "p_an_sys")):
        pv = stc[col].to_numpy(float); pv = pv[np.isfinite(pv)]
        R[f"p_set_{side}_bar"] = float(np.median(pv)) if len(pv) else float("nan")
        R[f"p_set_{side}_q10_q90_bar"] = [float(np.quantile(pv, 0.1)), float(np.quantile(pv, 0.9))] if len(pv) else []
        grp = _start_groups(Gtr, SEtr, col, r["min_build_bar"], I_ref)
        fit = {"events": len(grp)}
        if len(grp) >= r["min_events"]:
            ta, ra, ea = _fit_first_order(grp, "t")
            tb, rb, eb = _fit_first_order(grp, "x_I")
            fit.update({"constant_tau": {"tau_s": ta, "train_rmse_bar": ra, "at_grid_edge": ea},
                        "current_scaled_tau": {"tau_s_at_I_ref": tb, "train_rmse_bar": rb, "at_grid_edge": eb}})
            fit["selected"] = "constant_tau" if ra <= rb else "current_scaled_tau"
            fit["tau_s"] = ta if ra <= rb else tb
            fit["status"] = "IDENTIFIED"
        else:
            fit["status"] = "NOT_IDENTIFIED"
        R[f"pressure_rule_{side}"] = fit
    # ---- temperature: steady T(I), heating and cooling time constants ----
    Ts = st["T"].to_numpy(float); Is_ = st["I_tot"].to_numpy(float)
    okT = np.isfinite(Ts) & np.isfinite(Is_)
    qT = np.quantile(Is_[okT], np.linspace(0, 1, 11))
    TIg, TTg = [], []
    for a, b in zip(qT[:-1], qT[1:]):
        m = okT & (Is_ >= a) & (Is_ <= b)
        if m.sum() >= 5:
            TIg.append(float(np.median(Is_[m]))); TTg.append(float(np.median(Ts[m])))
    R["T_op_I_grid_A"], R["T_op_grid_C"] = TIg, TTg
    hg = _start_groups(Gtr, SEtr, "T", r["min_heat_K"], I_ref)
    hg = [g for g in hg if g["yt"] > g["y0"]]
    if len(hg) >= r["min_events"]:
        th, rh, eh = _fit_first_order(hg, "t")
        R["heating"] = {"status": "IDENTIFIED", "events": len(hg), "tau_s": th, "train_rmse_K": rh, "at_grid_edge": eh}
    else:
        R["heating"] = {"status": "NOT_IDENTIFIED", "events": len(hg), "tau_s": None,
                        "fallback": "temperature held at the start value inside the window; stop T = T_op(I)"}
    # long-off start temperature (observed): starts whose off period began before the file (unknown, long)
    lo_, hi_ = r["T_amb_bounds_C"]
    lng = SEtr[SEtr["off_kind"].isin(["START_AT_FILE_BEGIN", "PARTLY_OBSERVED"])]["T_start_C"].to_numpy(float) if len(SEtr) else np.array([])
    lng = lng[np.isfinite(lng)]
    T_amb_obs = float(np.clip(np.median(lng), lo_, hi_)) if len(lng) >= r["min_events"] else None
    cs = SPtr[SPtr["off_period_complete_in_file"].astype(bool)].copy() if len(SPtr) else SPtr
    if len(cs):
        cs = cs[np.isfinite(cs["T_stop_C"].to_numpy(float)) & np.isfinite(cs["T_end_C"].to_numpy(float)) &
                np.isfinite(cs["off_duration_s"].to_numpy(float))]
    if len(cs) >= r["min_events"]:
        T0, T1, to = cs["T_stop_C"].to_numpy(float), cs["T_end_C"].to_numpy(float), cs["off_duration_s"].to_numpy(float)
        lo, hi = r["T_amb_bounds_C"]
        best = None
        for tau in np.geomspace(60.0, 1e6, 300):
            e = np.exp(-to / tau)
            den = np.sum((1 - e) ** 2)
            if T_amb_obs is not None:
                Ta = T_amb_obs
            else:
                Ta = float(np.clip(np.sum((1 - e) * (T1 - T0 * e)) / den, lo, hi)) if den > 1e-12 else float(np.median(T1))
            s = float(np.sqrt(np.mean((Ta + (T0 - Ta) * e - T1) ** 2)))
            if best is None or s < best[2]:
                best = (tau, Ta, s)
        R["cooling"] = {"status": "IDENTIFIED", "stops": int(len(cs)), "tau_s": float(best[0]), "T_amb_C": best[1],
                        "train_rmse_K": best[2], "max_drop_K": float(np.max(T0 - T1)),
                        "median_off_s": float(np.median(to)), "off_s_min_max": [float(np.min(to)), float(np.max(to))],
                        "T_amb_source": ("median start temperature after long (unobserved) off periods, training starts "
                                         f"(n={len(lng)})") if T_amb_obs is not None else "joint fit (weakly identified)",
                        "tau_at_grid_edge": bool(best[0] <= 61.0 or best[0] >= 0.99e6)}
    else:
        R["cooling"] = {"status": "NOT_IDENTIFIED", "stops": int(len(cs)), "tau_s": 1e12,
                        "T_amb_C": float(np.nanmedian(Ts)), "fallback": "no cooling while off"}
    # ---- stop end states: VENT end pressure and HOLD pressure ratio (empirical, TRAINING stops) ----
    pol = classify_stop_policy(SPtr) if len(SPtr) else SPtr
    for side in ("cat", "an"):
        if len(pol):
            v = pol[pol[f"policy_{side}"] == "VENT"][f"p_{side}_end_bar"].to_numpy(float)
            h = pol[pol[f"policy_{side}"] == "HOLD"][f"pressure_ratio_{side}"].to_numpy(float)
            hd = pol[pol[f"policy_{side}"] == "HOLD"]["off_duration_s"].to_numpy(float)
        else:
            v = h = hd = np.array([])
        v, h = v[np.isfinite(v)], h[np.isfinite(h)]
        R[f"vent_end_bar_{side}"] = np.sort(v).tolist() if len(v) else [0.0]
        R[f"hold_ratio_{side}"] = np.sort(np.clip(h, 0, 1.0)).tolist() if len(h) else [1.0]
        R[f"stop_counts_{side}"] = {"VENT": int(len(v)), "HOLD": int(len(h)),
                                    "max_hold_off_s": float(np.max(hd)) if len(hd) else None}
    return R


def T_op_of_I(R, I):
    import numpy as np
    if len(R["T_op_I_grid_A"]) == 0:
        return np.full(np.shape(I), np.nan)
    return np.interp(np.asarray(I, float), R["T_op_I_grid_A"], R["T_op_grid_C"])


def I_of_P(R, P_kW):
    import numpy as np
    return np.interp(np.asarray(P_kW, float), R["P_grid_kW"], R["I_grid_A"])


def sim_pressure(R, side, t, xI, p0, pt):
    """First-order build-up from p0 towards pt (selected rule); t, xI broadcastable (xI = integral of I/I_ref dt);
    t < 0 -> p0 (plant off before the start)."""
    import numpy as np
    f = R[f"pressure_rule_{side}"]
    tau = f.get("tau_s", None)
    drv = np.maximum(t if f.get("selected") != "current_scaled_tau" else xI, 0.0)
    if tau is None or not np.isfinite(tau):
        return np.where(np.asarray(t) < 0, p0, pt) + 0.0 * drv
    return pt - (pt - p0) * np.exp(-drv / tau)


def sim_temperature(R, t, T0, Tt):
    import numpy as np
    tau = R["heating"].get("tau_s")
    if tau is None:
        return np.asarray(T0, float) + 0.0 * np.asarray(t, float)
    return Tt - (Tt - T0) * np.exp(-np.maximum(t, 0.0) / tau)


def T_after(R, T_stop, t_off):
    import numpy as np
    cl = R["cooling"]
    return cl["T_amb_C"] + (np.asarray(T_stop, float) - cl["T_amb_C"]) * np.exp(-np.asarray(t_off, float) / cl["tau_s"])


def storage_driver(t, pabs_over_T_fn, h):
    """Centred difference over +-h of the analytic p_abs/T_gas (same definition as the data driver, Step 6)."""
    return STORAGE_C * (pabs_over_T_fn(t + h) - pabs_over_T_fn(t - h)) / (2.0 * h)


# =============================================================================
# 10. W5 - REPLAY GATE: measured current, rule-simulated pressure and temperature
# =============================================================================
def replay_frames(te, SE, R, rs, target, W):
    """For held-out eligible starts: a copy of the measured start-window rows in which pressure (both sides),
    temperature and the storage driver are replaced by the rule simulation. Operating pressure and temperature
    targets = the held-out session's own steady medians (operating setpoints, inputs only)."""
    import numpy as np, pandas as pd
    c = CONFIG; pa = c["p_atm_bar"]
    elig = dict(zip(SE["sys_event_id"], SE["start_window_eligible"].astype(bool))) if len(SE) else {}
    sev = SE.set_index("sys_event_id") if len(SE) else None
    ts = te["t_since_sys_start_s"].to_numpy(float)
    eid = te["sys_event_id"].to_numpy(object)
    m = (ts < W) & pd.Series(eid).map(elig).fillna(False).to_numpy(bool) & te["qc_valid"].to_numpy(bool)
    if not m.any():
        return None
    steady = te["steady"].to_numpy(bool)
    rate = np.fmax(np.abs(te["dpdt_cat_bar_s"].to_numpy(float)), np.abs(te["dpdt_an_bar_s"].to_numpy(float)))
    const = steady & (rate <= c["meter_qc"]["pressure_rate_exempt_bar_s"])
    sess = te["session"].to_numpy(object)
    sp = {}
    for col in ("p_cat_sys", "p_an_sys", "T"):
        v = te[col].to_numpy(float)
        base = const if col != "T" else steady
        sp[col] = pd.Series(v[base]).groupby(sess[base]).median().to_dict()
    X = te[m].copy()
    X["_row"] = np.flatnonzero(m)
    h = rs["deriv_window_s"] / 2.0
    k_idx = rs["index"]; mode = rs["gas_T_mode"]
    outs = []
    for e, g in X.groupby("sys_event_id", sort=False):
        g = g.sort_values("t_since_sys_start_s")
        s_ = g["session"].iloc[0]
        t = g["t_since_sys_start_s"].to_numpy(float)
        I = np.nan_to_num(g["I_tot"].to_numpy(float), nan=0.0)
        p0 = {"cat": float(sev.loc[e, "p_cat_sys_start_bar"]), "an": float(sev.loc[e, "p_an_sys_start_bar"])}
        pt = {"cat": sp["p_cat_sys"].get(s_, np.nan), "an": sp["p_an_sys"].get(s_, np.nan)}
        T0 = float(g["T"].iloc[0]); Tt = sp["T"].get(s_, np.nan)
        if not all(np.isfinite([p0["cat"], p0["an"], pt["cat"], pt["an"], T0, Tt])):
            continue
        tg = np.arange(-c["replay"]["pad_s"], W + c["replay"]["pad_s"], c["replay"]["dense_dt_s"])
        Ig = np.where(tg < 0, 0.0, np.interp(tg, t, I))
        xg = np.r_[0.0, np.cumsum(0.5 * (Ig[1:] + Ig[:-1]) * np.diff(tg))] / R["I_ref_A"]
        xg = xg - np.interp(0.0, tg, xg)
        Tg = np.where(tg < 0, T0, sim_temperature(R, tg, T0, Tt))
        pg = {sd: np.where(tg < 0, p0[sd], sim_pressure(R, sd, tg, xg, p0[sd], pt[sd])) for sd in ("cat", "an")}
        y = g.copy()
        y["p_cat_sys"] = np.interp(t, tg, pg["cat"]); y["p_an_sys"] = np.interp(t, tg, pg["an"])
        y["T"] = np.interp(t, tg, Tg)
        sd = "cat" if target == "h2" else "an"
        ratio = (pg[sd] + pa) / gas_T_kelvin(Tg, mode)

        def f(tq, ratio=ratio, tg=tg):
            return np.interp(tq, tg, ratio)
        y[f"D_{target}_{k_idx}"] = storage_driver(t, f, h)
        y["p_meas_side"] = g[PRESSURE_OF[target]].to_numpy(float)
        outs.append(y)
    return pd.concat(outs) if outs else None


# =============================================================================
# 11. W1 - WIND INPUTS: download once, then FROZEN (SHA-256 manifest)
# =============================================================================
def _http(url):
    import urllib.request
    w = CONFIG["wind"]
    last = None
    for k in range(w["http_retries"]):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": f"JULICH3_S8/{VERSION} (research; urllib)"})
            with urllib.request.urlopen(req, timeout=w["http_timeout_s"]) as r:
                return r.read()
        except Exception as e:                               # network errors are reported, never hidden
            last = e
            log(f"   download attempt {k + 1} failed: {e}")
            time.sleep(3 * (k + 1))
    raise SystemExit(f"STOP: download failed: {url}\n  last error: {last}\n  Manual route: save the files into "
                     f"{CONFIG['wind']['input_dir_name']}/raw/ (names in the README of the review ZIP) and run with --offline")


def _haversine_km(lat1, lon1, lat2, lon2):
    import numpy as np
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def parse_dwd_station_list(text):
    """DWD 'Beschreibung_Stationen' file: id, from, to, height, lat, lon, name (fixed-width, Latin-1)."""
    import pandas as pd
    rows = []
    for ln in text.splitlines():
        tok = ln.split()
        if len(tok) < 8 or not tok[0].isdigit() or not tok[1].isdigit():
            continue
        try:
            rows.append({"station_id": int(tok[0]), "from": tok[1], "to": tok[2], "height_m": float(tok[3]),
                         "lat": float(tok[4]), "lon": float(tok[5]), "name": " ".join(tok[6:-2]) or tok[6]})
        except ValueError:
            continue
    return pd.DataFrame(rows)


def parse_dwd_zip(path):
    """DWD 10-min wind product: MESS_DATUM (UTC, END of the 10-min interval), FF_10 [m/s]; -999 = missing."""
    import io, numpy as np, pandas as pd
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().startswith("produkt") and n.lower().endswith(".txt")]
        if not names:
            raise SystemExit(f"STOP: no 'produkt' file inside {path}")
        raw = z.read(names[0]).decode("latin-1")
    d = pd.read_csv(io.StringIO(raw), sep=";", skipinitialspace=True, dtype=str)
    d.columns = [c.strip().upper() for c in d.columns]
    t = pd.to_datetime(d["MESS_DATUM"].str.strip(), format="%Y%m%d%H%M", utc=True)
    ff = pd.to_numeric(d["FF_10"], errors="coerce").to_numpy(float)
    ff[ff <= -999] = np.nan
    return pd.DataFrame({"t_end_s": (t.astype("int64") // 10**9).to_numpy(), "ff": ff})


def parse_nasa_json(path):
    """NASA POWER hourly point JSON: properties.parameter.{WS10M, WS50M}{'YYYYMMDDHH': value}; fill -999."""
    import numpy as np, pandas as pd
    j = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        par = j["properties"]["parameter"]
    except (KeyError, TypeError):
        raise SystemExit(f"STOP: unexpected NASA POWER response in {path}: {str(j)[:300]}")
    fill = float(j.get("header", {}).get("fill_value", -999.0)) if isinstance(j.get("header"), dict) else -999.0
    keys = sorted(par["WS10M"].keys())
    t = pd.to_datetime(pd.Series(keys), format="%Y%m%d%H", utc=True)
    out = pd.DataFrame({"hour_start_s": (t.astype("int64") // 10**9).to_numpy()})
    for k in ("WS10M", "WS50M"):
        v = np.array([float(par[k].get(x, fill)) for x in keys])
        v[(v <= -998) | (v == fill)] = np.nan
        out[k.lower()] = v
    return out


def acquire_wind(root: Path, offline: bool):
    """Returns (manifest, NASA hourly in the scenario period, NASA hourly all years, DWD 10-min, station, manifest SHA).
    First run: download and freeze; later runs: verify every file against the manifest (mismatch -> STOP)."""
    import re, numpy as np, pandas as pd
    w = CONFIG["wind"]
    wdir = root / w["input_dir_name"]; raw = wdir / "raw"; raw.mkdir(parents=True, exist_ok=True)
    man_p = wdir / "WIND_MANIFEST.json"
    d0, d1 = w["dwd_years"]
    n0, n1 = w["nasa_years"]
    if man_p.is_file():
        man = json.loads(man_p.read_text())
        for f in man["files"]:
            p = raw / f["name"]
            if not p.is_file() or sha256_file(p) != f["sha256"]:
                raise SystemExit(f"STOP: frozen wind file missing or changed: {p} (expected SHA {f['sha256'][:16]})")
        log(f"   wind inputs verified against frozen manifest ({len(man['files'])} files)")
    else:
        files = []

        def get(name, url, source):
            p = raw / name
            if not p.is_file():
                if offline:
                    raise SystemExit(f"STOP (--offline): missing {p}")
                log(f"   downloading {name} ...")
                p.write_bytes(_http(url))
            files.append({"name": name, "source": source, "url": url})
            return p
        for y in range(n0, n1 + 1):
            p = get(f"NASA_POWER_HOURLY_{y}.json", w["nasa_url"].format(lat=w["site"]["lat"], lon=w["site"]["lon"], y=y),
                    "NASA POWER hourly (MERRA-2)")
            parse_nasa_json(p)
        lst_p = get("DWD_10MIN_WIND_HISTORICAL_INDEX.html", w["dwd_base"], "DWD CDC index")
        html = lst_p.read_text(encoding="latin-1")
        m = re.findall(r'href="([^"]*Beschreibung_Stationen[^"]*\.txt)"', html)
        if not m and not (raw / "DWD_10MIN_WIND_STATIONS.txt").is_file():
            raise SystemExit("STOP: DWD station description file not found in the index")
        st_p = get("DWD_10MIN_WIND_STATIONS.txt", w["dwd_base"] + (m[0].split("/")[-1] if m else ""), "DWD CDC stations")
        S = parse_dwd_station_list(st_p.read_text(encoding="latin-1"))
        S["dist_km"] = _haversine_km(w["site"]["lat"], w["site"]["lon"], S["lat"].to_numpy(), S["lon"].to_numpy())
        S = S[(S["dist_km"] <= w["dwd_max_km"]) & (S["from"] <= f"{d0}0101") & (S["to"] >= f"{d1}1231")].sort_values("dist_km")
        links = re.findall(r'href="(10minutenwerte_wind_(\d{5})_(\d{8})_(\d{8})_hist\.zip)"', html)
        station, tried, dwd_files = None, [], []
        for _, s_ in S.head(5).iterrows():
            sid = f"{int(s_['station_id']):05d}"
            zl = sorted({l[0] for l in links if l[1] == sid and l[3] >= f"{d0}0101" and l[2] <= f"{d1}1231"})
            got = []
            for zn in zl:
                p = raw / zn
                if not p.is_file():
                    if offline:
                        continue
                    log(f"   downloading DWD {zn} ...")
                    p.write_bytes(_http(w["dwd_base"] + zn))
                got.append(p)
            cov = _dwd_coverage([parse_dwd_zip(p) for p in got], d0, 2023) if got else 0.0
            tried.append({"station_id": int(s_["station_id"]), "name": s_["name"], "dist_km": float(s_["dist_km"]),
                          "zip_files": [p.name for p in got], "coverage_2018_2023": cov})
            if cov >= w["dwd_min_coverage"]:
                station = {**tried[-1], "lat": float(s_["lat"]), "lon": float(s_["lon"]), "height_m": float(s_["height_m"])}
                dwd_files = got
                break
        if station is None:
            raise SystemExit(f"STOP: no DWD station within {w['dwd_max_km']} km with enough 10-min coverage. Tried: {tried}")
        for p in dwd_files:
            files.append({"name": p.name, "source": "DWD Climate Data Center 10-min wind (FF_10)", "url": w["dwd_base"] + p.name})
        for f in files:
            f["sha256"] = sha256_file(raw / f["name"]); f["bytes"] = (raw / f["name"]).stat().st_size
        man = {"manifest_version": 1, "created_utc": now_utc(), "site": w["site"], "period": w["period"],
               "nasa_years": w["nasa_years"], "dwd_station": station, "dwd_candidates_tried": tried,
               "files": files, "note": "frozen inputs; never edit; delete the whole folder to re-download"}
        write_json(man_p, man)
        log(f"   inputs downloaded and FROZEN: {len(files)} files; DWD station {station['name']} ({station['dist_km']:.1f} km)")
    t0, t1 = _period_s()
    nasa_all = pd.concat([parse_nasa_json(raw / f["name"]) for f in man["files"] if f["name"].startswith("NASA_POWER")])
    nasa_all = nasa_all.drop_duplicates("hour_start_s").sort_values("hour_start_s").reset_index(drop=True)
    nasa = nasa_all[(nasa_all["hour_start_s"] >= t0) & (nasa_all["hour_start_s"] < t1)].reset_index(drop=True)
    dz = [raw / f["name"] for f in man["files"] if f["name"].endswith(".zip")]
    dwd = pd.concat([parse_dwd_zip(p) for p in dz]).drop_duplicates("t_end_s").sort_values("t_end_s").reset_index(drop=True)
    ya = int(pd.Timestamp(f"{d0}-01-01", tz="UTC").value // 10**9); yb = int(pd.Timestamp(f"{d1 + 1}-01-01", tz="UTC").value // 10**9)
    dwd = dwd[(dwd["t_end_s"] > ya) & (dwd["t_end_s"] <= yb)].reset_index(drop=True)
    return man, nasa, nasa_all, dwd, man["dwd_station"], sha256_file(man_p)


def _period_s():
    import pandas as pd
    w = CONFIG["wind"]
    return (int(pd.Timestamp(w["period"][0], tz="UTC").value // 10**9),
            int(pd.Timestamp(w["period"][1], tz="UTC").value // 10**9) + 86400)


def _dwd_coverage(frames, y0, y1):
    import numpy as np, pandas as pd
    d = pd.concat(frames).drop_duplicates("t_end_s")
    t0 = int(pd.Timestamp(f"{y0}-01-01", tz="UTC").value // 10**9)
    t1 = int(pd.Timestamp(f"{y1 + 1}-01-01", tz="UTC").value // 10**9)
    m = (d["t_end_s"] > t0) & (d["t_end_s"] <= t1) & np.isfinite(d["ff"])
    return float(m.sum() / ((t1 - t0) / 600.0))


# =============================================================================
# 12. W2 - DOWNSCALING (hourly -> 2 s) AND ITS METHOD CHECK ON MEASURED 10-MIN WIND
# =============================================================================
def hub_hourly(nasa):
    """Hourly hub-height wind from the same hour's WS10M and WS50M (power law; 30 m lies between 10 and 50 m).
    Hours with WS10M below the minimum use the median exponent. Returns (hour_start_s, U_hub, alpha, median alpha)."""
    import numpy as np
    d = CONFIG["downscale"]
    w10, w50 = nasa["ws10m"].to_numpy(float), nasa["ws50m"].to_numpy(float)
    ok = np.isfinite(w10) & np.isfinite(w50) & (w10 >= d["min_ws_for_shear"]) & (w50 > 0)
    with np.errstate(all="ignore"):
        a = np.log(w50 / w10) / np.log(50.0 / 10.0)
    a = np.clip(a, *d["shear_clip"])
    a_med = float(np.median(a[ok])) if ok.any() else 1.0 / 7.0
    a = np.where(ok, a, a_med)
    U = w10 * (d["hub_height_m"] / 10.0) ** a
    return nasa["hour_start_s"].to_numpy(np.int64), U, a, a_med


def interp_hourly(hour_start_s, U_h, tq):
    """Linear interpolation between hour centres; NaN where the bracketing hours are missing or > 1 h apart."""
    import numpy as np
    c = hour_start_s.astype(float) + 1800.0
    ok = np.isfinite(U_h)
    c, v = c[ok], U_h[ok]
    tq = np.asarray(tq, float)
    out = np.interp(tq, c, v)
    k = np.clip(np.searchsorted(c, tq, "right"), 1, len(c) - 1)
    gap = c[k] - c[k - 1]
    out[(gap > 3600.0 * 1.5) & (tq > c[0]) & (tq < c[-1])] = np.nan
    return out


def dwd_hourly(dwd):
    """Hourly means of the 10-min data (hour of the interval START); hours need all 6 values."""
    import numpy as np, pandas as pd
    ok = np.isfinite(dwd["ff"].to_numpy(float))
    h = ((dwd["t_end_s"].to_numpy(np.int64) - 600) // 3600) * 3600
    g = pd.DataFrame({"h": h[ok], "v": dwd["ff"].to_numpy(float)[ok]}).groupby("h")["v"].agg(["size", "mean"])
    g = g[g["size"] == 6]
    return g.index.to_numpy(np.int64), g["mean"].to_numpy(float)


def ar1(n, phi, sigma, rng):
    import numpy as np
    from scipy.signal import lfilter
    e = rng.standard_normal(n) * sigma * math.sqrt(max(1 - phi * phi, 1e-12))
    return lfilter([1.0], [1.0, -phi], e, zi=[phi * rng.standard_normal() * sigma])[0]


def calibrate_10min(dwd, years):
    """10-min multiplicative residual r = FF_10 / (hourly-linear interpolation) - 1 on CALIBRATION years:
    sigma = std(r), phi = lag-1 autocorrelation of consecutive 10-min r."""
    import numpy as np, pandas as pd
    d = CONFIG["downscale"]
    yr = pd.to_datetime(dwd["t_end_s"] - 600, unit="s", utc=True).dt.year.to_numpy()
    x = dwd[np.isin(yr, years)].reset_index(drop=True)
    hs, hv = dwd_hourly(x)
    lin = interp_hourly(hs, hv, x["t_end_s"].to_numpy(float) - 300.0)
    ff = x["ff"].to_numpy(float)
    ok = np.isfinite(ff) & np.isfinite(lin) & (lin >= d["min_hourly_mean_for_calib"])
    r = np.where(ok, ff / np.where(ok, lin, 1.0) - 1.0, np.nan)
    t = x["t_end_s"].to_numpy(np.int64)
    pair = ok[1:] & ok[:-1] & (np.diff(t) == 600)
    phi = float(np.corrcoef(r[1:][pair], r[:-1][pair])[0, 1]) if pair.sum() > 100 else 0.0
    return {"sigma": float(np.nanstd(r[ok])), "phi": max(min(phi, 0.99), 0.0), "n": int(ok.sum()),
            "pairs": int(pair.sum()), "years": list(years)}


def _series_stats(x, lin, thr):
    """Regular 10-min series (NaN = missing): residual std, up-crossings per day, median below-threshold spell
    (in 10-min steps; spells bounded by valid values on both sides)."""
    import numpy as np
    ok = np.isfinite(x)
    okl = ok & np.isfinite(lin) & (lin >= CONFIG["downscale"]["min_hourly_mean_for_calib"])
    r = x[okl] / lin[okl] - 1.0
    pair = ok[1:] & ok[:-1]
    up = (x[:-1] < thr) & (x[1:] >= thr) & pair
    days = pair.sum() * 600.0 / 86400.0
    below = np.where(ok, x < thr, False)
    spells, run, open_ = [], 0, False
    for k in range(len(x)):
        if not ok[k]:
            run, open_ = 0, False
            continue
        if below[k]:
            if k > 0 and ok[k - 1] and not below[k - 1]:
                open_ = True; run = 0
            run += 1 if open_ else 0
        else:
            if open_ and run > 0:
                spells.append(run)
            open_, run = False, 0
    return {"residual_std": float(np.std(r)) if len(r) else float("nan"),
            "upcrossings_per_day": float(up.sum() / days) if days > 0 else float("nan"),
            "median_spell_10min_steps": float(np.median(spells)) if spells else float("nan"),
            "spells": int(len(spells)), "valid_days": float(days)}


def downscale_method_check(dwd, cal):
    """Method applied to DWD's OWN hourly means in the CHECK years -> synthetic 10-min series, compared with the
    measured 10-min series (pre-registered bands). Linear interpolation alone is reported as the naive reference."""
    import numpy as np, pandas as pd
    d = CONFIG["downscale"]; wy = CONFIG["wind"]
    yr = pd.to_datetime(dwd["t_end_s"] - 600, unit="s", utc=True).dt.year.to_numpy()
    x = dwd[np.isin(yr, wy["check_years"])].reset_index(drop=True)
    t0 = int(x["t_end_s"].min()); t1 = int(x["t_end_s"].max())
    grid = np.arange(t0, t1 + 1, 600, dtype=np.int64)
    obs = np.full(len(grid), np.nan)
    obs[((x["t_end_s"].to_numpy(np.int64) - t0) // 600).astype(int)] = x["ff"].to_numpy(float)
    hs, hv = dwd_hourly(x)
    lin = interp_hourly(hs, hv, grid - 300.0)
    thr = d["check_threshold_ms"]
    S_obs = _series_stats(obs, lin, thr)
    S_lin = _series_stats(np.where(np.isfinite(obs), lin, np.nan), lin, thr)
    sims = []
    for sd in d["check_seeds"]:
        rng = np.random.default_rng(sd)
        z = ar1(len(grid), cal["phi"], cal["sigma"], rng)
        sim = np.where(np.isfinite(obs) & np.isfinite(lin), np.maximum(lin * (1 + z), 0.0), np.nan)
        sims.append(_series_stats(sim, lin, thr))
    S_sim = {k: float(np.mean([s[k] for s in sims])) for k in sims[0]}
    ratio = {k: (S_sim[k] / S_obs[k] if S_obs[k] else float("nan"))
             for k in ("residual_std", "upcrossings_per_day", "median_spell_10min_steps")}
    ratio_lin = {k: (S_lin[k] / S_obs[k] if S_obs[k] else float("nan"))
                 for k in ("upcrossings_per_day", "median_spell_10min_steps")}
    ok = (d["check_std_ratio"][0] <= ratio["residual_std"] <= d["check_std_ratio"][1] and
          all(d["check_count_ratio"][0] <= ratio[k] <= d["check_count_ratio"][1]
              for k in ("upcrossings_per_day", "median_spell_10min_steps")))
    return {"check_years": wy["check_years"], "threshold_ms": thr, "measured": S_obs, "method": S_sim,
            "linear_only": S_lin, "ratio_method_over_measured": ratio, "ratio_linear_only_over_measured": ratio_lin,
            "status": "DOWNSCALING_VALIDATED_10MIN" if ok else "FAILED",
            "note": "sub-10-min turbulence (IEC 61400-1 NTM) cannot be checked with 10-min data: sensitivity only"}


def nasa_vs_dwd(nasa, dwd):
    """Information only: NASA WS10M (grid cell) vs DWD station hourly means at 10 m."""
    import numpy as np
    hs, hv = dwd_hourly(dwd)
    m = dict(zip(hs.tolist(), hv.tolist()))
    a = nasa["ws10m"].to_numpy(float)
    b = np.array([m.get(int(h), np.nan) for h in nasa["hour_start_s"].to_numpy(np.int64)])
    ok = np.isfinite(a) & np.isfinite(b)
    return {"common_hours": int(ok.sum()), "pearson_r": float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 10 else None,
            "mean_nasa_ms": float(a[ok].mean()) if ok.any() else None, "mean_dwd_ms": float(b[ok].mean()) if ok.any() else None}


def ou_unit(n, dt_s, T_L, rng):
    """Unit-variance Ornstein-Uhlenbeck (exact discretisation, constant time scale)."""
    import numpy as np
    from scipy.signal import lfilter
    a = math.exp(-dt_s / T_L)
    e = rng.standard_normal(n) * math.sqrt(1 - a * a)
    return lfilter([1.0], [1.0, -a], e, zi=[a * rng.standard_normal()])[0]


def wind_series(tq, src, prm, rng):
    """Hub-height wind on the regular grid tq (epoch s) for one scenario run.
    src: dict with 'kind' ('nasa'|'dwd'), hourly hub series, (dwd 10-min), calibration. Returns (U, info)."""
    import numpy as np
    d = CONFIG["downscale"]
    info = {}
    if src["kind"] == "nasa":
        lin = interp_hourly(src["hour_s"], src["U_hub"], tq)
        info["nan_rows_after_interp"] = int((~np.isfinite(lin)).sum())
        lin = np.where(np.isfinite(lin), lin, 0.0)
        blk = ((tq - tq[0]) // d["block_s"]).astype(np.int64)
        z = ar1(int(blk[-1]) + 1, src["cal"]["phi"], src["cal"]["sigma"], rng)
        U10 = np.maximum(lin * (1 + z[blk]), 0.0)
    else:
        te = src["dwd_t_end"]; ff = src["dwd_ff_hub"]
        k = np.searchsorted(te, tq, "right")                   # interval (t_end - 600, t_end] containing t
        k = np.clip(k, 0, len(te) - 1)
        inside = (te[k] - 600 < tq) & (tq <= te[k])
        U10 = np.where(inside, ff[k], np.nan)
        miss = ~np.isfinite(U10)
        ok = np.isfinite(ff)
        cen = te[ok] - 300.0
        gi = np.interp(tq, cen, ff[ok])
        kk = np.clip(np.searchsorted(cen, tq, "right"), 1, len(cen) - 1)
        gap = cen[kk] - cen[kk - 1]
        short = miss & (gap <= 3600.0)
        U10 = np.where(short, gi, U10)
        longg = ~np.isfinite(U10)
        nasa_lin = interp_hourly(src["hour_s"], src["U_hub"], tq)
        U10 = np.where(longg, nasa_lin, U10)
        U10 = np.where(np.isfinite(U10), U10, 0.0)
        info.update({"rows_gap_le_1h_interpolated": int(short.sum()), "rows_gap_gt_1h_from_nasa": int(longg.sum())})
    iref = prm.get("iec_iref", d["iec_iref"])
    if iref > 0:
        T_L = d["kaimal_factor"] * d["iec_lambda_factor"] * d["hub_height_m"] / d["u_ref_TL"]
        x = ou_unit(len(tq), float(tq[1] - tq[0]), T_L, rng)
        U = np.maximum(U10 + iref * (0.75 * U10 + d["iec_b_ms"]) * x, 0.0)
        info["turbulence_T_L_s"] = T_L
    else:
        U = U10
    return U.astype(np.float32), info


def turbine_power(U, P_rated):
    """Generic power curve: cubic between cut-in and rated, flat to cut-out, 0 outside."""
    import numpy as np
    t = CONFIG["turbine"]
    ci, ra, co = t["cut_in_ms"], t["rated_ms"], t["cut_out_ms"]
    U = np.asarray(U, float)
    f = np.clip((U ** 3 - ci ** 3) / (ra ** 3 - ci ** 3), 0.0, 1.0)
    return np.where((U >= ci) & (U < co), P_rated * f, 0.0)


# =============================================================================
# 12b. WQ - WIND LEVEL: QUANTILE MAPPING OF NASA (reanalysis, at the site) TO DWD (measured, 25 km away)
# =============================================================================
def _common_hub_hours(nasa_all, dwd, hub, years):
    """Common hours (both valid) of NASA hub wind and DWD hourly mean scaled to hub height, in `years`."""
    import numpy as np, pandas as pd
    hs, U, _, _ = hub_hourly(nasa_all)
    dh, dv = dwd_hourly(dwd)
    m = dict(zip(dh.tolist(), (dv * hub).tolist()))
    d = np.array([m.get(int(h), np.nan) for h in hs])
    yr = pd.to_datetime(hs, unit="s", utc=True).year.to_numpy()
    ok = np.isfinite(U) & np.isfinite(d) & np.isin(yr, list(years))
    return hs[ok], U[ok], d[ok]


def fit_quantile_map(nasa_all, dwd, hub):
    """Empirical quantile map NASA-hub -> DWD-hub fitted on the QM FIT years only (no 2024-2025 data)."""
    import numpy as np
    w = CONFIG["wind"]
    y0, y1 = w["qm_fit_years"]
    _, U, d = _common_hub_hours(nasa_all, dwd, hub, range(y0, y1 + 1))
    if len(U) < 1000:
        raise SystemExit(f"STOP: only {len(U)} common NASA/DWD hours for the quantile map")
    q = np.linspace(0.0005, 0.9995, int(w["qm_quantiles"]))
    return {"q": q.tolist(), "x": np.quantile(U, q).tolist(), "y": np.quantile(d, q).tolist(), "fit_hours": int(len(U)),
            "fit_years": [y0, y1], "mean_nasa_fit_ms": float(U.mean()), "mean_dwd_fit_ms": float(d.mean())}


def apply_quantile_map(U, qm):
    """Monotone map inside the fitted range; constant ratio beyond the end quantiles (no extrapolated slope)."""
    import numpy as np
    x, y = np.asarray(qm["x"]), np.asarray(qm["y"])
    x, idx = np.unique(x, return_index=True); y = np.maximum.accumulate(y[idx])
    U = np.asarray(U, float)
    out = np.interp(U, x, y)
    hi = U > x[-1]; lo = U < x[0]
    out = np.where(hi, U * (y[-1] / max(x[-1], 1e-9)), out)
    out = np.where(lo, U * (y[0] / max(x[0], 1e-9)) if x[0] > 0 else y[0], out)
    return np.where(np.isfinite(U), np.maximum(out, 0.0), np.nan)


def quantile_map_check(nasa_all, dwd, hub, qm, P_rated):
    """WQ on the scenario years (2024-2025, never used to fit): raw and mapped NASA vs DWD at hub height."""
    import numpy as np
    w = CONFIG["wind"]; g = CONFIG["gates_s12"]
    y0, y1 = int(w["period"][0][:4]), int(w["period"][1][:4])
    _, U, d = _common_hub_hours(nasa_all, dwd, hub, range(y0, y1 + 1))
    res = {"check_years": [y0, y1], "hours": int(len(U))}
    if len(U) < 500:
        res["status"] = "NOT_CHECKABLE"; return res
    Um = apply_quantile_map(U, qm)
    q = np.linspace(0.05, 0.95, 19)
    Ed = float(np.mean(turbine_power(d, P_rated)))
    for k, v in (("nasa_raw", U), ("nasa_qm", Um)):
        res[k] = {"mean_bias_ms": float(np.mean(v - d)), "mae_ms": float(np.mean(np.abs(v - d))),
                  "pearson_r": float(np.corrcoef(v, d)[0, 1]),
                  "quantile_rmse_ms": float(np.sqrt(np.mean((np.quantile(v, q) - np.quantile(d, q)) ** 2))),
                  "turbine_energy_ratio_vs_dwd": float(np.mean(turbine_power(v, P_rated)) / Ed) if Ed > 0 else None}
    res["mean_dwd_hub_ms"] = float(d.mean())
    ok = abs(res["nasa_qm"]["mean_bias_ms"]) <= g["qm_max_abs_bias_ms"] and \
        res["nasa_qm"]["turbine_energy_ratio_vs_dwd"] is not None and \
        g["qm_energy_ratio"][0] <= res["nasa_qm"]["turbine_energy_ratio_vs_dwd"] <= g["qm_energy_ratio"][1]
    res["status"] = "QM_VALIDATED" if ok else "QM_FAILED"
    res["note"] = ("DWD station is 25 km from the site: the map moves the reanalysis level to a MEASURED level, it does "
                   "not prove which level is right at Juelich")
    return res


# =============================================================================
# 11. STEP 9 - START-WINDOW DATASET, PRESSURE / TEMPERATURE SUB-MODELS, METRICS
# =============================================================================
def link_prev_stop(SE, SP):
    """For every system start: the preceding COMPLETE stop in the same file (if logged) -> operating pressure and
    temperature at that stop, off time and the observed stop policy (all known at the start time = causal)."""
    import numpy as np, pandas as pd
    rows = []
    if len(SE) == 0 or len(SP) == 0:
        return pd.DataFrame(columns=["event_id"])
    for p, g in SE.groupby("part_id"):
        sp = SP[(SP["part_id"] == p) & SP["off_period_complete_in_file"].astype(bool)]
        if len(sp) == 0:
            continue
        ts = sp["elapsed_s_stop"].to_numpy(float)
        for _, e in g.iterrows():
            k = np.flatnonzero(ts < e["elapsed_s_start"])
            if len(k) == 0:
                continue
            s_ = sp.iloc[k[-1]]
            if abs(s_["elapsed_s_stop"] + s_["off_duration_s"] - e["elapsed_s_start"]) > 3 * s_["file_median_dt_s"] + 30:
                continue
            rows.append({"event_id": e["sys_event_id"], "prev_p_cat_stop_bar": s_["p_cat_stop_bar"],
                         "prev_p_an_stop_bar": s_["p_an_stop_bar"], "prev_T_stop_C": s_["T_stop_C"],
                         "prev_off_s": s_["off_duration_s"], "prev_policy_cat": s_.get("policy_cat", "NA")})
    return pd.DataFrame(rows)


def start_dataset(G, SE, LINK):
    """Rows 0 <= t < window of every ELIGIBLE system start (valid operating rows of the gas frame), with the start
    state (measured pressure at the start row, first-row temperature), the integral of current since the start, the
    causal previous-stop information and (diagnostic only) the plateau pressure after the start."""
    import numpy as np, pandas as pd
    c = CONFIG["pt"]
    if len(SE) == 0:
        return pd.DataFrame()
    el = SE[SE["start_window_eligible"].astype(bool)]
    ts = G["t_since_sys_start_s"].to_numpy(float)
    inev = G["sys_event_id"].isin(set(el["sys_event_id"])).to_numpy()
    m = inev & (ts >= 0) & (ts < c["window_s"])
    cols = ["part_id", "excel_row", "session", "year", "sys_event_id", "t_since_sys_start_s", "p_cat_sys", "p_an_sys",
            "T", "I_tot", "j1", "j2", "jsum_lpf30", "jsum_lpf300", "steady"]
    D = G.loc[m, cols].rename(columns={"sys_event_id": "event_id", "t_since_sys_start_s": "t"})
    D = D.sort_values(["event_id", "t"], kind="mergesort").reset_index(drop=True)
    D["jsum"] = D["j1"].astype(float) + D["j2"].astype(float)
    I = np.nan_to_num(D["I_tot"].to_numpy(float), nan=0.0); t = D["t"].to_numpy(float)
    e = D["event_id"].to_numpy(object)
    first = np.r_[True, e[1:] != e[:-1]]
    inc = np.where(first, t * I, 0.5 * (I + np.r_[0.0, I[:-1]]) * (t - np.r_[0.0, t[:-1]]))
    D["xI_A_s"] = pd.Series(inc).groupby(e).cumsum().to_numpy()
    ev = el.set_index("sys_event_id")
    D["p0_cat"] = D["event_id"].map(ev["p_cat_sys_start_bar"]).astype(float)
    D["p0_an"] = D["event_id"].map(ev["p_an_sys_start_bar"]).astype(float)
    D["T0"] = D.groupby("event_id")["T"].transform("first").astype(float)
    L = LINK.set_index("event_id") if len(LINK) else pd.DataFrame()
    for k in ("prev_p_cat_stop_bar", "prev_p_an_stop_bar", "prev_off_s"):
        D[k] = D["event_id"].map(L[k]).astype(float) if len(L) else np.nan
    D["has_prev_stop"] = np.isfinite(D["prev_p_cat_stop_bar"].to_numpy(float)) & np.isfinite(D["prev_p_an_stop_bar"].to_numpy(float))
    # plateau after the start (DIAGNOSTIC, not causal): median of steady rows plateau_from..plateau_to of the same start
    mp = inev & (ts >= c["plateau_from_s"]) & (ts < c["plateau_to_s"]) & G["steady"].to_numpy(bool)
    P = G.loc[mp].groupby("sys_event_id")[["p_cat_sys", "p_an_sys"]].median()
    D["plateau_cat"] = D["event_id"].map(P["p_cat_sys"]) if len(P) else np.nan
    D["plateau_an"] = D["event_id"].map(P["p_an_sys"]) if len(P) else np.nan
    # ---- historical controller set point (input proxy): measured pressure at the next SETTLED row at or after t ----
    spc = CONFIG["setpoint"]
    mb = inev & (ts >= 0) & (ts < spc["build_window_s"])
    B = G.loc[mb, ["part_id", "excel_row", "sys_event_id", "t_since_sys_start_s", "p_cat_sys", "p_an_sys",
                   "dpdt_cat_bar_s", "dpdt_an_bar_s"]].sort_values(["sys_event_id", "t_since_sys_start_s"], kind="mergesort")
    for sd in ("cat", "an"):
        settled = np.abs(B[f"dpdt_{sd}_bar_s"].to_numpy(float)) <= spc["settle_rate_bar_s"]
        v = pd.Series(np.where(settled, B[f"p_{sd}_sys"].to_numpy(float), np.nan), index=B.index)
        g_ = B["sys_event_id"].to_numpy()
        sp = v.groupby(g_).bfill()
        sp = sp.groupby(g_).ffill()
        B[f"sp_{sd}"] = sp.to_numpy()
    D = D.merge(B[["part_id", "excel_row", "sp_cat", "sp_an"]], on=["part_id", "excel_row"], how="left")
    D["has_setpoint"] = D.groupby("event_id")["sp_cat"].transform(lambda x: np.isfinite(x).all()) & \
        D.groupby("event_id")["sp_an"].transform(lambda x: np.isfinite(x).all())
    D["F_h2_m3h"] = N_CELLS * np.nan_to_num(D["I_tot"].to_numpy(float), nan=0.0) / (2 * FARADAY) * VM_STP * 3600.0
    n = D.groupby("event_id")["t"].transform("size")
    ok = (n >= c["min_rows_per_start"]) & np.isfinite(D["p0_cat"]) & np.isfinite(D["p0_an"]) & np.isfinite(D["T0"])
    return D[ok.to_numpy()].reset_index(drop=True)


def fold_features(D, R):
    """Fold-dependent causal inputs (training-only constants from R)."""
    import numpy as np
    X = D.copy()
    X["t_n"] = X["t"] / CONFIG["pt"]["window_s"]
    X["xI_s"] = X["xI_A_s"] / R["I_ref_A"]                    # seconds at the reference current
    X["xI"] = X["xI_s"] / CONFIG["pt"]["window_s"]
    for sd in ("cat", "an"):
        X[f"ptgt_{sd}"] = np.where(X["has_prev_stop"], X[f"prev_p_{sd}_stop_bar"], R[f"p_set_{sd}_bar"])
    X["Ttgt"] = T_op_of_I(R, AREA_CM2 * X["jsum_lpf300"].to_numpy(float))
    X["has_prev_stop_f"] = X["has_prev_stop"].astype(float)
    return X


def side_matrix(X, sd):
    import numpy as np
    return np.column_stack([X["t_n"], X["xI"], X[f"p0_{sd}"], X[f"ptgt_{sd}"], X[f"ptgt_{sd}"] - X[f"p0_{sd}"],
                            X["jsum"], X["jsum_lpf300"], X["T0"], X["has_prev_stop_f"]]).astype(np.float64)


def T_matrix(X):
    import numpy as np
    return np.column_stack([X["t_n"], X["xI"], X["T0"], X["Ttgt"], X["jsum"], X["jsum_lpf300"],
                            X["jsum_lpf30"]]).astype(np.float64)


def fo_fit(X, sd, target_col):
    """First-order build-up y = yt - (yt - y0) exp(-drv / tau): constant tau (drv = t) vs current-scaled tau
    (drv = integral of I / I_ref); every start weighted equally; choice by TRAIN RMSE."""
    import numpy as np
    groups = []
    for _, g in X.groupby("event_id", sort=False):
        yt = g[target_col].to_numpy(float)
        if not np.isfinite(yt).all():
            continue
        groups.append({"t": g["t"].to_numpy(float), "x_I": g["xI_s"].to_numpy(float), "y": g[f"p_{sd}_sys"].to_numpy(float),
                       "y0": float(g[f"p0_{sd}"].iloc[0]), "yt": float(yt[0])})
    if len(groups) < CONFIG["rules"]["min_events"]:
        return {"status": "NOT_IDENTIFIED", "events": len(groups)}
    ta, ra, ea = _fit_first_order(groups, "t")
    tb, rb, eb = _fit_first_order(groups, "x_I")
    return {"status": "IDENTIFIED", "events": len(groups), "selected": "constant_tau" if ra <= rb else "current_scaled_tau",
            "tau_s": ta if ra <= rb else tb, "constant_tau": {"tau_s": ta, "train_rmse": ra, "at_grid_edge": ea},
            "current_scaled_tau": {"tau_s": tb, "train_rmse": rb, "at_grid_edge": eb}}


def fo_predict(X, sd, f, target_col):
    import numpy as np
    if f.get("status") != "IDENTIFIED":
        return X[f"p0_{sd}"].to_numpy(float)
    drv = X["t"].to_numpy(float) if f["selected"] == "constant_tau" else X["xI_s"].to_numpy(float)
    yt = X[target_col].to_numpy(float); y0 = X[f"p0_{sd}"].to_numpy(float)
    return yt - (yt - y0) * np.exp(-np.maximum(drv, 0) / f["tau_s"])


def rule_s8_pressure(X, R, sd):
    """Step-8 rule (P1): first-order to the TRAINING median operating pressure with the Step-8 tau."""
    import numpy as np
    return sim_pressure(R, sd, X["t"].to_numpy(float), X["xI_s"].to_numpy(float), X[f"p0_{sd}"].to_numpy(float),
                        R[f"p_set_{sd}_bar"]) + 0.0 * np.ones(len(X))


def rule_temperature(X, R):
    """T1: first-order heating from the start temperature to T_op(I) (training map, training tau)."""
    return sim_temperature(R, X["t"].to_numpy(float), X["T0"].to_numpy(float), X["Ttgt"].to_numpy(float))


class ResModel:
    """Residual DNN on a physical reference (GasNet architecture): y = ref + r(x, ref)."""
    def __init__(self, net, mu, sd, tmu, tsd, device):
        self.net, self.mu, self.sd, self.tmu, self.tsd, self.device = net, mu, sd, tmu, tsd, device

    def predict(self, Xm, ref):
        import numpy as np, torch
        Z = ((Xm - self.mu) / self.sd).astype(np.float32)
        r = ((np.asarray(ref, float) - self.tmu) / self.tsd).astype(np.float32)
        z = predict_std(self.net, torch.as_tensor(Z, device=self.device), torch.as_tensor(r, device=self.device))
        return z * self.tsd + self.tmu


def fit_res_model(rtag, out, ch, Xtr, rtr, ytr, str_, Xva, rva, yva, sva, seed, device):
    """Train (or reload a finished run with the same config hash) one residual DNN; train-only scaling."""
    import numpy as np, pandas as pd, torch
    c = CONFIG["pt"]
    rdir = out / "runs" / rtag
    done = rdir / "RESULT.json"
    if done.is_file() and (rdir / "MODEL.pt").is_file():
        res = json.loads(done.read_text())
        if res["config_sha256"] == ch:
            net = net_gas(Xtr.shape[1], True, c["dropout"]).to(device)
            net.load_state_dict(torch.load(rdir / "MODEL.pt", map_location=device, weights_only=True))
            sc = res["scaling"]
            return ResModel(net, np.array(sc["mu"]), np.array(sc["sd"]), sc["tmu"], sc["tsd"], device)
    rdir.mkdir(parents=True, exist_ok=True)
    mu, sd = _scaler(Xtr)
    tmu, tsd = float(np.mean(ytr)), max(float(np.std(ytr)), 1e-6)
    n_s = pd.Series(str_).map(pd.Series(str_).value_counts()).to_numpy(float)
    w = 1.0 / np.sqrt(n_s); w = (w / w.mean()).astype(np.float32)
    data = {"Xtr": ((Xtr - mu) / sd).astype(np.float32), "Rtr": ((rtr - tmu) / tsd).astype(np.float32),
            "ytr": ((ytr - tmu) / tsd).astype(np.float32), "wtr": w,
            "Xva": ((Xva - mu) / sd).astype(np.float32), "Rva": ((rva - tmu) / tsd).astype(np.float32)}
    t0 = time.time()
    net, hist = train_net(lambda: net_gas(Xtr.shape[1], True, c["dropout"]), data, c["hp"], seed, device, rdir, ch,
                          lambda p: date_rmse_soft(sva, yva, p * tsd + tmu))
    torch.save(net.state_dict(), rdir / "MODEL.pt")
    write_json(done, {"config_sha256": ch, "tag": rtag, "epochs": len(hist), "train_seconds": round(time.time() - t0, 1),
                      "scaling": {"mu": mu.tolist(), "sd": sd.tolist(), "tmu": tmu, "tsd": tsd}})
    rp = rdir / "RESUME.pt"
    if rp.is_file():
        rp.unlink()
    return ResModel(net, mu, sd, tmu, tsd, device)


def reg_metrics(y, p):
    import numpy as np
    y, p = np.asarray(y, float), np.asarray(p, float)
    ok = np.isfinite(y) & np.isfinite(p)
    y, p = y[ok], p[ok]
    if len(y) < 3:
        return {"n": int(len(y)), "rmse": float("nan"), "mae": float("nan"), "r2": float("nan"), "bias": float("nan")}
    ss = float(np.sum((y - y.mean()) ** 2))
    return {"n": int(len(y)), "rmse": float(np.sqrt(np.mean((p - y) ** 2))), "mae": float(np.mean(np.abs(p - y))),
            "r2": float(1 - np.sum((y - p) ** 2) / ss) if ss > 0 else float("nan"), "bias": float(np.mean(p - y))}


def at_time_rows(X, t_eval, tol=20.0):
    """Index of the row closest to t_eval (within tol) for every start."""
    import numpy as np
    d = np.abs(X["t"].to_numpy(float) - t_eval)
    tmp = X.assign(_d=d)[d <= tol]
    if len(tmp) == 0:
        return np.array([], int)
    return tmp.groupby("event_id")["_d"].idxmin().to_numpy()


def ramp_sim(X, sd, rs, k, Tcol):
    """Set point + physics build-up on the measured row grid of every start (see header). Rising rate =
    k * T_gas * F / (V * c) [bar/s]; F = Faraday flow of the side (H2 for cathode, O2 = H2/2 for anode)."""
    import numpy as np
    out = np.full(len(X), np.nan)
    t = X["t"].to_numpy(float); sp = X[f"sp_{sd}"].to_numpy(float); p0 = X[f"p0_{sd}"].to_numpy(float)
    F = X["F_h2_m3h"].to_numpy(float) * (1.0 if sd == "cat" else 0.5)
    Tg = gas_T_kelvin(X[Tcol].to_numpy(float), rs["gas_T_mode"])
    rate = k * Tg * F / (rs["V_m3"] * STORAGE_C)
    e = X["event_id"].to_numpy(object)
    starts = np.flatnonzero(np.r_[True, e[1:] != e[:-1]])
    ends = np.r_[starts[1:], len(X)]
    for a, b in zip(starts, ends):
        p, tp = p0[a], 0.0
        for i in range(a, b):
            dt_ = max(t[i] - tp, 0.0)
            target = sp[i]
            if not np.isfinite(target):
                out[i] = np.nan; tp = t[i]; continue
            p = min(target, p + rate[i] * dt_) if p < target else target
            out[i] = p; tp = t[i]
    return out


def fit_pt_fold(D, R, roles, tag, out, ch, device, rs_side):
    """Pressure (set point + physics build-up) and temperature candidates for one fold. rs_side = train-only
    storage terms of the gas hybrid per side ('cat' from H2, 'an' from O2). Returns (val+test predictions, fits,
    validation selection table)."""
    import numpy as np, pandas as pd
    c = CONFIG["pt"]; spc = CONFIG["setpoint"]
    X = fold_features(D, R)
    role = X["session"].map(roles).fillna("none").to_numpy()
    tr, va = X[role == "train"].copy(), X[role == "val"].copy()
    keep = X[(role == "val") | (role == "test")].copy()
    keep["role"] = role[(role == "val") | (role == "test")]
    fits, sel = {}, []
    if tr["event_id"].nunique() < CONFIG["rules"]["min_events"] or va["event_id"].nunique() < 1:
        return None, {"status": "INSUFFICIENT_STARTS", "train_starts": int(tr["event_id"].nunique()),
                      "val_starts": int(va["event_id"].nunique())}, pd.DataFrame(), None
    # ---- temperature first (the pressure build-up uses the simulated gas temperature) ----
    for frame in (tr, va, keep):
        frame["T1"] = rule_temperature(frame, R)
    preds_k, preds_tr, preds_va, tmodels = [], [], [], []
    for s in c["seeds"]:
        mdl = fit_res_model(f"{tag}__PT_T__seed{s}", out, ch, T_matrix(tr), tr["T1"].to_numpy(float), tr["T"].to_numpy(float),
                            tr["session"].to_numpy(), T_matrix(va), va["T1"].to_numpy(float), va["T"].to_numpy(float),
                            va["session"].to_numpy(), s, device)
        tmodels.append(mdl)
        preds_k.append(mdl.predict(T_matrix(keep), keep["T1"].to_numpy(float)))
        preds_tr.append(mdl.predict(T_matrix(tr), tr["T1"].to_numpy(float)))
        preds_va.append(mdl.predict(T_matrix(va), va["T1"].to_numpy(float)))
    keep["T2"] = np.mean(preds_k, 0)
    tr = tr.assign(T2=np.mean(preds_tr, 0)); va = va.assign(T2=np.mean(preds_va, 0))
    keep["T0m"] = keep["T0"]
    v = keep["role"] == "val"
    r1_, r2_ = reg_metrics(keep.loc[v, "T"], keep.loc[v, "T1"])["rmse"], reg_metrics(keep.loc[v, "T"], keep.loc[v, "T2"])["rmse"]
    tsel = "T2" if r2_ < r1_ else "T1"
    keep["TSEL"] = keep[tsel]; tr = tr.assign(TSEL=tr[tsel]); va = va.assign(TSEL=va[tsel])
    sel.append({"quantity": "T", "val_rmse_T1": r1_, "val_rmse_T2": r2_, "selected": tsel})
    # ---- pressure ----
    objs = {"T_models": tmodels, "T_selected": tsel, "k": {}, "k_sse": {}}
    lo, hi, nk = spc["k_grid"]
    for sd in ("cat", "an"):
        y = f"p_{sd}_sys"
        rs = rs_side[sd]
        keep[f"P0_{sd}"] = keep[f"p0_{sd}"]
        keep[f"P1_{sd}"] = rule_s8_pressure(keep, R, sd)
        f2 = fo_fit(tr, sd, f"ptgt_{sd}"); fits[f"P2_causal_FO_{sd}"] = f2
        keep[f"P2_{sd}"] = fo_predict(keep, sd, f2, f"ptgt_{sd}")
        trs = tr[tr["has_setpoint"]]
        best = None
        kg = np.linspace(lo, hi, int(nk))
        ev_u, ev_inv = np.unique(trs["event_id"].to_numpy(object).astype(str), return_inverse=True)
        sse = np.zeros((len(ev_u), len(kg)))
        for ik, kk in enumerate(kg):
            pk = ramp_sim(trs, sd, rs, kk, "TSEL")
            r_ = reg_metrics(trs[y], pk)["rmse"]
            err = trs[y].to_numpy(float) - pk
            okk = np.isfinite(err)
            sse[:, ik] = np.bincount(ev_inv[okk], weights=err[okk] ** 2, minlength=len(ev_u))
            if np.isfinite(r_) and (best is None or r_ < best[1]):
                best = (float(kk), r_)
        ev_sess = trs.groupby(trs["event_id"].astype(str))["session"].first().reindex(ev_u).to_numpy()
        objs["k_sse"][sd] = {"events": ev_u, "sessions": ev_sess, "k_grid": kg, "sse": sse, "V0_m3": float(rs["V_m3"])}
        kfit = best[0] if best else 1.0
        fits[f"P5_k_fitted_{sd}"] = {"k": kfit, "train_rmse_bar": best[1] if best else None,
                                     "k_grid": spc["k_grid"], "at_grid_edge": bool(best and kfit in (lo, hi)),
                                     "V_m3": rs["V_m3"], "gas_T_mode": rs["gas_T_mode"]}
        keep[f"P4_{sd}"] = ramp_sim(keep, sd, rs, 1.0, "TSEL")
        keep[f"P5_{sd}"] = ramp_sim(keep, sd, rs, kfit, "TSEL")
        vs = v & keep["has_setpoint"]
        r4 = reg_metrics(keep.loc[vs, y], keep.loc[vs, f"P4_{sd}"])["rmse"]
        r5 = reg_metrics(keep.loc[vs, y], keep.loc[vs, f"P5_{sd}"])["rmse"]
        bsel = "P5" if (np.isfinite(r5) and (not np.isfinite(r4) or r5 < r4)) else "P4"
        keep[f"PSEL_{sd}"] = keep[f"{bsel}_{sd}"]
        objs["k"][sd] = 1.0 if bsel == "P4" else kfit
        objs["k_sse"][sd]["selected"] = bsel
        sel.append({"quantity": f"p_{sd}", "val_rmse_P4_k1": r4, "val_rmse_P5_kfit": r5, "k_fitted": kfit, "selected": bsel})
    fits["status"] = "FITTED"
    fits["selected_k"] = dict(objs["k"])
    fits["temperature_selected"] = tsel
    return keep, fits, pd.DataFrame(sel), objs


PT_MODELS = {"cat": ["P0", "P1", "P2", "P4", "P5", "PSEL"], "an": ["P0", "P1", "P2", "P4", "P5", "PSEL"],
             "T": ["T0m", "T1", "T2", "TSEL"]}
PT_LABEL = {"P0": "persistence", "P1": "Step-8 rule", "P2": "causal first-order (Step 9)",
            "P4": "set point + physics build-up (k = 1)", "P5": "set point + build-up (k fitted)",
            "PSEL": "selected (validation)", "T0m": "persistence", "T1": "first-order rule", "T2": "hybrid DNN",
            "TSEL": "selected (validation)"}
PT_SUBSETS = {"starts_with_setpoint": "has_setpoint", "all_starts": None, "starts_with_previous_stop": "has_prev_stop"}


def pt_metrics(K, tag):
    """Test-row metrics (all eligible starts and the causal-setpoint subset), and per-start metrics at fixed times."""
    import pandas as pd
    rows = []
    te = K[K["role"] == "test"]
    for subset, flag in PT_SUBSETS.items():
        S = te if flag is None else te[te[flag].astype(bool)]
        for q, models in PT_MODELS.items():
            ycol = "T" if q == "T" else f"p_{q}_sys"
            for m in models:
                col = m if q == "T" else f"{m}_{q}"
                rows.append({**tag, "subset": subset, "quantity": ycol, "model": m, "label": PT_LABEL[m],
                             "starts": int(S["event_id"].nunique()), **reg_metrics(S[ycol], S[col]), "eval": "all_rows_0_900s"})
                for te_ in CONFIG["pt"]["eval_at_s"]:
                    k = at_time_rows(S, te_)
                    if len(k):
                        rows.append({**tag, "subset": subset, "quantity": ycol, "model": m, "label": PT_LABEL[m],
                                     "starts": int(len(k)), **reg_metrics(S.loc[k, ycol], S.loc[k, col]), "eval": f"at_{int(te_)}s"})
    return pd.DataFrame(rows)


def cooling_metrics(SPte, R, tag):
    import numpy as np, pandas as pd
    if len(SPte) == 0:
        return pd.DataFrame()
    s = SPte[SPte["off_period_complete_in_file"].astype(bool)]
    s = s[np.isfinite(s["T_stop_C"]) & np.isfinite(s["T_end_C"]) & np.isfinite(s["off_duration_s"])]
    if len(s) == 0:
        return pd.DataFrame()
    pc1 = T_after(R, s["T_stop_C"].to_numpy(float), s["off_duration_s"].to_numpy(float))
    return pd.DataFrame([{**tag, "model": "C0_persistence", **reg_metrics(s["T_end_C"], s["T_stop_C"])},
                         {**tag, "model": "C1_first_order_cooling", **reg_metrics(s["T_end_C"], pc1)}])


# =============================================================================
# 12. COUPLED REPLAY: measured CURRENT only -> sub-model p, T -> G5 gas twin
# =============================================================================
def replay_with(X, pc, pa, Tm, rs, target):
    """X = measured start-window rows (gas population) with p0_cat, p0_an, T0. pc/pa/Tm = predicted pressures and
    temperature at those rows. The storage driver is recomputed from the PREDICTED p/T (centred difference, same
    definition as the data); before the start p, T = the measured start values (plant off)."""
    import numpy as np, pandas as pd
    c = CONFIG; pa_ = c["p_atm_bar"]
    h = rs["deriv_window_s"] / 2.0
    Y = X.copy()
    Y["p_cat_sys"] = pc; Y["p_an_sys"] = pa; Y["T"] = Tm
    sd = "p_cat_sys" if target == "h2" else "p_an_sys"
    Dcol = f"D_{target}_{rs['index']}"
    out = np.full(len(Y), np.nan)
    tt = Y["t_since_sys_start_s"].to_numpy(float)
    pv = Y[sd].to_numpy(float); Tv = Y["T"].to_numpy(float)
    p0v = Y["p0_cat" if target == "h2" else "p0_an"].to_numpy(float); T0v = Y["T0"].to_numpy(float)
    e = Y["sys_event_id"].to_numpy(object)
    order = np.argsort(e.astype(str), kind="mergesort")
    es = e.astype(str)[order]
    bounds = np.flatnonzero(np.r_[True, es[1:] != es[:-1], True])
    for a, b in zip(bounds[:-1], bounds[1:]):
        k = order[a:b]
        k = k[np.argsort(tt[k])]
        t_, p_, T_ = tt[k], pv[k], Tv[k]
        p0, T0 = p0v[k[0]], T0v[k[0]]
        pre_t = [-c["replay"]["pad_s"], 0.0] if t_[0] > 0 else [-c["replay"]["pad_s"]]
        tg = np.r_[pre_t, t_, t_[-1] + c["replay"]["pad_s"]]
        rg = np.r_[[p0] * len(pre_t), p_, p_[-1]] + pa_
        Tg = gas_T_kelvin(np.r_[[T0] * len(pre_t), T_, T_[-1]], rs["gas_T_mode"])
        ratio = rg / Tg
        out[k] = STORAGE_C * (np.interp(t_ + h, tg, ratio) - np.interp(t_ - h, tg, ratio)) / (2 * h)
    Y[Dcol] = out
    return Y


# =============================================================================
# 13. FOLD RUNNER
# =============================================================================
def gate_ok(tr, va, te):
    g = CONFIG["gate"]
    n = {"train_rows": len(tr), "val_rows": len(va), "test_rows": len(te), "train_dates": tr["session"].nunique(),
         "val_dates": va["session"].nunique(), "test_dates": te["session"].nunique()}
    return all(n[k] >= g[k] for k in g), n


def load_or_train_gas(rtag, out, ch, target, tr, va, refs, seed, device):
    """Train G5 (or reload a finished run with the SAME config hash). Returns the GasModel."""
    import numpy as np, pandas as pd, torch
    rdir = out / "runs" / rtag
    done = rdir / "RESULT.json"
    fset, residual, rkind = GAS_MODEL_SPEC["G5_residual_storage"]
    if done.is_file() and (rdir / "MODEL.pt").is_file():
        res = json.loads(done.read_text())
        if res["config_sha256"] == ch:
            sc = res["scaling_train_only"]
            net = net_gas(len(GAS_FEATS[fset]), residual, CONFIG["gas_dropout"][target]).to(device)
            net.load_state_dict(torch.load(rdir / "MODEL.pt", map_location=device, weights_only=True))
            log(f"   reuse {rtag}")
            return GasModel("G5_residual_storage", net, np.array(sc["mu"]), np.array(sc["sd"]), GAS_FEATS[fset],
                            refs[rkind], target, sc["target_mean"], sc["target_sd"], device)
    rdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    model, hist, scal = fit_gas("G5_residual_storage", target, tr, va, refs, seed, device, rdir, ch)
    torch.save(model.net.state_dict(), rdir / "MODEL.pt")
    write_csv(pd.DataFrame(hist), rdir / "HISTORY.csv")
    write_json(done, {"config_sha256": ch, "tag": rtag, "epochs": len(hist), "train_seconds": round(time.time() - t0, 1),
                      "scaling_train_only": scal})
    rp = rdir / "RESUME.pt"
    if rp.is_file():
        rp.unlink()
    log(f"   {rtag}: {len(hist)} ep, {time.time() - t0:.0f} s")
    return model


REPLAY_VARIANTS = {"MEASURED_PT": None, "RULE_S8": ("P1", "T1"), "CAUSAL_FO_S9": ("P2", "TSEL"),
                   "SETPOINT_PHYSICS": ("PSEL", "TSEL"), "PERSISTENCE": ("P0", "T0m")}
GATE_VARIANT = "SETPOINT_PHYSICS"
PRIMARY_SUBSET = "starts_with_setpoint"


def storage_session_stats(tr, target, ref):
    """Per-session weighted sufficient statistics of the selected storage reference y = alpha F - beta D (weights =
    1 / rows of the session, as in fit_gas_reference) -> exact refits for session-cluster bootstrap draws."""
    import numpy as np, pandas as pd
    F = tr[f"ideal_{target}_m3h"].to_numpy(float); D = tr[f"D_{target}_{ref['index']}"].to_numpy(float)
    y = tr["y"].to_numpy(float); w = _session_w(tr)
    d = pd.DataFrame({"session": tr["session"].to_numpy(), "FF": w * F * F, "FD": w * F * D, "DD": w * D * D,
                      "Fy": w * F * y, "Dy": w * D * y})
    return d.groupby("session")[["FF", "FD", "DD", "Fy", "Dy"]].sum()


def solve_storage(ss_sum):
    """alpha, beta >= 0 from summed sufficient statistics (normal equations of y = alpha F - beta D)."""
    import numpy as np
    FF, FD, DD, Fy, Dy = (float(ss_sum[k]) for k in ("FF", "FD", "DD", "Fy", "Dy"))
    det = FF * DD - FD * FD
    if det > 1e-18 * max(FF * DD, 1e-30):
        a = (Fy * DD - Dy * FD) / det
        b = (Fy * FD - FF * Dy) / det
        if a > 0 and b >= 0:
            return a, b
    return max(Fy / FF, 1e-6) if FF > 0 else 1.0, 0.0


def run_fold(protocol, fold, lab, G, D, SE, SP, gpop, out, device, ch, store):
    import numpy as np, pandas as pd
    c = CONFIG; W = c["penalty"]["window_s"]
    tag = {"protocol": protocol, "fold": fold}
    roles = dict(lab)
    train_s = {s_ for s_, v in roles.items() if v == "train"}
    test_s = {s_ for s_, v in roles.items() if v == "test"}
    R = fit_plant_rules(G[G["session"].isin(train_s)], SE[SE["session"].isin(train_s)] if len(SE) else SE,
                        SP[SP["session"].isin(train_s)] if len(SP) else SP)
    store["rules"][(protocol, fold)] = R
    ptag = f"{protocol}__{fold}"
    sets = {}
    for target in c["gas_targets"]:
        d = gpop[target]
        r, nun = roles_for(d, lab)
        qv = d["qc_valid"].to_numpy(bool)
        tr = d[(r == "train") & qv].iloc[::c["train_stride_gas"]]
        va = d[(r == "val") & qv].iloc[::c["train_stride_gas"]]
        te = d[r == "test"]
        ok, n = gate_ok(tr, va, te)
        store["tasks"].append({**tag, "target": target, **n, "status": "RUN" if ok else "INSUFFICIENT_COVERAGE",
                               "unassigned_rows": nun})
        if not ok:
            continue
        store["tasks"][-1].update(leakage_check(tr, va, te, f"{protocol}/{fold}/{target}"))
        refs = {k: fit_gas_reference(tr, target, k) for k in ("static", "storage")}
        sets[target] = (tr, va, te, refs)
        if protocol == "P2_session_holdout":
            store.setdefault("storage_ss", {})[target] = storage_session_stats(tr, target, refs["storage"])
    if set(sets) != set(c["gas_targets"]):
        log("   gas populations insufficient for this fold")
        return
    rs_side = {"cat": sets["h2"][3]["storage"], "an": sets["o2"][3]["storage"]}
    K, fits, SEL, objs = fit_pt_fold(D, R, roles, ptag, out, ch, device, rs_side)
    store["fits"][(protocol, fold)] = fits
    if K is None:
        log(f"   pressure/temperature sub-models not fitted: {fits}")
        return
    store["pt_metrics"].append(pt_metrics(K, tag))
    store["selection"].append(SEL.assign(**tag))
    store["cooling"].append(cooling_metrics(SP[SP["session"].isin(test_s)] if len(SP) else SP, R, tag))
    if protocol == "P2_session_holdout":
        store["examples"] = K[K["role"] == "test"]
    Kt = K[K["role"] == "test"]
    kcols = ["part_id", "excel_row", "p0_cat", "p0_an", "T0", "has_prev_stop", "has_setpoint", "sp_cat", "sp_an"] + \
        [f"{m}_{sd}" for sd in ("cat", "an") for m in ("P0", "P1", "P2", "PSEL")] + ["T0m", "T1", "TSEL"]
    for target in c["gas_targets"]:
        tr, va, te, refs = sets[target]
        rs = refs["storage"]
        steady_tr = tr[tr["steady"].to_numpy(bool)]
        cyc = float(np.median(steady_tr["cycle_time_min"])) if len(steady_tr) else 30.0
        store["params"].append({**tag, "target": target, "alpha": rs["alpha"], "V_m3": rs["V_m3"],
                                "deriv_window_s": rs["deriv_window_s"], "gas_T_mode": rs["gas_T_mode"]})
        models = [load_or_train_gas(f"{protocol}__{fold}__{target}__G5__seed{s}", out, ch, target, tr, va, refs, s, device)
                  for s in c["gas_seeds"]]
        if protocol == "P2_session_holdout":
            store["twin"][target] = {"models": models, "rs": rs, "cyc": cyc}
            store["twin_pt"] = objs; store["twin_rules"] = R
        elig = dict(zip(SE["sys_event_id"], SE["start_window_eligible"].astype(bool))) if len(SE) else {}
        ts = te["t_since_sys_start_s"].to_numpy(float)
        m = (ts < W) & pd.Series(te["sys_event_id"].to_numpy(object)).map(elig).fillna(False).to_numpy(bool) & \
            te["qc_valid"].to_numpy(bool)
        X = te[m].merge(Kt[kcols], on=["part_id", "excel_row"], how="inner")
        if len(X) == 0:
            continue
        y = X["y"].to_numpy(float)
        e_ = X["sys_event_id"].to_numpy(object); t_ = X["t_since_sys_start_s"].to_numpy(float)
        dts = np.where(np.isfinite(X["file_median_dt_s"].to_numpy(float)), X["file_median_dt_s"].to_numpy(float), 2.0)
        fr = c["penalty"]["delivery_fraction"]
        cfm = counterfactual_frame(X, target, rs, cyc)
        cm = np.mean([mm.predict(cfm) for mm in models], 0)
        E = window_penalties(e_, t_, dts, cm, y, W, fr).rename(columns={"penalty_Nm3": "penalty_measured_Nm3",
                                                                        "t_delivery_s": "t_delivery_measured_s"})
        for vname, spec in REPLAY_VARIANTS.items():
            if spec is None:
                Y = X
            else:
                Y = replay_with(X, X[f"{spec[0]}_cat"].to_numpy(float), X[f"{spec[0]}_an"].to_numpy(float),
                                X[spec[1]].to_numpy(float), rs, target)
            okr = np.isfinite(Y[f"D_{target}_{rs['index']}"].to_numpy(float))
            pv = np.full(len(Y), np.nan); cv = np.full(len(Y), np.nan)
            pv[okr] = np.mean([mm.predict(Y[okr]) for mm in models], 0)
            cv[okr] = np.mean([mm.predict(counterfactual_frame(Y[okr], target, rs, cyc)) for mm in models], 0)
            P = window_penalties(e_, t_, dts, cv, pv, W, fr)[["event_id", "penalty_Nm3", "t_delivery_s"]].rename(
                columns={"penalty_Nm3": f"penalty_{vname}_Nm3", "t_delivery_s": f"t_delivery_{vname}_s"})
            E = E.merge(P, on="event_id", how="left")
            if spec is not None:
                Dc = f"D_{target}_{rs['index']}"
                for subset, mk in (("all_starts", np.ones(len(X), bool)), (PRIMARY_SUBSET, X["has_setpoint"].to_numpy(bool)),
                                   ("starts_with_previous_stop", X["has_prev_stop"].to_numpy(bool))):
                    store["pt_rows_replay"].append({**tag, "target": target, "variant": vname, "subset": subset,
                                                    **{f"driver_{k}": v for k, v in reg_metrics(X[Dc].to_numpy(float)[mk],
                                                                                                Y[Dc].to_numpy(float)[mk]).items()}})
        # ---- Step 14: UNIFIED end-to-end replay (measured power in; current, T, p simulated by the twin) ----
        vt = store.get("volt", {}).get((protocol, fold))
        okU = unified_eligible(X) if vt is not None else np.zeros(len(X), bool)
        if okU.any():
            Xu = X[okU]
            E["I_mean_measured_A"] = E["event_id"].map(pd.Series(Xu["I_tot"].to_numpy(float)).groupby(Xu["sys_event_id"].to_numpy(object)).mean())
            vlist = [("UNIFIED", "unified", Xu), ("UNIFIED_MAP", "map", Xu)]
            if all(f"u_stack_V{k}" in Xu.columns for k in (1, 2)):
                sv = Xu[["u_stack_V1", "u_stack_V2"]].to_numpy(float)
                okS = pd.Series(np.all(np.isfinite(sv) & (sv > 0), axis=1)).groupby(Xu["sys_event_id"].to_numpy(object)).transform("all").to_numpy(bool)
                if okS.any():
                    vlist.append(("UNIFIED_STACKV", "unified_stackV", Xu[okS]))
            for vname, mode, Xv in vlist:
                Yu, uinfo = unified_inputs(Xv, R, objs, rs_side, vt, mode)
                Yu = replay_with(Yu, Yu["p_cat_sys"].to_numpy(float), Yu["p_an_sys"].to_numpy(float), Yu["T"].to_numpy(float),
                                 rs, target)
                okr = np.isfinite(Yu[f"D_{target}_{rs['index']}"].to_numpy(float))
                pv = np.full(len(Yu), np.nan); cv = np.full(len(Yu), np.nan)
                pv[okr] = np.mean([mm.predict(Yu[okr]) for mm in models], 0)
                cv[okr] = np.mean([mm.predict(counterfactual_frame(Yu[okr], target, rs, cyc)) for mm in models], 0)
                eu = Yu["sys_event_id"].to_numpy(object); tu = Yu["t_since_sys_start_s"].to_numpy(float)
                dtu = np.where(np.isfinite(Yu["file_median_dt_s"].to_numpy(float)), Yu["file_median_dt_s"].to_numpy(float), 2.0)
                PU = window_penalties(eu, tu, dtu, cv, pv, W, fr)[["event_id", "penalty_Nm3", "t_delivery_s"]].rename(
                    columns={"penalty_Nm3": f"penalty_{vname}_Nm3", "t_delivery_s": f"t_delivery_{vname}_s"})
                E = E.merge(PU, on="event_id", how="left")
                Im = pd.Series(Yu["I_tot_measured"].to_numpy(float)).groupby(eu).mean()
                Is = pd.Series(Yu["I_tot"].to_numpy(float)).groupby(eu).mean()
                del Im
                E[f"I_mean_{vname}_A"] = E["event_id"].map(Is)
                E[f"I_rel_err_{vname}"] = E[f"I_mean_{vname}_A"] / E["I_mean_measured_A"] - 1.0
                store["unified_rows"].append(unified_row_metrics(Yu, tag, target, vname))
                store["unified_info"].append({**tag, "target": target, "variant": vname, **uinfo})
                if protocol == "P2_session_holdout" and target == "h2" and vname == "UNIFIED":
                    store["unified_example"] = Yu
        E["unified_eligible"] = E["event_id"].isin(set(X.loc[okU, "sys_event_id"]))
        E["session"] = E["event_id"].map(dict(zip(e_, X["session"].to_numpy())))
        E["has_prev_stop"] = E["event_id"].map(dict(zip(e_, X["has_prev_stop"].to_numpy())))
        E["has_setpoint"] = E["event_id"].map(dict(zip(e_, X["has_setpoint"].to_numpy())))
        E["usable"] = E["covered_s"] / W >= c["penalty"]["min_coverage"]
        jm = pd.Series(0.5 * (X["j1"].to_numpy(float) + X["j2"].to_numpy(float))).groupby(e_).mean()
        E["j_mean_window_Acm2"] = E["event_id"].map(jm)
        store["replay"].append(E.assign(**tag, target=target))


def decisions(store):
    import numpy as np, pandas as pd
    c = CONFIG; g = c["gates"]
    rng = np.random.default_rng(c["seed"])
    M = pd.concat(store["pt_metrics"], ignore_index=True) if store["pt_metrics"] else pd.DataFrame()
    E = pd.concat(store["replay"], ignore_index=True) if store["replay"] else pd.DataFrame()
    rows = []
    for (p, f, t), x in (E[E["usable"]].groupby(["protocol", "fold", "target"]) if len(E) else []):
        for subset, S in (("all_starts", x), (PRIMARY_SUBSET, x[x["has_setpoint"].astype(bool)]),
                          ("starts_with_previous_stop", x[x["has_prev_stop"].astype(bool)])):
            for v in REPLAY_VARIANTS:
                a = agreement(S["penalty_measured_Nm3"], S[f"penalty_{v}_Nm3"], S["session"], rng, 300)
                rows.append({"protocol": p, "fold": f, "target": t, "subset": subset, "variant": v,
                             "starts": int(len(S)), "r2": a.get("r2"), "total_ratio": a.get("total_ratio_pred_over_meas"),
                             "median_abs_rel_error": a.get("median_abs_rel_error"),
                             "median_measured_Nm3": a.get("median_measured")})
    RS = pd.DataFrame(rows)
    V = {}
    prim = PRIMARY_SUBSET

    def mrow(q, model, subset=prim):
        x = M[(M["protocol"] == "P2_session_holdout") & (M["subset"] == subset) & (M["quantity"] == q) &
              (M["model"] == model) & (M["eval"] == "all_rows_0_900s")] if len(M) else M
        return x.iloc[0].to_dict() if len(x) else {}
    gp = {}
    for q in ("p_cat_sys", "p_an_sys"):
        s_, r1 = mrow(q, "PSEL"), mrow(q, "P1")
        gp[q] = {"selected": s_, "rule_s8": r1,
                 "pass": bool(s_ and s_["r2"] >= g["p_r2_min"] and s_["rmse"] <= g["p_rmse_max_bar"])}
    V["G_P_pressure"] = {**gp, "status": "PASS" if all(v["pass"] for v in gp.values()) else "FAIL"}
    tsel = mrow("T", "TSEL")
    V["G_T_temperature"] = {"selected": tsel, "status": "PASS" if tsel and tsel["rmse"] <= g["T_rmse_max_K"] else "FAIL"}
    gr = {}
    for t in c["gas_targets"]:
        x = RS[(RS["protocol"] == "P2_session_holdout") & (RS["target"] == t) & (RS["subset"] == prim)] if len(RS) else RS
        sub = x[x["variant"] == GATE_VARIANT].iloc[0].to_dict() if len(x[x["variant"] == GATE_VARIANT]) else {}
        meas = x[x["variant"] == "MEASURED_PT"].iloc[0].to_dict() if len(x[x["variant"] == "MEASURED_PT"]) else {}
        ok = bool(sub) and sub.get("starts", 0) >= 3 and (sub["r2"] or -9) >= g["replay_r2_min"] and \
            g["replay_ratio_band"][0] <= (sub["total_ratio"] or 0) <= g["replay_ratio_band"][1]
        gr[t] = {"submodel": sub, "measured_pt_reference": meas, "pass": ok}
    V["G_R_coupled_replay"] = {**gr, "status": "PASS" if gr.get("h2", {}).get("pass") else "FAIL",
                               "gate_on": "H2 (O2 reported)"}
    allok = all(V[k]["status"] == "PASS" for k in ("G_P_pressure", "G_T_temperature", "G_R_coupled_replay"))
    V["DIGITAL_TWIN"] = "DIGITAL_TWIN_VALIDATED_WITH_SETPOINT_INPUT" if allok else \
        "NOT_VALIDATED (failed: " + ", ".join(k for k in ("G_P_pressure", "G_T_temperature", "G_R_coupled_replay")
                                             if V[k]["status"] != "PASS") + ")"
    V["primary_subset"] = prim
    return M, E, RS, V


# =============================================================================
# 13b. NEW IN STEP 14 - UNIFIED END-TO-END REPLAY (gate U): measured POWER in -> current, T, p, gas out
# =============================================================================
def _ev_bounds(e):
    import numpy as np
    s = np.flatnonzero(np.r_[True, e[1:] != e[:-1]])
    return s, np.r_[s[1:], len(e)]


def _ev_lpf(x, t, sb, eb, tau, y_pre, dt0):
    """First-order low-pass over the irregular rows of every event (exact exponential update with the actual time
    step). y_pre = state before the first row (operating history before the start), dt0 = file sampling step."""
    import numpy as np
    out = np.empty(len(x))
    for k, (a, b) in enumerate(zip(sb, eb)):
        y = float(y_pre[k]); tp = t[a] - dt0[k]
        for i in range(a, b):
            al = math.exp(-max(t[i] - tp, 0.0) / tau)
            y = al * y + (1.0 - al) * x[i]
            out[i] = y; tp = t[i]
    return out


def _ev_rccd(j, t, sb, eb, dt0):
    """Causal ramp rate per event with the Step-5 rule (look-back >= rccd_min_dt_s, cap); before the first row the
    stack is off (j = 0), which is the definition of a start."""
    import numpy as np
    ir = CONFIG["input_rules"]; md, cap = ir["rccd_min_dt_s"], ir["rccd_max_abs_A_cm2_s"]
    out = np.empty(len(j))
    for k, (a, b) in enumerate(zip(sb, eb)):
        tt = np.r_[t[a] - max(dt0[k], md), t[a:b]]; jj = np.r_[0.0, j[a:b]]
        idx = np.clip(np.searchsorted(tt, tt[1:] - md, "right") - 1, 0, None)
        out[a:b] = np.clip((jj[1:] - jj[idx]) / np.maximum(tt[1:] - tt[idx], md), -cap, cap)
    return out


def _ev_cum_current(I, t, e):
    """Integral of current since the start [A s] (same trapezoid rule as start_dataset)."""
    import numpy as np, pandas as pd
    first = np.r_[True, e[1:] != e[:-1]]
    inc = np.where(first, t * I, 0.5 * (I + np.r_[0.0, I[:-1]]) * (t - np.r_[0.0, t[:-1]]))
    return pd.Series(inc).groupby(e).cumsum().to_numpy()


def unified_eligible(X):
    """Rows of events usable for the unified replay: every row has a finite positive measured power of both stacks and
    a finite pressure set point of both sides."""
    import numpy as np, pandas as pd
    P1 = N_CELLS * X["u_mV1"].to_numpy(float) * AREA_CM2 * X["j1"].to_numpy(float) / 1e6
    P2 = N_CELLS * X["u_mV2"].to_numpy(float) * AREA_CM2 * X["j2"].to_numpy(float) / 1e6
    ok = np.isfinite(P1) & np.isfinite(P2) & (P1 > 0) & (P2 > 0) & np.isfinite(X["sp_cat"].to_numpy(float)) & \
        np.isfinite(X["sp_an"].to_numpy(float))
    for k in ("flow_an1", "flow_an2", "flow_cat1", "flow_cat2", "cond_anode_uScm", "cond_cathode_uScm"):
        ok &= np.isfinite(X[k].to_numpy(float))          # Step 15: boundary conditions measured (never filled)
    return pd.Series(ok).groupby(X["sys_event_id"].to_numpy(object)).transform("all").to_numpy(bool)


def unified_inputs(X, R, objs, rs_side, vt, mode="unified"):
    """The unified twin on measured start windows. INPUTS: measured electrical power of each stack, the pressure set
    point of both sides and the state at the start (p0, T0, operating history before the start). NOT inputs: the
    measured current, temperature, pressures. Coupling: current -> (T) temperature -> (P) pressure -> (E) voltage ->
    current, fixed-point iteration; mode 'map' = current from the Step-12 training power-current table instead of (E)
    (baseline without electrochemistry). Returns (frame with simulated inputs for the gas module, info, row frame)."""
    import numpy as np, pandas as pd
    c = CONFIG; u = c["unified"]; dy = c["dynamics"]
    Z = X.sort_values(["sys_event_id", "t_since_sys_start_s"], kind="mergesort").reset_index(drop=True)
    e = Z["sys_event_id"].to_numpy(object).astype(str)
    sb, eb = _ev_bounds(e)
    t = Z["t_since_sys_start_s"].to_numpy(float)
    fdt = Z["file_median_dt_s"].to_numpy(float)
    dt0 = np.where(np.isfinite(fdt[sb]), fdt[sb], 2.0)
    jm = [Z["j1"].to_numpy(float), Z["j2"].to_numpy(float)]
    if mode == "unified_stackV":       # Step 15 sensitivity: power from the recorded stack-voltage channel [V]
        Pk = [Z[f"u_stack_V{k + 1}"].to_numpy(float) * AREA_CM2 * jm[k] / 1e3 for k in (0, 1)]
        um = [Z[f"u_stack_V{k + 1}"].to_numpy(float) * 1000.0 / N_CELLS for k in (0, 1)]
    else:
        Pk = [N_CELLS * Z[f"u_mV{k + 1}"].to_numpy(float) * AREA_CM2 * jm[k] / 1e6 for k in (0, 1)]
        um = [Z[f"u_mV{k + 1}"].to_numpy(float) for k in (0, 1)]
    BC = [{"flow_an": Z[f"flow_an{k + 1}"].to_numpy(float), "flow_cat": Z[f"flow_cat{k + 1}"].to_numpy(float),
           "cond_an": Z["cond_anode_uScm"].to_numpy(float), "cond_cat": Z["cond_cathode_uScm"].to_numpy(float)} for k in (0, 1)]
    jsm = jm[0] + jm[1]
    pre = {}
    for nm, tau, meas in (("l30", dy["history_tau_s"][0], Z["jsum_lpf30"].to_numpy(float)),
                          ("l300", dy["history_tau_s"][1], Z["jsum_lpf300"].to_numpy(float)),
                          ("l60", dy["deviation_tau_s"], jsm - Z["jsum_dev60"].to_numpy(float))):
        al = np.exp(-dt0 / tau)
        v = (meas[sb] - (1.0 - al) * jsm[sb]) / al            # history BEFORE the start (start-row current removed)
        pre[nm] = np.where(np.isfinite(v), np.maximum(v, 0.0), 0.0)
    jlo, jhi = u["j_bracket"]
    T0 = Z["T0"].to_numpy(float); W = c["pt"]["window_s"]; I_ref = R["I_ref_A"]
    ton = np.minimum(np.maximum(t, 0.0), dy["t_on_cap_s"])

    def states(j):
        js = j[0] + j[1]; I = AREA_CM2 * js
        S = {"jsum": js, "I": I}
        S["l30"] = _ev_lpf(js, t, sb, eb, dy["history_tau_s"][0], pre["l30"], dt0)
        S["l300"] = _ev_lpf(js, t, sb, eb, dy["history_tau_s"][1], pre["l300"], dt0)
        S["dev60"] = js - _ev_lpf(js, t, sb, eb, dy["deviation_tau_s"], pre["l60"], dt0)
        xI = _ev_cum_current(I, t, e)
        Ttgt = T_op_of_I(R, AREA_CM2 * S["l300"])
        T1 = sim_temperature(R, t, T0, Ttgt)
        if objs["T_selected"] == "T2":
            TX = np.column_stack([t / W, xI / I_ref / W, T0, Ttgt, js, S["l300"], S["l30"]]).astype(np.float64)
            S["T"] = np.mean([m.predict(TX, T1) for m in objs["T_models"]], 0)
        else:
            S["T"] = T1
        F = N_CELLS * I / (2 * FARADAY) * VM_STP * 3600.0
        Q = pd.DataFrame({"event_id": e, "t": t, "sp_cat": Z["sp_cat"].to_numpy(float), "sp_an": Z["sp_an"].to_numpy(float),
                          "p0_cat": Z["p0_cat"].to_numpy(float), "p0_an": Z["p0_an"].to_numpy(float), "F_h2_m3h": F,
                          "Tsim": S["T"]})
        S["pc"] = ramp_sim(Q, "cat", rs_side["cat"], objs["k"]["cat"], "Tsim")
        S["pa"] = ramp_sim(Q, "an", rs_side["an"], objs["k"]["an"], "Tsim")
        for k in (0, 1):
            S[f"rccd{k}"] = _ev_rccd(j[k], t, sb, eb, dt0)
            S[f"l30_{k}"] = _ev_lpf(j[k], t, sb, eb, dy["history_tau_s"][0], 0.5 * pre["l30"], dt0)
            S[f"l300_{k}"] = _ev_lpf(j[k], t, sb, eb, dy["history_tau_s"][1], 0.5 * pre["l300"], dt0)
            S[f"dev60_{k}"] = j[k] - _ev_lpf(j[k], t, sb, eb, dy["deviation_tau_s"], 0.5 * pre["l60"], dt0)
        return S

    def stack_power(S, k):
        def f(jv):
            d = twin_volt_inputs(float(k), jv, S["T"], S["pc"], S["pa"], S[f"rccd{k}"], ton, S[f"l30_{k}"],
                                 S[f"l300_{k}"], S[f"dev60_{k}"])
            d.update(BC[k])                 # measured water-loop boundary conditions of this stack (replay)
            return N_CELLS * AREA_CM2 * np.asarray(jv, float) * vt.predict(d) / 1e6
        return f
    j = [np.clip(I_of_P(R, 2.0 * Pk[k]) / (2 * AREA_CM2), jlo, jhi) for k in (0, 1)]
    hist, clip = [], {}
    if mode in ("unified", "unified_stackV"):
        for it in range(int(u["replay_iters"])):
            S = states(j)
            jn = []
            for k in (0, 1):
                jk, clip[k] = solve_power(Pk[k], stack_power(S, k), jlo, jhi, u["bisect_iters"])
                jn.append(jk)
            ch = float(max(np.max(np.abs(jn[k] - j[k]) / np.maximum(j[k], 1e-6)) for k in (0, 1))) if len(t) else 0.0
            hist.append(ch); j = jn
            if ch < u["tol_rel"]:
                break
    elif mode != "map":
        raise ValueError(mode)
    S = states(j)
    Psim = [stack_power(S, k)(j[k]) for k in (0, 1)]
    Y = Z.copy()
    for k in (0, 1):
        Y[f"j{k + 1}_measured"] = jm[k]
        Y[f"j{k + 1}"] = j[k]
        Y[f"rccd{k + 1}"] = S[f"rccd{k}"]
    Y["T_measured"] = Z["T"].to_numpy(float); Y["p_cat_measured"] = Z["p_cat_sys"].to_numpy(float)
    Y["p_an_measured"] = Z["p_an_sys"].to_numpy(float); Y["I_tot_measured"] = Z["I_tot"].to_numpy(float)
    Y["T"] = S["T"]; Y["p_cat_sys"] = S["pc"]; Y["p_an_sys"] = S["pa"]
    Y["jsum_lpf30"] = S["l30"]; Y["jsum_lpf300"] = S["l300"]; Y["jsum_dev60"] = S["dev60"]
    Y["I_tot"] = S["I"]
    Y["ideal_h2_m3h"] = N_CELLS * S["I"] / (2 * FARADAY) * VM_STP * 3600.0
    Y["ideal_o2_m3h"] = 0.5 * Y["ideal_h2_m3h"]
    with np.errstate(all="ignore"):
        pclos = np.r_[(Psim[0] - Pk[0]) / Pk[0], (Psim[1] - Pk[1]) / Pk[1]]
        # Step 15 power-boundary identity: N U_twin(I) I = N U_meas I_meas  =>  I/I_meas - 1 = U_meas/U_twin - 1
        Utw = [Psim[k] * 1e6 / (N_CELLS * AREA_CM2 * np.maximum(j[k], 1e-9)) for k in (0, 1)]
        relI = np.r_[j[0] / jm[0] - 1.0, j[1] / jm[1] - 1.0]
        relU = np.r_[um[0] / Utw[0] - 1.0, um[1] / Utw[1] - 1.0]
        relV = np.r_[Utw[0] / um[0] - 1.0, Utw[1] / um[1] - 1.0]
    info = {"mode": mode, "rows": int(len(Y)), "events": int(len(sb)), "iterations": len(hist),
            "max_rel_change_per_iteration": hist, "converged": bool(mode == "map" or (hist and hist[-1] < u["tol_rel"])),
            "power_closure_median_abs_rel": float(np.nanmedian(np.abs(pclos))) if len(pclos) else None,
            "power_closure_p95_abs_rel": float(np.nanquantile(np.abs(pclos), 0.95)) if len(pclos) else None,
            **{f"stack{k + 1}_{a}": v for k in clip for a, v in clip[k].items() if a != "rows"}}
    if mode != "map":
        okr = np.isfinite(relI) & np.isfinite(relU)
        info.update({"current_error_minus_voltage_error_max_abs": float(np.max(np.abs(relI[okr] - relU[okr]))) if okr.any() else None,
                     "current_rel_error_median_abs": float(np.median(np.abs(relI[okr]))) if okr.any() else None,
                     "voltage_rel_error_median_abs_at_solution": float(np.median(np.abs(relV[okr]))) if okr.any() else None,
                     "voltage_abs_error_rmse_mV_at_solution": float(np.sqrt(np.mean((relV[okr] * np.r_[um[0], um[1]][okr]) ** 2))) if okr.any() else None})
    return Y, info


def unified_row_metrics(Y, tag, target, vname):
    import numpy as np, pandas as pd
    rows = []
    for q, m_, s_ in (("current_I_tot_A", "I_tot_measured", "I_tot"), ("temperature_C", "T_measured", "T"),
                      ("p_cat_bar", "p_cat_measured", "p_cat_sys"), ("p_an_bar", "p_an_measured", "p_an_sys"),
                      ("j_stack1_Acm2", "j1_measured", "j1"), ("j_stack2_Acm2", "j2_measured", "j2")):
        for subset, m in (("all_starts", np.ones(len(Y), bool)), (PRIMARY_SUBSET, Y["has_setpoint"].to_numpy(bool))):
            rows.append({**tag, "target_population": target, "variant": vname, "quantity": q, "subset": subset,
                         **reg_metrics(Y.loc[m, m_].to_numpy(float), Y.loc[m, s_].to_numpy(float))})
    return pd.DataFrame(rows)


def decide_unified(E, store):
    """Gate U on P2 unseen days (H2, usable starts with a logged set point, unified-eligible): R2 and total ratio of the
    start deficit + median absolute relative error of the window-mean current. The SETPOINT_PHYSICS (Step-10 twin with
    the MEASURED current) and UNIFIED_MAP (power -> current from the training table) variants are reported on the SAME
    starts (paired)."""
    import numpy as np, pandas as pd
    g = CONFIG["gates_s14"]
    rng = np.random.default_rng(CONFIG["seed"] + 14)
    rows = []
    if len(E) and "unified_eligible" in E:
        x0 = E[E["usable"].astype(bool) & E["unified_eligible"].fillna(False).astype(bool)]
        for (p, f, t), x in x0.groupby(["protocol", "fold", "target"]):
            for subset, S in (("all_starts", x), (PRIMARY_SUBSET, x[x["has_setpoint"].astype(bool)])):
                for v in ("SETPOINT_PHYSICS", "UNIFIED", "UNIFIED_MAP", "UNIFIED_STACKV"):
                    if f"penalty_{v}_Nm3" not in S:
                        continue
                    S_ = S[np.isfinite(S[f"penalty_{v}_Nm3"].to_numpy(float))] if v == "UNIFIED_STACKV" else S
                    if len(S_) < 3:
                        continue
                    S = S_ if v == "UNIFIED_STACKV" else S
                    a = agreement(S["penalty_measured_Nm3"], S[f"penalty_{v}_Nm3"], S["session"], rng, 300)
                    rel = S.get(f"I_rel_err_{v}")
                    rows.append({"protocol": p, "fold": f, "target": t, "subset": subset, "variant": v, "starts": int(len(S)),
                                 "r2": a.get("r2"), "total_ratio": a.get("total_ratio_pred_over_meas"),
                                 "median_abs_rel_error": a.get("median_abs_rel_error"),
                                 "current_median_abs_rel_error": float(np.nanmedian(np.abs(rel))) if rel is not None and np.isfinite(rel).any() else None,
                                 "current_median_rel_bias": float(np.nanmedian(rel)) if rel is not None and np.isfinite(rel).any() else None})
    US = pd.DataFrame(rows)

    def pick(v, target="h2", prot="P2_session_holdout"):
        z = US[(US["protocol"] == prot) & (US["target"] == target) & (US["subset"] == PRIMARY_SUBSET) & (US["variant"] == v)] if len(US) else US
        return z.iloc[0].to_dict() if len(z) else {}
    u_ = pick("UNIFIED")
    ok = bool(u_) and u_["starts"] >= 3 and (u_["r2"] if u_["r2"] is not None and np.isfinite(u_["r2"]) else -9) >= g["U_r2_min"] and \
        g["U_ratio_band"][0] <= (u_["total_ratio"] or 0) <= g["U_ratio_band"][1] and \
        (u_["current_median_abs_rel_error"] if u_.get("current_median_abs_rel_error") is not None else 9) <= g["U_current_mare_max"]
    info = [i for i in store.get("unified_info", []) if i.get("protocol") == "P2_session_holdout" and i.get("target") == "h2"]
    GU = {"status": "PASS" if ok else "FAIL", "unified_h2": u_, "paired_setpoint_physics_measured_current_h2": pick("SETPOINT_PHYSICS"),
          "paired_unified_map_h2": pick("UNIFIED_MAP"), "unified_o2_reported": pick("UNIFIED", "o2"),
          "P4_unified_h2_by_fold": US[(US["protocol"] == "P4_leave_year_out") & (US["target"] == "h2") & (US["subset"] == PRIMARY_SUBSET) &
                                      (US["variant"] == "UNIFIED")][["fold", "starts", "r2", "total_ratio", "current_median_abs_rel_error"]].to_dict("records")
          if len(US) else [],
          "solver_P2_h2": info, "inputs": "measured stack power, pressure set point, state at the start (p0, T0, history)",
          "not_inputs": "measured current, temperature, pressures",
          "kind": "CONDITIONAL_HISTORICAL_REPLAY",
          "paired_unified_stack_voltage_channel_h2": pick("UNIFIED_STACKV")}
    u0 = next((i for i in info if i.get("variant") == "UNIFIED"), {})
    GU["power_boundary"] = {
        "replay_power": "P_k = N_cells * U_k,meas * I_k,meas (measured mean cell voltage x measured current)",
        "identity": "the twin solves N U_twin(I) I = P_k exactly, so I_twin/I_meas - 1 = U_meas/U_twin - 1: the current error "
                    "IS the voltage error at the solved point",
        "identity_check_max_abs_difference": u0.get("current_error_minus_voltage_error_max_abs"),
        "current_rel_error_median_abs": u0.get("current_rel_error_median_abs"),
        "voltage_rel_error_median_abs_at_solution": u0.get("voltage_rel_error_median_abs_at_solution"),
        "classification": {"1_conditional_historical_replay": "THIS gate U (defensible as conditional replay)",
                           "2_independent_measured_power": "NOT AVAILABLE (no separate power meter; see stack-voltage channel check)",
                           "3_autonomous_power_commanded_simulation": "wind scenarios only; no historical ground truth (plant was current-controlled)",
                           "4_power_to_current_inverse": "current criterion = electrical consistency, NOT independent evidence"},
        "defensible_claims": ["gas start deficit reproduced when the twin chooses its own current, temperature and pressure "
                              "from the recorded electrical power (conditional on that power)",
                              "power balance closes numerically; solver converges"],
        "not_defensible": ["the current accuracy as independent validation of the voltage module",
                           "validation of an autonomous power-commanded operation"]}
    return US, GU


def _shift(arr, sh):
    """arr[:, k + sh] with linear interpolation for fractional shifts (edge-clamped)."""
    import numpy as np
    L = arr.shape[1]
    k = np.arange(L) + sh
    k0 = np.clip(np.floor(k).astype(int), 0, L - 1); k1 = np.clip(k0 + 1, 0, L - 1)
    w = np.clip(k - np.floor(k), 0, 1)
    return arr[:, k0] * (1 - w) + arr[:, k1] * w


def extract_windows(ops, pick):
    """Start-window inputs (0 <= t < W) and the extended current (pad before / after) for the sampled starts."""
    import numpy as np
    c = CONFIG
    dt = ops["dt"]; W = c["penalty"]["window_s"]
    nW = int(round(W / dt)); npad = int(math.ceil(c["replay"]["pad_s"] / dt))
    r0 = ops["seg"]["start_b"][pick] * ops["nI"]
    idx = r0[:, None] + np.arange(-npad, nW + npad)[None, :]
    win = idx[:, npad:npad + nW]
    return {"jext": ops["j"][idx].astype(float), "j": ops["j"][win].astype(float), "cyc": ops["cyc"][win].astype(float),
            "rccd": ops["rccd"][win].astype(float), "l30": ops["l30"][win].astype(float),
            "l300": ops["l300"][win].astype(float), "dev60": ops["dev60"][win].astype(float),
            "tg": (np.arange(-npad, nW + npad) * dt).astype(float), "npad": npad, "nW": nW, "dt": dt}


def twin_penalties(models, rs, cyc_settled, cols, target, ts, valid):
    """Ensemble G5 prediction and its no-start counterfactual on flattened valid rows -> per-start penalty."""
    import numpy as np, pandas as pd
    c = CONFIG
    flat = {k: v[valid] for k, v in cols.items()}
    df = pd.DataFrame(flat)
    eid = np.broadcast_to(np.arange(valid.shape[0])[:, None], valid.shape)[valid]
    cf_df = counterfactual_frame(df, target, rs, cyc_settled)
    pred = np.mean([m.predict(df) for m in models], 0)
    cf = np.mean([m.predict(cf_df) for m in models], 0)
    tt = np.broadcast_to(ts[None, :], valid.shape)[valid]
    dts = np.full(len(tt), ts[1] - ts[0])
    P = window_penalties(eid, tt, dts, cf, pred, c["penalty"]["window_s"], c["penalty"]["delivery_fraction"])
    out = pd.DataFrame({"event_id": np.arange(valid.shape[0])}).merge(P, on="event_id", how="left")
    return out, df


def ood_counts(df, bounds):
    import numpy as np
    return {f: int(np.sum((df[f].to_numpy(float) < lo) | (df[f].to_numpy(float) > hi)))
            for f, (lo, hi) in bounds.items() if f in df}


# =============================================================================
# 15. WIND OPERATION WITH MINIMUM ON/OFF TIMES (Step 11 controller) - Step 14: current from the twin's voltage module
# =============================================================================
def solve_power(P_kW, power_fn, lo, hi, iters):
    """Vectorised bisection for j in [lo, hi] with power_fn(j) = P (power_fn increasing in j, checked separately).
    Rows that cannot reach P at hi get hi; rows above P already at lo get lo (same clipping as the Step-12 map)."""
    import numpy as np
    P = np.asarray(P_kW, float); n = len(P)
    if n == 0:
        return np.zeros(0), {"clipped_high_fraction": 0.0, "clipped_low_fraction": 0.0, "rows": 0}
    a = np.full(n, float(lo)); b = np.full(n, float(hi))
    fa = power_fn(a) - P; fb = power_fn(b) - P
    for _ in range(int(iters)):
        m = 0.5 * (a + b)
        up = power_fn(m) - P > 0
        b = np.where(up, m, b); a = np.where(up, a, m)
    j = np.where(fb <= 0, hi, np.where(fa >= 0, lo, 0.5 * (a + b)))
    return j, {"clipped_high_fraction": float(np.mean(fb <= 0)), "clipped_low_fraction": float(np.mean(fa >= 0)), "rows": int(n)}


def nonmonotone_fraction(power_fn_rows, lo, hi, n_rows, k=16):
    """Share of rows whose power is not strictly increasing on a k-point current grid (bisection would still return a
    root, but the inverse would not be unique)."""
    import numpy as np
    if n_rows == 0:
        return 0.0
    g = np.linspace(lo, hi, k)
    P = np.column_stack([power_fn_rows(np.full(n_rows, v)) for v in g])
    return float(np.mean(np.any(np.diff(P, axis=1) <= 0, axis=1)))


def twin_volt_inputs(stack_label, j, T, pc, pa, rccd, t_on_s, l30, l300, dev60):
    import numpy as np
    n = len(j)
    f = lambda v: np.broadcast_to(np.asarray(v, float), (n,)).astype(float)
    return {"stack_label": f(stack_label), "j": f(j), "T": f(T), "p_cat_sys": f(pc), "p_an_sys": f(pa), "rccd": f(rccd),
            "t_on_capped_s": np.minimum(f(t_on_s), CONFIG["dynamics"]["t_on_cap_s"]), "j_lpf30": f(l30), "j_lpf300": f(l300),
            "j_dev60": f(dev60)}


def sys_power_fn(vt, T, pc, pa, ton, jl300):
    """Steady block power [kW] of BOTH stacks at equal current density j (scenario convention): P = N A j (U1 + U2)/1e6;
    voltage-module inputs: no ramp, 30-s history = j, 300-s history = jl300 (previous iterate), no 60-s deviation."""
    import numpy as np
    n = len(T)
    def f(j):
        j = np.asarray(j, float)
        d1 = twin_volt_inputs(0.0, j, T, pc, pa, 0.0, ton, j, jl300, 0.0)
        d2 = twin_volt_inputs(1.0, j, T, pc, pa, 0.0, ton, j, jl300, 0.0)
        U = vt.predict({k: np.r_[d1[k], d2[k]] for k in d1})
        return N_CELLS * AREA_CM2 * j * (U[:n] + U[n:]) / 1e6
    return f


def _runs(on_b):
    import numpy as np
    prev = np.r_[False, on_b[:-1]]
    sb = np.flatnonzero(on_b & ~prev); eb = np.flatnonzero(~on_b & prev)
    ends = np.array([eb[np.searchsorted(eb, s, "right")] if np.searchsorted(eb, s, "right") < len(eb) else len(on_b) for s in sb], int)
    return sb, ends


def time_on_blocks(on_b, interval):
    """Time since the start of the current run at the middle of every block [s] (0 while off)."""
    import numpy as np
    t = np.zeros(len(on_b))
    for s, e in zip(*_runs(on_b)):
        t[s:e] = (np.arange(e - s) + 0.5) * interval
    return t


def block_temperature(on_b, I_b, R, interval, no_cooling):
    """Stack temperature of every on-block from the twin's run-level temperature chain (heating towards T_op(mean run
    current) with the training heating time constant; cooling while off) - the same rule as temperature_chain."""
    import numpy as np
    T = np.full(len(on_b), np.nan)
    tau_h = R["heating"].get("tau_s")
    Tp = R["cooling"]["T_amb_C"]
    sb, eb = _runs(on_b)
    for r, (s, e) in enumerate(zip(sb, eb)):
        Tt = float(T_op_of_I(R, float(np.mean(I_b[s:e]))))
        k = np.arange(e - s)
        if tau_h:
            T[s:e] = Tt - (Tt - Tp) * np.exp(-(k + 0.5) * interval / tau_h)
            Ts = Tt - (Tt - Tp) * math.exp(-(e - s) * interval / tau_h)
        else:
            T[s:e] = Tt; Ts = Tt
        nxt = sb[r + 1] if r + 1 < len(sb) else len(on_b)
        Tp = Ts if no_cooling else float(T_after(R, Ts, (nxt - e) * interval))
    return T


def _block_lpf(x, interval, tau):
    import numpy as np
    from scipy.signal import lfilter
    a = math.exp(-interval / tau)
    return lfilter([1.0 - a], [1.0, -a], np.asarray(x, float), zi=[0.0])[0]


def unified_setpoints(on_b, forced, Pt, I_map, R, interval, prm, vt):
    """Step 14: current of every free-running block = the current at which the twin's voltage module draws the
    commanded power (both stacks, equal j), at the twin's run-level stack temperature and at the pressure set point.
    Fixed-point iteration: current -> run temperature + 300-s current history -> voltage -> current."""
    import numpy as np
    u = CONFIG["unified"]
    I = np.where(on_b, np.where(forced, R["I_min_A"], I_map), 0.0).astype(float)
    act = on_b & ~forced
    ton = time_on_blocks(on_b, interval)[act]
    n = int(act.sum())
    pc = np.full(n, R["p_set_cat_bar"]); pa = np.full(n, R["p_set_an_bar"])
    jlo, jhi = R["I_min_A"] / (2 * AREA_CM2), R["I_max_A"] / (2 * AREA_CM2)
    hist, clip = [], {}
    nc = bool(prm.get("no_cooling"))
    for it in range(int(u["block_iters"])):
        Tb = block_temperature(on_b, I, R, interval, nc)
        jl300 = _block_lpf(I / (2 * AREA_CM2), interval, CONFIG["dynamics"]["history_tau_s"][1])
        f = sys_power_fn(vt, Tb[act], pc, pa, ton, jl300[act])
        jn, clip = solve_power(Pt[act], f, jlo, jhi, u["bisect_iters"])
        In = I.copy(); In[act] = 2 * AREA_CM2 * jn
        ch = float(np.max(np.abs(In[act] - I[act]) / np.maximum(I[act], 1.0))) if n else 0.0
        hist.append(ch); I = In
        if ch < u["tol_rel"]:
            break
    Tb = block_temperature(on_b, I, R, interval, nc)
    jl300 = _block_lpf(I / (2 * AREA_CM2), interval, CONFIG["dynamics"]["history_tau_s"][1])
    rng = np.random.default_rng(0)
    pick = np.sort(rng.choice(n, min(n, u["monotone_check_blocks"]), replace=False)) if n else np.zeros(0, int)
    f_s = sys_power_fn(vt, Tb[act][pick], pc[pick], pa[pick], ton[pick], jl300[act][pick])
    info = {"mode": "unified", "iterations": len(hist), "max_rel_change_per_iteration": hist,
            "converged": bool(hist and hist[-1] < u["tol_rel"]), **clip,
            "nonmonotone_power_fraction": nonmonotone_fraction(f_s, jlo, jhi, len(pick)),
            "map_vs_unified_current_ratio_median": float(np.median(I[act] / np.maximum(I_map[act], 1e-9))) if n else float("nan"),
            "free_running_blocks": n}
    return np.where(on_b, I, I_map), Tb, info


def operate(tq, U, R, prm, vt=None):
    """Pre-registered controller (Step 11, unchanged; no forecast gate): set point every interval = mean available
    power of the previous interval; start only if that power >= plant minimum and the minimum OFF time has passed;
    stop when the power is below the minimum and the minimum ON time has passed (deficit while forced on is imported
    from the grid and reported). Step 14: (a) on/off decisions are computed first (they never depend on the current);
    (b) block currents come from the twin's voltage module ('unified', default) or the Step-12 training power-current
    table ('map', sensitivity / self-test); (c) ramp limit and all derived inputs exactly as Step 12."""
    import numpy as np
    from scipy.signal import lfilter
    c = CONFIG; dy = c["dynamics"]; dsp = c["dispatch"]
    dt = float(tq[1] - tq[0])
    interval = float(prm.get("interval_s", dsp["interval_s"]))
    nI = max(1, int(round(interval / dt))); nb = len(tq) // nI; n = nb * nI
    Prated = R["P_rated_turbine_kW"]; Pmin = R["P_min_kW"]
    Pav = turbine_power(U[:n], Prated).reshape(nb, nI).mean(1)
    Pcmd = np.r_[0.0, Pav[:-1]]
    desire = Pcmd >= Pmin
    tb = tq[np.arange(nb) * nI].astype(float)
    n_on = int(math.ceil(float(prm.get("min_on_s", dsp["min_on_s"])) / interval))
    n_off = int(math.ceil(float(prm.get("min_off_s", dsp["min_off_s"])) / interval))
    # ---- (a) on/off decisions ----
    on_b = np.zeros(nb, bool); forced = np.zeros(nb, bool)
    on, dur = False, 10 ** 9
    for k in range(nb):
        if on:
            if (not desire[k]) and dur >= n_on:
                on, dur = False, 0
        else:
            if desire[k] and dur >= n_off:
                on, dur = True, 0
        dur += 1
        on_b[k] = on
        if on:
            forced[k] = not desire[k]
    # ---- (b) block current set points ----
    Pt = np.clip(Pcmd, Pmin, R["P_max_kW"])
    Iset_d = np.clip(I_of_P(R, Pt), R["I_min_A"], R["I_max_A"])
    mode = prm.get("current_model", c["unified"]["current_model"])
    solver = {"mode": "map"}
    if mode == "unified":
        if vt is None:
            raise SystemExit("STOP: the unified current model needs the twin's voltage module")
        Iset_d, _, solver = unified_setpoints(on_b, forced, Pt, Iset_d, R, interval, prm, vt)
    elif mode != "map":
        raise SystemExit(f"STOP: unknown current model {mode}")
    # ---- (c) ramp-limited current (Step 12) ----
    jset = np.zeros(nb); jprev = np.zeros(nb)
    lim = R["ramp_Acm2_s"] * interval
    jp = 0.0
    for k in range(nb):
        jprev[k] = jp
        if on_b[k]:
            js = (R["I_min_A"] if forced[k] else Iset_d[k]) / (2 * AREA_CM2)
            jset[k] = js
            d = js - jp
            jp = jp + (d if abs(d) <= lim else math.copysign(lim, d))
        else:
            jp = 0.0
    off = dt * np.arange(nI)
    dj = jset - jprev
    j = np.where(on_b[:, None], jprev[:, None] + np.sign(dj)[:, None] *
                 np.minimum(R["ramp_Acm2_s"] * off[None, :], np.abs(dj)[:, None]), 0.0).ravel().astype(np.float32)
    chg = np.r_[True, (np.abs(np.diff(jset)) > c["setpoint_change_tol_A_cm2"]) | (np.diff(on_b.astype(int)) != 0)]
    last = np.maximum.accumulate(np.where(chg, np.arange(nb), 0))
    cyc = (((np.arange(nb) - last) * interval)[:, None] + off[None, :]).ravel().astype(np.float32) / 60.0
    lag = max(1, int(math.ceil(c["input_rules"]["rccd_min_dt_s"] / dt)))
    rccd = np.zeros(n, np.float32)
    rccd[lag:] = np.clip((j[lag:] - j[:-lag]) / (lag * dt), -c["input_rules"]["rccd_max_abs_A_cm2_s"],
                         c["input_rules"]["rccd_max_abs_A_cm2_s"])
    jsum = 2.0 * j.astype(float)

    def lpf(tau):
        a = math.exp(-dt / tau)
        return lfilter([1.0 - a], [1.0, -a], jsum, zi=[0.0])[0].astype(np.float32)
    l30, l300 = lpf(dy["history_tau_s"][0]), lpf(dy["history_tau_s"][1])
    dev60 = (jsum - lpf(dy["deviation_tau_s"])).astype(np.float32)
    jb = j.reshape(nb, nI).mean(1).astype(float)
    prev = np.r_[False, on_b[:-1]]
    sb = np.flatnonzero(on_b & ~prev); eb = np.flatnonzero(~on_b & prev)
    cj = np.r_[0.0, np.cumsum(jb)]
    k_stop = np.searchsorted(eb, sb, "right"); k_next = np.searchsorted(sb, sb, "right")
    S = {"start_b": sb.astype(np.int64),
         "stop_b": (np.where(k_stop < len(eb), eb[np.minimum(k_stop, max(len(eb) - 1, 0))], nb) if len(eb) else np.full(len(sb), nb)).astype(np.int64),
         "next_b": (np.where(k_next < len(sb), sb[np.minimum(k_next, max(len(sb) - 1, 0))], nb) if len(sb) else np.full(len(sb), nb)).astype(np.int64)}
    S["censored"] = k_next >= len(sb)
    S["L_on_s"] = (S["stop_b"] - S["start_b"]) * interval
    S["t_off_s"] = (S["next_b"] - S["stop_b"]) * interval
    S["I_mean_A"] = 2 * AREA_CM2 * (cj[S["stop_b"]] - cj[S["start_b"]]) / np.maximum(S["stop_b"] - S["start_b"], 1)
    S["t_start"] = tb[np.minimum(S["start_b"], nb - 1)] if len(sb) else np.array([])
    S["t_stop"] = (tb[0] + S["stop_b"] * interval).astype(float) if len(sb) else np.array([])
    faraday_b = N_CELLS * (2 * AREA_CM2 * jb) / (2 * FARADAY) * VM_STP * 3600.0 * interval / 3600.0   # Nm3 per block
    day_b = np.floor((tb - tb[0]) / 86400.0).astype(int)
    ops = {"dt": dt, "nI": nI, "interval_s": interval, "n": n, "j": j, "cyc": cyc, "rccd": rccd, "l30": l30,
           "l300": l300, "dev60": dev60, "seg": S, "on_hours": float(on_b.sum() * interval / 3600.0),
           "faraday_h2_Nm3": float(faraday_b.sum()), "day_faraday_h2": np.bincount(day_b, weights=faraday_b),
           "grid_import_kWh": float(np.sum((Pmin - Pcmd)[forced]) * interval / 3600.0),
           "wind_energy_kWh": float(Pav.sum() * interval / 3600.0),
           "wind_energy_used_kWh": float(np.sum(np.where(on_b & ~forced, np.minimum(Pcmd, R["P_max_kW"]), 0.0)) * interval / 3600.0),
           "Pav_b": Pav, "tb": tb, "hours": float(n * dt / 3600.0), "t0": float(tb[0]), "current_solver": solver}
    # ---- Step 14: stack electrical energy from the twin's voltage module (block-mean current, steady inputs) ----
    if vt is not None:
        onb = on_b & (jb > 0)
        Tb = block_temperature(on_b, 2 * AREA_CM2 * jb, R, interval, bool(prm.get("no_cooling")))
        jl300 = _block_lpf(jb, interval, dy["history_tau_s"][1])
        m_ = int(onb.sum())
        f = sys_power_fn(vt, Tb[onb], np.full(m_, R["p_set_cat_bar"]), np.full(m_, R["p_set_an_bar"]),
                         time_on_blocks(on_b, interval)[onb], jl300[onb])
        Pb = np.zeros(nb)
        if m_:
            Pb[onb] = f(jb[onb])
        Eb = Pb * interval / 3600.0
        ops["stack_energy_kWh"] = float(Eb.sum())
        ops["day_stack_energy_kWh"] = np.bincount(day_b, weights=Eb)
        ops["stack_power_vs_command_ratio"] = float(Pb[on_b & ~forced].sum() / max(Pt[on_b & ~forced].sum(), 1e-9))
    return ops


def _operate_s12_reference(tq, U, R, prm):
    """FROZEN COPY of the Step-12 operate() (software check only: map-mode operate() must equal it).
    Pre-registered controller (Step 11, unchanged; no forecast gate): set point every interval = mean available
    power of the previous interval; start only if that power >= plant minimum and the minimum OFF time has passed;
    stop when the power is below the minimum and the minimum ON time has passed (deficit while forced on is imported
    from the grid and reported)."""
    import numpy as np
    from scipy.signal import lfilter
    c = CONFIG; dy = c["dynamics"]; dsp = c["dispatch"]
    dt = float(tq[1] - tq[0])
    interval = float(prm.get("interval_s", dsp["interval_s"]))
    nI = max(1, int(round(interval / dt))); nb = len(tq) // nI; n = nb * nI
    Prated = R["P_rated_turbine_kW"]; Pmin = R["P_min_kW"]
    Pav = turbine_power(U[:n], Prated).reshape(nb, nI).mean(1)
    Pcmd = np.r_[0.0, Pav[:-1]]
    desire = Pcmd >= Pmin
    tb = tq[np.arange(nb) * nI].astype(float)
    n_on = int(math.ceil(float(prm.get("min_on_s", dsp["min_on_s"])) / interval))
    n_off = int(math.ceil(float(prm.get("min_off_s", dsp["min_off_s"])) / interval))
    Iset_d = np.clip(I_of_P(R, np.clip(Pcmd, Pmin, R["P_max_kW"])), R["I_min_A"], R["I_max_A"])
    on_b = np.zeros(nb, bool); forced = np.zeros(nb, bool); jset = np.zeros(nb); jprev = np.zeros(nb)
    lim = R["ramp_Acm2_s"] * interval
    on, dur, jp = False, 10 ** 9, 0.0
    for k in range(nb):
        if on:
            if (not desire[k]) and dur >= n_on:
                on, dur = False, 0
        else:
            if desire[k] and dur >= n_off:
                on, dur = True, 0
        dur += 1
        on_b[k] = on
        jprev[k] = jp
        if on:
            forced[k] = not desire[k]
            js = (R["I_min_A"] if forced[k] else Iset_d[k]) / (2 * AREA_CM2)
            jset[k] = js
            d = js - jp
            jp = jp + (d if abs(d) <= lim else math.copysign(lim, d))
        else:
            jp = 0.0
    off = dt * np.arange(nI)
    dj = jset - jprev
    j = np.where(on_b[:, None], jprev[:, None] + np.sign(dj)[:, None] *
                 np.minimum(R["ramp_Acm2_s"] * off[None, :], np.abs(dj)[:, None]), 0.0).ravel().astype(np.float32)
    chg = np.r_[True, (np.abs(np.diff(jset)) > c["setpoint_change_tol_A_cm2"]) | (np.diff(on_b.astype(int)) != 0)]
    last = np.maximum.accumulate(np.where(chg, np.arange(nb), 0))
    cyc = (((np.arange(nb) - last) * interval)[:, None] + off[None, :]).ravel().astype(np.float32) / 60.0
    lag = max(1, int(math.ceil(c["input_rules"]["rccd_min_dt_s"] / dt)))
    rccd = np.zeros(n, np.float32)
    rccd[lag:] = np.clip((j[lag:] - j[:-lag]) / (lag * dt), -c["input_rules"]["rccd_max_abs_A_cm2_s"],
                         c["input_rules"]["rccd_max_abs_A_cm2_s"])
    jsum = 2.0 * j.astype(float)

    def lpf(tau):
        a = math.exp(-dt / tau)
        return lfilter([1.0 - a], [1.0, -a], jsum, zi=[0.0])[0].astype(np.float32)
    l30, l300 = lpf(dy["history_tau_s"][0]), lpf(dy["history_tau_s"][1])
    dev60 = (jsum - lpf(dy["deviation_tau_s"])).astype(np.float32)
    jb = j.reshape(nb, nI).mean(1).astype(float)
    prev = np.r_[False, on_b[:-1]]
    sb = np.flatnonzero(on_b & ~prev); eb = np.flatnonzero(~on_b & prev)
    cj = np.r_[0.0, np.cumsum(jb)]
    k_stop = np.searchsorted(eb, sb, "right"); k_next = np.searchsorted(sb, sb, "right")
    S = {"start_b": sb.astype(np.int64),
         "stop_b": (np.where(k_stop < len(eb), eb[np.minimum(k_stop, max(len(eb) - 1, 0))], nb) if len(eb) else np.full(len(sb), nb)).astype(np.int64),
         "next_b": (np.where(k_next < len(sb), sb[np.minimum(k_next, max(len(sb) - 1, 0))], nb) if len(sb) else np.full(len(sb), nb)).astype(np.int64)}
    S["censored"] = k_next >= len(sb)
    S["L_on_s"] = (S["stop_b"] - S["start_b"]) * interval
    S["t_off_s"] = (S["next_b"] - S["stop_b"]) * interval
    S["I_mean_A"] = 2 * AREA_CM2 * (cj[S["stop_b"]] - cj[S["start_b"]]) / np.maximum(S["stop_b"] - S["start_b"], 1)
    S["t_start"] = tb[np.minimum(S["start_b"], nb - 1)] if len(sb) else np.array([])
    S["t_stop"] = (tb[0] + S["stop_b"] * interval).astype(float) if len(sb) else np.array([])
    faraday_b = N_CELLS * (2 * AREA_CM2 * jb) / (2 * FARADAY) * VM_STP * 3600.0 * interval / 3600.0   # Nm3 per block
    day_b = np.floor((tb - tb[0]) / 86400.0).astype(int)
    ops = {"dt": dt, "nI": nI, "interval_s": interval, "n": n, "j": j, "cyc": cyc, "rccd": rccd, "l30": l30,
           "l300": l300, "dev60": dev60, "seg": S, "on_hours": float(on_b.sum() * interval / 3600.0),
           "faraday_h2_Nm3": float(faraday_b.sum()), "day_faraday_h2": np.bincount(day_b, weights=faraday_b),
           "grid_import_kWh": float(np.sum((Pmin - Pcmd)[forced]) * interval / 3600.0),
           "wind_energy_kWh": float(Pav.sum() * interval / 3600.0),
           "wind_energy_used_kWh": float(np.sum(np.where(on_b & ~forced, np.minimum(Pcmd, R["P_max_kW"]), 0.0)) * interval / 3600.0),
           "Pav_b": Pav, "tb": tb, "hours": float(n * dt / 3600.0), "t0": float(tb[0])}
    return ops


def window_twin(Wd, R, pt_objs, T0, p0, twin, k_side):
    """Full validated twin on sampled start windows: temperature (selected sub-model), pressure (set point +
    build-up physics), storage driver from the simulated p/T, G5 + counterfactual -> penalty 0-300 s, delay."""
    import numpy as np
    c = CONFIG; pa = c["p_atm_bar"]
    tg, npad, nW, dt = Wd["tg"], Wd["npad"], Wd["nW"], Wd["dt"]
    j = Wd["j"]; jext = Wd["jext"]
    Iext = 2 * AREA_CM2 * jext
    xg = np.cumsum(Iext, axis=1) * dt
    xg = xg - xg[:, [npad]]
    sl = slice(npad, npad + nW)
    t = tg[sl]
    Ttgt = T_op_of_I(R, AREA_CM2 * Wd["l300"])
    tau = R["heating"].get("tau_s")
    T1 = Ttgt - (Ttgt - T0[:, None]) * np.exp(-np.maximum(t, 0)[None, :] / tau) if tau else np.broadcast_to(T0[:, None], j.shape).copy()
    if pt_objs["T_selected"] == "T2":
        cw = CONFIG["pt"]["window_s"]
        Xm = np.column_stack([np.broadcast_to(t[None, :] / cw, j.shape).ravel(), (xg[:, sl] / R["I_ref_A"] / cw).ravel(),
                              np.broadcast_to(T0[:, None], j.shape).ravel(), Ttgt.ravel(), (2 * j).ravel(),
                              Wd["l300"].ravel(), Wd["l30"].ravel()]).astype(np.float64)
        Tw = np.mean([m.predict(Xm, T1.ravel()) for m in pt_objs["T_models"]], 0).reshape(j.shape)
    else:
        Tw = T1
    Tg_full = np.concatenate([np.broadcast_to(T0[:, None], (len(T0), npad)), Tw,
                              np.broadcast_to(Tw[:, [-1]], (len(T0), Wd["jext"].shape[1] - npad - nW))], axis=1)
    F_full = N_CELLS * Iext / (2 * FARADAY) * VM_STP * 3600.0
    P = {}
    for side, gas in (("cat", "h2"), ("an", "o2")):
        r = twin[gas]["rs"]
        pset = R[f"p_set_{side}_bar"]
        rate = k_side[side] * gas_T_kelvin(Tg_full, r["gas_T_mode"]) * F_full * (1.0 if side == "cat" else 0.5) / (r["V_m3"] * STORAGE_C)
        inc = np.where(tg[None, :] >= 0, rate * dt, 0.0)
        p = np.minimum(pset, p0[side][:, None] + np.cumsum(inc, axis=1))
        P[side] = np.where(p0[side][:, None] >= pset, pset, p)
        P[side] = np.where(tg[None, :] < 0, p0[side][:, None], P[side])
    res = {}
    valid = j >= c["min_j_A_cm2"]
    I = 2 * AREA_CM2 * j
    Fw = N_CELLS * I / (2 * FARADAY) * VM_STP * 3600.0
    for side, gas in (("cat", "h2"), ("an", "o2")):
        r = twin[gas]["rs"]
        ratio = (P[side] + pa) / gas_T_kelvin(Tg_full, r["gas_T_mode"])
        sh = r["deriv_window_s"] / 2.0 / dt
        D = STORAGE_C * (_shift(ratio, sh) - _shift(ratio, -sh)) / r["deriv_window_s"]
        cols = {"j1": j, "j2": j, "T": Tw, "rccd1": Wd["rccd"], "rccd2": Wd["rccd"], "p_cat_sys": P["cat"][:, sl],
                "p_an_sys": P["an"][:, sl], "cycle_time_min": Wd["cyc"], "jsum_lpf30": Wd["l30"],
                "jsum_lpf300": Wd["l300"], "jsum_dev60": Wd["dev60"], "ideal_h2_m3h": Fw, "ideal_o2_m3h": Fw / 2.0,
                f"D_{gas}_{r['index']}": D[:, sl]}
        pen, df = twin_penalties(twin[gas]["models"], r, twin[gas]["cyc"], cols, gas, t, valid)
        res[gas] = (pen, df)
    return res


# =============================================================================
# 16. STEP 12 - MEASURED PRESSURE RETENTION DURING HOLDS
# =============================================================================
def retention_table(SP, rs_side, criterion=None):
    """Every logged stop that was HELD through its whole observed off period; off periods cut by the file end are
    included (observed up to the file end). Criterion 'strict' (v1.0.1 primary = Step-7 HOLD definition): stop pressure
    >= 2 bar(g) and minimum GAUGE pressure while off >= 0.7 x stop pressure, both gas sides. Criterion 'loose' (v1.0.0,
    sensitivity): minimum ABSOLUTE pressure >= 0.5 x stop absolute pressure, stop >= 0.5 bar(g). Retained gas fraction per side: f = [(p_end + p_atm) / T_gas,end] / [(p_stop + p_atm) /
    T_gas,stop] with the gas-temperature assumption of the side's train-only storage reference."""
    import numpy as np, pandas as pd
    c = CONFIG; rt = c["retention"]; pa = c["p_atm_bar"]
    cr = rt["criteria"][criterion or rt["primary_criterion"]]
    if SP is None or len(SP) == 0:
        return pd.DataFrame()
    d = SP.copy()
    ps = d["p_cat_stop_bar"].to_numpy(float); pmin = d["p_cat_min_off_bar"].to_numpy(float)
    with np.errstate(all="ignore"):
        if cr["kind"] == "gauge":
            held = (ps >= cr["min_stop_pressure_bar"]) & (pmin / ps >= cr["min_ratio"]) & \
                (d["p_an_stop_bar"].to_numpy(float) >= cr["min_stop_pressure_bar"])
        else:
            held = (ps >= cr["min_stop_pressure_bar"]) & ((pmin + pa) / (ps + pa) >= cr["min_ratio"])
    d = d[held & np.isfinite(d["off_duration_s"].to_numpy(float)) & (d["off_duration_s"].to_numpy(float) > 0)].copy()
    for side in ("cat", "an"):
        mode = rs_side[side]["gas_T_mode"]
        T0 = gas_T_kelvin(d["T_stop_C"].to_numpy(float), mode); T1 = gas_T_kelvin(d["T_end_C"].to_numpy(float), mode)
        p0 = d[f"p_{side}_stop_bar"].to_numpy(float); p1 = d[f"p_{side}_end_bar"].to_numpy(float)
        with np.errstate(all="ignore"):
            d[f"f_{side}"] = ((p1 + pa) / T1) / ((p0 + pa) / T0)
        ok = (p0 >= cr["min_stop_pressure_bar"]) & np.isfinite(d[f"f_{side}"].to_numpy(float))
        d[f"f_{side}"] = np.where(ok, d[f"f_{side}"], np.nan)
    # metered H2 during the hold vs the stored-gas decrease (information: gas that left towards the product line)
    V = rs_side["cat"]["V_m3"]; a = rs_side["cat"]["alpha"]; mode = rs_side["cat"]["gas_T_mode"]
    dS = a * V * STORE_NM3 * ((d["p_cat_stop_bar"].to_numpy(float) + pa) / gas_T_kelvin(d["T_stop_C"].to_numpy(float), mode) -
                             (d["p_cat_end_bar"].to_numpy(float) + pa) / gas_T_kelvin(d["T_end_C"].to_numpy(float), mode))
    d["stored_drop_h2_Nm3"] = dS
    d["metered_h2_during_hold_Nm3"] = d["h2_metered_off_Nm3"].to_numpy(float) if "h2_metered_off_Nm3" in d else np.nan
    keep = ["stop_id", "session", "year", "off_duration_s", "off_period_complete_in_file", "p_cat_stop_bar",
            "p_cat_end_bar", "p_an_stop_bar", "p_an_end_bar", "T_stop_C", "T_end_C", "f_cat", "f_an",
            "stored_drop_h2_Nm3", "metered_h2_during_hold_Nm3", "h2_meter_coverage_off"]
    return d[[k for k in keep if k in d.columns]].reset_index(drop=True)


def retention_curve(t, a, tau):
    import numpy as np
    return (1.0 - a) * np.exp(-np.asarray(t, float) / tau)


def fit_retention(t, f, w):
    """f(t) = (1 - a) exp(-t / tau); session weights w; robust soft-L1 loss (pre-registered). Returns (a, tau, info)."""
    import numpy as np
    from scipy.optimize import least_squares
    rt = CONFIG["retention"]
    t, f, w = np.asarray(t, float), np.asarray(f, float), np.asarray(w, float)
    ok = np.isfinite(t) & np.isfinite(f) & (w > 0)
    t, f, w = t[ok], f[ok], w[ok]
    if len(t) < rt["min_events"]:
        return None, None, {"status": "NOT_IDENTIFIED", "events": int(len(t))}
    lo_a, hi_a = rt["a_bounds"]; lo_t, hi_t = rt["tau_bounds_s"]
    sw = np.sqrt(w / w.mean())

    def res(x):
        return sw * (retention_curve(t, x[0], math.exp(x[1])) - f)
    best = None
    for a0 in (0.0, 0.03, 0.1):
        for lt0 in (math.log(3e3), math.log(3e5), math.log(3e7)):
            r = least_squares(res, [a0, lt0], bounds=([lo_a, math.log(lo_t)], [hi_a, math.log(hi_t)]),
                              loss=rt["loss"], f_scale=rt["f_scale"])
            if best is None or r.cost < best.cost:
                best = r
    a, tau = float(best.x[0]), float(math.exp(best.x[1]))
    resid = f - retention_curve(t, a, tau)
    return a, tau, {"status": "IDENTIFIED", "events": int(len(t)), "a": a, "tau_s": tau,
                    "tau_at_upper_bound": bool(tau >= 0.98 * hi_t), "a_at_bound": bool(a <= lo_a + 1e-6 or a >= hi_a - 1e-6),
                    "weighted_rmse": float(np.sqrt(np.sum(w * resid ** 2) / np.sum(w))),
                    "max_observed_hold_s": float(t.max()), "fraction_f_above_1": float(np.mean(f > 1.0))}


# =============================================================================
# 17. STEP 12 - PARAMETER DRAWS (session-cluster bootstrap of the train-only physics layer)
# =============================================================================
def make_draws(store, SPc, train_sessions, R, rng, criterion=None):
    """Draw 0 = point estimates (identical to Step 11 where Step 11 had them); draws 1..B = one resample of the
    P2 TRAINING sessions each, used jointly for: storage coefficient beta = alpha V (both gases), build-up rate k/V
    (both sides; the pressure data identify the rate), retention curve (a, tau) and the vent-end pressure pool."""
    import numpy as np, pandas as pd
    c = CONFIG; B = int(c["uncertainty"]["n_draws"])
    twin = store["twin"]; pt = store["twin_pt"]
    rs_side = {"cat": twin["h2"]["rs"], "an": twin["o2"]["rs"]}
    sess = np.array(sorted(train_sessions))
    counts = [pd.Series(1.0, index=sess)]
    for _ in range(B):
        pick = rng.choice(sess, len(sess), replace=True)
        counts.append(pd.Series(pick).value_counts().reindex(sess).fillna(0.0))
    D = {"B": B + 1, "sessions": sess.tolist(), "side": {}}
    RT = retention_table(SPc[SPc["session"].isin(set(sess))] if len(SPc) else SPc, rs_side, criterion)
    info = {"retention_criterion": criterion or c["retention"]["primary_criterion"], "retention_table_rows": int(len(RT))}
    for side, gas in (("cat", "h2"), ("an", "o2")):
        rs = rs_side[side]
        ss = store["storage_ss"][gas]
        beta = np.empty(B + 1); alpha = np.empty(B + 1)
        for b, cnt in enumerate(counts):
            w_ = cnt.reindex(ss.index).fillna(0.0).to_numpy()
            tot = (ss.mul(w_, axis=0)).sum()
            a_, b_ = solve_storage(tot)
            alpha[b], beta[b] = a_, b_
        point_beta = rs["alpha"] * rs["V_m3"]
        info[f"storage_{gas}"] = {"point_alpha": rs["alpha"], "point_beta": point_beta, "draw0_refit_beta": float(beta[0]),
                                  "draw0_matches_point_fit": bool(abs(beta[0] - point_beta) <= 1e-6 * max(abs(point_beta), 1e-12) + 1e-12)}
        beta[0] = point_beta; alpha[0] = rs["alpha"]
        # build-up rate coefficient k / V [1/m3]
        K = pt["k_sse"][side]
        rate = np.empty(B + 1)
        k_point = pt["k"][side]
        for b, cnt in enumerate(counts):
            if K.get("selected") == "P5":
                w_ = pd.Series(K["sessions"]).map(cnt).fillna(0.0).to_numpy()
                kb = float(K["k_grid"][int(np.argmin((K["sse"] * w_[:, None]).sum(0)))])
            else:
                kb = 1.0
            rate[b] = kb / K["V0_m3"]
        info[f"k_{side}"] = {"point_k": k_point, "draw0_refit_k": float(rate[0] * K["V0_m3"]), "selected": K.get("selected")}
        rate[0] = k_point / rs["V_m3"]
        # retention curve
        a_r = np.full(B + 1, np.nan); tau_r = np.full(B + 1, np.nan); rinfo = None
        if len(RT):
            nps = RT.groupby("session")["session"].transform("size").to_numpy(float)
            for b, cnt in enumerate(counts):
                w_ = RT["session"].map(cnt).fillna(0.0).to_numpy() / nps
                a_, t_, inf_ = fit_retention(RT["off_duration_s"], RT[f"f_{side}"], w_)
                if b == 0:
                    rinfo = inf_
                if a_ is not None:
                    a_r[b], tau_r[b] = a_, t_
        if not np.isfinite(a_r[0]):
            hr = np.asarray(R[f"hold_ratio_{side}"], float)
            a_r[:] = 1.0 - float(np.median(hr)) if len(hr) else 0.0
            tau_r[:] = c["retention"]["tau_bounds_s"][1]
            rinfo = {**(rinfo or {}), "status": "NOT_IDENTIFIED_FALLBACK_STEP11_MEDIAN_RATIO_NO_DECAY"}
        bad = ~np.isfinite(a_r)
        a_r[bad], tau_r[bad] = a_r[0], tau_r[0]
        info[f"retention_{side}"] = rinfo
        # vent-end pressure pool (training VENT stops of this side) with session weights per draw
        pol = SPc[SPc["session"].isin(set(sess)) & (SPc[f"policy_{side}"] == "VENT")] if len(SPc) else SPc
        v = pol[f"p_{side}_end_bar"].to_numpy(float) if len(pol) else np.array([])
        vs = pol["session"].to_numpy() if len(pol) else np.array([])
        okv = np.isfinite(v)
        v, vs = v[okv], vs[okv]
        if len(v) == 0:
            v, vs = np.asarray(R[f"vent_end_bar_{side}"], float), np.array(["_"] * len(R[f"vent_end_bar_{side}"]))
        o = np.argsort(v, kind="mergesort"); v, vs = v[o], vs[o]
        W = np.array([pd.Series(vs).map(cnt).fillna(1.0 if vs[0] == "_" else 0.0).to_numpy() for cnt in counts])
        W[W.sum(1) <= 0] = 1.0
        D["side"][side] = {"beta": beta, "alpha": alpha, "rate": rate, "a": a_r, "tau": tau_r, "gas_T_mode": rs["gas_T_mode"],
                           "vent_pool": v, "vent_cumw": np.cumsum(W, 1) / W.sum(1, keepdims=True)}
    D["info"] = info
    D["retention_table"] = RT
    return D


def vent_matrix(Dside, u):
    """Vent-end pressure per draw (rows) and stop (columns) from one common uniform per stop."""
    import numpy as np
    cw = Dside["vent_cumw"]; v = Dside["vent_pool"]
    idx = np.vstack([np.minimum(np.searchsorted(cw[b], u, "left"), len(v) - 1) for b in range(cw.shape[0])])
    return v[idx]


# =============================================================================
# 18. STEP 12 - HOLD-TIME CHAINS (vectorised over hold times x parameter draws)
# =============================================================================
def temperature_chain(S, R, no_cooling):
    """Step 11 temperature chain (unchanged): heating to T_op(I) during the run, cooling while off."""
    import numpy as np
    n = len(S["L_on_s"])
    T = {"T_start": np.empty(n), "T_stop": np.empty(n), "T_end": np.empty(n)}
    tau_h = R["heating"].get("tau_s")
    Tt = T_op_of_I(R, S["I_mean_A"])
    Tp = R["cooling"]["T_amb_C"]
    for i in range(n):
        T["T_start"][i] = Tp
        Ts = Tt[i] - (Tt[i] - Tp) * math.exp(-S["L_on_s"][i] / tau_h) if tau_h else Tt[i]
        T["T_stop"][i] = Ts
        Tp = Ts if no_cooling else float(T_after(R, Ts, S["t_off_s"][i]))
        T["T_end"][i] = Tp
    return T


def chains_vec(S, R, T, DR, holds, u, t0, nd):
    """Gas balance of every stop for all hold times (rows) and all parameter draws (columns), both gas sides.
    Stop pressure: validated build-up physics p_stop = min(p_set, p_start + (k/V) T_gas F L_on / c). At a stop held for
    the whole off time t_off: retained gas f(t_off) = (1 - a) exp(-t_off / tau) (MEASURED curve); otherwise vent to
    the vent-end pressure. Gas lost per stop = beta (p_abs/T_gas at stop - after the off time) [Nm3], beta = alpha V.
    Gas lost while held is counted in full (conservative against holding)."""
    import numpy as np
    c = CONFIG; pa = c["p_atm_bar"]; sc = c["scenario"]; ev = sc["evidence_hold_s"]
    H = np.asarray(holds, float)
    P = len(H); n = len(S["L_on_s"]); B = DR["B"]
    day = np.clip(np.floor((S["t_stop"] - t0) / 86400.0).astype(int), 0, nd - 1) if n else np.zeros(0, int)
    out = {}
    for side, gas in (("cat", "h2"), ("an", "o2")):
        d = DR["side"][side]
        pset = R[f"p_set_{side}_bar"]
        Tg0 = gas_T_kelvin(T["T_stop"], d["gas_T_mode"]); Tg1 = gas_T_kelvin(T["T_end"], d["gas_T_mode"])
        F = N_CELLS * S["I_mean_A"] / (2 * FARADAY) * VM_STP * 3600.0 * (1.0 if side == "cat" else 0.5)
        g = Tg0 * F * S["L_on_s"] / STORAGE_C
        pv = vent_matrix(d, u) if n else np.zeros((B, 0))
        beta = d["beta"][None, :] * STORE_NM3; rate = d["rate"][None, :]
        lost_tot = np.zeros((P, B)); lost_day0 = np.zeros((P, nd)); lost_hold0 = np.zeros(P)
        held = np.zeros(P); held_x = np.zeros(P); p0rec = np.empty((P, n))
        p0 = np.broadcast_to(pv[:, 0][None, :], (P, B)).copy() if n else np.zeros((P, B))
        for i in range(n):
            p0rec[:, i] = p0[:, 0]
            ps = np.where(p0 >= pset, pset, np.minimum(pset, p0 + rate * g[i]))
            to = S["t_off_s"][i]
            if to <= 0:
                p0 = ps
                continue
            thr = H >= to
            f = retention_curve(to, d["a"], d["tau"])[None, :]
            pen = np.where(thr[:, None], f * (ps + pa) * Tg1[i] / Tg0[i] - pa, pv[:, i][None, :])
            lost = np.maximum(beta * ((ps + pa) / Tg0[i] - (pen + pa) / Tg1[i]), 0.0)
            lost_tot += lost
            lost_day0[:, day[i]] += lost[:, 0]
            lost_hold0 += np.where(thr, lost[:, 0], 0.0)
            hp = ps[:, 0] >= sc["held_pressure_min_bar"]
            ht = np.minimum(to, H)
            held += np.where(hp, np.minimum(ht, ev), 0.0)
            held_x += np.where(hp, np.maximum(ht - ev, 0.0), 0.0)
            p0 = pen
        out[gas] = {"lost_tot": lost_tot, "lost_day0": lost_day0, "lost_hold0": lost_hold0, "held_s": held,
                    "held_beyond_s": held_x, "p0": p0rec}
    return out


def run_scenario3(name, prm, seed, src, R, twin, pt_objs, DR, bounds, vt=None):
    """One wind realisation (2024-2025): Step-11 controller, hold-time grid x parameter draws on every stop, full twin
    on sampled starts for the hold times in scenario.twin_holds_s (draw 0)."""
    import numpy as np, pandas as pd
    c = CONFIG; sc = c["scenario"]
    rng = np.random.default_rng(seed * 7919 + sum(map(ord, prm.get("rng_name", name))))   # rng_name: paired wind
    t0p, t1p = _period_s()
    years = list(range(int(c["wind"]["period"][0][:4]), int(c["wind"]["period"][1][:4]) + 1))
    HG = hold_grid(); H = [h for h, _ in HG]; names = [s for _, s in HG]
    twin_h = [float("inf") if h == "inf" else float(h) for h in sc["twin_holds_s"]]
    k_side = pt_objs["k"]
    daily, yearly, draws, samples = [], [], {}, []
    ood = {"rows": 0}
    for y in years:
        ya = int(pd.Timestamp(f"{y}-01-01", tz="UTC").value // 10**9)
        yb = int(pd.Timestamp(f"{y + 1}-01-01", tz="UTC").value // 10**9)
        a, b = max(ya, t0p), min(yb, t1p)
        if prm.get("max_days"):
            b = min(b, a + int(prm["max_days"] * 86400))
        if b - a < 7200:
            continue
        tq = np.arange(a, b, c["downscale"]["dt_s"], dtype=float)
        U, winfo = wind_series(tq, src, prm, rng)
        ops = operate(tq, U, R, prm, vt)
        S = ops["seg"]; n = len(S["L_on_s"]); nd = len(ops["day_faraday_h2"])
        T = temperature_chain(S, R, bool(prm.get("no_cooling")))
        u = np.random.default_rng(seed * 104729 + y).random(n)
        CH = chains_vec(S, R, T, DR, H, u, ops["t0"], nd)
        st_d = np.bincount(np.clip(np.floor((S["t_start"] - ops["t0"]) / 86400.0).astype(int), 0, nd - 1), minlength=nd) if n else np.zeros(nd)
        prod_d = twin["h2"]["rs"]["alpha"] * ops["day_faraday_h2"]
        for p, s in enumerate(names):
            daily.append(pd.DataFrame({"run": name, "seed": seed, "year": y, "day": np.arange(nd), "strategy": s,
                                       "hold_s": H[p], "prod_h2_Nm3": prod_d, "vented_h2_Nm3": CH["h2"]["lost_day0"][p],
                                       "starts": st_d}))
            yearly.append({"run": name, "seed": seed, "year": y, "strategy": s, "hold_s": H[p], "days": (b - a) / 86400.0,
                           "starts": n, "on_hours": ops["on_hours"], "prod_h2_Nm3": float(prod_d.sum()),
                           "vented_h2_Nm3": float(CH["h2"]["lost_tot"][p, 0]),
                           "vented_h2_while_held_Nm3": float(CH["h2"]["lost_hold0"][p]),
                           "vented_o2_Nm3": float(CH["o2"]["lost_tot"][p, 0]),
                           "held_h_le_900s": float(CH["h2"]["held_s"][p] / 3600.0),
                           "held_h_beyond_900s": float(CH["h2"]["held_beyond_s"][p] / 3600.0),
                           "grid_import_kWh": ops["grid_import_kWh"], "wind_energy_kWh": ops["wind_energy_kWh"],
                           "wind_energy_used_kWh": ops["wind_energy_used_kWh"],
                           "stack_energy_kWh": ops.get("stack_energy_kWh", float("nan")),
                           "stack_power_vs_command_ratio": ops.get("stack_power_vs_command_ratio", float("nan")),
                           "current_model": ops["current_solver"].get("mode"),
                           "solver_converged": bool(ops["current_solver"].get("converged", True)),
                           "solver_iterations": int(ops["current_solver"].get("iterations", 0)),
                           "solver_clipped_high_fraction": ops["current_solver"].get("clipped_high_fraction", float("nan")),
                           "solver_clipped_low_fraction": ops["current_solver"].get("clipped_low_fraction", float("nan")),
                           "solver_nonmonotone_fraction": ops["current_solver"].get("nonmonotone_power_fraction", float("nan")),
                           "unified_over_map_current_median": ops["current_solver"].get("map_vs_unified_current_ratio_median", float("nan")),
                           "median_off_s": float(np.median(S["t_off_s"][~S["censored"]])) if n > 1 else float("nan"),
                           "fraction_off_le_900s": float(np.mean(S["t_off_s"][~S["censored"]] <= 900.0)) if n > 1 else float("nan"),
                           **{f"wind_{k}": v for k, v in winfo.items()}})
        draws[f"vented_h2_draws_{y}"] = CH["h2"]["lost_tot"]
        # ---- full twin on a random sample of starts ----
        npad = int(math.ceil(c["replay"]["pad_s"] / ops["dt"])); nW = int(round(c["penalty"]["window_s"] / ops["dt"]))
        r0 = S["start_b"] * ops["nI"]
        cand = np.flatnonzero((r0 - npad >= 0) & (r0 + nW + npad <= ops["n"]))
        if len(cand):
            pick = np.sort(rng.choice(cand, min(sc["twin_sample_starts_per_year"], len(cand)), replace=False))
            Wd = extract_windows(ops, pick)
            for h in twin_h:
                p = H.index(h)
                p0 = {"cat": CH["h2"]["p0"][p][pick], "an": CH["o2"]["p0"][p][pick]}
                R2 = window_twin(Wd, R, pt_objs, T["T_start"][pick], p0, twin, k_side)
                rec = {"run": name, "seed": seed, "year": y, "strategy": names[p], "hold_s": h, "weight": len(cand) / len(pick),
                       "p0_cat_bar": p0["cat"], "T0_C": T["T_start"][pick], "j_mean_window_Acm2": Wd["j"].mean(1)}
                for gas in c["gas_targets"]:
                    pen, df = R2[gas]
                    rec[f"{gas}_penalty_Nm3"] = pen["penalty_Nm3"].to_numpy(float)
                    rec[f"{gas}_delivery_s"] = pen["t_delivery_s"].to_numpy(float)
                    if gas == "h2" and h in (0.0, 900.0):
                        for f_, k_ in ood_counts(df, bounds["h2"]).items():
                            ood[f_] = ood.get(f_, 0) + k_
                        ood["rows"] += len(df)
                samples.append(pd.DataFrame(rec))
        del ops, U
    return (pd.concat(daily, ignore_index=True), pd.DataFrame(yearly),
            (pd.concat(samples, ignore_index=True) if samples else pd.DataFrame()), draws, ood)


# =============================================================================
# 19. STEP 12 - SUMMARIES, INTERVALS AND GATES
# =============================================================================
def _q(x, lo=0.025, hi=0.975):
    import numpy as np
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return [float(np.quantile(x, lo)), float(np.quantile(x, hi))] if len(x) else [None, None]


def summarise_group(DY, YR, DRW, SM, rng, nb, metered_share=0.0):
    """One wind source (seeds pooled) or one sensitivity run. Per hold time: production, vented, net, H2 saved per
    start vs always-vent (point = draw 0), parameter interval (draws 1..B), weather interval (day-block bootstrap of
    draw 0) and combined interval (draw b + an independent weather deviation; additive approximation)."""
    import numpy as np, pandas as pd
    HG = hold_grid(); names = [s for _, s in HG]
    seeds = sorted(YR["seed"].unique())
    nseed = len(seeds)
    days_total = YR.groupby(["seed", "year"])["days"].first().sum()
    yrs = days_total / 365.25 / nseed
    starts_total = YR.groupby(["seed", "year"])["starts"].first().sum()
    prod_total = YR.groupby(["seed", "year"])["prod_h2_Nm3"].first().sum()
    E_tot = float(YR.groupby(["seed", "year"])["stack_energy_kWh"].first().sum(min_count=1)) if "stack_energy_kWh" in YR else float("nan")
    kg_prod = prod_total * H2_KG_PER_NM3
    Vd = sum(DRW.values())                                     # (P, B) summed over seeds and years
    gper = H2_KG_PER_NM3 * 1000.0
    base = DY[DY["strategy"] == "ALWAYS_VENT"].set_index(["seed", "year", "day"])
    rows = []
    for p, s in enumerate(names):
        g = YR[YR["strategy"] == s]
        vent0 = float(Vd[p, 0]); ventd = Vd[p, 1:]
        sav0 = (Vd[0, 0] - vent0) / max(starts_total, 1) * gper
        savd = (Vd[0, 1:] - ventd) / max(starts_total, 1) * gper
        A = DY[DY["strategy"] == s].set_index(["seed", "year", "day"]).reindex(base.index)
        dd = (base["vented_h2_Nm3"] - A["vented_h2_Nm3"]).to_numpy(float); sd = base["starts"].to_numpy(float)
        vd = A["vented_h2_Nm3"].to_numpy(float)
        L = len(dd)
        wb_sav, wb_frac = np.empty(nb), np.empty(nb)
        pdays = base["prod_h2_Nm3"].to_numpy(float)
        for k in range(nb):
            ix = rng.integers(0, L, L)
            wb_sav[k] = dd[ix].sum() / max(sd[ix].sum(), 1) * gper
            wb_frac[k] = vd[ix].sum() / max(pdays[ix].sum(), 1e-9)
        nd_ = len(savd)
        comb_sav = savd + (wb_sav[rng.integers(0, nb, nd_)] - sav0) if nd_ else np.array([])
        frac0 = vent0 / prod_total if prod_total > 0 else np.nan
        fracd = ventd / prod_total if prod_total > 0 else np.array([])
        comb_frac = fracd + (wb_frac[rng.integers(0, nb, nd_)] - frac0) if nd_ else np.array([])
        r = {"strategy": s, "hold_s": HG[p][0], "seeds": nseed, "years_simulated_per_seed": yrs,
             "starts_per_day": starts_total / days_total, "production_Nm3_per_year": prod_total / nseed / yrs,
             "vented_Nm3_per_year": vent0 / nseed / yrs, "vented_fraction_of_production": frac0,
             "vented_fraction_param_ci95": _q(fracd), "vented_fraction_combined_ci95": _q(comb_frac),
             "net_delivered_Nm3_per_year": (prod_total - vent0) / nseed / yrs,
             "saved_vs_vent_g_per_start": sav0, "saved_param_ci95": _q(savd), "saved_weather_ci95": _q(wb_sav),
             "saved_combined_ci95": _q(comb_sav),
             "saved_vs_vent_Nm3_per_year": (Vd[0, 0] - vent0) / nseed / yrs,
             "saved_g_per_start_if_hold_gas_metered": (Vd[0, 0] - (vent0 - metered_share * float(g["vented_h2_while_held_Nm3"].sum())))
                                                      / max(starts_total, 1) * gper,
             "vented_while_held_fraction_of_vented": float(g["vented_h2_while_held_Nm3"].sum() / max(g["vented_h2_Nm3"].sum(), 1e-12)),
             "held_h_per_year_le_900s": g["held_h_le_900s"].sum() / nseed / yrs,
             "held_h_per_year_beyond_900s_NOT_VERIFIED": g["held_h_beyond_900s"].sum() / nseed / yrs,
             "grid_import_kWh_per_year": g["grid_import_kWh"].sum() / nseed / yrs,
             "median_off_s": float(g["median_off_s"].median()), "fraction_off_le_900s": float(g["fraction_off_le_900s"].mean()),
             # Step 14: STACK electrical energy from the twin's voltage module (balance of plant not modelled)
             "stack_energy_MWh_per_year": E_tot / nseed / yrs / 1000.0,
             "specific_energy_kWh_per_kg_produced": E_tot / kg_prod if kg_prod > 0 else float("nan"),
             "specific_energy_kWh_per_kg_delivered": E_tot / ((prod_total - vent0) * H2_KG_PER_NM3) if prod_total > vent0 else float("nan"),
             "energy_in_vented_h2_MWh_per_year": (vent0 / nseed / yrs * H2_KG_PER_NM3 * E_tot / kg_prod / 1000.0) if kg_prod > 0 else float("nan")}
        x = SM[SM["strategy"] == s] if len(SM) else SM
        if len(x):
            w = x["weight"].to_numpy(float)
            for gas in ("h2", "o2"):
                pen = x[f"{gas}_penalty_Nm3"].to_numpy(float); dl = x[f"{gas}_delivery_s"].to_numpy(float)
                ok = np.isfinite(pen); okd = np.isfinite(dl)
                r[f"twin_{gas}_penalty_per_start_g"] = (float(np.sum(w[ok] * pen[ok]) / np.sum(w[ok])) * (gper if gas == "h2" else 1000 * 1.42900)
                                                        if ok.any() else np.nan)
                r[f"twin_{gas}_delay_s"] = float(np.sum(w[okd] * dl[okd]) / np.sum(w[okd])) if okd.any() else np.nan
        rows.append(r)
    out = pd.DataFrame(rows)
    sinf = float(out.loc[out["strategy"] == "ALWAYS_HOLD", "saved_vs_vent_g_per_start"].iloc[0]) if (out["strategy"] == "ALWAYS_HOLD").any() else float("nan")
    out.insert(out.columns.get_loc("saved_vs_vent_g_per_start") + 1, "share_of_hold_forever_benefit",
               out["saved_vs_vent_g_per_start"] / sinf if np.isfinite(sinf) and sinf > 0 else np.nan)
    return out


def gates_s12(SUMS, coprim):
    """Gates H (curve flattens), L (per-start law) and the forecast ceiling, per co-primary source."""
    import numpy as np
    g = CONFIG["gates_s12"]
    out = {"H_curve_flattens_after_900s": {}, "L_per_start_law": {}, "forecast_ceiling_pct_of_production": {}}
    for src in coprim:
        s = SUMS[SUMS["group"] == src].set_index("strategy")
        if not {"TIMER_900", "ALWAYS_HOLD", "ALWAYS_VENT"} <= set(s.index):
            continue
        s9, si = float(s.loc["TIMER_900", "saved_vs_vent_g_per_start"]), float(s.loc["ALWAYS_HOLD", "saved_vs_vent_g_per_start"])
        extra = (si - s9) / s9 if s9 > 0 else float("nan")
        out["H_curve_flattens_after_900s"][src] = {"saved_900s_g": s9, "saved_infinite_hold_g": si, "extra_fraction": extra,
                                                   "status": "PASS" if np.isfinite(extra) and extra <= g["flat_after_900_max_extra"] else "FAIL"}
        ci = s.loc["TIMER_900", "saved_combined_ci95"]
        lo, hi = g["law_g_per_start"]
        out["L_per_start_law"][src] = {"saved_900s_g_per_start": s9, "combined_ci95": ci,
                                       "status": "PASS" if (lo <= s9 <= hi and ci[0] is not None and ci[0] > 0) else "FAIL"}
        out["forecast_ceiling_pct_of_production"][src] = {
            "timer_900_vented_pct": 100 * float(s.loc["TIMER_900", "vented_fraction_of_production"]),
            "combined_ci95_pct": [100 * v if v is not None else None for v in s.loc["TIMER_900", "vented_fraction_combined_ci95"]],
            "meaning": "upper bound of what ANY forecast-informed stop policy could still recover (Step 11: oracle = timer)"}
    for k in ("H_curve_flattens_after_900s", "L_per_start_law"):
        v = out[k]
        out[k]["overall"] = "PASS" if v and all(x["status"] == "PASS" for x in v.values() if isinstance(x, dict)) else "FAIL"
    return out


def gate_c(SUMS, YR):
    """Gate C (information): Step-14 TIMER_900 saving per start vs the frozen Step-12 values, and the PAIRED current-
    model check (same wind realisation as DWD seed 1: voltage-module current vs the Step-12 power-current table)."""
    import numpy as np
    g = CONFIG["gates_s14"]; gper = H2_KG_PER_NM3 * 1000.0
    by = {}
    for src, ref in g["s12_reference_g_per_start"].items():
        x = SUMS[(SUMS["group"] == src) & (SUMS["strategy"] == "TIMER_900")]
        v = float(x["saved_vs_vent_g_per_start"].iloc[0]) if len(x) else float("nan")
        rel = v / ref - 1.0 if np.isfinite(v) else float("nan")
        r14 = g["s14_reference"]["saved_g_per_start"][src]["TIMER_900"]
        by[src] = {"S15_g_per_start": v, "S12_reference_g_per_start": ref, "relative_change": rel,
                   "S14_reference_g_per_start": r14, "relative_change_vs_S14": v / r14 - 1.0 if np.isfinite(v) else float("nan"),
                   "status": "CONSISTENT_WITH_S12" if np.isfinite(rel) and abs(rel) <= g["C_rel_tol"] else "CHANGED_BY_UNIFIED_TWIN"}
    out = {"by_source": by, "tolerance": g["C_rel_tol"],
           "status": "CONSISTENT_WITH_S12" if by and all(v["status"] == "CONSISTENT_WITH_S12" for v in by.values()) else "CHANGED_BY_UNIFIED_TWIN",
           "meaning": "information only; if CHANGED, the Step-15 values supersede Step 12/14 in the paper"}
    sens = [x for x in CONFIG["scenario"]["sensitivity"] if x.get("current_model") == "map"]
    if sens and len(YR):
        nm, src = sens[0]["name"], sens[0]["source"]
        seed0 = CONFIG["scenario"]["seeds"][0]
        A = YR[(YR["group"] == src) & (YR["seed"] == seed0)]; B = YR[YR["group"] == nm]

        def tot(x, st, col):
            return float(x[x["strategy"] == st][col].sum())

        def sav(x):
            n = tot(x, "ALWAYS_VENT", "starts")
            return (tot(x, "ALWAYS_VENT", "vented_h2_Nm3") - tot(x, "TIMER_900", "vented_h2_Nm3")) / max(n, 1) * gper
        pa, pb = tot(A, "ALWAYS_VENT", "prod_h2_Nm3"), tot(B, "ALWAYS_VENT", "prod_h2_Nm3")
        out["paired_current_model"] = {
            "run": nm, "source": src, "seed": seed0,
            "starts_unified": tot(A, "ALWAYS_VENT", "starts"), "starts_map": tot(B, "ALWAYS_VENT", "starts"),
            "starts_identical": bool(len(A) and len(B) and tot(A, "ALWAYS_VENT", "starts") == tot(B, "ALWAYS_VENT", "starts")),
            "production_Nm3_unified": pa, "production_Nm3_map": pb,
            "production_ratio_unified_over_map": pa / pb if pb > 0 else float("nan"),
            "TIMER_900_saved_g_per_start_unified": sav(A), "TIMER_900_saved_g_per_start_map": sav(B),
            "stack_energy_MWh_unified": tot(A, "ALWAYS_VENT", "stack_energy_kWh") / 1000.0,
            "stack_energy_MWh_map_current": tot(B, "ALWAYS_VENT", "stack_energy_kWh") / 1000.0,
            "median_block_current_unified_over_map": float(np.nanmedian(A["unified_over_map_current_median"].to_numpy(float))) if len(A) else None}
    return out


# =============================================================================
# 20b. NEW IN STEP 15 - AUDIT TABLES, ACCEPTANCE LOGIC, SCENARIO COMPARISON, EXECUTIVE ASSESSMENT
# =============================================================================
VOLT_MODELS_REPORTED = ["M0_physics", "M0_physics_OLS", "C0_S14_TWIN_hybrid", "C1_TWIN_BOUNDARY_hybrid",
                        "C2_TWIN_CAPACITY_hybrid", "D1_S5_INFORMATION_hybrid", "VT_selected"]


def ablation_table(MV):
    import pandas as pd
    if not len(MV):
        return pd.DataFrame()
    cols = ["protocol", "fold", "subset", "model", "rows", "sessions", "rmse", "mae", "r2", "bias"]
    x = MV[MV["model"].isin(VOLT_MODELS_REPORTED)][[c for c in cols if c in MV.columns]].copy()
    order = {m: i for i, m in enumerate(VOLT_MODELS_REPORTED)}
    x["_o"] = x["model"].map(order)
    return x.sort_values(["protocol", "fold", "subset", "_o"]).drop(columns="_o").reset_index(drop=True)


def _pooled(MV, prot, model, subset="all_on_load"):
    """Row-pooled RMSE over the folds of one protocol: sqrt(sum n rmse^2 / sum n)."""
    import numpy as np
    x = MV[(MV["protocol"] == prot) & (MV["model"] == model) & (MV["subset"] == subset)] if len(MV) else MV
    if not len(x):
        return float("nan")
    n = x["rows"].to_numpy(float); r = x["rmse"].to_numpy(float)
    ok = np.isfinite(r) & (n > 0)
    return float(np.sqrt(np.sum(n[ok] * r[ok] ** 2) / np.sum(n[ok]))) if ok.any() else float("nan")


def comparability_audit(MV, DEC, infoA, pop):
    """Stage A: how much of 4.356 mV (V4.8) vs 13.69 mV (S14) is split, inputs, transients, physics weighting,
    capacity and day offsets - every S15 number below is computed on IDENTICAL rows within a partition."""
    c = CONFIG
    M0, C0, C1, C2, D1 = ("M0_physics", "C0_S14_TWIN_hybrid", "C1_TWIN_BOUNDARY_hybrid", "C2_TWIN_CAPACITY_hybrid",
                          "D1_S5_INFORMATION_hybrid")
    att = {}
    for prot in ("A_v49_historical", "P2_session_holdout", "P4_leave_year_out"):
        a = {m: _pooled(MV, prot, m) for m in VOLT_MODELS_REPORTED}
        st_ = {m: _pooled(MV, prot, m, "steady") for m in (M0, C0, D1)}
        att[prot] = {"rmse_all_on_load_mV": a, "rmse_steady_mV": st_,
                     "effect_residual_dnn_C0_minus_M0_mV": a[C0] - a[M0],
                     "effect_boundary_conditions_C1_minus_C0_mV": a[C1] - a[C0],
                     "effect_capacity_C2_minus_C0_mV": a[C2] - a[C0],
                     "effect_V48_information_D1_minus_C0_mV": a[D1] - a[C0],
                     "effect_session_weighting_OLS_minus_WLS_mV": a["M0_physics_OLS"] - a[M0],
                     "effect_including_start_transients_C0_all_minus_steady_mV": a[C0] - st_[C0],
                     "effect_including_start_transients_D1_all_minus_steady_mV": a[D1] - st_[D1]}
    dec = {}
    if len(DEC):
        for prot in ("A_v49_historical", "P2_session_holdout", "P4_leave_year_out"):
            x = DEC[DEC["protocol"] == prot]
            for m in (M0, C0, "VT_selected", D1):
                z = x[x["model"] == m]
                if len(z):
                    tot = float((z["rmse_total_mV"] ** 2 * 1.0).mean())
                    dec[f"{prot}|{m}"] = {"folds": int(len(z)), "between_share_of_mse_mean": float(z["between_share_of_mse"].mean()),
                                          "rmse_between_session_mV_mean": float(z["rmse_between_session_mV"].mean()),
                                          "rmse_within_session_mV_mean": float(z["rmse_within_session_mV"].mean()),
                                          "mean_mse_mV2": tot}
    nA = MV[(MV["protocol"] == "A_v49_historical") & (MV["model"] == M0) & (MV["subset"] == "all_on_load")] if len(MV) else MV
    return {
        "question": "why does V4.8 report 4.356 mV while the S14 voltage module reports 13.69 mV?",
        "V48_reference": c["v48_reference"], "step5_reference": c["step5_reference"],
        "S14_reference": {k: v for k, v in c["gates_s14"]["s14_reference"].items() if k.startswith("voltage")},
        "lane_A_partition": infoA,
        "lane_A_test_rows_in_S15_population": int(nA["rows"].iloc[0]) if len(nA) else None,
        "population_S15": pop.get("voltage_module"),
        "comparability": {
            "same_partition_as_V48": "Lane A uses the identical 83-date roles (SHA-verified table)",
            "same_model_as_V48": "NO - the V4.8 model, checkpoint and row population are not available to this script; "
                                 "D1 carries the same INFORMATION (inputs) on the S15 population",
            "same_rows_as_V48": "NO - S15 scores every on-load row with valid inputs (start-ups included); V4.8 scored its "
                                "canonical rows. Row counts are reported; numbers are comparable in kind, not identical",
            "apples_to_apples_inside_S15": "YES - within each partition every model is scored on identical rows"},
        "attribution_by_partition": att, "error_decomposition_summary": dec,
        "how_to_read": ["split effect = same model across Lane A (interleaved dates) vs P2 (random unseen days) vs P4 (unseen years)",
                        "input effect = D1 (V4.8 information) minus C0 (S14 twin inputs) on the same rows",
                        "transient effect = all on-load rows minus steady rows (start windows are included since S14)",
                        "between-session share = part of the MSE that is a constant offset per stack-day; no input that "
                        "is constant within a day and absent from the model can be learnt by more network capacity"]}


def voltage_channel_check(G):
    """Is the recorded stack-voltage channel a separate measurement or 27 x mean cell voltage?"""
    import numpy as np
    if not all(f"u_stack_V{k}" in G.columns for k in (1, 2)):
        return {"status": "NOT_AVAILABLE", "meaning": "no recorded stack-voltage channel in the release; no independent power signal"}
    per, fr = {}, []
    for k in (1, 2):
        a = G[f"u_stack_V{k}"].to_numpy(float); b = N_CELLS * G[f"u_mV{k}"].to_numpy(float) / 1000.0
        m = np.isfinite(a) & np.isfinite(b) & (G[f"j{k}"].to_numpy(float) >= CONFIG["min_j_A_cm2"])
        if m.sum() < 30:
            per[f"stack{k}"] = {"rows": int(m.sum())}
            fr.append(float("nan")); continue
        d = a[m] - b[m]
        f = float(np.mean(np.abs(d) <= 0.010))
        per[f"stack{k}"] = {"rows": int(m.sum()), "median_diff_V": float(np.median(d)), "p95_abs_diff_V": float(np.quantile(np.abs(d), 0.95)),
                            "fraction_abs_diff_le_10mV_stack": f, "correlation": float(np.corrcoef(a[m], b[m])[0, 1])}
        fr.append(f)
    fr = np.asarray(fr, float)
    if not np.isfinite(fr).all():
        status = "INSUFFICIENT_ROWS"
    elif fr.min() >= 0.99:
        status = "IDENTICAL_WITHIN_10mV - most likely derived from the same cell voltages (not an independent power signal)"
    else:
        status = "DIFFERENT_CHANNEL - consistent with a separate measurement; independence NOT VERIFIABLE without instrument documentation"
    return {"status": status, **per}


def acceptance_status(GV, GE, GU, GT):
    """Corrected S15 logic: FULLY_VALIDATED only if every mandatory gate passes; T or U failure stops the scenarios."""
    mand = {"V_voltage_module": GV["status"], "E_energy": GE["status"], "U_conditional_replay": GU["status"],
            "T_twin_reproduction": GT["status"]}
    failed = [k for k, v in mand.items() if v != "PASS"]
    if GT["status"] != "PASS" or GU["status"] != "PASS":
        st = "STOPPED"
    elif failed:
        st = "CONDITIONAL_NOT_FULLY_VALIDATED"
    else:
        st = "FULLY_VALIDATED"
    return {"status": st, "mandatory_gates": mand, "failed": failed,
            "rule": "FULLY_VALIDATED only if V, E, U and T all PASS (thresholds unchanged from S14); T or U FAIL -> no scenarios; "
                    "otherwise scenarios are labelled CONDITIONAL with the failed gate(s) named",
            "S14_note": "S14 required only T and U for its 'validated' label; its gate V had FAILED (13.69 mV). That label is corrected here."}


def scenario_comparison(SUMS, sources):
    import numpy as np, pandas as pd
    ref = CONFIG["gates_s14"]["s14_reference"]; r12 = CONFIG["gates_s14"]["s12_reference_g_per_start"]
    rows = []
    for src in sources:
        for stg in ("ALWAYS_VENT", "TIMER_900", "ALWAYS_HOLD"):
            x = SUMS[(SUMS["group"] == src) & (SUMS["strategy"] == stg)]
            if not len(x):
                continue
            x = x.iloc[0]
            prod = float(x.get("production_Nm3_per_year", np.nan)); vf = float(x.get("vented_fraction_of_production", np.nan))
            rows.append({"source": src, "strategy": stg,
                         "S15_production_Nm3_per_year": prod, "S15_delivered_Nm3_per_year": prod * (1.0 - vf),
                         "S15_saved_g_per_start": float(x["saved_vs_vent_g_per_start"]),
                         "S14_saved_g_per_start": ref["saved_g_per_start"].get(src, {}).get(stg, 0.0 if stg == "ALWAYS_VENT" else np.nan),
                         "S12_saved_g_per_start": r12.get(src) if stg == "TIMER_900" else (0.0 if stg == "ALWAYS_VENT" else np.nan),
                         "S15_stack_energy_MWh_per_year": float(x.get("stack_energy_MWh_per_year", np.nan)),
                         "S14_stack_energy_MWh_per_year": ref["stack_energy_MWh_per_year"].get(src),
                         "S15_specific_energy_kWh_per_kg_produced": float(x.get("specific_energy_kWh_per_kg_produced", np.nan)),
                         "S15_specific_energy_kWh_per_kg_delivered": float(x.get("specific_energy_kWh_per_kg_delivered", np.nan)),
                         "S14_specific_energy_kWh_per_kg_delivered": ref["specific_energy_kWh_per_kg_delivered"].get(src, {}).get(stg),
                         "S14_production_Nm3_per_year": ref["production_Nm3_per_year"].get(src)})
    return pd.DataFrame(rows)


def executive_assessment(V):
    """Plain statements generated from this run's numbers (no hand-typed results)."""
    L = []

    def add(f):
        try:
            L.append(f())
        except Exception as e:            # a missing number must never break the report
            L.append(f"(statement not available: {type(e).__name__})")
    AS = V["acceptance"]; GV = V["V_voltage_module"]; CA = V["A_comparability_audit"]; GU = V["U_unified_replay"]
    add(lambda: f"Acceptance: {AS['status']}; failed mandatory gates: {', '.join(AS['failed']) or 'none'} (thresholds unchanged from S14).")
    add(lambda: f"Primary voltage module = {GV['primary']['candidate']} (chosen on P2 validation days; {GV['selected']} in the P2 fold). "
                f"Open-loop P2 RMSE {GV['P2_all_on_load']['rmse']:.2f} mV on all on-load rows, {GV['P2_start_window']['rmse']:.2f} mV in start "
                f"windows (S14: {CONFIG['gates_s14']['s14_reference']['voltage_P2_all_mV']:.2f} / {CONFIG['gates_s14']['s14_reference']['voltage_P2_start_mV']:.2f} mV); gate V {GV['status']}.")
    a2 = CA["attribution_by_partition"]["P2_session_holdout"]; aA = CA["attribution_by_partition"]["A_v49_historical"]
    a4 = CA["attribution_by_partition"]["P4_leave_year_out"]
    add(lambda: f"P2, identical rows: physics {a2['rmse_all_on_load_mV']['M0_physics']:.2f}, S14-type C0 {a2['rmse_all_on_load_mV']['C0_S14_TWIN_hybrid']:.2f}, "
                f"+boundary C1 {a2['rmse_all_on_load_mV']['C1_TWIN_BOUNDARY_hybrid']:.2f}, +capacity C2 {a2['rmse_all_on_load_mV']['C2_TWIN_CAPACITY_hybrid']:.2f}, "
                f"V4.8-information D1 (diagnostic) {a2['rmse_all_on_load_mV']['D1_S5_INFORMATION_hybrid']:.2f} mV.")
    add(lambda: f"Lane A (V4.8 date split, S15 rows): physics {aA['rmse_all_on_load_mV']['M0_physics']:.2f}, C0 {aA['rmse_all_on_load_mV']['C0_S14_TWIN_hybrid']:.2f}, "
                f"D1 {aA['rmse_all_on_load_mV']['D1_S5_INFORMATION_hybrid']:.2f} mV (steady rows: D1 {aA['rmse_steady_mV']['D1_S5_INFORMATION_hybrid']:.2f} mV) vs the "
                f"V4.8 report {CONFIG['v48_reference']['rmse_mV']} mV (different model and rows; same dates).")
    add(lambda: f"Unseen years P4 (row-pooled): physics {a4['rmse_all_on_load_mV']['M0_physics']:.2f}, C0 {a4['rmse_all_on_load_mV']['C0_S14_TWIN_hybrid']:.2f}, "
                f"primary {a4['rmse_all_on_load_mV']['VT_selected']:.2f}, D1 {a4['rmse_all_on_load_mV']['D1_S5_INFORMATION_hybrid']:.2f} mV.")
    dec = CA["error_decomposition_summary"]
    add(lambda: f"Day offsets: {100 * dec['P2_session_holdout|VT_selected']['between_share_of_mse_mean']:.0f} % of the primary module's P2 MSE "
                f"and {100 * dec['P4_leave_year_out|VT_selected']['between_share_of_mse_mean']:.0f} % of its P4 MSE (mean over folds) are constant "
                f"per stack-day offsets.")
    sy = [x for x in V.get("synchronised_twin", []) if x.get("protocol") == "P2_session_holdout" and x.get("model") == "VT_selected" and x.get("status") == "RUN"]
    add(lambda: f"Synchronised monitoring twin (P2, primary, later rows of each day): {sy[0]['synchronised_rmse_mV']:.2f} mV vs open loop "
                f"{sy[0]['open_loop_rmse_mV']:.2f} mV on the same {sy[0]['scored_rows']:,} rows (not the gate).")
    pb = GU["power_boundary"]
    add(lambda: f"Power boundary: gate U is a CONDITIONAL replay; current error equals voltage error at the solved point "
                f"(max |difference| {pb['identity_check_max_abs_difference']:.1e}); stack-voltage channel: {pb['stack_voltage_channel']['status']}.")
    add(lambda: f"Gate U {GU['status']}: H2 deficit R2 {GU['unified_h2']['r2']:.3f}, ratio {GU['unified_h2']['total_ratio']:.3f} on "
                f"{GU['unified_h2']['starts']} starts (measured-current twin on the same starts: R2 {GU['paired_setpoint_physics_measured_current_h2']['r2']:.3f}).")
    if "C_consistency_with_S12" in V:
        C = V["C_consistency_with_S12"]["by_source"]
        add(lambda: "Hold saving (TIMER_900, g H2/start) S15 vs S14 vs S12: " + "; ".join(
            f"{k} {v['S15_g_per_start']:.3f} / {v['S14_reference_g_per_start']:.3f} / {v['S12_reference_g_per_start']:.2f}" for k, v in C.items()) + ".")
    L.append("HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.")
    return L


def low_current_check(E, SM, rng):
    """Gate LC: replay agreement of held-out real starts with mean current in 0-300 s at or below the median of the
    simulated wind starts (co-primary sources, TIMER_900 samples)."""
    import numpy as np, pandas as pd
    g = CONFIG["gates_s12"]
    res = {}
    if SM is None or len(SM) == 0 or "j_mean_window_Acm2" not in E:
        return {"status": "NOT_VERIFIABLE", "reason": "no simulated windows or no event currents"}
    x = SM[(SM["strategy"] == "TIMER_900") & SM["group"].isin(CONFIG["scenario"]["sources"])]
    jstar = float(np.nanmedian(x["j_mean_window_Acm2"])) if len(x) else float("nan")
    res["wind_start_median_j_Acm2"] = jstar
    for prot in ("P2_session_holdout", "P4_leave_year_out"):
        e = E[(E["protocol"] == prot) & (E["target"] == "h2") & E["usable"].astype(bool) & E["has_setpoint"].astype(bool)]
        e = e[np.isfinite(e["j_mean_window_Acm2"].to_numpy(float))]
        for sub, m in (("low_current", e["j_mean_window_Acm2"] <= jstar), ("higher_current", e["j_mean_window_Acm2"] > jstar)):
            s = e[m.to_numpy(bool)]
            a = agreement(s["penalty_measured_Nm3"], s["penalty_SETPOINT_PHYSICS_Nm3"], s["session"], rng, 300) if len(s) >= 3 else {}
            dm = s["t_delivery_measured_s"].to_numpy(float); dp = s["t_delivery_SETPOINT_PHYSICS_s"].to_numpy(float)
            okd = np.isfinite(dm) & np.isfinite(dp)
            res[f"{prot}__{sub}"] = {"starts": int(len(s)), "r2": a.get("r2"), "total_ratio": a.get("total_ratio_pred_over_meas"),
                                     "median_abs_rel_error": a.get("median_abs_rel_error"),
                                     "delay_measured_median_s": float(np.median(dm[okd])) if okd.any() else None,
                                     "delay_twin_median_s": float(np.median(dp[okd])) if okd.any() else None,
                                     "delay_mae_s": float(np.mean(np.abs(dm[okd] - dp[okd]))) if okd.any() else None,
                                     "j_mean_median_Acm2": float(s["j_mean_window_Acm2"].median()) if len(s) else None}
    p = res.get("P2_session_holdout__low_current", {})
    if p.get("starts", 0) < g["lc_min_starts"]:
        res["status"] = "NOT_VERIFIABLE"
    elif (p.get("r2") or -9) >= g["lc_r2_min"] and g["lc_ratio_band"][0] <= (p.get("total_ratio") or 0) <= g["lc_ratio_band"][1]:
        res["status"] = "SUPPORTED_AT_LOW_CURRENT"
    else:
        res["status"] = "FAILED"
    res["consequence"] = {"SUPPORTED_AT_LOW_CURRENT": "twin start penalty and delay under wind may be reported",
                          "NOT_VERIFIABLE": "too few low-current held-out starts: report twin delay as HYPOTHESIS; claims rest on the physics-layer vented gas",
                          "FAILED": "do not claim the twin start penalty/delay under wind; claims rest on the physics-layer vented gas"}[res["status"]]
    return res


def retention_validation(SPc, test_sessions, rs_side, DR):
    """Held-out check of the retention curve on stops of TEST sessions (never used to fit), same criterion as DR."""
    import numpy as np
    RT = retention_table(SPc[SPc["session"].isin(set(test_sessions))] if len(SPc) else SPc, rs_side, DR["info"]["retention_criterion"])
    res = {"held_out_held_stops": int(len(RT))}
    for side in ("cat", "an"):
        if len(RT) == 0:
            continue
        d = DR["side"][side]
        f = RT[f"f_{side}"].to_numpy(float); t = RT["off_duration_s"].to_numpy(float)
        ok = np.isfinite(f)
        pr = retention_curve(t[ok], d["a"][0], d["tau"][0])
        res[side] = {"n": int(ok.sum()), "rmse": float(np.sqrt(np.mean((f[ok] - pr) ** 2))) if ok.any() else None,
                     "bias_pred_minus_meas": float(np.mean(pr - f[ok])) if ok.any() else None,
                     "max_t_s": float(t[ok].max()) if ok.any() else None}
    return res, RT


# =============================================================================
# 20. ORCHESTRATION
# =============================================================================
def _scenario_cached3(out, ch, tag, fn):
    """Checkpoint of one wind realisation: DAILY / YEARS / SAMPLES (CSV) + parameter-draw totals (NPZ), keyed by the
    configuration hash (a changed configuration never reuses an old run)."""
    import numpy as np, pandas as pd
    d = out / "scenarios"; d.mkdir(exist_ok=True)
    done = d / f"{tag}.DONE.json"
    names = ("DAILY", "YEARS", "SAMPLES")
    if not (done.is_file() and json.loads(done.read_text()).get("config_sha256") == ch and (d / f"{tag}_DRAWS.npz").is_file()):
        t0 = time.time()
        DY, YR, SM, DRW, ood = fn()
        for k, df in zip(names, (DY, YR, SM)):
            write_csv(df, d / f"{tag}_{k}.csv")
        tmp = d / f"{tag}_DRAWS.tmp.npz"
        np.savez_compressed(tmp, **DRW)
        os.replace(tmp, d / f"{tag}_DRAWS.npz")
        write_json(done, {"config_sha256": ch, "ood": ood, "seconds": round(time.time() - t0, 1)})
        log(f"   scenario {tag}: {int(YR.groupby('year')['starts'].first().sum()) if len(YR) else 0} starts, {time.time() - t0:.0f} s")
    else:
        log(f"   reuse scenario {tag}")
    out_ = []
    for k in names:
        p = d / f"{tag}_{k}.csv"
        out_.append(pd.read_csv(p) if p.is_file() and p.stat().st_size > 0 else pd.DataFrame())
    with np.load(d / f"{tag}_DRAWS.npz") as z:
        DRW = {k: z[k] for k in z.files}
    return out_[0], out_[1], out_[2], DRW, json.loads(done.read_text())["ood"]


def _wind_gates(nasa, nasa_all, dwd, station, man, man_sha):
    import numpy as np, pandas as pd
    c = CONFIG
    t0p, t1p = _period_s()
    nh = (t1p - t0p) / 3600.0
    W1 = {"nasa_hourly_coverage_2024_2025": float((np.isfinite(nasa["ws10m"]) & np.isfinite(nasa["ws50m"])).sum() / nh),
          "nasa_years_loaded": sorted(pd.to_datetime(nasa_all["hour_start_s"], unit="s", utc=True).dt.year.unique().tolist()),
          "dwd_station": station, "manifest_sha256": man_sha, "files": len(man["files"])}
    yr_d = pd.to_datetime(dwd["t_end_s"] - 600, unit="s", utc=True).dt.year.to_numpy()
    W1["dwd_10min_coverage_2018_2023"] = float(np.isfinite(dwd["ff"].to_numpy()[yr_d <= 2023]).sum() / (6 * 365.25 * 144))
    W1["dwd_10min_coverage_2024_2025"] = float(np.isfinite(dwd["ff"].to_numpy()[yr_d >= 2024]).sum() / (nh * 6))
    ok = (W1["nasa_hourly_coverage_2024_2025"] >= c["wind"]["nasa_min_coverage"] and
          W1["dwd_10min_coverage_2018_2023"] >= c["wind"]["dwd_min_coverage"])
    W1["status"] = "PASS" if ok else "FAIL"
    return W1


def run_all(root: Path, args):
    import numpy as np, pandas as pd, torch
    t_start = time.time()
    c = CONFIG; sc = c["scenario"]
    rel, rinfo = locate_and_verify(root / c["clean_dir_name"], args.release or c["expected_release_config_prefix"])
    log(f"[1/9] Release verified: {rel.name}")
    log("[2/9] Wind inputs (download once, then frozen) ...")
    man, nasa, nasa_all, dwd, station, man_sha = acquire_wind(root, bool(getattr(args, "offline", False)))
    W1 = _wind_gates(nasa, nasa_all, dwd, station, man, man_sha)
    if W1["status"] != "PASS":
        raise SystemExit(f"STOP: W1 data gate failed: {W1}")
    log(f"   W1 PASS: NASA {W1['nasa_hourly_coverage_2024_2025']:.1%} (2024-2025), DWD {W1['dwd_10min_coverage_2018_2023']:.1%} ({station['name']})")
    cal = calibrate_10min(dwd, c["wind"]["calibration_years"])
    W2 = downscale_method_check(dwd, cal); W2["calibration"] = cal
    log(f"   W2 downscaling check: {W2['status']}")
    ch = cfg_hash()
    out = root / c["out_dir_name"] / f"RUN_{ch[:12]}"
    (out / "runs").mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "2")))
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass
    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    log(f"   device: {device}" + (f" ({torch.cuda.get_device_name(0)})" if device.type == "cuda" else ""))
    if device.type == "cuda":
        torch.backends.cudnn.benchmark = False; torch.backends.cudnn.deterministic = True
        torch.backends.cuda.matmul.allow_tf32 = False
    log("[3/9] Plant data population ...")
    popS3, G, SE, SP, pop, popV = _prepare_population(rel, out, rinfo)
    SPc = classify_stop_policy(SP) if len(SP) else SP
    LINK = link_prev_stop(SE, SPc)
    D = start_dataset(G, SE, LINK)
    folds, _ = lane_b_folds(popS3, np.random.default_rng(c["split_seed"]))
    FOLDS = pd.DataFrame([{"protocol": p, "fold": f, "session": s, "role": r} for p, f, lab in folds for s, r in lab.items()])
    write_csv(FOLDS, out / "LANE_B_DATE_FOLDS.csv")
    p2 = FOLDS[FOLDS["protocol"] == "P2_session_holdout"].sort_values("session")
    fold_fp = hashlib.sha256(p2[["session", "role"]].to_csv(index=False).encode()).hexdigest()
    gpop = {t: gas_target_population(G, t)[0] for t in c["gas_targets"]}
    store = {k: [] for k in ("tasks", "params", "pt_metrics", "selection", "cooling", "replay", "pt_rows_replay")}
    store.update({"rules": {}, "fits": {}, "examples": None, "twin": {}})
    store.update({k: [] for k in ("volt_tasks", "volt_metrics", "volt_energy", "unified_rows", "unified_info")})
    store.update({"volt": {}, "volt_pred_p2": None, "unified_example": None, "twin_volt": None})
    store.update({k: [] for k in ("volt_decomp", "volt_sync", "volt_regime")}); store["volt_primary"] = None
    labA, infoA = lane_a_fold(popV)
    vfolds = [f for f in folds if f[0] == "P2_session_holdout"] + [f for f in folds if f[0] != "P2_session_holdout"] + \
        ([("A_v49_historical", "v49", labA)] if labA else [])
    log("[3b/9] Voltage module (E): physics + 4 residual candidates on identical rows; P2 first (primary chosen on P2 "
        "validation), then P4 and Lane A (V4.8 split, comparability only) ...")
    for protocol, fold, lab in vfolds:
        store["volt"][(protocol, fold)] = fit_volt_fold(popV, lab, protocol, fold, out, ch, device, store)
        if protocol == "P2_session_holdout":
            store["twin_volt"] = store["volt"][(protocol, fold)]
    MV, GV, GE = decide_volt(store)
    write_csv(MV, out / "V_VOLTAGE_MODULE_METRICS.csv"); write_csv(pd.DataFrame(store["volt_tasks"]), out / "V_VOLTAGE_MODULE_TASKS.csv")
    write_csv(pd.DataFrame(store["volt_energy"]), out / "E_ENERGY_BIAS_BY_FOLD.csv")
    DEC = pd.DataFrame(store["volt_decomp"]); SYNC = pd.DataFrame(store["volt_sync"]); REG = pd.DataFrame(store["volt_regime"])
    write_csv(DEC, out / "V_ERROR_DECOMPOSITION.csv"); write_csv(SYNC, out / "V_SYNCHRONISED_TWIN.csv")
    write_csv(REG, out / "V_METRICS_BY_REGIME.csv")
    AB = ablation_table(MV); write_csv(AB, out / "V_ABLATION_SUMMARY.csv")
    write_json(out / "V_PRIMARY_SELECTION.json", store["volt_primary"])
    CA = comparability_audit(MV, DEC, infoA, pop)
    write_json(out / "A_COMPARABILITY_AUDIT.json", CA)
    VC = voltage_channel_check(G)
    write_json(out / "D_VOLTAGE_CHANNEL_CHECK.json", VC)
    log(f"   gate V: {GV['status']} (P2 RMSE all {GV['P2_all_on_load'].get('rmse')} mV, starts {GV['P2_start_window'].get('rmse')} mV; "
        f"selected {GV['selected']}); gate E: {GE['status']}")
    log("[4/9] Gate T: retrain the Step-10 twin (P2 = gate; P4 = low-current check only) ...")
    for protocol, fold, lab in folds:
        run_fold(protocol, fold, lab, G, D, SE, SPc, gpop, out, device, ch, store)
    M, E, RS, V10 = decisions(store)
    write_csv(M, out / "T_PT_SUBMODEL_METRICS.csv"); write_csv(RS, out / "T_COUPLED_REPLAY_SUMMARY.csv")
    write_csv(E, out / "T_COUPLED_REPLAY_EVENTS.csv"); write_csv(pd.DataFrame(store["tasks"]), out / "TASKS_AND_LEAKAGE_CHECKS.csv")
    GT = {"coupled_replay_h2": V10["G_R_coupled_replay"]["h2"]["submodel"], "pressure": V10["G_P_pressure"]["status"],
          "temperature": V10["G_T_temperature"]["status"], "status": V10["G_R_coupled_replay"]["status"],
          "selected_k": store["twin_pt"]["k"] if store.get("twin_pt") else None,
          "temperature_model": store["twin_pt"]["T_selected"] if store.get("twin_pt") else None}
    log(f"   gate T: {GT['status']} (H2 replay R2 {GT['coupled_replay_h2'].get('r2')})")
    US, GU = decide_unified(E, store)
    write_csv(US, out / "U_UNIFIED_REPLAY_SUMMARY.csv")
    write_csv(pd.concat(store["unified_rows"], ignore_index=True) if store["unified_rows"] else pd.DataFrame(),
              out / "U_UNIFIED_ROW_METRICS.csv")
    write_csv(pd.DataFrame(store["unified_info"]), out / "U_UNIFIED_SOLVER.csv")
    log(f"   gate U (unified, power in): {GU['status']} (H2 R2 {GU['unified_h2'].get('r2')}, ratio "
        f"{GU['unified_h2'].get('total_ratio')}, current MARE {GU['unified_h2'].get('current_median_abs_rel_error')})")
    AS = acceptance_status(GV, GE, GU, GT)
    GU["power_boundary"]["stack_voltage_channel"] = VC
    write_json(out / "D_POWER_BOUNDARY.json", GU["power_boundary"])
    log(f"   ACCEPTANCE: {AS['status']} (failed mandatory gates: {AS['failed'] or 'none'})")
    verdict = {"acceptance": AS, "A_comparability_audit": CA,
               "voltage_ablation": AB.to_dict("records"), "voltage_error_decomposition": DEC.to_dict("records"),
               "synchronised_twin": SYNC.to_dict("records"),
               "V_voltage_module": GV, "E_energy": GE, "U_unified_replay": GU, "T_twin_reproduction": GT,
               "W1_data": W1, "W2_downscaling": W2,
               "not_established": {"HEALTH_INDEX": "NOT_ESTABLISHED", "SOH": "NOT_ESTABLISHED",
                                   "RUL_STATUS": "NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA"}}
    if store.get("twin_volt") is not None:
        vt0 = store["twin_volt"]
        write_json(out / "SCENARIO_VOLTAGE_MODULE_P2.json", {"selected": vt0.selected, "candidate": vt0.name, "inputs": vt0.feats,
                                                              "scenario_boundary_conditions_training_median": vt0.bc,
                                                              "physics_form": "c0 + c1 ln j + c2 j + c3 (T-70) + c4 j (T-70) + c5 ln(p_cat + p_atm)",
                                                              "physics_coef_stack1": vt0.coef[1], "physics_coef_stack2": vt0.coef[2],
                                                              "residual_dnn_seeds": CONFIG["volt"]["seeds"]})
    tabs = {}
    if GT["status"] == "PASS" and GU["status"] == "PASS":
        R = store["twin_rules"]; twin = store["twin"]; pt_objs = store["twin_pt"]; VT = store["twin_volt"]
        write_json(out / "SCENARIO_PLANT_RULES_P2.json", {k: v for k, v in R.items() if k not in ("I_grid_A", "P_grid_kW")})
        train_s = set(FOLDS[(FOLDS["protocol"] == "P2_session_holdout") & (FOLDS["role"] == "train")]["session"])
        test_s = set(FOLDS[(FOLDS["protocol"] == "P2_session_holdout") & (FOLDS["role"] == "test")]["session"])
        rs_side = {"cat": twin["h2"]["rs"], "an": twin["o2"]["rs"]}
        # ---- [5] measured retention + parameter draws ----
        log("[5/9] Measured pressure retention during holds and parameter draws ...")
        DR = make_draws(store, SPc, train_s, R, np.random.default_rng(c["seed"] + 12), c["retention"]["primary_criterion"])
        DRL = make_draws(store, SPc, train_s, R, np.random.default_rng(c["seed"] + 12), "loose")
        DRS = {"strict": DR, "loose": DRL, c["retention"]["primary_criterion"]: DR}
        RV, RT_test = retention_validation(SPc, test_s, rs_side, DR)
        write_csv(DRL["retention_table"].assign(role="train_loose_criterion"), out / "D_RETENTION_STOPS_TRAIN_LOOSE_CRITERION.csv")
        write_csv(DR["retention_table"].assign(role="train"), out / "D_RETENTION_STOPS_TRAIN.csv")
        write_csv(RT_test.assign(role="held_out"), out / "D_RETENTION_STOPS_HELD_OUT.csv")
        par = pd.DataFrame({f"{k}_{sd}": DR["side"][sd][k] for sd in ("cat", "an") for k in ("beta", "alpha", "rate", "a", "tau")})
        par.insert(0, "draw", np.arange(len(par)))
        write_csv(par, out / "PD_PARAMETER_DRAWS.csv")
        rc = DR["side"]["cat"]
        f_at = {f"f_{int(t)}s": float(retention_curve(t, rc["a"][0], rc["tau"][0])) for t in (300, 900, 3600, 14400)}
        f_ci = {f"f_{int(t)}s_ci95": _q(retention_curve(t, rc["a"][1:], rc["tau"][1:])) for t in (900, 3600)}
        rinf = DR["info"].get("retention_cat") or {}
        Dg = {"status": rinf.get("status"), "gas_T_mode": {sd: DR["side"][sd]["gas_T_mode"] for sd in ("cat", "an")},
              "fit_cat_h2_side": rinf, "fit_an_o2_side": DR["info"].get("retention_an"),
              **f_at, **f_ci, "held_out_validation": RV,
              "LONG_HOLD_LOSSY": bool(f_at["f_3600s"] < c["gates_s12"]["long_hold_f3600_min"]),
              "LONG_HOLD_LOSSY_at_ci_lower_bound": bool((f_ci["f_3600s_ci95"][0] or 1.0) < c["gates_s12"]["long_hold_f3600_min"]),
              "criterion": DR["info"]["retention_criterion"], "criterion_definition": c["retention"]["criteria"],
              "loose_criterion_sensitivity": {"stops": DRL["info"]["retention_table_rows"], "fit_cat": DRL["info"].get("retention_cat"),
                                              **{f"f_{int(t)}s": float(retention_curve(t, DRL["side"]["cat"]["a"][0], DRL["side"]["cat"]["tau"][0]))
                                                 for t in (900, 3600)}},
              "high_pressure_holds_longer_than_1h": DR["retention_table"].loc[DR["retention_table"]["off_duration_s"] > 3600,
                                                                             ["session", "off_duration_s", "p_cat_stop_bar", "f_cat"]].to_dict("records")
              if len(DR["retention_table"]) else [],
              "extrapolated_beyond_longest_observed_hold_s": rinf.get("max_observed_hold_s"),
              "metered_share_of_stored_drop_during_holds": (float(np.nansum(DR["retention_table"]["metered_h2_during_hold_Nm3"]) /
                                                            max(float(np.nansum(np.clip(DR["retention_table"]["stored_drop_h2_Nm3"], 0, None))), 1e-12))
                                                           if len(DR["retention_table"]) else None)}
        verdict["D_retention"] = Dg
        verdict["PD_parameter_draws"] = {"draws": DR["B"] - 1, "train_sessions": len(DR["sessions"]), **DR["info"]}
        log(f"   retention: {Dg['status']}; f(900 s) = {f_at['f_900s']:.3f}, f(3600 s) = {f_at['f_3600s']:.3f}; "
            f"held-out stops {RV.get('held_out_held_stops')}")
        # ---- OOD reference = TRAINING START-WINDOW rows ----
        el = set(SE.loc[SE["start_window_eligible"].astype(bool), "sys_event_id"]) if len(SE) else set()
        mw = G["session"].isin(train_s) & G["sys_event_id"].isin(el) & (G["t_since_sys_start_s"] < c["penalty"]["window_s"])
        qlo, qhi = sc["ood_quantiles"]
        bounds = {}
        for gas in c["gas_targets"]:
            feats = GAS_FEATS["dyn"] + [f"D_{gas}_{twin[gas]['rs']['index']}"]
            bounds[gas] = {f: (float(np.nanquantile(G.loc[mw, f], qlo)), float(np.nanquantile(G.loc[mw, f], qhi))) for f in feats}
        # ---- [6] wind sources ----
        log("[6/9] Wind sources: NASA, DWD measured, NASA quantile-mapped to DWD ...")
        hs, U, a_, a_med = hub_hourly(nasa)
        _, _, _, a_med_all = hub_hourly(nasa_all)
        hub = (c["downscale"]["hub_height_m"] / 10.0) ** a_med
        qm = fit_quantile_map(nasa_all, dwd, hub)
        WQ = quantile_map_check(nasa_all, dwd, hub, qm, R["P_rated_turbine_kW"])
        WQ["map"] = {k: v for k, v in qm.items() if k not in ("q", "x", "y")}
        verdict["WQ_quantile_map"] = WQ
        write_csv(pd.DataFrame({"q": qm["q"], "nasa_hub_ms": qm["x"], "dwd_hub_ms": qm["y"]}), out / "WQ_QUANTILE_MAP.csv")
        log(f"   WQ: {WQ['status']} (2024-2025 energy ratio raw {WQ.get('nasa_raw', {}).get('turbine_energy_ratio_vs_dwd')}, "
            f"mapped {WQ.get('nasa_qm', {}).get('turbine_energy_ratio_vs_dwd')})")
        base = {"hour_s": hs, "U_hub": U, "cal": cal}
        Uqm = apply_quantile_map(U, qm)
        SRC = {"NASA": {**base, "kind": "nasa"},
               "DWD": {**base, "U_hub": Uqm, "kind": "dwd", "dwd_t_end": dwd["t_end_s"].to_numpy(np.int64).astype(float),
                       "dwd_ff_hub": dwd["ff"].to_numpy(float) * hub},
               "NASA_QM": {**base, "U_hub": Uqm, "kind": "nasa"}}
        dh_s, dh_v = dwd_hourly(dwd)
        t0p_, t1p_ = _period_s()
        inper = (dh_s >= t0p_) & (dh_s < t1p_)
        verdict["sources"] = {"median_shear_exponent_2024_2025": a_med, "median_shear_exponent_all_years": a_med_all,
                              "hub_scale_from_10m": hub,
                              "mean_U_hub_ms_2024_2025": {"NASA": float(np.nanmean(U)), "DWD": float(np.nanmean(dh_v[inper] * hub)),
                                                          "NASA_QM": float(np.nanmean(Uqm))},
                              "dwd_gaps_longer_than_1h_filled_from": "NASA_QM",
                              "plant_P_min_kW": R["P_min_kW"], "plant_P_max_kW": R["P_max_kW"],
                              "turbine_rated_kW": R["P_rated_turbine_kW"], "pressure_setpoint_bar": [R["p_set_cat_bar"], R["p_set_an_bar"]]}
        # ---- [7] scenarios ----
        log("[7/9] Scenarios 2024-2025: hold-time grid x parameter draws (3 sources x 3 seeds + sensitivities) ...")
        runs = [(src_, {}, s_, src_) for src_ in sc["sources"] for s_ in sc["seeds"]]
        for sv in sc["sensitivity"]:
            runs.append((sv["name"], {k: v for k, v in sv.items() if k not in ("name", "source")}, sc["seeds"][0], sv["source"]))
        dr_of = {r_[0]: DRS[r_[1].pop("retention", c["retention"]["primary_criterion"])] for r_ in runs}
        ALL = {"DAILY": [], "YEARS": [], "SAMPLES": []}; DRALL = {}; OOD = []
        for name, prm, seed, sname in runs:
            prm = {**prm, **({"max_days": sc["max_days"]} if sc.get("max_days") else {})}
            tag = f"{name}_seed{seed}"
            DY_, YR_, SM_, DRW_, ood = _scenario_cached3(out, ch, tag, lambda: run_scenario3(name, prm, seed, SRC[sname], R, twin,
                                                                                            pt_objs, dr_of[name], bounds, VT))
            for k, df in zip(("DAILY", "YEARS", "SAMPLES"), (DY_, YR_, SM_)):
                ALL[k].append(df.assign(group=name) if len(df) else df)
            DRALL.setdefault(name, {}).update({f"{seed}_{k}": v for k, v in DRW_.items()})
            if ood.get("rows"):
                OOD.append({"run": name, "seed": seed, "rows": ood["rows"], **{k: v / ood["rows"] for k, v in ood.items() if k != "rows"}})
        DY, YR, SM = (pd.concat([x for x in ALL[k] if len(x)], ignore_index=True) for k in ("DAILY", "YEARS", "SAMPLES"))
        OD = pd.DataFrame(OOD)
        write_csv(YR, out / "H_SCENARIO_YEARS.csv"); write_csv(OD, out / "W3_OOD_FRACTIONS.csv")
        # ---- [8] summaries and gates ----
        log("[8/9] Hold-time curves, intervals and gates ...")
        rng = np.random.default_rng(c["seed"])
        groups = list(dict.fromkeys([r_[0] for r_ in runs]))
        msh = float(np.clip(Dg["metered_share_of_stored_drop_during_holds"] or 0.0, 0.0, 1.0))
        verdict["D_retention"]["metered_share_used_in_sensitivity_column"] = msh
        SUMS = pd.concat([summarise_group(DY[DY["group"] == gname], YR[YR["group"] == gname], DRALL[gname],
                                          SM[SM["group"] == gname] if len(SM) else SM, rng, c["gates_s12"]["n_boot"], msh).assign(group=gname)
                          for gname in groups], ignore_index=True)
        write_csv(SUMS, out / "H_HOLD_TIME_SUMMARY.csv")
        verdict["H_L_gates"] = gates_s12(SUMS, sc["sources"])
        verdict["C_consistency_with_S12"] = gate_c(SUMS, YR)
        CMP = scenario_comparison(SUMS, sc["sources"])
        write_csv(CMP, out / "C_SCENARIO_COMPARISON_S12_S14_S15.csv")
        verdict["scenario_comparison"] = CMP.to_dict("records")
        verdict["energy_tables"] = {g_: SUMS[SUMS["group"] == g_][["strategy", "stack_energy_MWh_per_year", "specific_energy_kWh_per_kg_produced",
                                                                  "specific_energy_kWh_per_kg_delivered", "energy_in_vented_h2_MWh_per_year"]].to_dict("records")
                                    for g_ in sc["sources"]}
        sv = YR[YR["group"].isin(sc["sources"])]
        verdict["scenario_current_solver"] = {"converged_all": bool(sv["solver_converged"].astype(bool).all()) if len(sv) else None,
                                              "max_iterations": int(sv["solver_iterations"].max()) if len(sv) else None,
                                              "max_clipped_high_fraction": float(sv["solver_clipped_high_fraction"].max()) if len(sv) else None,
                                              "max_clipped_low_fraction": float(sv["solver_clipped_low_fraction"].max()) if len(sv) else None,
                                              "max_nonmonotone_fraction": float(sv["solver_nonmonotone_fraction"].max()) if len(sv) else None,
                                              "median_unified_over_map_current": float(sv["unified_over_map_current_median"].median()) if len(sv) else None,
                                              "median_stack_power_over_command": float(sv["stack_power_vs_command_ratio"].median()) if len(sv) else None}
        LC = low_current_check(E, SM, np.random.default_rng(c["seed"] + 3))
        verdict["LC_low_current_twin"] = LC
        flagged = []
        if len(OD):
            op = OD[OD["run"].isin(sc["sources"])]
            flagged = [k for k in op.columns if k not in ("run", "seed", "rows") and float(op[k].max()) > c["gates_s12"]["ood_max_fraction"]]
        verdict["W3_inputs_in_experience"] = {"status": "OK" if not flagged else "FLAGGED", "flagged_inputs": flagged,
                                              "reference": "training start-window rows (P2 train sessions)",
                                              "affects": "twin start penalty / delay only; vented gas comes from the physics layer"}
        law = SUMS[SUMS["strategy"] == "TIMER_900"][["group", "starts_per_day", "saved_vs_vent_Nm3_per_year",
                                                       "saved_vs_vent_g_per_start", "saved_combined_ci95"]]
        verdict["per_start_law_all_runs"] = law.to_dict("records")
        verdict["primary_tables"] = {g_: SUMS[SUMS["group"] == g_][["strategy", "hold_s", "saved_vs_vent_g_per_start", "saved_combined_ci95",
                                                                   "vented_fraction_of_production"]].to_dict("records")
                                     for g_ in sc["sources"]}
        tabs = {"SUMS": SUMS, "YR": YR, "SM": SM, "RT_train": DR["retention_table"], "RT_test": RT_test, "DR": DR, "DRL": DRL,
                "WQ": WQ, "qm": qm, "E": E, "LC": LC, "nasa_all": nasa_all, "dwd": dwd, "hub": hub}
        verdict["label"] = (("FULLY VALIDATED" if AS["status"] == "FULLY_VALIDATED" else
                             f"CONDITIONAL - NOT FULLY VALIDATED (failed mandatory gate(s): {', '.join(AS['failed'])})") +
                            " SCENARIO results for this plant with the unified twin (power -> current by its voltage module)" +
                            ("" if not flagged else f"; twin inputs outside training start-window range FLAGGED: {flagged}"))
    else:
        verdict["label"] = ("STOPPED: gate " + " and ".join(k for k, v_ in (("T", GT), ("U", GU)) if v_["status"] != "PASS") +
                            " failed - no wind results computed (agreed stop rule)")
    log("[9/9] Figures, report and review ZIP ...")
    verdict["executive_assessment"] = executive_assessment(verdict)
    figs = figures(verdict, E, tabs, out, {"volt_pred": store.get("volt_pred_p2"), "volt_total": store.get("volt_pred_p2_total_rows"),
                                           "M": MV, "DEC": DEC, "SYNC": SYNC, "REG": REG})
    import pyarrow, scipy
    receipt = {"script": Path(__file__).name, "version": VERSION, "config_sha256": ch, "config": CONFIG,
               "created_utc": now_utc(), "runtime_s": round(time.time() - t_start, 1), "python": sys.version.split()[0],
               "platform": platform.platform(), "torch": torch.__version__, "device": str(device),
               "numpy": np.__version__, "pandas": pd.__version__, "pyarrow": pyarrow.__version__, "scipy": scipy.__version__,
               "release": rinfo, "population": pop, "p2_fold_fingerprint_sha256": fold_fp, "wind_manifest_sha256": man_sha,
               "verdict": verdict, "script_sha256": sha256_file(Path(__file__))}
    receipt["s14_script_sha256_prefix_built_from"] = "c7e978380a6464d1"
    write_json(out / "S15_RECEIPT.json", receipt)
    (out / "S15_REPORT.md").write_text(report(receipt, figs, tabs), encoding="utf-8")
    z = root / c["zip_name"]; tmp = Path(str(z) + ".tmp")
    zdir = "S15_UNIFIED_DIGITAL_TWIN_REVIEW/"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(out.iterdir()):
            if p.is_file() and p.suffix in (".csv", ".json", ".md", ".png") and p.stat().st_size < 60e6:
                zf.write(p, zdir + p.name)
        zf.write(root / c["wind"]["input_dir_name"] / "WIND_MANIFEST.json", zdir + "WIND_MANIFEST.json")
        zf.write(Path(__file__), zdir + "SCRIPT_COPY_" + Path(__file__).name)
    os.replace(tmp, z)
    log(f"DONE in {time.time() - t_start:.0f}s. Results: {out} | Review ZIP: {z}")
    return {"status": "PASS", "out": str(out), "zip": str(z), "verdict": verdict}


def _prepare_population(rel, out, rinfo):
    import pandas as pd
    key = rinfo["config_sha256"][:12]
    pf = {k: out / f"{k}_{key}.parquet" for k in ("POP_VOLT_S3_FOLDS_ONLY", "GAS_FRAME", "POP_VOLT_TWIN")}
    csvs = ("A1_SYSTEM_START_EVENTS", "B0_SYSTEM_STOP_EVENTS", "INPUT_REPAIR_REPORT", "ANALYSER_BASELINE_BY_SESSION",
            "SAMPLING_INTERVAL_BY_SESSION")
    if all(p.is_file() for p in pf.values()) and (out / "POPULATION.json").is_file() and all((out / f"{k}.csv").is_file() for k in csvs):
        popS3, G = pd.read_parquet(pf["POP_VOLT_S3_FOLDS_ONLY"]), pd.read_parquet(pf["GAS_FRAME"])
        SE, SP, REP, B, SAMP = (pd.read_csv(out / f"{k}.csv") for k in csvs)
        pop = json.loads((out / "POPULATION.json").read_text())
        popV = pd.read_parquet(pf["POP_VOLT_TWIN"])
        log(f"   reusing population checkpoints (gas {len(G):,} rows; voltage {len(popV):,} rows; starts {len(SE)}; stops {len(SP)})")
        return popS3, G, SE, SP, pop, popV
    st, sy, REP = stack_frame(rel)
    popS3, rep3 = voltage_population(st, "S3")
    G, SE, SP, B, ginfo, SAMP = gas_frame(st, sy)
    popV, repV = volt_twin_population(st)
    del st, sy
    pop = {"S3_for_folds": rep3, "gas": {k: v for k, v in ginfo.items() if k not in ("grid_flow",)}, "voltage_module": repV}
    popV.to_parquet(pf["POP_VOLT_TWIN"], index=False)
    popS3[["session", "year", "stack", "part_id", "excel_row"]].to_parquet(pf["POP_VOLT_S3_FOLDS_ONLY"], index=False)
    G.to_parquet(pf["GAS_FRAME"], index=False)
    for k, d in zip(csvs, (SE, SP, REP, B, SAMP)):
        write_csv(d, out / f"{k}.csv")
    write_json(out / "POPULATION.json", pop)
    return popS3, G, SE, SP, pop, popV


def md_table(df):
    if df is None or len(df) == 0:
        return "(no rows)"
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(f"{v:.4g}" if isinstance(v, float) else str(v) for v in r) + " |")
    return "\n".join(out)


# =============================================================================
# 21. FIGURES AND REPORT
# =============================================================================
SRC_COL = {"NASA": "#c0504d", "DWD": "#2a6f97", "NASA_QM": "#9bbb59"}


def _hold_label(h):
    return "inf" if math.isinf(h) else (f"{h / 60:g} min" if h > 0 else "0")


def figures(V, E, tabs, out: Path, x14=None):
    import numpy as np, pandas as pd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    figs = []

    def save(fig, name):
        fig.tight_layout(); fig.savefig(out / f"{name}.png", dpi=150); plt.close(fig); figs.append(f"{name}.png")
    try:
        g = E[E["usable"] & E["has_setpoint"].astype(bool) & (E["protocol"] == "P2_session_holdout")]
        js = (V.get("LC_low_current_twin") or {}).get("wind_start_median_j_Acm2")
        fig, axs = plt.subplots(1, 2, figsize=(10, 4))
        for ax, t in zip(axs, ("h2", "o2")):
            x = g[g["target"] == t]
            low = (x["j_mean_window_Acm2"] <= js).to_numpy(bool) if js is not None and np.isfinite(js) else np.zeros(len(x), bool)
            ax.scatter(1000 * x["penalty_measured_Nm3"][~low], 1000 * x["penalty_SETPOINT_PHYSICS_Nm3"][~low], s=14, color="#2a6f97",
                       label="higher current")
            ax.scatter(1000 * x["penalty_measured_Nm3"][low], 1000 * x["penalty_SETPOINT_PHYSICS_Nm3"][low], s=22, color="#c0504d",
                       marker="s", label="low current (<= wind-start median)")
            mx = 1000 * max(x["penalty_measured_Nm3"].max(), 1e-3) if len(x) else 1.0
            ax.plot([0, mx], [0, mx], "k--", lw=0.8); ax.set_xlabel(f"measured {t.upper()} start penalty [NL]"); ax.set_ylabel("twin [NL]")
            ax.set_title(f"Gates T / LC: unseen days - {t.upper()}", fontsize=9); ax.legend(fontsize=7)
        save(fig, "FIG_S15_1_TWIN_AND_LOW_CURRENT")
    except Exception as e:
        log(f"   figure warning: {e}")
    # ---- Step 14: voltage module and unified replay (also written when the scenarios are stopped) ----
    try:
        vp = (x14 or {}).get("volt_pred")
        if vp is not None and len(vp):
            fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
            sw = vp["start_window"].to_numpy(bool)
            lo_, hi_ = np.nanquantile(vp["y"], [0.001, 0.999])
            for ax, (lab, m, col) in zip(axs, (("rows after the first 300 s", ~sw, "#2a6f97"),
                                              ("first 300 s after a stack start", sw, "#c0504d"))):
                x = vp[m]
                r_ = float(np.sqrt(np.mean((x["pred"] - x["y"]) ** 2))) if len(x) else float("nan")
                if len(x) > 30000:
                    x = x.sample(30000, random_state=1)
                ax.scatter(x["y"], x["pred"], s=2, alpha=0.3, color=col)
                ax.plot([lo_, hi_], [lo_, hi_], "k--", lw=0.8)
                ntot = ((x14 or {}).get("volt_total") or {}).get("start_window" if lab.startswith("first") else "all")
                ax.set_title(f"V: {lab} - RMSE {r_:.1f} mV (plotted sample {int(m.sum()):,}" +
                             (f"; all-row metrics in V_VOLTAGE_MODULE_METRICS.csv, n_all = {ntot:,})" if ntot else ")"), fontsize=8)
                ax.set_xlabel("measured mean cell voltage [mV]"); ax.set_ylabel("twin voltage module (E) [mV]")
            save(fig, "FIG_S15_6_VOLTAGE_MODULE_UNSEEN_DAYS")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        if len(E) and "penalty_UNIFIED_Nm3" in E:
            g = E[(E["protocol"] == "P2_session_holdout") & (E["target"] == "h2") & E["usable"].astype(bool) &
                  E["unified_eligible"].fillna(False).astype(bool) & E["has_setpoint"].astype(bool)]
            fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
            ax = axs[0]
            ax.scatter(1000 * g["penalty_measured_Nm3"], 1000 * g["penalty_SETPOINT_PHYSICS_Nm3"], s=12, color="#bbbbbb",
                       label="Step-10 twin (measured current)")
            ax.scatter(1000 * g["penalty_measured_Nm3"], 1000 * g["penalty_UNIFIED_Nm3"], s=16, color="#2a6f97",
                       label="unified twin (measured POWER only)")
            mx = 1000 * max(float(g["penalty_measured_Nm3"].max()), 1e-3) if len(g) else 1.0
            ax.plot([0, mx], [0, mx], "k--", lw=0.8)
            ax.set_xlabel("measured H2 start deficit [NL]"); ax.set_ylabel("twin [NL]")
            ax.set_title("U: unified end-to-end replay, unseen days", fontsize=9); ax.legend(fontsize=7)
            ax = axs[1]
            ax.scatter(g["I_mean_measured_A"], g["I_mean_UNIFIED_A"], s=16, color="#2a6f97", label="voltage module (E)")
            if "I_mean_UNIFIED_MAP_A" in g:
                ax.scatter(g["I_mean_measured_A"], g["I_mean_UNIFIED_MAP_A"], s=12, marker="x", color="#c0504d",
                           label="training power-current table")
            if len(g):
                lo_, hi_ = float(g["I_mean_measured_A"].min()), float(g["I_mean_measured_A"].max())
                ax.plot([lo_, hi_], [lo_, hi_], "k--", lw=0.8)
            ax.set_xlabel("measured mean current, first 300 s [A]"); ax.set_ylabel("twin current from power [A]")
            ax.set_title("U: current drawn for the measured power", fontsize=9); ax.legend(fontsize=7)
            save(fig, "FIG_S15_7_UNIFIED_REPLAY")
    except Exception as e:
        log(f"   figure warning: {e}")
    # ---- Step 15: ablation, error decomposition, synchronised twin, residuals by regime ----
    import pandas as pd
    MV_ = (x14 or {}).get("M"); DEC_ = (x14 or {}).get("DEC"); SYNC_ = (x14 or {}).get("SYNC"); REG_ = (x14 or {}).get("REG")
    lab_ = {"M0_physics": "physics", "C0_S14_TWIN_hybrid": "C0 (S14)", "C1_TWIN_BOUNDARY_hybrid": "C1 +boundary",
            "C2_TWIN_CAPACITY_hybrid": "C2 capacity", "D1_S5_INFORMATION_hybrid": "D1 V4.8 info (diag.)", "VT_selected": "primary"}
    try:
        if MV_ is not None and len(MV_):
            x = MV_[(MV_["subset"] == "all_on_load") & MV_["model"].isin(list(lab_))]
            keys = [k for k in (("A_v49_historical", "v49"), ("P2_session_holdout", "all")) if len(x[(x["protocol"] == k[0]) & (x["fold"] == k[1])])]
            keys += sorted({(p, f) for p, f in zip(x["protocol"], x["fold"]) if p == "P4_leave_year_out"}, key=lambda t: t[1])
            fig, ax = plt.subplots(figsize=(11, 4.4))
            w = 0.8 / len(lab_)
            for i, (m, lb) in enumerate(lab_.items()):
                y = [float(x[(x["protocol"] == p) & (x["fold"] == f) & (x["model"] == m)]["rmse"].iloc[0])
                     if len(x[(x["protocol"] == p) & (x["fold"] == f) & (x["model"] == m)]) else np.nan for p, f in keys]
                ax.bar(np.arange(len(keys)) + (i - (len(lab_) - 1) / 2) * w, y, w, label=lb,
                       hatch="//" if m.startswith("D1") else None, edgecolor="white" if not m.startswith("D1") else "#444444")
            ax.axhline(CONFIG["gates_s14"]["V_rmse_all_max_mV"], color="k", ls="--", lw=0.8, label="gate V (P2)")
            ax.axhline(CONFIG["v48_reference"]["rmse_mV"], color="#c0504d", ls=":", lw=1.0, label="V4.8 report (other model/rows)")
            ax.set_xticks(np.arange(len(keys)))
            ax.set_xticklabels(["Lane A (V4.8 dates)" if p.startswith("A_") else "P2 unseen days" if p.startswith("P2") else f"P4 {f[5:]}"
                                for p, f in keys], fontsize=8)
            ax.set_ylabel("voltage RMSE, all on-load rows [mV]")
            ax.set_title("Voltage candidates on identical held-out rows (hatched = diagnostic, not a twin input set)", fontsize=9)
            ax.legend(fontsize=7, ncol=4)
            save(fig, "FIG_S15_9_VOLTAGE_ABLATION")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        if DEC_ is not None and len(DEC_):
            prots = [p for p in ("A_v49_historical", "P2_session_holdout", "P4_leave_year_out") if p in set(DEC_["protocol"])]
            ms = [m for m in ("M0_physics", "C0_S14_TWIN_hybrid", "VT_selected", "D1_S5_INFORMATION_hybrid") if m in set(DEC_["model"])]
            fig, axs = plt.subplots(1, len(prots), figsize=(4 * len(prots), 4.2), squeeze=False)
            for ax, p in zip(axs[0], prots):
                z = DEC_[DEC_["protocol"] == p]
                b = [float((z[z["model"] == m]["rmse_between_session_mV"] ** 2).mean()) for m in ms]
                wv = [float((z[z["model"] == m]["rmse_within_session_mV"] ** 2).mean()) for m in ms]
                xs = np.arange(len(ms))
                ax.bar(xs, b, 0.6, color="#c0504d", label="between stack-days (offsets)")
                ax.bar(xs, wv, 0.6, bottom=b, color="#2a6f97", label="within stack-day")
                ax.set_xticks(xs); ax.set_xticklabels([lab_.get(m, m) for m in ms], fontsize=7, rotation=20)
                ax.set_title({"A_v49_historical": "Lane A (V4.8 dates)", "P2_session_holdout": "P2 unseen days",
                              "P4_leave_year_out": "P4 unseen years (mean of folds)"}[p], fontsize=9)
                ax.set_ylabel("mean squared error [mV$^2$]")
            axs[0][0].legend(fontsize=7)
            save(fig, "FIG_S15_10_ERROR_DECOMPOSITION")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        if SYNC_ is not None and len(SYNC_) and "open_loop_rmse_mV" in SYNC_:
            z = SYNC_[(SYNC_["model"] == "VT_selected") & (SYNC_["status"] == "RUN")]
            if len(z):
                fig, ax = plt.subplots(figsize=(8, 4))
                xs = np.arange(len(z))
                ax.bar(xs - 0.2, z["open_loop_rmse_mV"], 0.4, color="#bbbbbb", label="open loop (simulator)")
                ax.bar(xs + 0.2, z["synchronised_rmse_mV"], 0.4, color="#2a6f97",
                       label=f"synchronised (offset from first {CONFIG['volt']['sync']['calib_s']:.0f} s of steady load)")
                ax.set_xticks(xs)
                ax.set_xticklabels([("Lane A" if p.startswith("A_") else "P2" if p.startswith("P2") else f"P4 {f[5:]}")
                                    for p, f in zip(z["protocol"], z["fold"])], fontsize=8)
                ax.set_ylabel("voltage RMSE on the later rows of each day [mV]"); ax.legend(fontsize=7)
                ax.set_title("Primary voltage module: open-loop vs synchronised monitoring twin (same rows)", fontsize=9)
                save(fig, "FIG_S15_11_SYNCHRONISED_TWIN")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        if REG_ is not None and len(REG_):
            z = REG_[REG_["protocol"] == "P2_session_holdout"]
            fig, axs = plt.subplots(1, 3, figsize=(13, 4))
            for ax, dim in zip(axs, ("j_bin_Acm2", "T_bin_C", "operating_regime")):
                for k, (m, col) in enumerate((("C0_S14_TWIN_hybrid", "#bbbbbb"), ("VT_selected", "#2a6f97"))):
                    q = z[(z["dimension"] == dim) & (z["model"] == m)].sort_values("level")
                    xs = np.arange(len(q))
                    ax.bar(xs + (k - 0.5) * 0.4, q["rmse"], 0.4, color=col, label=lab_[m])
                    ax.plot(xs + (k - 0.5) * 0.4, q["bias"], "k.", ms=4)
                    ax.set_xticks(xs); ax.set_xticklabels(q["level"], fontsize=7, rotation=30)
                ax.set_title(f"P2 by {dim} (bars RMSE, dots bias)", fontsize=9); ax.axhline(0, color="k", lw=0.5)
            axs[0].set_ylabel("mV"); axs[0].legend(fontsize=7)
            save(fig, "FIG_S15_12_VOLTAGE_ERROR_BY_REGIME")
    except Exception as e:
        log(f"   figure warning: {e}")
    if not tabs:
        return figs
    S = tabs["SUMS"]
    try:
        DR = tabs["DR"]; rc = DR["side"]["cat"]
        fig, ax = plt.subplots(figsize=(7.5, 4.3))
        DRL = tabs.get("DRL")
        if DRL is not None and len(DRL["retention_table"]):
            L_ = DRL["retention_table"]
            only = ~L_["stop_id"].isin(set(tabs["RT_train"]["stop_id"])) if len(tabs["RT_train"]) else np.ones(len(L_), bool)
            ax.scatter(L_.loc[only, "off_duration_s"], L_.loc[only, "f_cat"], marker="x", s=18, color="#999999",
                       label="excluded by strict criterion (low pressure / partial vent)")
            ax.plot(np.geomspace(30, 3e4, 200), retention_curve(np.geomspace(30, 3e4, 200), DRL["side"]["cat"]["a"][0],
                                                                DRL["side"]["cat"]["tau"][0]), color="#999999", ls="--", lw=1.0,
                    label="fit with v1.0.0 loose criterion (sensitivity)")
        for RT, mk, lab in ((tabs["RT_train"], "o", "training stops (fit)"), (tabs["RT_test"], "^", "held-out stops (check)")):
            if len(RT):
                ax.scatter(RT["off_duration_s"], RT["f_cat"], marker=mk, s=18, alpha=0.8, label=lab,
                           facecolors="none" if mk == "^" else None, edgecolors="#2a6f97" if mk == "^" else None)
        tt = np.geomspace(30, 3e4, 200)
        band = np.array([retention_curve(tt, a_, t_) for a_, t_ in zip(rc["a"][1:], rc["tau"][1:])]) if len(rc["a"]) > 1 else None
        if band is not None and len(band):
            ax.fill_between(tt, np.quantile(band, 0.025, 0), np.quantile(band, 0.975, 0), color="#9bbb59", alpha=0.3, label="95 % (parameter draws)")
        ax.plot(tt, retention_curve(tt, rc["a"][0], rc["tau"][0]), "k-", lw=1.2, label="fit f(t) = (1-a) exp(-t/tau)")
        ax.axvline(900, color="#c0504d", ls="--", lw=0.8); ax.text(950, ax.get_ylim()[0] + 0.01, "15 min (H2-in-O2 evidence)", fontsize=7, color="#c0504d")
        ax.set_xscale("log"); ax.set_xlabel("time held after the stop [s]"); ax.set_ylabel("retained H2-side gas fraction f")
        ax.set_title("D: measured gas retention while the pressure is held", fontsize=9); ax.legend(fontsize=7)
        save(fig, "FIG_S15_2_MEASURED_RETENTION")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        HG = hold_grid()
        fig, ax = plt.subplots(figsize=(8.5, 4.3))
        xs = np.arange(len(HG))
        for k, src in enumerate(CONFIG["scenario"]["sources"]):
            s = S[S["group"] == src].set_index("strategy").reindex([n for _, n in HG])
            y = s["saved_vs_vent_g_per_start"].to_numpy(float)
            ci = np.array([v if isinstance(v, (list, tuple)) and v[0] is not None else [np.nan, np.nan] for v in s["saved_combined_ci95"]], float)
            ax.errorbar(xs + (k - 1) * 0.12, y, yerr=[y - ci[:, 0], ci[:, 1] - y], fmt="o-", ms=4, capsize=2, color=SRC_COL.get(src), label=src)
        ev = [i for i, (h, _) in enumerate(HG) if h > CONFIG["scenario"]["evidence_hold_s"]]
        if ev:
            ax.axvspan(min(ev) - 0.5, len(HG) - 0.5, color="#dddddd", alpha=0.6)
            ax.text(min(ev) - 0.4, ax.get_ylim()[1] * 0.95, "beyond 15 min: safety NOT VERIFIED", fontsize=7, va="top")
        ax.set_xticks(xs); ax.set_xticklabels([_hold_label(h) for h, _ in HG], fontsize=8)
        ax.set_xlabel("hold time before venting"); ax.set_ylabel("H2 saved per start vs always-vent [g]")
        ax.set_title("H: hold-time curve (point, combined 95 % interval)", fontsize=9); ax.legend(fontsize=8)
        save(fig, "FIG_S15_3_HOLD_TIME_CURVE")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        qm = tabs["qm"]; hub = tabs["hub"]
        w = CONFIG["wind"]; y0, y1 = int(w["period"][0][:4]), int(w["period"][1][:4])
        _, U, d = _common_hub_hours(tabs["nasa_all"], tabs["dwd"], hub, range(y0, y1 + 1))
        q = np.linspace(0.01, 0.99, 99)
        fig, ax = plt.subplots(figsize=(5.5, 5))
        if len(U):
            ax.plot(np.quantile(d, q), np.quantile(U, q), ".", color=SRC_COL["NASA"], label="NASA raw")
            ax.plot(np.quantile(d, q), np.quantile(apply_quantile_map(U, qm), q), ".", color=SRC_COL["NASA_QM"], label="NASA mapped (fit 2018-2023)")
            mx = float(max(np.quantile(U, 0.99), np.quantile(d, 0.99)))
            ax.plot([0, mx], [0, mx], "k--", lw=0.8)
        ax.set_xlabel("DWD measured, hub height [m/s] (quantiles 2024-2025)"); ax.set_ylabel("NASA [m/s]")
        ax.set_title(f"WQ: wind level check 2024-2025 - {tabs['WQ'].get('status')}", fontsize=9); ax.legend(fontsize=8)
        save(fig, "FIG_S15_4_WIND_LEVEL_QQ")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        t = S[S["strategy"] == "TIMER_900"]
        fig, ax = plt.subplots(figsize=(7, 4.3))
        for _, r in t.iterrows():
            col = SRC_COL.get(r["group"], "#888888")
            ax.scatter(r["starts_per_day"], r["saved_vs_vent_Nm3_per_year"], color=col, s=30)
            ax.annotate(r["group"], (r["starts_per_day"], r["saved_vs_vent_Nm3_per_year"]), fontsize=6, xytext=(3, 3), textcoords="offset points")
        xm = max(1.0, float(t["starts_per_day"].max()) * 1.1)
        xx = np.linspace(0, xm, 50)
        for gps, ls in ((2.0, ":"), (4.0, "--")):
            ax.plot(xx, xx * 365.25 * gps / 1000 / H2_KG_PER_NM3, "k", ls=ls, lw=0.8, label=f"{gps:g} g per start")
        ax.set_xlabel("starts per day"); ax.set_ylabel("H2 saved by the 15-min timer [Nm3/year]")
        ax.set_title("L: per-start law across wind sources and sensitivities", fontsize=9); ax.legend(fontsize=7)
        save(fig, "FIG_S15_5_PER_START_LAW")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        C = (V.get("C_consistency_with_S12") or {}).get("by_source", {})
        if C:
            fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
            src = list(C); xs = np.arange(len(src))
            axs[0].bar(xs - 0.18, [C[k]["S12_reference_g_per_start"] for k in src], 0.36, color="#bbbbbb", label="Step 12 (current from table)")
            axs[0].bar(xs + 0.18, [C[k]["S15_g_per_start"] for k in src], 0.36, color=[SRC_COL.get(k, "#888888") for k in src],
                       label="Step 15 unified twin")
            axs[0].set_xticks(xs); axs[0].set_xticklabels(src)
            axs[0].set_ylabel("H2 saved per start by the 15-min timer [g]")
            axs[0].set_title(f"C: consistency with Step 12 - {V['C_consistency_with_S12']['status']}", fontsize=9)
            axs[0].legend(fontsize=7)
            strat = ["ALWAYS_VENT", "TIMER_900", "ALWAYS_HOLD"]
            for k, st_ in enumerate(strat):
                y = [float(S[(S["group"] == g_) & (S["strategy"] == st_)]["specific_energy_kWh_per_kg_delivered"].iloc[0])
                     if len(S[(S["group"] == g_) & (S["strategy"] == st_)]) else np.nan for g_ in src]
                axs[1].bar(xs + (k - 1) * 0.26, y, 0.26, label=st_.replace("_", " ").lower())
            axs[1].set_xticks(xs); axs[1].set_xticklabels(src)
            vals = S[S["group"].isin(src)]["specific_energy_kWh_per_kg_delivered"].to_numpy(float)
            if np.isfinite(vals).any():
                axs[1].set_ylim(0.97 * np.nanmin(vals), 1.01 * np.nanmax(vals))
            axs[1].set_ylabel("stack energy per kg H2 delivered [kWh/kg]")
            axs[1].set_title("Stack specific energy under wind (voltage module)", fontsize=9); axs[1].legend(fontsize=7)
            save(fig, "FIG_S15_8_UNIFIED_VS_S12_AND_ENERGY")
    except Exception as e:
        log(f"   figure warning: {e}")
    return figs


def report(rec, figs, tabs):
    import pandas as pd
    V = rec["verdict"]
    J = lambda o: json.dumps(_clean(o), indent=1, default=_jd)
    L = [f"# Step 15 - forensic audit and controlled improvement of the unified digital twin  |  {rec['script']} v{rec['version']}", "",
         f"Config `{rec['config_sha256'][:12]}`, device {rec['device']}, runtime {rec['runtime_s']} s, wind manifest "
         f"`{rec['wind_manifest_sha256'][:12]}`, P2 fold fingerprint `{rec['p2_fold_fingerprint_sha256'][:12]}`.", "",
         f"**{V['label']}**", "",
         "## Executive scientific assessment (generated from this run's numbers)"] + [f"- {x}" for x in V.get("executive_assessment", [])] + [
         "", "## Acceptance status (corrected logic: FULLY_VALIDATED only if V, E, U and T all PASS)", "```", J(V["acceptance"]), "```",
         "## Stage A - comparability audit: V4.8 (4.356 mV) vs S14 vs S15 on identical rows", "```", J(V["A_comparability_audit"]), "```",
         "## Stage B/C - voltage candidates (all scored on identical held-out rows; primary chosen on P2 validation)",
         md_table(pd.DataFrame(V["voltage_ablation"])) if V.get("voltage_ablation") else "(none)", "",
         "## Error decomposition (between-session offsets vs within-session error)",
         md_table(pd.DataFrame(V["voltage_error_decomposition"])) if V.get("voltage_error_decomposition") else "(none)", "",
         "## Synchronised twin (monitoring use; first 1800 s of steady load of each test day calibrate an offset; later rows scored) - NOT the open-loop gate",
         md_table(pd.DataFrame(V["synchronised_twin"])) if V.get("synchronised_twin") else "(none)", "",
         "## Gate V - voltage module (E), open loop, on unseen days (P2 gate; P4 and Lane A reported)", "```", J(V["V_voltage_module"]), "```",
         "## Gate E - electrical energy for a given current (P2)", "```", J(V["E_energy"]), "```",
         "## Gate U - CONDITIONAL historical replay: recorded power in, current/T/p/gas simulated (P2 gate; P4 reported; see power_boundary)", "```",
         J(V["U_unified_replay"]), "```",
         "## Gate T - Step-10 twin reproduction with the measured current (P2 unseen days)", "```", J(V["T_twin_reproduction"]), "```",
         "## W1 data / W2 downscaling", "```", J({"W1": V["W1_data"], "W2_status": V["W2_downscaling"]["status"],
                                                  "W2_ratios": V["W2_downscaling"].get("ratio_method_over_measured")}), "```"]
    if tabs:
        S = tabs["SUMS"]
        L += ["## D - measured retention while holding (training stops; held-out check)", "```", J(V["D_retention"]), "```",
              "## WQ - wind level (NASA vs DWD; map fitted 2018-2023, checked 2024-2025)", "```", J(V["WQ_quantile_map"]), "```",
              "## Mean hub wind per source", "```", J(V["sources"]), "```"]
        cols = ["strategy", "starts_per_day", "vented_fraction_of_production", "vented_fraction_combined_ci95",
                "saved_vs_vent_g_per_start", "share_of_hold_forever_benefit", "saved_g_per_start_if_hold_gas_metered", "saved_param_ci95", "saved_weather_ci95", "saved_combined_ci95",
                "saved_vs_vent_Nm3_per_year", "held_h_per_year_le_900s", "held_h_per_year_beyond_900s_NOT_VERIFIED",
                "vented_while_held_fraction_of_vented", "twin_h2_penalty_per_start_g", "twin_h2_delay_s"]
        for g_ in S["group"].unique():
            x = S[S["group"] == g_][[k for k in cols if k in S.columns]].copy()
            for k in [k for k in x.columns if k.endswith("ci95")]:
                x[k] = x[k].apply(lambda v: "[" + ", ".join(f"{u:.3g}" if u is not None else "NA" for u in v) + "]" if isinstance(v, (list, tuple)) else str(v))
            L += [f"## Hold-time table - {g_}", md_table(x), ""]
        L += ["## Scenario comparison S12 / S14 / S15 (stack energies only; not plant efficiency)",
              md_table(pd.DataFrame(V["scenario_comparison"])) if V.get("scenario_comparison") else "(none)", "",
              "## Gate C - consistency with Step 12 / Step 14 and the paired current-model check", "```", J(V["C_consistency_with_S12"]), "```",
              "## Stack electrical energy under wind (voltage module; balance of plant not modelled)", "```", J(V["energy_tables"]), "```",
              "## Scenario current solver (power -> current by the voltage module)", "```", J(V["scenario_current_solver"]), "```",
              "## Gates H (curve flattens), L (per-start law), forecast ceiling", "```", J(V["H_L_gates"]), "```",
              "## Gate LC - twin at low current", "```", J(V["LC_low_current_twin"]), "```",
              "## W3 inputs inside the twin's experience", "```", J(V["W3_inputs_in_experience"]), "```",
              "## Parameter draws (session-cluster bootstrap)", "```", J(V["PD_parameter_draws"]), "```"]
    L += ["", "## Limitations (fixed text)",
          "- SCENARIOS for this plant only; the number of starts per day depends on sub-10-min turbulence and the controller minimum on/off times (assumptions; sensitivity runs). Use the per-start values to transfer results.",
          "- Gas lost while held is counted in full (conservative against holding); the metered share is reported in D.",
          "- Holding beyond 900 s: gas retention is measured (D), SAFETY (H2 in O2) is NOT VERIFIABLE with these data.",
          "- DWD station is 25 km from the site; NASA is a reanalysis at the site. Neither level is proven for Juelich.",
          "- Combined intervals add parameter (session bootstrap) and weather (day blocks) variation (additive approximation); twin neural-network and temperature sub-models are not re-drawn.",
          "- Forecasts were not re-run (Step 11): the forecast ceiling is the H2 still vented by TIMER_900.",
          "- Step 15: the voltage module uses only twin-simulated inputs and (candidate C1) measured water-loop boundary conditions; no operating-time / ageing proxy. Unseen YEARS (P4) are reported, not gated. D1 (V4.8 information) is a diagnostic only.",
          "- Step 15: Lane A reproduces the V4.8 date split but NOT the V4.8 model or its row population (the V4.8 model is not available to this script); it is a comparability analysis, not a re-run of V4.8.",
          "- Step 15: P2 has been evaluated since Step 3; all P2 numbers are retrospective. The synchronised-twin numbers describe a monitoring twin that uses the first 1800 s of each day, not the open-loop simulator.",
          "- Step 15: stack electrical energy and kWh/kg are STACK quantities; they are not plant (system) efficiency.",
          "- Step 14: in the scenarios both stacks receive the same current density; block currents use steady voltage-module inputs at the pressure set point (identical operation for every hold policy). Energies are STACK electrical energies; balance-of-plant power is not logged.",
          "- Step 14/15: gate U uses the historical pressure set point and the measured state at the start as inputs (as gate T); the measured current, temperature and pressures are not inputs, but the recorded power contains the measured voltage and current (conditional replay; see power_boundary).",
          "- HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.", "",
          "## Figures"] + [f"- {f}" for f in figs]
    return "\n".join(L)


# =============================================================================
# 22. SELF-TEST (synthetic data only - never used for research claims)
# =============================================================================


SYN_DATES = sorted([f"{y}-{m:02d}-10" for y in (2018, 2019, 2020, 2021, 2023) for m in (2, 5, 8, 11)] +
                   [f"{y}-{m:02d}-20" for y in (2018, 2019, 2020, 2021, 2023) for m in (3, 9)])
SYN_V = {"h2": 0.04, "o2": 0.03}
SYN_ALPHA = {"h2": 0.95, "o2": 0.93}
SYN_TAU_P = 250.0
SYN_K = 0.8                       # synthetic: 80 % of the produced gas stored during build-up
SYN_TAU_H, SYN_TAU_C, SYN_T_OP, SYN_T_AMB = 600.0, 1800.0, 60.0, 20.0


def _syn_flags(j, I, F_h2, F_o2, h2, o2):
    import numpy as np
    loaded = j >= 0.15; cur = 2 * I > 1.0
    with np.errstate(all="ignore"):
        ratio = h2 / o2
    return {"f_h2_dropout": loaded & (h2 < 0.1 * F_h2), "f_h2_zero_while_current": cur & (h2 == 0),
            "f_h2_excess": cur & (h2 > 1.5 * F_h2), "f_o2_dropout": loaded & (o2 < 0.1 * F_o2),
            "f_o2_zero_while_current": cur & (o2 == 0), "f_o2_excess": cur & (o2 > 1.5 * F_o2),
            "f_h2_o2_ratio_out_of_band": loaded & np.isfinite(ratio) & ((ratio < 1.5) | (ratio > 3.0))}


def _syn_states(t_abs, j):
    import numpy as np
    on = np.isfinite(j) & (j >= 0.05)
    prev = np.r_[False, on[:-1]]
    sev, pev = on & ~prev, ~on & prev
    last = np.maximum.accumulate(np.where(sev | pev | (np.arange(len(j)) == 0), t_abs, -np.inf))
    return on, sev, pev, np.cumsum(sev), t_abs - last


def _synthetic_release(root: Path):
    """Synthetic plant: first-order pressure build-up (tau 250 s) to the day's set pressure, first-order heating
    (600 s) to 60 C and cooling (1800 s) to 20 C; gas meters = alpha (Faraday - V c d(p/T)/dt) (storage-consistent).
    Odd days HOLD pressure at the mid-day stop, even days VENT."""
    import numpy as np, pandas as pd
    rng = np.random.default_rng(5)
    rel = root / CONFIG["clean_dir_name"] / f"RELEASE_{CONFIG['expected_release_config_prefix']}abcdef"
    rel.mkdir(parents=True)
    st_rows, sy_rows = [], []
    for di, ds in enumerate(SYN_DATES):
        d0 = np.datetime64(pd.Timestamp(ds).to_pydatetime(), "ms")
        p_set = [5.0, 8.0, 3.0][di % 3]
        for fi, dur in enumerate((3600.0, 1200.0)):
            t = np.arange(0.0, dur, 2.0) + 0.0
            n = len(t)
            if fi == 0:
                on_ = (t >= 600) & ~((t >= 2400) & (t < 2700)) & (t < 3300)
                j = np.where(on_, np.where(t < 1500, 1.0, 1.6), 0.0)
                hold = (di % 2 == 1)
                pc = np.zeros(n); T = np.full(n, 25.0)
                for i in range(1, n):
                    dti = t[i] - t[i - 1]
                    if on_[i]:
                        T[i] = SYN_T_OP - (SYN_T_OP - T[i - 1]) * math.exp(-dti / SYN_TAU_H)
                        sp_i = p_set + (2.0 if t[i] >= 1800 else 0.0)
                        Fi = N_CELLS * 2 * AREA_CM2 * j[i] / (2 * FARADAY) * VM_STP * 3600
                        rate = SYN_K * (T[i] + 273.15) * Fi / (SYN_V["h2"] * STORAGE_C)
                        pc[i] = min(sp_i, pc[i - 1] + rate * dti) if pc[i - 1] < sp_i else sp_i
                    else:
                        pc[i] = pc[i - 1] if (hold and 2400 <= t[i] < 2700) else 0.2 + (pc[i - 1] - 0.2) * math.exp(-dti / 20.0)
                        T[i] = SYN_T_AMB + (T[i - 1] - SYN_T_AMB) * math.exp(-dti / SYN_TAU_C)
            else:
                j = np.full(n, 1.2); pc = np.full(n, p_set)
                T = SYN_T_OP - (SYN_T_OP - (SYN_T_AMB + 1.0)) * np.exp(-t / SYN_TAU_H)
            pan = 0.4 * pc            # anode: 0.4 x cathode (synthetic; the O2 storage volume then follows from the fit)
            abs_t = d0 + np.timedelta64(int(fi * 4 * 3600 * 1000), "ms") + (t * 1000).round().astype("int64").astype("timedelta64[ms]")
            pid = f"P{di:03d}_{fi}"
            I = AREA_CM2 * j; Tk = T + 273.15
            F_h2 = N_CELLS * 2 * I / (2 * FARADAY) * VM_STP * 3600; F_o2 = F_h2 / 2
            dc = np.gradient((pc + 1.01325) / Tk, t); da = np.gradient((pan + 1.01325) / Tk, t)
            h2 = SYN_ALPHA["h2"] * (F_h2 - SYN_V["h2"] * STORAGE_C * dc) * (1 + rng.normal(0, 0.002, n))
            o2 = SYN_ALPHA["o2"] * (F_o2 - SYN_V["o2"] * STORAGE_C * da) * (1 + rng.normal(0, 0.002, n))
            h2 = np.where(j > 0, np.maximum(h2, 0), 0.0); o2 = np.where(j > 0, np.maximum(o2, 0), 0.0)
            for s in (1, 2):
                st_rows.append(pd.DataFrame({
                    "part_id": pid, "stack": s, "excel_row": np.arange(n) + 53, "date": ds, "abs_time": abs_t,
                    "elapsed_s": t, "campaign": "synthetic", "j_Acm2": j, "j_set_Acm2": j,
                    "T_anode_out_C": T + rng.normal(0, 0.02, n), "flow_anode_lpm": 10.0 + (di % 3), "flow_cathode_lpm": 5.0 + 0.5 * (di % 2)}))
            x = np.where(j > 0, 0.3, -0.036) if ds >= "2020-06-15" else np.full(n, np.nan)
            sy_rows.append(pd.DataFrame({
                "part_id": pid, "excel_row": np.arange(n) + 53, "date": ds, "elapsed_s": t, "j1_Acm2": j, "j2_Acm2": j,
                "I1_A": I, "I2_A": I, "ideal_h2_m3h": F_h2, "ideal_o2_m3h": F_o2, "h2_out_m3h": h2, "o2_out_m3h": o2,
                "h2_unit_status": "OK", "o2_unit_status": "OK", "h2_in_o2_molpct": x, "p_cathode_sys_bar": pc,
                "p_anode_sys_bar": pan, "cond_anode_uScm": 0.1, "cond_cathode_uScm": 0.2,
                **_syn_flags(j, I, F_h2, F_o2, h2, o2)}))
    ST = pd.concat(st_rows, ignore_index=True)
    out = []
    for s in (1, 2):
        d = ST[ST["stack"] == s].sort_values("abs_time", kind="mergesort").reset_index(drop=True)
        ta = d["abs_time"].to_numpy("datetime64[ms]").astype("int64") / 1000.0
        on, sev, pev, cum, since = _syn_states(ta, d["j_Acm2"].to_numpy(float))
        d["is_on"], d["start_event"], d["stop_event"], d["starts_cum"], d["s_since_state_change"] = on, sev, pev, cum, since
        d["load_h_015"] = np.cumsum(np.r_[0, np.minimum(np.diff(ta), 60)] * np.r_[False, on[:-1]]) / 3600.0
        jj = np.maximum(d["j_Acm2"].to_numpy(float), 0.05)
        d["u_cell_mV"] = 1450 + 30 * np.log(jj) + 180 * jj - 2.5 * (d["T_anode_out_C"] - 70) + rng.normal(0, 0.3, len(d))
        d["u_stack_V"] = N_CELLS * d["u_cell_mV"] / 1000.0 + rng.normal(0, 0.003, len(d))
        out.append(d)
    ST = pd.concat(out, ignore_index=True)
    for f in [c_ for c_ in STACK_COLS if c_.startswith("f_")]:
        ST[f] = False
    ST = ST[STACK_COLS + OPTIONAL_STACK_COLS]
    ST.to_parquet(rel / "STACK_ROWS.parquet", index=False)
    pd.concat(sy_rows, ignore_index=True).to_parquet(rel / "SYSTEM_ROWS.parquet", index=False)
    write_json(rel / "RELEASE_COMPLETE.json", {"config_sha256": CONFIG["expected_release_config_prefix"] + "abcdef",
                                                 "outputs": {p.name: {"sha256": sha256_file(p)} for p in rel.glob("*.parquet")}})
    return rel, ST


def _synthetic_wind(root: Path):
    """Synthetic NASA POWER hourly files 2018-2025 and a DWD station with 10-min data 2018-2025 whose level is 0.8 x
    the NASA 10-m level (so the quantile map has a known job)."""
    import numpy as np, pandas as pd
    rng = np.random.default_rng(9)
    w = CONFIG["wind"]
    raw = root / w["input_dir_name"] / "raw"; raw.mkdir(parents=True)
    t0 = int(pd.Timestamp("2018-01-01", tz="UTC").value // 10**9); t1 = int(pd.Timestamp("2026-01-01", tz="UTC").value // 10**9)
    hs = np.arange(t0, t1, 3600, dtype=np.int64)
    w10 = 7.5 * np.exp(ar1(len(hs), 0.97, 0.45, rng) - 0.1)
    yrs = pd.to_datetime(hs, unit="s", utc=True).year.to_numpy()
    for y in range(w["nasa_years"][0], w["nasa_years"][1] + 1):
        m = yrs == y
        keys = pd.to_datetime(hs[m], unit="s", utc=True).strftime("%Y%m%d%H")
        (raw / f"NASA_POWER_HOURLY_{y}.json").write_text(json.dumps({"header": {"fill_value": -999.0}, "properties": {"parameter": {
            "WS10M": dict(zip(keys, np.round(w10[m], 2).tolist())), "WS50M": dict(zip(keys, np.round(1.35 * w10[m], 2).tolist()))}}}))
    st = ("Stations_id von_datum bis_datum Stationshoehe geoBreite geoLaenge Stationsname Bundesland Abgabe\n"
          "----------- --------- --------- ------------- --------- --------- ---------------- ---------- --------\n"
          "00100 19900101 20261231            50     50.000    8.000 Far Away     Hessen  Frei\n"
          "00200 19900101 20261231            90     50.950    6.300 Near Station   Nordrhein-Westfalen  Frei\n")
    (raw / "DWD_10MIN_WIND_STATIONS.txt").write_bytes(st.encode("latin-1"))
    zn = "10minutenwerte_wind_00200_20180101_20251231_hist.zip"
    (raw / "DWD_10MIN_WIND_HISTORICAL_INDEX.html").write_text(f'<a href="{zn}">{zn}</a>', encoding="latin-1")
    te = np.arange(t0 + 600, t1 + 1, 600, dtype=np.int64)
    lin = interp_hourly(hs, w10 * 0.8, te - 300.0)
    ff = np.maximum(lin * (1 + ar1(len(te), 0.5, 0.12, rng)), 0.0)
    ff[rng.random(len(te)) < 0.02] = -999
    md = pd.to_datetime(te, unit="s", utc=True).strftime("%Y%m%d%H%M")
    txt = "STATIONS_ID;MESS_DATUM;  QN;FF_10;DD_10;eor\n" + "".join(f"200;{a};    3;{b:.1f};180;eor\n" for a, b in zip(md, ff))
    with zipfile.ZipFile(raw / zn, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("produkt_zehn_min_ff_20180101_20251231_00200.txt", txt)


def _chain_scalar_reference(S, R, T, DR, h, u, t0, nd, b=0):
    """Plain scalar re-implementation of chains_vec for ONE hold time and ONE draw (software check only)."""
    import numpy as np
    pa = CONFIG["p_atm_bar"]
    d = DR["side"]["cat"]
    pset = R["p_set_cat_bar"]
    Tg0 = gas_T_kelvin(T["T_stop"], d["gas_T_mode"]); Tg1 = gas_T_kelvin(T["T_end"], d["gas_T_mode"])
    pv = vent_matrix(d, u)[b]
    tot, p0 = 0.0, pv[0]
    for i in range(len(S["L_on_s"])):
        F = N_CELLS * S["I_mean_A"][i] / (2 * FARADAY) * VM_STP * 3600.0
        ps = pset if p0 >= pset else min(pset, p0 + d["rate"][b] * Tg0[i] * F * S["L_on_s"][i] / STORAGE_C)
        to = S["t_off_s"][i]
        if to <= 0:
            p0 = ps; continue
        if h >= to:
            f = (1 - d["a"][b]) * math.exp(-to / d["tau"][b])
            pen = f * (ps + pa) * Tg1[i] / Tg0[i] - pa
        else:
            pen = pv[i]
        tot += max(d["beta"][b] * STORE_NM3 * ((ps + pa) / Tg0[i] - (pen + pa) / Tg1[i]), 0.0)
        p0 = pen
    return tot


def _self_test_units(res):
    import numpy as np, pandas as pd
    rng = np.random.default_rng(0)
    # controller: minimum on/off times are respected
    R = {"P_rated_turbine_kW": 100.0, "P_min_kW": 30.0, "P_max_kW": 100.0, "I_min_A": 200.0, "I_max_A": 1000.0,
         "I_grid_A": [200.0, 1000.0], "P_grid_kW": [30.0, 100.0], "ramp_Acm2_s": 0.05, "I_ref_A": 600.0}
    tq = np.arange(0, 6 * 3600, 2.0)
    U = np.where((tq // 240) % 2 == 0, 12.0, 2.0)
    ops = operate(tq, U, R, {"min_on_s": 600.0, "min_off_s": 300.0, "current_model": "map"})
    S = ops["seg"]
    res["controller_min_on_respected"] = len(S["L_on_s"]) > 0 and bool(np.all(S["L_on_s"][~S["censored"]] >= 600.0 - 1e-6))
    res["controller_min_off_respected"] = bool(np.all(S["t_off_s"][~S["censored"]] >= 300.0 - 1e-6))
    _self_test_units_s14(res, tq, U, R, ops, rng)
    # retention fit recovers a known curve
    t = rng.uniform(40, 20000, 60); f = retention_curve(t, 0.04, 30000.0) + rng.normal(0, 0.005, 60)
    a_, tau_, _ = fit_retention(t, f, np.ones(60))
    res["retention_fit_recovers_known_curve"] = abs(a_ - 0.04) < 0.015 and 0.6 < tau_ / 30000.0 < 1.6
    # retention criteria: strict keeps true high-pressure holds only; loose (v1.0.0) also keeps drains / partial vents
    SPt = pd.DataFrame({"stop_id": ["hold", "drain", "partial", "vent"], "session": "s", "year": 2020,
                        "off_duration_s": [900.0, 900.0, 900.0, 900.0], "off_period_complete_in_file": True,
                        "p_cat_stop_bar": [5.0, 1.0, 5.2, 5.0], "p_cat_end_bar": [4.8, 0.1, 2.5, 0.1],
                        "p_cat_min_off_bar": [4.8, 0.05, 2.5, 0.05], "p_an_stop_bar": [4.0, 0.8, 4.0, 4.0],
                        "p_an_end_bar": [3.9, 0.1, 2.0, 0.1], "T_stop_C": 70.0, "T_end_C": 65.0,
                        "h2_metered_off_Nm3": 0.0, "h2_meter_coverage_off": 1.0})
    rsx = {"cat": {"gas_T_mode": "stack_outlet", "V_m3": 0.013, "alpha": 0.99}, "an": {"gas_T_mode": "stack_outlet", "V_m3": 0.012, "alpha": 0.97}}
    st_ = set(retention_table(SPt, rsx, "strict")["stop_id"]); lo_ = set(retention_table(SPt, rsx, "loose")["stop_id"])
    res["strict_retention_criterion_excludes_drains_and_partial_vents"] = st_ == {"hold"} and {"hold", "drain", "partial"} <= lo_ and "vent" not in lo_
    # quantile map recovers a known level change
    hs = np.arange(0, 6 * 365 * 86400, 3600, dtype=np.int64) + int(pd.Timestamp("2018-01-01", tz="UTC").value // 10**9)
    x = 6.0 * np.exp(rng.normal(0, 0.4, len(hs)))
    qm = {"x": np.quantile(x, np.linspace(0.0005, 0.9995, 999)).tolist(), "y": np.quantile(0.8 * x, np.linspace(0.0005, 0.9995, 999)).tolist()}
    xt = 6.0 * np.exp(rng.normal(0, 0.4, 5000))
    res["quantile_map_recovers_known_level"] = abs(apply_quantile_map(xt, qm).mean() / (0.8 * xt.mean()) - 1) < 0.02
    # storage normal equations reproduce the bounded least-squares fit
    from scipy.optimize import lsq_linear
    Fv = rng.uniform(1, 20, 400); Dv = rng.normal(0, 2, 400); yv = 0.95 * Fv - 0.04 * Dv + rng.normal(0, 0.05, 400)
    ss = pd.DataFrame({"session": np.repeat(["a", "b", "c", "d"], 100), "FF": Fv * Fv, "FD": Fv * Dv, "DD": Dv * Dv,
                       "Fy": Fv * yv, "Dy": Dv * yv}).groupby("session").sum()
    a1, b1 = solve_storage(ss.sum())
    fit = lsq_linear(np.column_stack([Fv, -Dv]), yv, bounds=([1e-6, 0.0], [100.0, np.inf]))
    res["storage_normal_equations_match_lsq"] = abs(a1 - fit.x[0]) < 1e-6 and abs(b1 - fit.x[1]) < 1e-6
    # vectorised hold chain == scalar reference; monotone in hold time; 0 = vent, inf = hold
    Rr = {"heating": {"tau_s": 600.0}, "cooling": {"tau_s": 1800.0, "T_amb_C": 20.0}, "T_op_I_grid_A": [100.0, 1000.0],
          "T_op_grid_C": [60.0, 60.0], "p_set_cat_bar": 5.0, "p_set_an_bar": 2.0}
    k = 300
    Sx = {"L_on_s": rng.uniform(600, 3000, k), "t_off_s": rng.choice([300.0, 600.0, 1200.0, 5000.0], k),
          "I_mean_A": rng.uniform(300, 900, k), "t_stop": np.cumsum(rng.uniform(1000, 6000, k))}
    B = 4
    side = lambda beta, a: {"beta": np.full(B, beta), "alpha": np.full(B, 0.95), "rate": np.linspace(40, 60, B),
                            "a": np.full(B, a), "tau": np.full(B, 5e4), "gas_T_mode": "stack_outlet",
                            "vent_pool": np.array([0.1, 0.2, 0.3]), "vent_cumw": np.tile([1 / 3, 2 / 3, 1.0], (B, 1))}
    DRx = {"B": B, "side": {"cat": side(0.0124, 0.03), "an": side(0.011, 0.03)}}
    T = temperature_chain(Sx, Rr, False)
    u = rng.random(k)
    H = [0.0, 600.0, 900.0, 3600.0, float("inf")]
    nd = int(Sx["t_stop"][-1] // 86400) + 1
    CH = chains_vec(Sx, Rr, T, DRx, H, u, 0.0, nd)
    ref = [_chain_scalar_reference(Sx, Rr, T, DRx, h, u, 0.0, nd, b=2) for h in H]
    res["vectorised_chain_equals_scalar_reference"] = bool(np.allclose(CH["h2"]["lost_tot"][:, 2], ref, rtol=1e-10, atol=1e-12))
    lt = CH["h2"]["lost_tot"][:, 0]
    res["vented_gas_decreases_with_hold_time"] = bool(np.all(np.diff(lt) <= 1e-12))
    res["day_totals_equal_annual_totals"] = bool(np.allclose(CH["h2"]["lost_day0"].sum(1), lt))
    res["infinite_hold_never_vents"] = bool(np.allclose(CH["h2"]["lost_hold0"][-1], lt[-1])) and CH["h2"]["lost_hold0"][0] == 0.0


class _FakeVolt:
    """Analytic voltage module for software checks: U = 1500 + 120 j - 0.5 (T - 60) [mV]."""
    selected = "physics"

    def predict(self, d, force=None):
        import numpy as np
        return 1500.0 + 120.0 * np.asarray(d["j"], float) - 0.5 * (np.asarray(d["T"], float) - 60.0)


def _self_test_units_s14(res, tq, U, R, ops_map, rng):
    import numpy as np
    ref = _operate_s12_reference(tq, U, R, {"min_on_s": 600.0, "min_off_s": 300.0})
    res["map_mode_operate_equals_frozen_step12_controller"] = bool(np.array_equal(ops_map["j"], ref["j"])) and \
        all(np.array_equal(np.asarray(ops_map["seg"][k]), np.asarray(ref["seg"][k])) for k in ref["seg"]) and \
        ops_map["faraday_h2_Nm3"] == ref["faraday_h2_Nm3"] and np.array_equal(ops_map["l300"], ref["l300"])
    f = lambda jj: N_CELLS * AREA_CM2 * np.asarray(jj, float) * (1500.0 + 120.0 * np.asarray(jj, float)) / 1e6
    jt = rng.uniform(0.3, 2.5, 500)
    jr, info = solve_power(f(jt), f, 0.05, 3.0, 40)
    res["power_bisection_recovers_known_current"] = float(np.max(np.abs(jr - jt))) < 1e-6 and info["clipped_high_fraction"] == 0.0
    Ru = {**R, "heating": {"tau_s": 600.0}, "cooling": {"tau_s": 1800.0, "T_amb_C": 20.0}, "T_op_I_grid_A": [200.0, 1000.0],
          "T_op_grid_C": [55.0, 65.0], "p_set_cat_bar": 5.0, "p_set_an_bar": 2.0}
    # block temperature == Step-11 run-level temperature chain (start temperature of every run recovered)
    on_b = np.r_[np.zeros(10, bool), np.ones(80, bool), np.zeros(20, bool), np.ones(90, bool), np.zeros(15, bool), np.ones(40, bool)]
    sb, eb = _runs(on_b)
    I_b = np.where(on_b, 600.0, 0.0)
    nxt = np.r_[sb[1:], len(on_b)]
    Sx = {"L_on_s": (eb - sb) * 60.0, "t_off_s": (nxt - eb) * 60.0, "I_mean_A": np.full(len(sb), 600.0)}
    Tc = temperature_chain(Sx, Ru, False)
    Tb = block_temperature(on_b, I_b, Ru, 60.0, False)
    Tt = float(T_op_of_I(Ru, 600.0)); e1 = math.exp(-30.0 / 600.0)
    rec = Tt - (Tt - Tb[sb]) / e1
    res["block_temperature_equals_run_temperature_chain"] = bool(np.allclose(rec, Tc["T_start"], atol=1e-9))
    # unified block currents draw the commanded power; on/off decisions are those of the map controller
    Pt = rng.uniform(R["P_min_kW"], R["P_max_kW"], len(on_b))
    I_u, Tb2, inf = unified_setpoints(on_b, np.zeros(len(on_b), bool), Pt, np.clip(I_of_P(Ru, Pt), R["I_min_A"], R["I_max_A"]),
                                      Ru, 60.0, {}, _FakeVolt())
    j_ = I_u[on_b] / (2 * AREA_CM2)
    Pchk = 2 * N_CELLS * AREA_CM2 * j_ * (1500.0 + 120.0 * j_ - 0.5 * (Tb2[on_b] - 60.0)) / 1e6
    lo, hi = R["I_min_A"] / (2 * AREA_CM2), R["I_max_A"] / (2 * AREA_CM2)
    free = (j_ > lo + 1e-6) & (j_ < hi - 1e-6)
    res["unified_blocks_draw_commanded_power"] = bool(free.sum() > 20) and float(np.max(np.abs(Pchk[free] / Pt[on_b][free] - 1))) < 5e-3 \
        and inf["converged"] and inf["nonmonotone_power_fraction"] == 0.0
    ops_u = operate(tq, U, Ru, {"min_on_s": 600.0, "min_off_s": 300.0, "current_model": "unified"}, _FakeVolt())
    res["unified_on_off_decisions_identical_to_map"] = all(np.array_equal(ops_u["seg"][k], ops_map["seg"][k]) for k in ("start_b", "stop_b", "next_b")) \
        and ops_u["current_solver"]["mode"] == "unified" and np.isfinite(ops_u["stack_energy_kWh"]) and ops_u["stack_energy_kWh"] > 0


def _self_test_units_s15(res):
    """Step-15 software checks on hand-made data (no research meaning)."""
    import numpy as np, pandas as pd
    rng = np.random.default_rng(15)
    # 1) error decomposition: total^2 = between^2 + within^2; pure offsets -> between share 1
    te = pd.DataFrame({"stack": np.repeat([1, 2], 500), "session": np.tile(np.repeat(["d1", "d2"], 250), 2)})
    y = rng.normal(1800, 50, 1000); off = np.repeat([5.0, -3.0, 2.0, -7.0], 250)
    d = error_decomposition(te, y, y + off + rng.normal(0, 1.0, 1000))
    d0 = error_decomposition(te, y, y + off)
    res["s15_error_decomposition_adds_up"] = abs(d["rmse_total_mV"] ** 2 - d["rmse_between_session_mV"] ** 2 - d["rmse_within_session_mV"] ** 2) < 1e-6 \
        and abs(d0["between_share_of_mse"] - 1.0) < 1e-9
    # 2) synchronisation: offsets estimated on the calibration rows only; calibration rows never scored
    t = np.tile(np.arange(250) * 20.0, 4) + np.repeat([0, 1e5, 2e5, 3e5], 250)
    te2 = te.assign(t_abs=t, steady=True, start_window=False)
    s = sync_metrics(te2, y, y + off + rng.normal(0, 1.0, 1000), {"protocol": "unit", "fold": "unit"}, "unit")
    n_later = int(sum((np.arange(250) * 20.0 > CONFIG["volt"]["sync"]["calib_s"]).sum() for _ in range(4)))
    res["s15_sync_scores_only_later_rows_and_removes_offsets"] = s["status"] == "RUN" and s["scored_rows"] == n_later and \
        s["synchronised_rmse_mV"] < 1.5 < s["open_loop_rmse_mV"]
    # 3) VoltTwin: a missing boundary condition takes the training median of its stack; a missing clock input is an error
    tr = pd.DataFrame({"stack": [1] * 60 + [2] * 60, "flow_an": [10.0] * 60 + [12.0] * 60, "flow_cat": 5.0, "cond_an": 0.1, "cond_cat": 0.2})
    bc = bc_medians(tr)

    class _M:
        def predict(self, X, ref):
            return ref + X[:, -4]               # residual = flow_an (to see which value was used)
    vt = VoltTwin({1: [1500, 0, 0, 0, 0, 0], 2: [1500, 0, 0, 0, 0, 0]}, [_M()], "hybrid", VT_FEATS + VT_BC, bc, "unit")
    dd = {k: np.zeros(2) for k in VT_FEATS}; dd["stack_label"] = np.array([0.0, 1.0]); dd["j"] = np.array([1.0, 1.0])
    dd["T"] = np.array([70.0, 70.0]); dd["p_cat_sys"] = np.array([-0.01325, -0.01325])
    u = vt.predict(dd)
    vt2 = VoltTwin(vt.coef, [_M()], "hybrid", VT_FEATS + VT_BC + ["op_time_h"], bc, "unit2")
    try:
        vt2.predict(dd); raised = False
    except KeyError:
        raised = True
    res["s15_boundary_conditions_filled_by_training_median_only"] = bool(np.allclose(u, [1510.0, 1512.0])) and raised
    # 4) corrected acceptance logic
    P_, F_ = {"status": "PASS"}, {"status": "FAIL"}
    res["s15_acceptance_logic"] = acceptance_status(P_, P_, P_, P_)["status"] == "FULLY_VALIDATED" and \
        acceptance_status(F_, P_, P_, P_)["status"] == "CONDITIONAL_NOT_FULLY_VALIDATED" and \
        acceptance_status(P_, P_, F_, P_)["status"] == "STOPPED" and acceptance_status(P_, F_, P_, P_)["failed"] == ["E_energy"]
    # 5) net_volt [64, 32] is layer-for-layer the S14 network
    a = net_volt(10, [64, 32], 0.0); b = net_gas(10, True, 0.0)
    res["s15_c0_network_identical_to_s14"] = [tuple(p.shape) for p in a.parameters()] == [tuple(p.shape) for p in b.parameters()]


def _self_test_integration_s15(res, out, V):
    import numpy as np, pandas as pd
    pr = V["V_voltage_module"]["primary"]
    elig = ["M0_physics"] + [k for k, v in VOLT_CANDIDATES.items() if v["twin_eligible"]]
    res["s15_primary_chosen_among_eligible_on_P2_validation"] = pr is not None and pr["candidate"] in elig and \
        set(pr["validation_rmse_mV"]) == {"M0_physics"} | {f"{k}_hybrid" for k in elig if k != "M0_physics"}
    AB = pd.read_csv(out / "V_ABLATION_SUMMARY.csv")
    need = set(VOLT_MODELS_REPORTED)
    res["s15_all_candidates_scored_on_lane_A_P2_P4"] = all(
        need <= set(AB[(AB["protocol"] == p) & (AB["subset"] == "all_on_load")]["model"])
        for p in ("A_v49_historical", "P2_session_holdout", "P4_leave_year_out"))
    q = AB[AB["subset"] == "all_on_load"].groupby(["protocol", "fold"])["rows"].nunique()
    res["s15_identical_rows_for_every_model_in_a_partition"] = bool((q == 1).all())
    DEC = pd.read_csv(out / "V_ERROR_DECOMPOSITION.csv")
    res["s15_decomposition_written_and_consistent"] = len(DEC) > 0 and bool(np.allclose(
        DEC["rmse_total_mV"] ** 2, DEC["rmse_between_session_mV"] ** 2 + DEC["rmse_within_session_mV"] ** 2, rtol=1e-6, atol=1e-9))
    SY = pd.read_csv(out / "V_SYNCHRONISED_TWIN.csv")
    res["s15_sync_metrics_written"] = bool(((SY["protocol"] == "P2_session_holdout") & (SY["status"] == "RUN")).any())
    pb = V["U_unified_replay"]["power_boundary"]
    res["s15_current_error_equals_voltage_error_identity"] = pb["identity_check_max_abs_difference"] is not None and \
        pb["identity_check_max_abs_difference"] < 1e-3 and V["U_unified_replay"]["kind"] == "CONDITIONAL_HISTORICAL_REPLAY"
    US = pd.read_csv(out / "U_UNIFIED_REPLAY_SUMMARY.csv")
    res["s15_stack_voltage_channel_replay_and_check"] = "UNIFIED_STACKV" in set(US["variant"]) and \
        pb["stack_voltage_channel"]["status"].startswith(("IDENTICAL", "DIFFERENT"))
    AS = V["acceptance"]
    exp = "FULLY_VALIDATED" if all(V[k]["status"] == "PASS" for k in ("V_voltage_module", "E_energy", "U_unified_replay", "T_twin_reproduction")) else "CONDITIONAL_NOT_FULLY_VALIDATED"
    res["s15_acceptance_status_consistent_with_gates"] = AS["status"] == exp and V["label"].startswith("FULLY VALIDATED" if exp == "FULLY_VALIDATED" else "CONDITIONAL")
    CA = V["A_comparability_audit"]
    res["s15_comparability_audit_complete"] = all(k in CA["attribution_by_partition"] for k in ("A_v49_historical", "P2_session_holdout", "P4_leave_year_out")) \
        and CA["lane_A_test_rows_in_S15_population"] and CA["V48_reference"]["rmse_mV"] == 4.3561
    CMP = pd.read_csv(out / "C_SCENARIO_COMPARISON_S12_S14_S15.csv")
    res["s15_scenario_comparison_written"] = set(CMP["source"]) == set(CONFIG["scenario"]["sources"]) and len(CMP) == 3 * len(CONFIG["scenario"]["sources"])
    res["s15_executive_assessment_complete"] = len(V["executive_assessment"]) >= 10 and not any("not available" in x for x in V["executive_assessment"])
    rep_ = (out / "S15_REPORT.md").read_text(encoding="utf-8")
    res["s15_report_sections_present"] = all(h in rep_ for h in ("Executive scientific assessment", "Acceptance status", "Stage A - comparability",
                                                                 "Error decomposition", "Synchronised twin", "power_boundary", "Scenario comparison"))


def self_test():
    import tempfile, numpy as np, pandas as pd
    res = {}
    saved = json.loads(json.dumps(CONFIG))
    CONFIG["gas_hp"].update({"max_epochs": 6, "patience": 3, "batch": 512})
    CONFIG["pt"]["hp"].update({"max_epochs": 30, "patience": 6, "batch": 256})
    CONFIG["pt"].update({"seeds": [11]})
    CONFIG.update({"gas_seeds": [11], "n_bootstrap": 200})
    CONFIG["gate"].update({"train_rows": 300, "val_rows": 50, "test_rows": 50})
    CONFIG["scenario"].update({"seeds": [1, 2], "max_days": 4, "twin_sample_starts_per_year": 40,
                               "sensitivity": [{"name": "DWD_RETENTION_LOOSE_CRITERION", "source": "DWD", "retention": "loose"},
                                               {"name": "DWD_CURRENT_FROM_MAP", "source": "DWD", "current_model": "map", "rng_name": "DWD"}]})
    CONFIG["volt"].update({"seeds": [11]})
    CONFIG["volt"]["hp"].update({"max_epochs": 8, "patience": 3, "batch": 1024})
    CONFIG["volt"]["sync"].update({"calib_s": 600.0, "min_rows": 10})
    global _V49_SPLIT_OVERRIDE
    _V49_SPLIT_OVERRIDE = "date,split,v49_voltage_rows,rows_kind\n" + "".join(
        f"{d_},{('test' if i_ % 5 == 0 else 'validation' if i_ % 5 == 1 else 'train')},1000,synthetic\n" for i_, d_ in enumerate(SYN_DATES))
    CONFIG["uncertainty"].update({"n_draws": 20})
    CONFIG["gates_s12"].update({"n_boot": 200})
    try:
        _self_test_units(res)
        _self_test_units_s15(res)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "Julich_3"; root.mkdir()
            rel, ST = _synthetic_release(root)
            _synthetic_wind(root)

            class A:
                release = None; cpu = True; force_unlock = False; offline = True
            t0 = time.time(); r = run_all(root, A); t_first = time.time() - t0
            out = Path(r["out"]); V = r["verdict"]
            res["gate_T_twin_reproduced"] = V["T_twin_reproduction"]["status"] == "PASS"
            res["W1_and_W2_pass_on_synthetic"] = V["W1_data"]["status"] == "PASS" and V["W2_downscaling"]["status"] == "DOWNSCALING_VALIDATED_10MIN"
            res["quantile_map_validated_on_synthetic"] = V["WQ_quantile_map"]["status"] == "QM_VALIDATED"
            res["retention_gate_reported"] = "f_3600s" in V["D_retention"] and V["D_retention"]["status"] is not None
            S = pd.read_csv(out / "H_HOLD_TIME_SUMMARY.csv")
            names = [n for _, n in hold_grid()]
            res["all_hold_times_and_sources_present"] = all(set(names) <= set(S[S["group"] == g_]["strategy"]) for g_ in CONFIG["scenario"]["sources"]) \
                and S["group"].nunique() == len(CONFIG["scenario"]["sources"]) + 2
            p = S[S["group"] == "NASA"].set_index("strategy")
            res["saving_increases_with_hold_time"] = bool(np.all(np.diff(p.reindex(names)["saved_vs_vent_g_per_start"].to_numpy(float)) >= -1e-9))
            ci = json.loads(p.loc["TIMER_900", "saved_combined_ci95"].replace("None", "null")) if isinstance(p.loc["TIMER_900", "saved_combined_ci95"], str) else p.loc["TIMER_900", "saved_combined_ci95"]
            res["intervals_finite_and_ordered"] = ci[0] is not None and np.isfinite(ci[0]) and np.isfinite(ci[1]) and ci[0] <= ci[1]
            res["loose_criterion_sensitivity_run_present"] = "DWD_RETENTION_LOOSE_CRITERION" in set(S["group"]) and \
                "loose_criterion_sensitivity" in V["D_retention"] and "share_of_hold_forever_benefit" in S.columns
            dr = V["PD_parameter_draws"]
            res["draw0_reproduces_point_fits"] = dr["storage_h2"]["draw0_matches_point_fit"] and dr["storage_o2"]["draw0_matches_point_fit"]
            res["low_current_gate_reported"] = V["LC_low_current_twin"]["status"] in ("SUPPORTED_AT_LOW_CURRENT", "NOT_VERIFIABLE", "FAILED")
            res["gates_H_L_and_ceiling_reported"] = "overall" in V["H_L_gates"]["L_per_start_law"] and len(V["H_L_gates"]["forecast_ceiling_pct_of_production"]) == 3
            T = pd.read_csv(out / "TASKS_AND_LEAKAGE_CHECKS.csv"); ran = T[T["status"] == "RUN"]
            res["held_out_tasks_leakage_free"] = len(ran) >= 2 and bool((ran["session_overlap_train_test"] == 0).all())
            res["gate_V_voltage_module_pass_on_synthetic"] = V["V_voltage_module"]["status"] == "PASS"
            res["gate_E_energy_pass_on_synthetic"] = V["E_energy"]["status"] == "PASS"
            res["gate_U_unified_replay_pass_on_synthetic"] = V["U_unified_replay"]["status"] == "PASS"
            res["unified_replay_recovers_current_from_power"] = (V["U_unified_replay"]["unified_h2"].get("current_median_abs_rel_error") or 9) <= 0.02
            res["unified_replay_solver_converged"] = all(i.get("converged") for i in V["U_unified_replay"]["solver_P2_h2"]) and \
                len(V["U_unified_replay"]["solver_P2_h2"]) == 3
            res["energy_columns_finite"] = bool(np.isfinite(S[S["group"].isin(CONFIG["scenario"]["sources"])][
                ["stack_energy_MWh_per_year", "specific_energy_kWh_per_kg_delivered"]].to_numpy(float)).all())
            pc_ = V["C_consistency_with_S12"].get("paired_current_model", {})
            res["paired_current_model_run_has_identical_starts"] = bool(pc_.get("starts_identical")) and pc_.get("starts_unified", 0) > 0
            res["gate_C_reported_per_source"] = set(V["C_consistency_with_S12"]["by_source"]) == set(CONFIG["scenario"]["sources"])
            res["scenario_solver_converged"] = bool(V["scenario_current_solver"]["converged_all"])
            res["figures_written"] = len(list(out.glob("FIG_S15_*.png"))) >= 12
            res["report_and_zip_written"] = (out / "S15_REPORT.md").is_file() and (root / CONFIG["zip_name"]).is_file()
            _self_test_integration_s15(res, out, V)
            t0 = time.time(); r2 = run_all(root, A)
            res["resume_reuses_runs_identically"] = (time.time() - t0) < 0.7 * t_first + 30 and \
                json.dumps(_clean(r2["verdict"]["primary_tables"])) == json.dumps(_clean(V["primary_tables"]))
            wf = root / CONFIG["wind"]["input_dir_name"] / "raw" / "NASA_POWER_HOURLY_2019.json"
            orig = wf.read_bytes(); wf.write_bytes(orig + b" ")
            try:
                run_all(root, A); res["tampered_wind_file_rejected"] = False
            except SystemExit:
                res["tampered_wind_file_rejected"] = True
            wf.write_bytes(orig)
            b = bytearray((rel / "STACK_ROWS.parquet").read_bytes()); b[-64] ^= 0xFF
            (rel / "STACK_ROWS.parquet").write_bytes(bytes(b))
            try:
                run_all(root, A); res["tampered_release_rejected"] = False
            except SystemExit:
                res["tampered_release_rejected"] = True
    finally:
        CONFIG.clear(); CONFIG.update(saved)
        _V49_SPLIT_OVERRIDE = None
    res = {k: bool(v) for k, v in res.items()}
    print(json.dumps(res, indent=2))
    ok = all(res.values())
    print(f"SELF-TEST: {'PASS' if ok else 'FAIL'} ({sum(res.values())}/{len(res)})")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="Julich_3 Step 15: forensic audit and controlled improvement of the unified "
                                             "digital twin, corrected acceptance, and the hold-time study")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--release", default=None)
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--offline", action="store_true", help="use only files already in WIND_INPUT_JULICH_S12/raw")
    ap.add_argument("--force-unlock", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    root = Path(a.root).resolve()
    (root / CONFIG["out_dir_name"]).mkdir(parents=True, exist_ok=True)
    with RunLock(root / CONFIG["out_dir_name"] / "ACTIVE_RUN.lock", a.force_unlock):
        r = run_all(root, a)
    print(json.dumps(_clean({k: v for k, v in r.items() if k != "verdict"}), indent=2, default=_jd))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)


