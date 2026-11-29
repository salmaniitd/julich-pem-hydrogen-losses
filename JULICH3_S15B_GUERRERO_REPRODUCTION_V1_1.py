#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
JULICH3_S15B_GUERRERO_REPRODUCTION_V1_1.py — S15B-G1 V1.1: forensic investigation + high-fidelity reproduction
                                                                                                  Version 1.1.0

PURPOSE (beginner summary)
  Independent reproduction of the hydrogen-flow model of
    Guerrero-Rodriguez, Ramirez-Rivera & Ramos Ciprian (2026), Hydrogen 7, 154, doi:10.3390/hydrogen7040154
  on the public Juelich FEKKSS data. V1.0 (JULICH3_S15B_GUERRERO_REPRODUCTION.py, run RUN_5a8c8a36b567) reproduced the
  LSTM results within tolerance but missed the published observation counts by 43-44 rows per campaign, the minimum
  temperatures/pressures of Tables A1/A2, beta_I, MLR-S1/S4 and the PHOEBUS OOD PSB error. V1.1 investigates why,
  WITHOUT tuning anything to the published errors, and re-runs the reproduction only if the corrected population is
  identified by deterministic, count-based evidence.

  One command runs four automatically managed stages:
    I   Integrity: frozen V2 pins, raw-release fingerprint, deep verification of the EXISTING V1.0 supplementary dataset
        (FEKKSS_S4_SUPPLEMENT_V1, SHA 5599675a...; no workbook is re-read when it verifies), V1.0 baseline provenance
        (read-only; V1.0 is never modified), OpenMP/MKL-safe environment and a crash-isolated library preflight.
    F   Forensic investigation (deterministic, CPU, about a minute):
          F1 hypothesis register: every start-up/population hypothesis (including the ones that fail) is evaluated on
             every deterministic anchor; the rule is ADOPTED only by a pre-declared count test (published N of
             CS1-CS4 and the PHOEBUS common-target count must be reproduced exactly), never by model error.
          F2 per-campaign population accounting (raw rows -> V2 -> eligible -> start exclusion -> windows -> targets),
             row-level evidence for every excluded row, start/end profiles, admissible cut-time interval.
          F3 Table A1/A2 comparison with rounding exactness; PSB/MLR population sensitivity.
          F4 2018 campaign identification from the labels printed in Guerrero Figure 10(a) (identification from the
             publication, not from model errors) + rule-based sets kept as sensitivity analyses.
          F5 DETERMINISTIC GATE: population + deterministic anchors + hard tests must pass before any GPU training.
             If they fail, a diagnostic review package is written and the run stops (no blind training).
    R   Retraining (only if the gate passes): the frozen published LSTM specification (unchanged from V1.0) on the
        identified population: 4 LOEO folds x 5 seeds x 2 models + full-family transfer models (PHOEBUS, 2018).
    V   Verdicts: published vs V1.0 vs V1.1 for every anchor, labels, figures, report, receipt, compact review ZIP.

WHAT THIS SCRIPT DOES NOT DO
  - No G5, no G2 benchmark, no Franic, no Sakas, no G5-causal, no architecture search, no hyper-parameter tuning.
  - Reproduction-specific population rules (the start-up exclusion) are recorded as NATIVE-REPRODUCTION rules only; they
    are not G2 evaluation exclusions (G1_FROZEN_SPEC_FOR_G2.json says so explicitly).
  - It never modifies FEKKSS_RAW, FEKKSS_CLEAN_V2, the V1.0 supplement, the V1.0 results, S15 or S15A
    (before/after snapshot in PROTECTED_FILES_CHECK.json).
  - HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.

EXACTNESS
  Matching published counts and rounded statistics is NUMERICAL CONSISTENCY, not proof of row-by-row identity (the
  authors' row lists are not available). LSTM results can only be "consistent within pre-registered tolerances"
  (MATLAB vs PyTorch random streams). The start-up rule was formulated AFTER V1.0 (post hoc); the report separates the
  anchors used to discover it (D1, D2) from the confirmation anchors that were not used (D4, D6, D7, D8, D9).

USAGE (Windows, Anaconda Prompt, from the repository root D:\\JULICH_REPRO_TEST)
  conda activate helsinki_hres
  python JULICH3_S15B_GUERRERO_REPRODUCTION_V1_1.py --root .
  Options: --cpu  --workers N  --force-unlock  --force-training (train even if the deterministic gate fails; recorded)
           --skip-preflight  --self-test (synthetic software tests only)

OUTPUTS
  <root>\\S15B_GUERRERO_REPRODUCTION_V1_1\\RUN_<hash>\\        all V1.1 results (V1.0 folders are read-only inputs)
  <root>\\S15B_GUERRERO_REPRODUCTION_V1_1\\RUN_<hash>\\S15B_G1_V1_1_GUERRERO_REPRODUCTION_REVIEW.zip
"""
from __future__ import annotations

# ---------------------------------------------------------------------------------------------------------------------
# 0. SAFE NUMERICAL-LIBRARY ENVIRONMENT (must run before numpy / torch / MKL are imported anywhere, including in the
#    Excel reader processes, which inherit it). V1.0 crashed on this desktop with an OpenMP conflict between
#    libomp.dll and libiomp5md.dll; the verified fix is MKL's sequential threading layer and single-threaded MKL/OpenMP.
#    KMP_DUPLICATE_LIB_OK=TRUE only hides the conflict (and can corrupt results), so it is removed, never set.
#    Explicit user settings of the three variables below are respected and recorded.
# ---------------------------------------------------------------------------------------------------------------------
import os as _os

ENV_DEFAULTS = {"MKL_THREADING_LAYER": "SEQUENTIAL", "MKL_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
ENV_NOTES = []
if _os.environ.get("KMP_DUPLICATE_LIB_OK", "").strip().upper() in ("TRUE", "1", "YES", "Y", "ON"):
    _os.environ.pop("KMP_DUPLICATE_LIB_OK", None)
    ENV_NOTES.append("KMP_DUPLICATE_LIB_OK=TRUE was set and has been REMOVED for this run (it masks OpenMP conflicts).")
for _k, _v in ENV_DEFAULTS.items():
    if _os.environ.get(_k) in (None, ""):
        _os.environ[_k] = _v
        ENV_NOTES.append(f"{_k}={_v} set by the script")
    elif _os.environ[_k] != _v:
        ENV_NOTES.append(f"{_k}={_os.environ[_k]} kept (user-defined; recommended {_v})")
    else:
        ENV_NOTES.append(f"{_k}={_v} already set")

import argparse
import copy
import datetime as dt
import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

VERSION = "1.1.0"
SCRIPT_NAME = "JULICH3_S15B_GUERRERO_REPRODUCTION_V1_1.py"
EXTRACT_VERSION = "G0-X1.0.0"   # UNCHANGED from V1.0: the supplement key (and folder SUPP_6d5c58999044) must not change
TRAIN_CODE_VERSION = "T1.1.0"   # enters every checkpoint hash (V1.0 checkpoints can never be reused by V1.1)

# =============================================================================
# 1. CENTRAL CONFIGURATION  (any change -> new configuration hash -> new run folder; nothing is overwritten)
# =============================================================================
CONFIG = {
    # ---------------- folders (relative to --root) ----------------
    "raw_dir": "FEKKSS_RAW",
    "clean_dir": "FEKKSS_CLEAN_V2",
    "release_name": "RELEASE_31ca56cffbf4",
    "supp_dir_name": "FEKKSS_S4_SUPPLEMENT_V1",
    "out_dir_name": "S15B_GUERRERO_REPRODUCTION_V1_1",
    "zip_name": "S15B_G1_V1_1_GUERRERO_REPRODUCTION_REVIEW.zip",
    # ---------------- frozen-input pins (SHA-256) ----------------
    "pins": {
        "SYSTEM_ROWS.parquet": "7181cd2dcfcc41625a9abd9f149a36f602b0c592a7cf056be8dcbfcfa949d64d",
        "STACK_ROWS.parquet": "112de626d614800236a7ca68614496d29c6001cc92e67d7fac7950f3c4f4798e",
        "ROLE_MAPPING.csv": "c441606ec39c9fe3d326c368c8de283dc304b5cd7acac601a301846917a39171",
        "COLUMN_DICTIONARY.csv": "fb4fa4eb7d57d1c65ad6ed68709f8c5a85a8aa25c71047c24ceccfd349684dc4",
        "raw_release_fingerprint": "945d0a0aefb29071129002cfecdcd3aafed6807c9c147cc564301351ad2bc13f",
        "raw_file_count": 264,
        "v2_parts": 186,
    },
    # ---------------- V1.0 supplementary dataset: verified and REUSED (never rewritten) ----------------
    "supp_reuse": {"dir": "SUPP_6d5c58999044",
                   "key": "6d5c589990449c87252ec5981ab0a21746c040624d0cf66ea643505572acf84f",
                   "supp_rows_sha256": "5599675a1d4a4384ab639e4cc1483a9b81dd96a18b9b183f748480bd32051a14",
                   "rows": 1798497, "parts": 186, "alignment_checked": 558},
    # ---------------- V1.0 results: immutable comparison baseline (read-only) ----------------
    "v10_baseline": {
        "out_dir_name": "S15B_GUERRERO_REPRODUCTION", "run_dir": "RUN_5a8c8a36b567",
        "script_sha256": "e4031468ca3b421c9c8fb7290c0e094f5e8611cff947030d03f3e757bc6afcce",
        "config_hash": "5a8c8a36b5678d1442357f11bf87d8d53cbd90b43f8fb72e972b076c09d1bba9",
        # values of the independently reviewed V1.0 review ZIP (used if the V1.0 folder is absent; cross-checked if present)
        "reference": {
            "N": {"CS1": 13827, "CS2": 13985, "CS3": 13915, "CS4": 3276},
            "tableA_cells_rounding_exact": "83/120",
            "guard_I_max_A": 762.18771, "beta_full": 0.011143879529635584,
            "beta_folds": {"CS1": 0.011156677202679975, "CS2": 0.011147050413295168, "CS3": 0.01111572276474513,
                           "CS4": 0.01114631997489419},
            "psb_loeo_common": 0.26798108104034474, "psb_loeo_rows": 0.32459028346428115,
            "mlr_s1_rows": 0.32237491326520706, "mlr_s4_rows": 0.28592893020731147,
            "phoebus_common": 14021, "phoebus_ood": 4167, "psb_phoebus_ood": 0.2465975084405987,
            "hybrid_loeo": 0.15903882115992218, "direct_loeo": 0.17264405950536063,
            "hybrid_dynamic": 0.3194711092099868, "pairs_hybrid_better": 19, "pairs_total": 20,
            "mean_pairwise_reduction_pct": 7.511193084012919,
            "transition_0_10": {"direct": 0.721488, "hybrid": 0.740577},
            "phoebus_hybrid": 0.33922591396087476, "phoebus_direct": 0.7321540091502544,
            "phoebus_ood_direct": 1.182865317518074,
            "y2018_rule_based_35": {"PSB": 0.6193707833787622, "hybrid": 1.1724647990645871,
                                    "direct": 3.102407924892735},
            "y2018_published_11": {"PSB": 0.5486590136145983, "hybrid": 1.0244242090390416,
                                   "direct": 3.0827370069318656},
        },
    },
    # files that must be byte-identical before and after this run (reported; never written by this script)
    "protected_hashes": ["JULICH3_S15_UNIFIED_DIGITAL_TWIN.py", "results/unified_twin/S15_RECEIPT.json",
                         "results/unified_twin/SCENARIO_PLANT_RULES_P2.json",
                         "checks/S15A_TURBULENCE_ROBUSTNESS_2026-11-27.md"],
    "s15_script_sha256": "05aa7255b122a2b6fdc8ae05b9bda77db8c96e44ed55f688d46ebcdb886c1911",
    # ---------------- G0: label-based extraction (UNCHANGED from V1.0; used only if the supplement is absent) --------
    "header_search_rows": 80,
    "header_key": "zeit fortlaufend",
    # name -> (normalised raw label, accepted normalised aliases, accepted normalised units, purpose)
    "supp_channels": {
        "T_an_in_sys_C":   ("temperatur anodeneintritt", ["tic11a/b"], ["°c"], "S4"),
        "T_an_out_sys_C":  ("temperatur anodenaustritt", ["ticas+12/13"], ["°c"], "S4"),
        "T_cat_in_sys_C":  ("temperatur kathodeneintritt", ["tic21a/b"], ["°c"], "S4"),
        "T_cat_out_sys_C": ("temperatur kathodenaustritt", ["ticas+22/23"], ["°c"], "S4"),
        "ve_cat_lpm":      ("volumenstrom ve-wasser kathode", ["fic-26", "fias-26"], ["l/min"], "S4"),
        "ve_an_lpm":       ("volumenstrom ve-wasser anode", ["fic-31", "fias-31"], ["l/min"], "S4"),
        "T_an_in_1_C":     ("temperatur anodeneintritt stack 1", ["tic11a"], ["°c"], "ALT_A_T"),
        "T_cat_in_1_C":    ("temperatur kathodeneintritt stack 1", ["tic21a"], ["°c"], "ALT_A_T"),
        "T_cat_out_1_C":   ("temperatur kathodenaustritt stack 1", ["ticas+22"], ["°c"], "ALT_A_T"),
        "U_netz_1_V":      ("spannung netzteil stack 1", ["u_netz-1"], ["v"], "DIAGNOSTIC"),
        "U_netz_2_V":      ("spannung netzteil stack 2", ["u_netz-2"], ["v"], "DIAGNOSTIC"),
        "chk_I1_A":        ("strom stack 1", ["i_stack-1"], ["a"], "ALIGNMENT"),
        "chk_h2_raw":      ("volumenstrom h2-auslass", ["fi-24", "fias-24"], ["m³/h", "m3/h", "l/min"], "ALIGNMENT"),
        "chk_T_an_out_1_C": ("temperatur anodenaustritt stack 1", ["ticas+12"], ["°c"], "ALIGNMENT"),
    },
    # alignment proof: supplement channel -> (V2 table, V2 column, V2 stack or None, ROLE_MAPPING role)
    "alignment": {"chk_I1_A": ("SYSTEM", "I1_A", None, "I_A_1"),
                  "chk_h2_raw": ("SYSTEM", "h2_out_raw", None, "h2_out_raw"),
                  "chk_T_an_out_1_C": ("STACK", "T_anode_out_C", 1, "T_anode_out_C_1")},
    # ---------------- Guerrero campaigns (VERIFIED from ROLE_MAPPING / COLUMN_DICTIONARY) ----------------
    "cs_campaigns": {"CS1": ("64b32677fe7b_S0", "65.C_60min_1"), "CS2": ("89c7c86a0216_S0", "65.C_60min_2"),
                     "CS3": ("749469483123_S0", "65.C_60min_3"), "CS4": ("5a376eb4ca61_S0", "65.C_60min_4")},
    "phoebus_candidates": {"PHOEBUS-1": ("8aa8f2ae37e8_S0", "PHOEBUS-1"),
                           "PHOEBUS-2": ("5abbe5cf763e_S0", "PHOEBUS-2")},
    "year_2018_prefix": "2018",
    # ---------------- Guerrero preprocessing (published, Section 2.2-2.3) ----------------
    "min_total_current_A": 5.0,
    "min_target_m3h": -0.02,
    "dt_tolerance_frac": 0.25,          # UNREPORTED: |dt - median dt| <= 0.25 median dt keeps a sequence contiguous
    "gas_unit_factor_to_m3h": {"m³/h": 1.0, "m3/h": 1.0, "l/min": 0.06},   # Guerrero Eq. 1
    # pre-registered eligibility readings (V1.0), tried in this order (identification against published counts only)
    "readings": [
        {"id": "A_published", "current_op": "gt", "target_floor": True, "n_population": "S4"},
        {"id": "B_current_ge", "current_op": "ge", "target_floor": True, "n_population": "S4"},
        {"id": "C_S1_population", "current_op": "gt", "target_floor": True, "n_population": "S1"},
        {"id": "D_no_target_floor", "current_op": "gt", "target_floor": False, "n_population": "S4"},
    ],
    # ---------------- V1.1 FORENSIC: start-up population hypotheses (register; all are evaluated and reported) -------
    # Selection rule (pre-declared, count-based identification only): a hypothesis is ACCEPTED if it reproduces the
    # published N of CS1-CS4 AND the published PHOEBUS common-target count EXACTLY. Among accepted hypotheses the first
    # in "preference" is adopted; the others are reported as count-equivalent aliases. If none is accepted, V1.0's
    # population ("NONE_V1_0") is kept and the deterministic gate fails (no training).
    "start_exclusion": {
        "cut_s": 100.0, "first_rows": 48, "first_eligible_rows": 43, "pressure_bar": 2.4, "after_on_s": 86.0,
        "preference": ["H1a_ELAPSED_GE_100S", "H1b_FIRST_48_DATA_ROWS", "H1c_RELATIVE_100S"],
        "hypotheses": {
            "NONE_V1_0": "no start-up exclusion (V1.0 population)",
            "H1a_ELAPSED_GE_100S": "exclude rows whose recorded elapsed time ('Zeit fortlaufend') is < 100 s; "
                                   "excluded rows are not usable as window history",
            "H1b_FIRST_48_DATA_ROWS": "exclude the first 48 data rows of each worksheet (fixed import offset)",
            "H1c_RELATIVE_100S": "exclude rows recorded < 100 s after the first data row of the worksheet",
            "H2_FIRST_43_ELIGIBLE": "exclude the first 43 model-eligible rows (pure count match)",
            "H3_MEAN_PRESSURE_GE_2P4BAR": "exclude rows whose mean S4 pressure is < 2.4 bar (pressurisation)",
            "H5_86S_AFTER_SWITCH_ON": "exclude rows < 86 s after the first model-eligible row (stabilisation after start)",
            "H6_TARGETS_ONLY_AFTER_100S": "exclude rows with elapsed time < 100 s as TARGETS only; they remain usable "
                                          "as window history",
        },
    },
    # S4 predictor order (Guerrero Table 3). Temperature and water slots are filled by the mapping under test.
    "s4_fixed": ["I1_A", "I2_A", "u_stack_V_1", "u_stack_V_2"],
    "s4_pressure": ["p_anode_sys_bar", "p_cathode_sys_bar", "p_anode1_bar", "p_cathode1_bar"],
    "temperature_sets": {   # tried in this order; SYSTEM is the primary mapping
        "SYSTEM": ["T_an_in_sys_C", "T_an_out_sys_C", "T_cat_in_sys_C", "T_cat_out_sys_C"],
        "ALT_A_T": ["T_an_in_1_C", "T_anode_out_C_1", "T_cat_in_1_C", "T_cat_out_1_C"],
    },
    "water_sets": {         # [cathode, anode]; tried in this order; VE (make-up de-ionised water) is primary
        "VE_MAKEUP": ["ve_cat_lpm", "ve_an_lpm"],
        "CIRCULATION_STACK1": ["flow_cathode_lpm_1", "flow_anode_lpm_1"],
        "CIRCULATION_BOTH": ["flow_cathode_sum_lpm", "flow_anode_sum_lpm"],
        "CONTROLLER_TOTAL": ["flow_cathode_ctrl_lpm", "flow_anode_ctrl_lpm"],
    },
    # ---------------- published model specification (Guerrero Tables 4, Section 2.3-2.5) — UNCHANGED from V1.0 -------
    "spec": {
        "dt_nominal_s": 2.0,
        "models": {"hybrid": {"history_s": 30.0, "hidden": 64, "residual": True},
                   "direct": {"history_s": 60.0, "hidden": 64, "residual": False}},
        "dropout": 0.10, "epochs": 40, "batch": 256, "lr": 1e-3, "betas": [0.9, 0.999], "eps": 1e-8,
        "grad_threshold": 1.0,
        # ---- ASSUMPTIONS (MATLAB R2026a trainingOptions/layer defaults; not reported in the paper) ----
        "lstm_layers": 1, "loss": "half_mse", "l2": 1e-4, "shuffle": "once", "drop_last": True,
        "response_scaling": "none", "init": "matlab_default", "clip_method": "l2norm_per_learnable",
        "seeds": [20260811, 20260812, 20260813, 20260814, 20260815],
    },
    "alt1": {"policy": "if_primary_fails",   # "if_primary_fails" | "never" | "always"
             "response_scaling": "zscore", "shuffle": "every_epoch", "l2": 0.0},
    # ---------------- evaluation descriptors (published Section 2.6) ----------------
    "dynamics": {"d60_window_s": 60.0, "regime_pct": [50.0, 90.0], "transition_mad_k": 20.0,
                 "transition_pct": 99.9, "refractory_s": 300.0, "intervals_s": [0.0, 10.0, 30.0, 60.0, 120.0]},
    "quantile_method": "hazen",   # = MATLAB prctile/quantile convention
    "tableA_decimals": {"total_current_A": 2, "mean_stack_voltage_V": 2, "mean_temperature_C": 2,
                        "mean_pressure_bar": 2, "total_water_flow_lpm": 4, "h2_flow_m3h": 3},
    # ---------------- 2018 locked test ----------------
    "t2018": {"min_rows_above_5A": 300, "median_dt_range_s": [1.9, 2.1],
              "families": [["upto_2a", "High-current"], ["pressure-control", "Pressure-control"],
                           ["temperature-control", "Temperature-control (not in Guerrero families)"],
                           ["heating-up", "Heating-up (not in Guerrero families)"],
                           ["emergency-stop", "Emergency-stop (not in Guerrero families)"],
                           ["startup-phase", "Manual"]],
              "restricted_pool_note": "folder-named Feb-Apr 2018 campaigns of the three Guerrero families"},
    # V1.1: the eleven campaigns printed on the y-axis of Guerrero Figure 10(a) (dates) with the family separators of
    # that panel. Each entry must resolve to exactly one V2 part by date AND family keyword (identification from the
    # publication; independent of any model error).
    "y2018_published_set": [["2018-02-07", "Manual"], ["2018-02-16", "Manual"], ["2018-02-19", "Manual"],
                            ["2018-02-22", "Manual"], ["2018-02-20", "High-current"], ["2018-02-21", "High-current"],
                            ["2018-02-23", "Pressure-control"], ["2018-02-26", "Pressure-control"],
                            ["2018-02-27", "Pressure-control"], ["2018-02-28", "Pressure-control"],
                            ["2018-03-07", "Pressure-control"]],
    # Guerrero Figure 10(a) PSB markers, digitised automatically (blue-ring centroids at 400 dpi; log axis calibrated on
    # the seven printed gridlines, residual < 1.6 px; 1 px = 0.24 % of the value). NON-BINDING per-campaign check.
    "fig10a_psb_digitised": {"2018-02-07": 0.2887, "2018-02-16": 0.1961, "2018-02-19": 0.4837, "2018-02-22": 0.0996,
                             "2018-02-20": 0.2436, "2018-02-21": 0.2492, "2018-02-23": 0.5971, "2018-02-26": 0.5323,
                             "2018-02-27": 1.8223, "2018-02-28": 0.8132, "2018-03-07": 0.6927},
    "fig10a_clipped_at_axis": ["2018-02-22"],
    "fig10a_digitisation_rel": 0.01,
    # ---------------- PHOEBUS identification rule (pre-registered, target-free) ----------------
    "phoebus_rule": {"common_targets": 13978, "tol_common_frac": 0.01, "ood_targets": 4167, "tol_ood_frac": 0.02},
    # ---------------- deterministic gate (V1.1) ----------------
    "deterministic_gate": {"policy": "require_pass"},   # "require_pass" | "always_train" (self-test only)
    # ---------------- published values (Guerrero 2026) ----------------
    "published": {
        "N": {"CS1": 13784, "CS2": 13942, "CS3": 13871, "CS4": 3233},
        "tableA": {   # min / P5 / median / P95 / max over model-eligible observations (Tables A1, A2)
            "CS1": {"total_current_A": [37.35, 38.23, 67.46, 560.33, 762.19],
                    "mean_stack_voltage_V": [41.37, 41.38, 42.16, 49.59, 49.71],
                    "mean_temperature_C": [26.13, 50.06, 65.08, 65.30, 65.69],
                    "mean_pressure_bar": [2.42, 4.45, 4.46, 4.48, 4.78],
                    "total_water_flow_lpm": [-0.0017, 0.0028, 0.0054, 1.1958, 3.5236],
                    "h2_flow_m3h": [0.000, 0.388, 0.730, 6.429, 8.547]},
            "CS2": {"total_current_A": [65.92, 66.80, 67.68, 583.71, 745.49],
                    "mean_stack_voltage_V": [42.01, 42.09, 42.30, 49.60, 49.77],
                    "mean_temperature_C": [25.28, 48.96, 64.76, 65.40, 65.85],
                    "mean_pressure_bar": [2.53, 4.45, 4.46, 4.48, 4.77],
                    "total_water_flow_lpm": [-0.0021, 0.0020, 0.3473, 1.2145, 2.9579],
                    "h2_flow_m3h": [0.000, 0.634, 0.761, 6.584, 8.457]},
            "CS3": {"total_current_A": [66.14, 66.80, 67.68, 574.91, 740.43],
                    "mean_stack_voltage_V": [42.02, 42.10, 42.25, 49.56, 49.79],
                    "mean_temperature_C": [26.85, 50.22, 64.44, 65.44, 65.76],
                    "mean_pressure_bar": [2.42, 4.44, 4.46, 4.48, 4.94],
                    "total_water_flow_lpm": [-0.0010, 0.0031, 0.4504, 1.4095, 2.5747],
                    "h2_flow_m3h": [0.000, 0.637, 0.767, 6.591, 8.366]},
            "CS4": {"total_current_A": [66.14, 66.58, 67.24, 736.67, 748.56],
                    "mean_stack_voltage_V": [41.99, 42.05, 42.13, 49.76, 49.83],
                    "mean_temperature_C": [24.06, 30.37, 64.00, 65.48, 65.64],
                    "mean_pressure_bar": [2.40, 3.59, 4.46, 4.48, 4.73],
                    "total_water_flow_lpm": [-0.0009, 0.0016, 0.4087, 1.7933, 3.0555],
                    "h2_flow_m3h": [0.001, 0.630, 0.752, 8.247, 8.513]},
        },
        "guard_I_max_A": 762.188, "guard_I_min_A_tableA1": 37.35,
        "beta_full": 0.011178, "beta_fold_range": [0.011161, 0.011187],
        "psb_loeo_rmse_derived": 0.547 / 2.05,         # from the published 2018 inflation factor (2.05x)
        "psb_loeo_rmse_derived_interval": [0.5465 / 2.055, 0.5475 / 2.045],   # rounding interval of 0.547 and 2.05
        "mlr_s1_rmse": 0.264, "mlr_s4_rmse": 0.246,
        "phoebus_common": 13978, "phoebus_ood": 4167,
        "psb_phoebus_ood_rmse": 0.237,   # published as the PSB-ResLSTM-G OOD RMSE; identical to PSB under the guard
        "hybrid_loeo_rmse": 0.156, "direct_loeo_rmse": 0.172, "hybrid_dynamic_rmse": 0.317,
        "pairs_hybrid_better": 20, "pairs_total": 20, "mean_pairwise_reduction_pct": 10.4,
        "transition_0_10": {"direct": 0.706, "hybrid": 0.794},
        "phoebus_hybrid": 0.361, "phoebus_direct": 0.931, "phoebus_ood_direct": 1.559,
        "t2018": {"psb": 0.547, "hybrid": 1.344, "direct": 3.257, "campaigns": 11,
                  "families": {"Manual": 4, "High-current": 2, "Pressure-control": 5}},
        "inflation_2018": {"psb": 2.05, "hybrid": 8.64, "direct": 18.94},
    },
    # ---------------- pre-registered tolerances (UNCHANGED from V1.0) ----------------
    "tolerances": {
        "N_abs": 5, "N_rel_pass": 0.001, "N_rel_warn": 0.005,
        "quantile_rel": 0.005,
        "quantile_abs": {"total_current_A": 0.01, "mean_stack_voltage_V": 0.01, "mean_temperature_C": 0.01,
                         "mean_pressure_bar": 0.01, "total_water_flow_lpm": 0.001, "h2_flow_m3h": 0.002},
        "guard_abs_A": 0.01, "beta_abs": 1e-5, "deterministic_rmse_rel": 0.02,
        "hybrid_rmse_rel": 0.15, "direct_rmse_rel": 0.15, "dynamic_rmse_rel": 0.20, "pairs_min": 18,
        "phoebus_hybrid_rel": 0.20, "phoebus_direct_rel": 0.30, "phoebus_ood_direct_rel": 0.30,
    },
    # ---------------- run control ----------------
    "infer_batch": 65536,
    "fig_dpi": 300,
}

STATUS_LINES = ("HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; "
                "RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA")

# Colours (validated reference categorical palette, slots 1-3; measured = neutral text ink)
COL = {"measured": "#191919", "psb": "#257de0", "direct": "#f47230", "hybrid": "#00b894",
       "pass": "#0aac23", "fail": "#dc3c3d", "warn": "#fbb315", "grid": "#d9d9d9", "muted": "#666666",
       "v10": "#8a8a8a", "v11": "#257de0", "excluded": "#f2d4d4"}


class StopRun(SystemExit):
    """A hard gate failed: the run stops with a clear message (no partial results are labelled as valid)."""


# =============================================================================
# 2. SMALL UTILITIES
# =============================================================================
def log(msg):
    print(f"[{dt.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def now_utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def long_path(p) -> str:
    s = str(Path(p).resolve())
    if os.name == "nt" and not s.startswith("\\\\?\\"):
        s = "\\\\?\\" + s
    return s


def sha256_file(p) -> str:
    h = hashlib.sha256()
    with open(long_path(p), "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def is_lfs_pointer(p) -> bool:
    """True if the file is a Git LFS pointer (text stub) instead of the real data."""
    try:
        if os.path.getsize(long_path(p)) > 1024:
            return False
        with open(long_path(p), "rb") as f:
            return f.read(64).startswith(b"version https://git-lfs")
    except OSError:
        return False


def _clean(o):
    """Recursively make an object strict-JSON safe (non-finite floats -> None, numpy -> python)."""
    try:
        import numpy as np
    except Exception:   # pragma: no cover
        np = None
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if np is not None:
        if isinstance(o, np.ndarray):
            return _clean(o.tolist())
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, np.floating):
            o = float(o)
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, Path):
        return str(o)
    return o


def write_json(p: Path, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(p) + ".tmp")
    tmp.write_text(json.dumps(_clean(obj), indent=2, allow_nan=False, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def read_json(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def write_csv(df, p: Path):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(p) + ".tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, p)


def config_hash(C) -> str:
    return sha256_text(json.dumps({"c": _clean(C), "v": VERSION, "x": EXTRACT_VERSION}, sort_keys=True))


def norm_label(x) -> str:
    """Identical to JULICH3_S1_RAW_TO_CLEAN.norm_label (V2 extraction)."""
    if x is None:
        return ""
    s = str(x).replace("\xa0", " ").replace("–", "-").replace("—", "-").strip().lower()
    return re.sub(r"\s+", " ", s)


def norm_unit(x) -> str:
    """Identical to JULICH3_S1_RAW_TO_CLEAN.norm_unit (V2 extraction)."""
    if x is None:
        return ""
    s = str(x).strip().lower().replace("[", "").replace("]", "").replace(" ", "")
    return s.replace("µ", "u").replace("μ", "u")


def walk_files(root: Path):
    out = []
    for dirpath, _d, files in os.walk(long_path(root)):
        for fn in files:
            out.append(Path(dirpath.replace("\\\\?\\", "")) / fn)
    return sorted(out, key=lambda p: str(p).lower())


def rel(p: Path, root: Path) -> str:
    return str(Path(p).resolve().relative_to(Path(root).resolve())).replace("\\", "/")


def pid_alive(pid: int) -> bool:
    """True if a process with this PID is running (Windows: OpenProcess/GetExitCodeProcess; POSIX: signal 0)."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            h = k32.OpenProcess(0x1000, False, int(pid))          # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return ctypes.get_last_error() == 5               # access denied -> the process exists
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            k32.CloseHandle(h)
            return bool(ok) and code.value == 259                  # STILL_ACTIVE
        except Exception:
            return True                                           # unknown -> assume alive (safe side)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return True


class RunLock:
    """Prevents two simultaneous runs writing into the same output folder. V1.1: a lock left by a crashed run (its
    process no longer exists on this computer) is detected and removed automatically; a live lock still stops the run
    unless --force-unlock is given."""

    def __init__(self, path: Path, force: bool):
        self.path, self.force, self.fd = Path(path), force, None
        self.note = ""

    def _stale(self) -> bool:
        try:
            txt = self.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        m = re.search(r"pid=(\d+)", txt)
        host = re.search(r"host=(\S+)", txt)
        if not m:
            return False
        if host and host.group(1) != platform.node():
            return False                                          # another computer: cannot check, keep the lock
        return not pid_alive(int(m.group(1)))

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            if self.force:
                self.path.unlink()
                self.note = "lock removed by --force-unlock"
            elif self._stale():
                self.path.unlink()
                self.note = "stale lock of a crashed run removed automatically (its process no longer exists)"
        try:
            self.fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(self.fd, f"pid={os.getpid()} host={platform.node()} started={now_utc()}".encode())
        except FileExistsError:
            raise StopRun(f"STOP: another run seems active (lock file {self.path}, process still running). "
                          f"If no run is active, rerun with --force-unlock.")
        return self

    def __exit__(self, *a):
        try:
            if self.fd is not None:
                os.close(self.fd)
            if self.path.exists():
                self.path.unlink()
        except Exception:
            pass


class Progress:
    """Counts expensive units (trainings) and prints an estimated remaining time from measured durations."""

    def __init__(self, total: int, label: str):
        self.total, self.label, self.done, self.t = max(int(total), 1), label, 0, []

    def tick(self, seconds: float, what: str, reused: bool = False):
        self.done += 1
        if not reused:
            self.t.append(seconds)
        rem = self.total - self.done
        eta = (sum(self.t) / len(self.t) * rem) if self.t else float("nan")
        eta_s = "n/a" if not math.isfinite(eta) else (f"{eta / 60:.1f} min" if eta >= 60 else f"{eta:.0f} s")
        tag = "reused checkpoint" if reused else f"{seconds:.1f} s"
        log(f"    [{self.label} {self.done}/{self.total}] {what}: {tag}; estimated remaining {eta_s}")


# =============================================================================
# 3. STAGE 0 — INPUT INTEGRITY, ENVIRONMENT, PROTECTED-FILE SNAPSHOT
# =============================================================================
def locate_inputs(root: Path, C) -> dict:
    """Find the frozen inputs inside the existing repository layout. Never copies anything."""
    root = Path(root).resolve()
    raw = root / C["raw_dir"]
    clean = root / C["clean_dir"]
    release = clean / C["release_name"]
    reports = clean / "REPORTS"
    paths = {"root": root, "raw": raw, "clean": clean, "release": release, "reports": reports,
             "SYSTEM_ROWS.parquet": release / "SYSTEM_ROWS.parquet",
             "STACK_ROWS.parquet": release / "STACK_ROWS.parquet",
             "RELEASE_COMPLETE.json": release / "RELEASE_COMPLETE.json",
             "ROLE_MAPPING.csv": reports / "ROLE_MAPPING.csv",
             "COLUMN_DICTIONARY.csv": reports / "COLUMN_DICTIONARY.csv"}
    missing = [k for k in ("raw", "release") if not paths[k].is_dir()]
    missing += [k for k in ("SYSTEM_ROWS.parquet", "STACK_ROWS.parquet", "RELEASE_COMPLETE.json",
                            "ROLE_MAPPING.csv", "COLUMN_DICTIONARY.csv") if not paths[k].is_file()]
    if missing:
        raise StopRun(f"STOP: required frozen inputs not found under {root}: {missing}. Run this script from the "
                      f"repository root (e.g. D:\\JULICH_REPRO_TEST) or pass --root <folder>.")
    lfs = [k for k in ("SYSTEM_ROWS.parquet", "STACK_ROWS.parquet", "ROLE_MAPPING.csv", "COLUMN_DICTIONARY.csv")
           if is_lfs_pointer(paths[k])]
    if lfs:
        raise StopRun(f"STOP: these files are Git LFS pointer stubs, not data: {lfs}. Run 'git lfs pull' in the "
                      f"repository root first.")
    return paths


def verify_pins(paths: dict, C) -> dict:
    """SHA-256 of every frozen V2 input must equal its pin AND the release's own RELEASE_COMPLETE.json."""
    pins = C["pins"]
    comp = read_json(paths["RELEASE_COMPLETE.json"])
    out = {}
    for name in ("SYSTEM_ROWS.parquet", "STACK_ROWS.parquet", "ROLE_MAPPING.csv", "COLUMN_DICTIONARY.csv"):
        h = sha256_file(paths[name])
        rel_pin = comp.get("outputs", {}).get(name, {}).get("sha256")
        ok = (h == pins[name]) and (rel_pin is None or rel_pin == h)
        out[name] = {"sha256": h, "pin": pins[name], "release_complete_sha256": rel_pin, "match": ok}
        if not ok:
            raise StopRun(f"STOP: frozen input {name} changed or differs from its pin (found {h[:16]}..., "
                          f"expected {pins[name][:16]}...). The frozen dataset must not be modified.")
    return out


def load_v2_parts(paths: dict):
    """One row per V2 part (worksheet): part_id, rel_path, source_sha256, sheet, date, rows."""
    import pyarrow.parquet as pq
    t = pq.read_table(str(paths["SYSTEM_ROWS.parquet"]), columns=["part_id", "rel_path", "source_sha256", "sheet",
                                                                  "date"]).to_pandas()
    g = t.groupby("part_id", sort=False).agg(rel_path=("rel_path", "first"), source_sha256=("source_sha256", "first"),
                                             sheet=("sheet", "first"), date=("date", "first"),
                                             rows=("rel_path", "size")).reset_index()
    if g.groupby("part_id")["rel_path"].nunique().max() > 1:
        raise StopRun("STOP: a V2 part_id maps to more than one source file.")
    return g


def verify_raw(paths: dict, C, v2parts, workers: int) -> dict:
    """Hash every raw file (read-only), compare the release fingerprint with the pin and every V2 source file with
    its recorded SHA-256. Git LFS pointer stubs are detected and stop the run."""
    from concurrent.futures import ThreadPoolExecutor
    raw = paths["raw"]
    files = walk_files(raw)
    lfs = [rel(p, raw) for p in files if is_lfs_pointer(p)]
    if lfs:
        raise StopRun(f"STOP: {len(lfs)} raw files are Git LFS pointer stubs (e.g. {lfs[:3]}). Run 'git lfs pull'.")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, min(8, workers))) as ex:
        shas = list(ex.map(sha256_file, files))
    inv = {rel(p, raw): h for p, h in zip(files, shas)}
    fp = sha256_text("\n".join(sorted(inv.values())))
    res = {"files_found": len(inv), "release_fingerprint": fp, "expected_fingerprint": C["pins"]["raw_release_fingerprint"],
           "expected_files": C["pins"]["raw_file_count"], "hash_seconds": round(time.time() - t0, 1)}
    res["fingerprint_match"] = fp == C["pins"]["raw_release_fingerprint"]
    res["count_match"] = len(inv) == C["pins"]["raw_file_count"]
    bad = []
    for _, r in v2parts.iterrows():
        h = inv.get(str(r["rel_path"]))
        if h is None or h != r["source_sha256"]:
            bad.append({"part_id": r["part_id"], "rel_path": r["rel_path"], "found": h})
    res["v2_sources_checked"] = int(len(v2parts))
    res["v2_sources_mismatch"] = bad
    if not (res["fingerprint_match"] and res["count_match"]) or bad:
        raise StopRun(f"STOP: raw release differs from the frozen public release (fingerprint match "
                      f"{res['fingerprint_match']}, count {len(inv)}, V2 source mismatches {len(bad)}).")
    if len(v2parts) != C["pins"]["v2_parts"]:
        raise StopRun(f"STOP: V2 has {len(v2parts)} parts, expected {C['pins']['v2_parts']}.")
    return res


def environment_report(device_name: str) -> dict:
    import numpy, pandas, pyarrow
    env = {"python": sys.version.split()[0], "platform": platform.platform(), "numpy": numpy.__version__,
           "pandas": pandas.__version__, "pyarrow": pyarrow.__version__, "device": device_name}
    for mod in ("openpyxl", "torch", "matplotlib"):
        try:
            env[mod] = __import__(mod).__version__
        except Exception as e:   # pragma: no cover
            env[mod] = f"MISSING ({e})"
    try:
        import torch
        env["cuda_available"] = bool(torch.cuda.is_available())
        env["cuda_version"] = torch.version.cuda
        if torch.cuda.is_available():
            env["gpu"] = torch.cuda.get_device_name(0)
    except Exception:
        pass
    return env


def check_dependencies():
    """Required packages are the existing helsinki_hres stack; nothing is installed by this script."""
    missing = []
    for mod in ("numpy", "pandas", "pyarrow", "openpyxl", "torch", "matplotlib"):
        try:
            __import__(mod)
        except Exception:
            missing.append(mod)
    if missing:
        raise StopRun(f"STOP: missing Python packages in this environment: {missing}. "
                      f"Activate the existing environment first: conda activate helsinki_hres")
    import numpy as np
    if tuple(int(x) for x in np.__version__.split(".")[:2]) < (1, 22):
        raise StopRun("STOP: numpy >= 1.22 is required (quantile method 'hazen').")


def protected_snapshot(root: Path, exclude_top: list) -> dict:
    """(size, mtime) of every file outside the output folders and .git. Cheap; proves nothing else was written."""
    root = Path(root).resolve()
    snap = {}
    for dirpath, dirs, files in os.walk(long_path(root)):
        d = Path(dirpath.replace("\\\\?\\", ""))
        relp = d.relative_to(root).as_posix() if d != root else ""
        if relp == "":
            dirs[:] = [x for x in dirs if x not in set(exclude_top) | {".git", "__pycache__"}]
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for fn in files:
            p = d / fn
            r = (relp + "/" + fn) if relp else fn
            if r.endswith(".lock"):
                continue
            try:
                st = os.stat(long_path(p))
                snap[r] = [int(st.st_size), int(st.st_mtime_ns)]
            except OSError:
                pass
    return snap


def protected_diff(before: dict, after: dict) -> dict:
    created = sorted(set(after) - set(before))
    deleted = sorted(set(before) - set(after))
    modified = sorted(k for k in set(before) & set(after) if before[k] != after[k])
    return {"files_checked": len(before), "created": created[:200], "deleted": deleted[:200],
            "modified": modified[:200], "n_created": len(created), "n_deleted": len(deleted),
            "n_modified": len(modified), "unchanged": not (created or deleted or modified)}


def protected_hashes(root: Path, C) -> dict:
    out = {}
    for r in C["protected_hashes"]:
        p = Path(root) / r
        out[r] = sha256_file(p) if p.is_file() else None
    return out


# ---------------------------------------------------------------------------------------------------------------------
# V1.1 additions: crash-isolated library preflight, deep verification of the reused supplement, V1.0 baseline (read-only)
# ---------------------------------------------------------------------------------------------------------------------
_PREFLIGHT_CODE = r'''
import json, sys
res = {}
import numpy as np
res["numpy"] = np.__version__
a = np.random.default_rng(0).normal(size=(200, 200))
res["np_matmul_trace"] = float((a @ a).trace())
res["np_lstsq"] = float(np.linalg.lstsq(a, a[:, 0], rcond=None)[0][0])
import pandas as pd
res["pandas"] = pd.__version__
import pyarrow, pyarrow.parquet
res["pyarrow"] = pyarrow.__version__
import openpyxl
res["openpyxl"] = openpyxl.__version__
import torch
res["torch"] = torch.__version__
x = torch.randn(64, 64)
res["torch_cpu_matmul"] = float((x @ x).sum())
lstm = torch.nn.LSTM(4, 8, batch_first=True)
res["torch_cpu_lstm"] = float(lstm(torch.randn(2, 5, 4))[0].sum())
if torch.cuda.is_available() and "--cpu" not in sys.argv:
    y = torch.randn(64, 64, device="cuda")
    res["torch_cuda_matmul"] = float((y @ y).sum())
    l2 = torch.nn.LSTM(4, 8, batch_first=True).cuda()
    res["torch_cuda_lstm"] = float(l2(torch.randn(2, 5, 4, device="cuda"))[0].sum())
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig = plt.figure(); plt.close(fig)
res["matplotlib"] = matplotlib.__version__
print("PREFLIGHT_JSON=" + json.dumps(res))
'''


def env_preflight(cpu: bool, timeout_s: int = 900) -> dict:
    """Import every numerical library in a SEPARATE process, in the same order as this script, and run small MKL,
    OpenMP, LSTM and CUDA operations. An OpenMP/MKL conflict (e.g. libomp.dll vs libiomp5md.dll) then kills only the
    test process and is reported clearly here, instead of crashing the run halfway."""
    cmd = [sys.executable, "-c", _PREFLIGHT_CODE] + (["--cpu"] if cpu else [])
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout_s,
                           env=os.environ.copy())
    except subprocess.TimeoutExpired:
        raise StopRun(f"STOP: library preflight did not finish within {timeout_s} s.")
    out = (r.stdout or "") + (r.stderr or "")
    line = next((ln for ln in (r.stdout or "").splitlines() if ln.startswith("PREFLIGHT_JSON=")), None)
    if r.returncode != 0 or line is None:
        tail = "\n".join(out.strip().splitlines()[-12:])
        raise StopRun("STOP: the numerical-library preflight failed in a separate test process (exit code "
                      f"{r.returncode}). Last output:\n{tail}\n"
                      "This script already sets MKL_THREADING_LAYER=SEQUENTIAL, MKL_NUM_THREADS=1 and OMP_NUM_THREADS=1 "
                      "and removes KMP_DUPLICATE_LIB_OK=TRUE. If 'OMP: Error #15' is shown, please run in the same "
                      "Anaconda Prompt:\n  set KMP_DUPLICATE_LIB_OK=\n  set MKL_THREADING_LAYER=SEQUENTIAL\n"
                      "  set MKL_NUM_THREADS=1\n  set OMP_NUM_THREADS=1\nand rerun. Do NOT set KMP_DUPLICATE_LIB_OK=TRUE.")
    res = json.loads(line.split("=", 1)[1])
    res["seconds"] = round(time.time() - t0, 1)
    res["status"] = "PASS"
    return res


def verify_supplement_reuse(paths: dict, C, supp_base: Path):
    """Deep verification of the EXISTING supplementary dataset (V1.0) without re-reading any Excel workbook.
    Returns None if the folder does not exist (the G0 extraction is then run as a fallback)."""
    import pandas as pd, pyarrow.parquet as pq
    R = C["supp_reuse"]
    key = g0_extract_key(C)
    if key != R["key"]:
        raise StopRun(f"STOP: the extraction configuration no longer reproduces the V1.0 supplement key "
                      f"({key[:12]} != {R['key'][:12]}). The supplement settings must stay unchanged.")
    sdir = supp_base / R["dir"]
    if not sdir.is_dir():
        return None
    checks = []

    def chk(name, ok, detail=""):
        checks.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": str(detail)[:400]})
        return ok
    need = ["SUPP_COMPLETE.json", "SUPP_ROWS.parquet", "SUPP_RECEIPT.json", "ALIGNMENT_CHECK.csv",
            "LABEL_ALIAS_LOG.csv", "ROW_ACCOUNTING.csv"]
    miss = [n for n in need if not (sdir / n).is_file()]
    if miss:
        raise StopRun(f"STOP: the supplementary dataset folder {sdir} is incomplete (missing {miss}). It is not reused "
                      f"and not modified; move it aside to let this script rebuild it, or restore it.")
    comp = read_json(sdir / "SUPP_COMPLETE.json")
    h = sha256_file(sdir / "SUPP_ROWS.parquet")
    chk("complete_key", comp.get("key") == key, comp.get("key"))
    chk("rows_sha256_equals_complete", h == comp.get("supp_rows_sha256"), h)
    chk("rows_sha256_equals_v10_pin", h == R["supp_rows_sha256"], f"{h[:16]} vs pin {R['supp_rows_sha256'][:16]}")
    rec = read_json(sdir / "SUPP_RECEIPT.json")
    al = rec.get("alignment", {})
    chk("receipt_rows", rec.get("rows") == R["rows"], rec.get("rows"))
    chk("receipt_parts", rec.get("parts") == R["parts"], rec.get("parts"))
    chk("receipt_alignment_558_identical", al.get("checked") == R["alignment_checked"] and al.get("mismatches") == 0
        and al.get("skipped") == 0, al)
    chk("receipt_no_unexpected_alias_or_unit", not rec.get("alias_unexpected") and not rec.get("unit_unexpected"))
    chk("receipt_no_rows_outside_v2", rec.get("rows_with_supp_values_not_in_v2") == 0)
    inp = rec.get("inputs", {})
    chk("receipt_input_pins", inp.get("SYSTEM_ROWS.parquet") == C["pins"]["SYSTEM_ROWS.parquet"] and
        inp.get("STACK_ROWS.parquet") == C["pins"]["STACK_ROWS.parquet"] and
        inp.get("raw_release_fingerprint") == C["pins"]["raw_release_fingerprint"])
    a = pd.read_csv(sdir / "ALIGNMENT_CHECK.csv")
    chk("alignment_csv_all_identical", len(a) == R["alignment_checked"] and bool((a["status"] == "IDENTICAL").all())
        and float(pd.to_numeric(a["mismatches"], errors="coerce").fillna(0).sum()) == 0,
        f"{int((a['status'] == 'IDENTICAL').sum())}/{len(a)} IDENTICAL")
    lg = pd.read_csv(sdir / "LABEL_ALIAS_LOG.csv")
    exp = lambda c: lg[c].astype(str).str.lower().eq("true")
    chk("label_log_all_found_expected", bool((lg["status"] == "FOUND").all() and exp("alias_expected").all() and
                                             exp("unit_expected").all()),
        f"{len(lg)} channel-part entries; unexpected alias {int((~exp('alias_expected')).sum())}, "
        f"unexpected unit {int((~exp('unit_expected')).sum())}")
    ra = pd.read_csv(sdir / "ROW_ACCOUNTING.csv")
    chk("row_accounting", int(ra["rows_with_supp_values_not_in_v2"].sum()) == 0 and int(ra["v2_rows"].sum()) == R["rows"],
        f"v2 rows {int(ra['v2_rows'].sum())}, supplement values outside V2 {int(ra['rows_with_supp_values_not_in_v2'].sum())}")
    import numpy as np
    sk = pq.read_table(str(sdir / "SUPP_ROWS.parquet"), columns=["part_id", "excel_row"]).to_pandas()
    vk = pq.read_table(str(paths["SYSTEM_ROWS.parquet"]), columns=["part_id", "excel_row"]).to_pandas()

    def _keys(d):
        d = pd.DataFrame({"p": d["part_id"].astype(str).to_numpy(), "r": d["excel_row"].to_numpy(np.int64)})
        return d.sort_values(["p", "r"], kind="mergesort").reset_index(drop=True)
    same = len(sk) == len(vk)
    if same:
        a_, b_ = _keys(sk), _keys(vk)
        same = bool((a_["p"].to_numpy() == b_["p"].to_numpy()).all() and np.array_equal(a_["r"].to_numpy(),
                                                                                     b_["r"].to_numpy()))
    chk("row_keys_identical_to_v2", same, f"{len(sk)} supplement rows vs {len(vk)} V2 rows")
    bad = [c for c in checks if c["status"] != "PASS"]
    if bad:
        raise StopRun(f"STOP: the existing supplementary dataset {sdir} does not verify: "
                      f"{[b['check'] for b in bad]}. It is not modified. Details: {bad[:3]}")
    return {"dir": str(sdir), "key": key, "supp_rows_sha256": h, "reused": True, "alignment": al,
            "rows": int(len(sk)), "checks": checks, "row_accounting": ra}


def load_v10_baseline(root: Path, C) -> dict:
    """V1.0 results are an immutable, read-only baseline. Values used for comparison are those of the independently
    reviewed V1.0 review ZIP (embedded); if the V1.0 run folder is present, its provenance and key values are
    cross-checked and its files are hashed (never modified)."""
    import pandas as pd
    B = C["v10_baseline"]
    d = Path(root) / B["out_dir_name"] / B["run_dir"]
    out = {"dir": str(d), "found": d.is_dir(), "values": copy.deepcopy(B["reference"]), "files": {},
           "provenance_ok": None, "crosscheck": {}, "ensemble_predictions": None,
           "source": "embedded values of the reviewed V1.0 review ZIP"}
    if not d.is_dir():
        out["note"] = "V1.0 run folder not found; embedded reviewed values used"
        return out
    for fn in ("S15B_G1_RECEIPT.json", "G1_ANCHORS.csv", "R1_MACRO_SUMMARY.csv", "R1_PAIRED_FOLD_SEED.csv",
               "R1_LOEO_PREDICTIONS_ENSEMBLE.csv.gz", "R1_2018_METRICS.csv", "R1_PHOEBUS_METRICS.csv",
               "R0_TABLE_A_COMPARISON.csv", "G1_LABELS.json"):
        p = d / fn
        if p.is_file():
            out["files"][fn] = sha256_file(p)
    rp = d / "S15B_G1_RECEIPT.json"
    if rp.is_file():
        rec = read_json(rp)
        out["provenance_ok"] = (rec.get("script_sha256") == B["script_sha256"] and
                                rec.get("config_hash") == B["config_hash"] and rec.get("version") == "1.0.0")
    ap = d / "G1_ANCHORS.csv"
    if ap.is_file():
        an = pd.read_csv(ap).set_index("anchor")["reproduced"].to_dict()
        ref = B["reference"]
        pairs = {f"D1_{k}": ref["N"][k] for k in ref["N"]}
        pairs.update({"D4_beta_full": ref["beta_full"], "S1_hybrid_LOEO": ref["hybrid_loeo"],
                      "S2_direct_LOEO": ref["direct_loeo"], "D6_MLR_S1": ref["mlr_s1_rows"],
                      "D6_MLR_S4": ref["mlr_s4_rows"]})
        for k, v in pairs.items():
            try:
                f = float(an.get(k))
                out["crosscheck"][k] = abs(f - v) <= 1e-9 * max(1.0, abs(v))
            except (TypeError, ValueError):
                out["crosscheck"][k] = False
    ep = d / "R1_LOEO_PREDICTIONS_ENSEMBLE.csv.gz"
    if ep.is_file():
        out["ensemble_predictions"] = str(ep)
    out["source"] = "V1.0 run folder (read-only) cross-checked against the embedded reviewed values"
    return out


# =============================================================================
# 4. STAGE G0 — LABEL-BASED SUPPLEMENTARY EXTRACTION (read-only) AND ALIGNMENT PROOF
# =============================================================================
def _g0_channels(C):
    return [(name, lab, list(al), list(un), purpose) for name, (lab, al, un, purpose) in C["supp_channels"].items()]


def g0_extract_key(C) -> str:
    payload = {"x": EXTRACT_VERSION, "ch": C["supp_channels"], "hdr": C["header_search_rows"],
               "key": C["header_key"], "pins": {k: C["pins"][k] for k in ("SYSTEM_ROWS.parquet", "STACK_ROWS.parquet",
                                                                          "raw_release_fingerprint")}}
    return sha256_text(json.dumps(payload, sort_keys=True))


def _g0_read_part(task: dict) -> dict:
    """Worker (separate process): read ONE worksheet read-only and return the requested channels for every data row.
    Header logic is identical to S1: the label row is the first of the top rows containing 'Zeit fortlaufend';
    aliases are on the next row, units on the row after, data start 4 rows below the label row. Columns are found
    by their normalised LABEL (never by column letter). No row is skipped, nothing is imputed."""
    import numpy as np, pandas as pd, openpyxl
    from openpyxl.utils import get_column_letter
    t0 = time.time()
    out = {"part_id": task["part_id"], "status": "OK", "channels": [], "values": {}, "nonnumeric": {}, "infinite": {},
           "excel_row": None, "rows_read": 0, "seconds": 0.0, "label_row_excel": None, "data_start_excel": None}
    wb = openpyxl.load_workbook(long_path(task["path"]), read_only=True, data_only=True)
    try:
        ws = wb.worksheets[task["sheet_index"]]
        head = [list(r) for r in ws.iter_rows(min_row=1, max_row=task["header_rows"], values_only=True)]
        label_row = None
        for ri, r in enumerate(head):
            if any(norm_label(v) == task["header_key"] for v in r):
                label_row = ri
                break
        if label_row is None:
            out["status"] = "NO_MEASUREMENT_HEADER"
            return out
        labels_raw = head[label_row]
        aliases = head[label_row + 1] if label_row + 1 < len(head) else []
        units = head[label_row + 2] if label_row + 2 < len(head) else []
        data_start = label_row + 4
        out["label_row_excel"], out["data_start_excel"] = label_row + 1, data_start
        idx = {}
        for name, lab, al_ok, un_ok, purpose in task["channels"]:
            hits = [j for j, v in enumerate(labels_raw) if v is not None and norm_label(v) == lab]
            if len(hits) == 1:
                j = hits[0]
                a = aliases[j] if j < len(aliases) else None
                u = units[j] if j < len(units) else None
                st = "FOUND"
                idx[name] = j
                meta = {"channel": name, "purpose": purpose, "status": st, "col_letter": get_column_letter(j + 1),
                        "label_raw": None if labels_raw[j] is None else str(labels_raw[j]),
                        "alias_raw": None if a is None else str(a), "unit_raw": None if u is None else str(u),
                        "alias_expected": norm_label(a) in al_ok, "unit_expected": norm_unit(u) in un_ok}
            else:
                meta = {"channel": name, "purpose": purpose, "status": "MISSING" if not hits else f"AMBIGUOUS_{len(hits)}",
                        "col_letter": None, "label_raw": None, "alias_raw": None, "unit_raw": None,
                        "alias_expected": False, "unit_expected": False}
            out["channels"].append(meta)
        maxidx = max(idx.values()) if idx else 0
        names = list(idx.keys())
        cols = {n: [] for n in names}
        n = 0
        for r in ws.iter_rows(min_row=data_start, max_col=maxidx + 1, values_only=True):
            if len(r) <= maxidx:
                r = tuple(r) + (None,) * (maxidx + 1 - len(r))
            for nm in names:
                cols[nm].append(r[idx[nm]])
            n += 1
        out["rows_read"] = n
        out["excel_row"] = np.arange(data_start, data_start + n, dtype=np.int64)
        for nm in names:
            col = pd.Series(cols[nm], dtype=object)
            present = col.notna() & ~col.astype(str).str.strip().isin(["", "None"])
            num = pd.to_numeric(col, errors="coerce")
            arr = np.array(num.to_numpy(dtype=np.float64), dtype=np.float64, copy=True)
            bad = int((present.to_numpy() & ~np.isfinite(arr) & ~np.isinf(arr)).sum())
            inf = np.isinf(arr)
            out["nonnumeric"][nm] = bad
            out["infinite"][nm] = int(inf.sum())
            arr[inf] = np.nan                       # +/-inf is not a measurement (same rule as V2 v2.2.0)
            out["values"][nm] = arr
        for nm in [c[0] for c in task["channels"] if c[0] not in names]:
            out["values"][nm] = np.full(n, np.nan)
            out["nonnumeric"][nm] = 0
            out["infinite"][nm] = 0
    finally:
        wb.close()
    out["seconds"] = time.time() - t0
    return out


def _g0_save_part(work: Path, key: str, res: dict, source_sha: str):
    import numpy as np
    f = work / f"{res['part_id']}_{key[:12]}.npz"
    arrays = {"excel_row": res["excel_row"] if res["excel_row"] is not None else np.zeros(0, np.int64)}
    for k, v in res["values"].items():
        arrays["v__" + k] = v
    tmp = Path(str(f) + ".tmp.npz")
    np.savez_compressed(tmp, **arrays)
    os.replace(tmp, f)
    meta = {k: res[k] for k in ("part_id", "status", "channels", "nonnumeric", "infinite", "rows_read", "seconds",
                                "label_row_excel", "data_start_excel")}
    meta.update({"key": key, "source_sha256": source_sha, "npz_sha256": sha256_file(f)})
    write_json(work / f"{res['part_id']}_{key[:12]}.json", meta)


def _g0_load_part(work: Path, key: str, part_id: str, source_sha: str):
    import numpy as np
    jf, nf = work / f"{part_id}_{key[:12]}.json", work / f"{part_id}_{key[:12]}.npz"
    if not (jf.is_file() and nf.is_file()):
        return None
    meta = read_json(jf)
    if meta.get("key") != key or meta.get("source_sha256") != source_sha or meta.get("npz_sha256") != sha256_file(nf):
        return None                                  # incompatible or damaged checkpoint -> re-extract
    z = np.load(nf)
    meta["excel_row"] = z["excel_row"]
    meta["values"] = {k[3:]: z[k] for k in z.files if k.startswith("v__")}
    return meta


def run_g0(paths: dict, C, v2parts, workers: int, supp_base: Path) -> dict:
    """Extract (or reuse) the supplementary channels for all V2 parts and prove row alignment with V2."""
    import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
    key = g0_extract_key(C)
    sdir = supp_base / f"SUPP_{key[:12]}"
    work = sdir / "WORK"
    complete = sdir / "SUPP_COMPLETE.json"
    if complete.is_file():
        comp = read_json(complete)
        f = sdir / "SUPP_ROWS.parquet"
        if comp.get("key") == key and f.is_file() and sha256_file(f) == comp.get("supp_rows_sha256"):
            log(f"  G0: verified supplementary dataset reused ({sdir.name}, SHA {comp['supp_rows_sha256'][:12]}...)")
            comp["reused"] = True
            comp["dir"] = str(sdir)
            return comp
        raise StopRun(f"STOP: {complete} exists but its contents do not verify. Do not edit frozen supplements; "
                      f"delete the folder {sdir} to rebuild it.")
    work.mkdir(parents=True, exist_ok=True)
    chans = _g0_channels(C)
    tasks, results = [], {}
    for _, r in v2parts.iterrows():
        m = _g0_load_part(work, key, r["part_id"], r["source_sha256"])
        if m is not None:
            results[r["part_id"]] = m
            continue
        si = int(str(r["part_id"]).rsplit("_S", 1)[1])
        tasks.append({"part_id": r["part_id"], "path": str(paths["raw"] / r["rel_path"]), "sheet_index": si,
                      "channels": chans, "header_rows": C["header_search_rows"], "header_key": C["header_key"],
                      "source_sha256": r["source_sha256"]})
    log(f"  G0: {len(results)} parts reused from extraction checkpoints, {len(tasks)} workbooks to read "
        f"(read-only, {workers} process(es))")
    if tasks:
        prog = Progress(len(tasks), "G0 workbook")
        sha_of = {t["part_id"]: t["source_sha256"] for t in tasks}

        def _done(res):
            if res["status"] != "OK":
                raise StopRun(f"STOP: workbook of part {res['part_id']} has no measurement header ({res['status']}).")
            _g0_save_part(work, key, res, sha_of[res["part_id"]])
            results[res["part_id"]] = _g0_load_part(work, key, res["part_id"], sha_of[res["part_id"]])
            prog.tick(res["seconds"], f"{res['part_id']} rows={res['rows_read']}")

        if workers > 1 and len(tasks) > 1:
            from concurrent.futures import ProcessPoolExecutor, as_completed
            import multiprocessing as mp
            with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as ex:
                futs = [ex.submit(_g0_read_part, t) for t in tasks]
                for fu in as_completed(futs):
                    _done(fu.result())
        else:
            for t in tasks:
                _done(_g0_read_part(t))

    # ---------- assembly on V2 keys + alignment proof ----------
    log("  G0: aligning extracted rows with FEKKSS_CLEAN_V2 and proving identity of re-read channels ...")
    sy = pq.read_table(str(paths["SYSTEM_ROWS.parquet"]), columns=["part_id", "excel_row", "date", "I1_A", "I2_A",
                                                                   "h2_out_raw"]).to_pandas()
    st = pq.read_table(str(paths["STACK_ROWS.parquet"]), columns=["part_id", "excel_row", "stack",
                                                                  "T_anode_out_C"]).to_pandas()
    st1 = st[st["stack"] == 1][["part_id", "excel_row", "T_anode_out_C"]]
    sy = sy.merge(st1, on=["part_id", "excel_row"], how="left", validate="one_to_one")
    rm = pd.read_csv(paths["ROLE_MAPPING.csv"], dtype=str, keep_default_na=False)
    role_ok = {(r.part_id, r.role): (str(r.status).startswith("FOUND") and r.unit_status in ("EXPECTED", "ACCEPTED_VARIANT"))
               for r in rm.itertuples(index=False)}
    out_names = [c[0] for c in chans if c[4] != "ALIGNMENT"]
    frames, align_rows, comp_rows, alias_rows, extra_rows = [], [], [], [], []
    for pid, g in sy.groupby("part_id", sort=False):
        m = results.get(pid)
        if m is None:
            raise StopRun(f"STOP: no extraction for part {pid}.")
        er = m["excel_row"]
        if len(er) == 0:
            raise StopRun(f"STOP: part {pid} returned no data rows.")
        pos = g["excel_row"].to_numpy(np.int64) - int(er[0])
        if (pos < 0).any() or (pos >= len(er)).any() or not np.array_equal(er[np.clip(pos, 0, len(er) - 1)],
                                                                             g["excel_row"].to_numpy(np.int64)):
            raise StopRun(f"STOP: V2 rows of part {pid} are not all present in the re-read workbook (row alignment).")
        vals = {nm: m["values"][nm][pos] for nm in m["values"]}
        in_v2 = np.zeros(len(er), bool)
        in_v2[pos] = True
        nonblank = np.zeros(len(er), bool)
        for nm in out_names:
            nonblank |= np.isfinite(m["values"][nm])
        extra_rows.append({"part_id": pid, "rows_read": int(len(er)), "v2_rows": int(len(g)),
                           "rows_with_supp_values_not_in_v2": int((nonblank & ~in_v2).sum())})
        for chk, (tab, col, _stk, role) in C["alignment"].items():
            a = vals[chk]
            b = g[col].to_numpy(np.float64)
            if not role_ok.get((pid, role), False):
                align_rows.append({"part_id": pid, "channel": chk, "v2_column": col, "rows": len(a),
                                   "status": "SKIPPED_V2_ROLE_NOT_ACCEPTED", "mismatches": None})
                continue
            same = (a == b) | (np.isnan(a) & np.isnan(b))
            align_rows.append({"part_id": pid, "channel": chk, "v2_column": col, "rows": len(a),
                               "status": "IDENTICAL" if same.all() else "MISMATCH", "mismatches": int((~same).sum())})
        Itot = g["I1_A"].to_numpy(float) + g["I2_A"].to_numpy(float)
        op = np.isfinite(Itot) & (Itot > C["min_total_current_A"])
        for nm in out_names:
            v = vals[nm]
            comp_rows.append({"part_id": pid, "date": g["date"].iloc[0], "channel": nm, "rows": int(len(v)),
                              "finite_fraction_all_rows": float(np.isfinite(v).mean()) if len(v) else float("nan"),
                              "operating_rows": int(op.sum()),
                              "finite_fraction_operating_rows": float(np.isfinite(v[op]).mean()) if op.any() else float("nan"),
                              "nonnumeric_cells": int(m["nonnumeric"].get(nm, 0)),
                              "infinite_cells_set_to_nan": int(m["infinite"].get(nm, 0))})
        for cm in m["channels"]:
            alias_rows.append({"part_id": pid, "date": g["date"].iloc[0], **cm})
        f = pd.DataFrame({"part_id": pid, "excel_row": g["excel_row"].to_numpy(np.int64),
                          **{nm: vals[nm].astype(np.float64) for nm in out_names}})
        frames.append(f)
    align = pd.DataFrame(align_rows)
    write_csv(align, sdir / "ALIGNMENT_CHECK.csv")
    write_csv(pd.DataFrame(comp_rows), sdir / "CHANNEL_COMPLETENESS_BY_PART.csv")
    write_csv(pd.DataFrame(alias_rows), sdir / "LABEL_ALIAS_LOG.csv")
    write_csv(pd.DataFrame(extra_rows), sdir / "ROW_ACCOUNTING.csv")
    mism = align[align["status"] == "MISMATCH"]
    if len(mism):
        raise StopRun(f"STOP: alignment proof failed for {mism['part_id'].nunique()} part(s) "
                      f"(see {sdir / 'ALIGNMENT_CHECK.csv'}). The supplement is not trustworthy.")
    supp = pd.concat(frames, ignore_index=True)
    tmp = sdir / "SUPP_ROWS.parquet.tmp"
    pq.write_table(pa.Table.from_pandas(supp, preserve_index=False), str(tmp), compression="zstd")
    os.replace(tmp, sdir / "SUPP_ROWS.parquet")
    h = sha256_file(sdir / "SUPP_ROWS.parquet")
    al = pd.DataFrame(alias_rows)
    found = al.groupby("channel")["status"].apply(lambda s: int((s == "FOUND").sum())).to_dict()
    info = {"key": key, "created_utc": now_utc(), "extract_version": EXTRACT_VERSION, "supp_rows_sha256": h,
            "rows": int(len(supp)), "parts": int(supp["part_id"].nunique()), "channels": out_names,
            "found_in_parts": found,
            "alias_unexpected": al[(al["status"] == "FOUND") & ~al["alias_expected"].astype(bool)]
            .groupby("channel").size().to_dict(),
            "unit_unexpected": al[(al["status"] == "FOUND") & ~al["unit_expected"].astype(bool)]
            .groupby("channel").size().to_dict(),
            "alignment": {"checked": int((align["status"] == "IDENTICAL").sum()),
                          "skipped": int((align["status"] != "IDENTICAL").sum()), "mismatches": 0},
            "rows_with_supp_values_not_in_v2": int(sum(r["rows_with_supp_values_not_in_v2"] for r in extra_rows)),
            "inputs": {k: C["pins"][k] for k in ("SYSTEM_ROWS.parquet", "STACK_ROWS.parquet",
                                                  "raw_release_fingerprint")},
            "imputation": "none", "rows_deleted": 0, "raw_files_modified": False, "v2_modified": False,
            "note": "Keyed to FEKKSS_CLEAN_V2 rows (part_id, excel_row). Raw values as recorded; +/-inf set to NaN."}
    write_json(sdir / "SUPP_RECEIPT.json", info)
    (sdir / "SUPP_REPORT.md").write_text(
        "# FEKKSS_S4_SUPPLEMENT_V1\n\n"
        f"Created {info['created_utc']} by {SCRIPT_NAME} v{VERSION} (extraction {EXTRACT_VERSION}).\n\n"
        f"- Rows: {info['rows']:,} in {info['parts']} parts, keyed to FEKKSS_CLEAN_V2 (part_id, excel_row).\n"
        f"- Channels: {', '.join(out_names)}.\n"
        f"- Columns located by normalised German label in every workbook (never by column letter).\n"
        f"- Alignment proof: {info['alignment']['checked']} part-channel comparisons IDENTICAL to V2 "
        f"(I_Stack-1, FI-24 raw, TICAS+12); {info['alignment']['skipped']} skipped (V2 role not accepted).\n"
        f"- No imputation, no row deleted, raw files and V2 unchanged.\n"
        f"- SUPP_ROWS.parquet SHA-256: {h}\n\n{STATUS_LINES}\n", encoding="utf-8")
    write_json(complete, {"key": key, "supp_rows_sha256": h, "completed_utc": now_utc()})
    shutil.rmtree(work, ignore_errors=True)       # per-workbook checkpoints are no longer needed
    info["reused"] = False
    info["dir"] = str(sdir)
    log(f"  G0: supplement written ({info['rows']:,} rows, SHA {h[:12]}...), alignment IDENTICAL")
    return info


# =============================================================================
# 5. STAGE G1 — DATA ASSEMBLY (Guerrero preprocessing; no S15 rules, no input repair)
# =============================================================================
SYS_COLS = ["part_id", "rel_path", "date", "excel_row", "elapsed_s", "I1_A", "I2_A", "h2_out_raw", "h2_out_m3h",
            "h2_unit_status", "p_anode1_bar", "p_cathode1_bar", "p_anode_sys_bar", "p_cathode_sys_bar"]
STK_COLS = ["part_id", "excel_row", "stack", "u_stack_V", "T_anode_out_C", "flow_anode_lpm", "flow_cathode_lpm",
            "flow_anode_share_lpm", "flow_cathode_share_lpm"]


def campaign_labels(C, v2parts):
    """label -> part_id for the Current-Step and PHOEBUS campaigns (verified by file name) and all 2018 parts."""
    lab = {}
    for group in ("cs_campaigns", "phoebus_candidates"):
        for k, (pid, name_key) in C[group].items():
            row = v2parts[v2parts["part_id"] == pid]
            if len(row) != 1 or name_key not in str(row["rel_path"].iloc[0]):
                raise StopRun(f"STOP: campaign {k} expected as part {pid} with '{name_key}' in its file name; "
                              f"found {row['rel_path'].tolist()}. Campaign identity cannot be verified.")
            lab[k] = pid
    y18 = v2parts[v2parts["date"].astype(str).str.startswith(C["year_2018_prefix"])]
    for _, r in y18.sort_values(["date", "rel_path"]).iterrows():
        lab[f"Y18_{r['date']}_{r['part_id'][:6]}"] = r["part_id"]
    return lab


def load_campaigns(paths, C, supp_dir: Path, labels: dict):
    """Per campaign: numpy arrays in FILE ORDER (excel_row), exactly as recorded in V2 + supplement."""
    import numpy as np, pandas as pd, pyarrow.parquet as pq
    pids = sorted(set(labels.values()))
    flt = [("part_id", "in", pids)]
    sy = pq.read_table(str(paths["SYSTEM_ROWS.parquet"]), columns=SYS_COLS, filters=flt).to_pandas()
    st = pq.read_table(str(paths["STACK_ROWS.parquet"]), columns=STK_COLS, filters=flt).to_pandas()
    sp = pq.read_table(str(supp_dir / "SUPP_ROWS.parquet"), filters=flt).to_pandas()
    for s in (1, 2):
        x = st[st["stack"] == s].drop(columns=["stack"])
        x = x.rename(columns={c: f"{c}_{s}" for c in x.columns if c not in ("part_id", "excel_row")})
        sy = sy.merge(x, on=["part_id", "excel_row"], how="left", validate="one_to_one")
    sy = sy.merge(sp, on=["part_id", "excel_row"], how="left", validate="one_to_one", indicator=True)
    if (sy["_merge"] != "both").any():
        raise StopRun(f"STOP: {(sy['_merge'] != 'both').sum()} V2 rows have no supplement row (join failed).")
    sy = sy.drop(columns=["_merge"])
    sy["flow_cathode_sum_lpm"] = sy["flow_cathode_lpm_1"] + sy["flow_cathode_lpm_2"]
    sy["flow_anode_sum_lpm"] = sy["flow_anode_lpm_1"] + sy["flow_anode_lpm_2"]
    sy["flow_cathode_ctrl_lpm"] = sy["flow_cathode_share_lpm_1"] + sy["flow_cathode_share_lpm_2"]
    sy["flow_anode_ctrl_lpm"] = sy["flow_anode_share_lpm_1"] + sy["flow_anode_share_lpm_2"]
    rm = pd.read_csv(paths["ROLE_MAPPING.csv"], dtype=str, keep_default_na=False)
    unit_of = rm[rm["role"] == "h2_out_raw"].set_index("part_id")["unit_norm"].to_dict()
    sy = sy.sort_values(["part_id", "excel_row"], kind="mergesort").reset_index(drop=True)
    camps = {}
    for label, pid in labels.items():
        g = sy[sy["part_id"] == pid]
        if len(g) == 0:
            raise StopRun(f"STOP: no rows for campaign {label} ({pid}).")
        un = unit_of.get(pid, "")
        cu = C["gas_unit_factor_to_m3h"].get(un)
        d = {c: g[c].to_numpy(np.float64) for c in g.columns
             if c not in ("part_id", "rel_path", "date", "h2_unit_status", "excel_row")}
        d["excel_row"] = g["excel_row"].to_numpy(np.int64)
        d["t"] = d.pop("elapsed_s")
        d["Itot"] = d["I1_A"] + d["I2_A"]                       # Guerrero Eq. 2 (no clipping)
        d["yG"] = d["h2_out_raw"] * (cu if cu is not None else np.nan)   # Guerrero Eq. 1 (recorded label)
        d["yV2"] = d["h2_out_m3h"]                               # V2 Faraday-verified conversion
        tt = d["t"]
        dts = np.diff(tt)
        dts = dts[np.isfinite(dts) & (dts > 0)]
        camps[label] = {"label": label, "part_id": pid, "date": str(g["date"].iloc[0]),
                        "rel_path": str(g["rel_path"].iloc[0]), "unit_label": un, "c_u": cu,
                        "v2_unit_status": str(g["h2_unit_status"].iloc[0]), "n": int(len(g)),
                        "median_dt": float(np.median(dts)) if len(dts) else float("nan"), "a": d}
    return camps


def s4_columns(C, temp_set: str, water_set: str):
    return (list(C["s4_fixed"]) + list(C["temperature_sets"][temp_set]) + list(C["s4_pressure"])
            + list(C["water_sets"][water_set]))


def eligibility(camp, C, reading: dict, temp_set: str, water_set: str, target: str = "yG"):
    """Guerrero Section 2.2: finite target, target >= -0.02 m3/h, finite stack currents, total current > 5 A;
    S4 population additionally requires all 14 predictors finite. Returns (E1, E4, X)."""
    import numpy as np
    a = camp["a"]
    y = a[target]
    I = a["Itot"]
    cur = (I > C["min_total_current_A"]) if reading["current_op"] == "gt" else (I >= C["min_total_current_A"])
    e1 = np.isfinite(y) & np.isfinite(a["I1_A"]) & np.isfinite(a["I2_A"]) & cur
    if reading["target_floor"]:
        e1 &= (y >= C["min_target_m3h"])
    X = np.column_stack([a[c] for c in s4_columns(C, temp_set, water_set)])
    e4 = e1 & np.isfinite(X).all(axis=1)
    return e1, e4, X


def chain_runs(ok_row, t, tol_frac):
    """Length of the contiguous run of OK rows ending at each row (0 where the row is not OK). Two rows are
    contiguous if both are OK and their time step is within tol_frac of the campaign median step (file order).
    A window of K rows ending at row i is valid iff runs[i] >= K."""
    import numpy as np
    ok_row = np.asarray(ok_row, bool)
    n = len(ok_row)
    if n == 0:
        return np.zeros(0, np.int64)
    dt_ = np.r_[np.nan, np.diff(np.asarray(t, float))]
    pos = dt_[np.isfinite(dt_) & (dt_ > 0)]
    med = float(np.median(pos)) if len(pos) else float("nan")
    step_ok = np.isfinite(dt_) & (np.abs(dt_ - med) <= tol_frac * med) if math.isfinite(med) else np.zeros(n, bool)
    cont = ok_row & np.r_[False, ok_row[:-1]] & step_ok
    idx = np.arange(n)
    start = np.maximum.accumulate(np.where(~cont, idx, 0))
    run = idx - start + 1
    run[~ok_row] = 0
    return run.astype(np.int64)


def k_of(history_s: float, C) -> int:
    """Guerrero Eq.: K = round(H / dt) + 1 (dt = 2 s) -> 16 for 30 s, 31 for 60 s."""
    return int(round(history_s / C["spec"]["dt_nominal_s"])) + 1


def start_keep(camp, e4, rule: str, C):
    """V1.1 start-up population hypotheses (CONFIG['start_exclusion']). Returns (keep, history_may_use_excluded):
    keep[i] = False removes row i from the model-eligible population; if history_may_use_excluded is True the removed
    rows may still serve as window history (H6 only). Rows are in FILE ORDER (excel_row)."""
    import numpy as np
    a = camp["a"]
    n = len(a["t"])
    S = C["start_exclusion"]
    t = np.asarray(a["t"], float)
    if rule == "NONE_V1_0":
        return np.ones(n, bool), False
    if rule == "H1a_ELAPSED_GE_100S":
        return np.isfinite(t) & (t >= S["cut_s"]), False
    if rule == "H1b_FIRST_48_DATA_ROWS":
        xr = np.asarray(a["excel_row"], np.int64)
        return (xr - xr.min()) >= int(S["first_rows"]), False
    if rule == "H1c_RELATIVE_100S":
        t0 = t[np.isfinite(t)][0] if np.isfinite(t).any() else 0.0
        return np.isfinite(t) & ((t - t0) >= S["cut_s"]), False
    if rule == "H2_FIRST_43_ELIGIBLE":
        keep = np.ones(n, bool)
        keep[np.flatnonzero(e4)[:int(S["first_eligible_rows"])]] = False
        return keep, False
    if rule == "H3_MEAN_PRESSURE_GE_2P4BAR":
        P = np.mean(np.column_stack([a[c] for c in C["s4_pressure"]]), axis=1)
        return np.isfinite(P) & (P >= S["pressure_bar"]), False
    if rule == "H5_86S_AFTER_SWITCH_ON":
        el = np.flatnonzero(e4)
        if len(el) == 0:
            return np.ones(n, bool), False
        return np.isfinite(t) & ((t - t[el[0]]) >= S["after_on_s"]), False
    if rule == "H6_TARGETS_ONLY_AFTER_100S":
        return np.isfinite(t) & (t >= S["cut_s"]), True
    raise StopRun(f"STOP: unknown start-exclusion hypothesis '{rule}'.")


class CampData:
    """Model-ready arrays of one campaign under ONE decision (reading, temperature set, water set and, from V1.1, the
    start-up population rule). e1/e4 are the populations AFTER the start rule; e1_base/e4_base before it."""

    def __init__(self, camp, C, decision: dict, target: str = "yG"):
        import numpy as np
        rd = next(r for r in C["readings"] if r["id"] == decision["reading"])
        self.label, self.part_id, self.date = camp["label"], camp["part_id"], camp["date"]
        e1b, e4b, self.X = eligibility(camp, C, rd, decision["temp_set"], decision["water_set"], target)
        self.start_rule = decision.get("start_rule", "NONE_V1_0")
        self.keep, self.history_uses_excluded = start_keep(camp, e4b, self.start_rule, C)
        self.e1_base, self.e4_base = e1b, e4b
        self.e1, self.e4 = e1b & self.keep, e4b & self.keep
        a = camp["a"]
        self.y = a[target].copy()
        self.I = a["Itot"].copy()
        self.t = a["t"].copy()
        self.excel_row = np.asarray(a["excel_row"], np.int64).copy()
        self.n = len(self.y)
        tol = C["dt_tolerance_frac"]
        # rows a window may contain (history) and rows a window may end on (targets)
        self.e4_hist = self.e4_base if self.history_uses_excluded else self.e4
        self.run_r1 = chain_runs(self.e4_hist, self.t, tol)
        hist_ok = np.isfinite(self.X).all(axis=1) & np.isfinite(self.y)
        self.run_r2 = chain_runs(hist_ok, self.t, tol)
        self.K = {m: k_of(v["history_s"], C) for m, v in C["spec"]["models"].items()}
        self.ends = {m: np.flatnonzero((self.run_r1 >= k) & self.e4) for m, k in self.K.items()}
        self.ends_r2 = {m: np.flatnonzero((self.run_r2 >= k) & self.e4) for m, k in self.K.items()}
        kmax = max(self.K.values())
        mk = max(self.K, key=self.K.get)
        self.common = self.ends[mk]                         # longest history: its valid ends are valid for all models
        for m in self.K:
            if not np.isin(self.common, self.ends[m]).all():
                raise StopRun(f"STOP: window logic error in {self.label}: common targets not valid for {m}.")
        self.kmax = kmax


# =============================================================================
# 6. R0 — POPULATION AND SENSOR-MAPPING IDENTIFICATION (target-free except the published H2 quantiles)
# =============================================================================
TABLEA_VARS = ["total_current_A", "mean_stack_voltage_V", "mean_temperature_C", "mean_pressure_bar",
               "total_water_flow_lpm", "h2_flow_m3h"]
STATS = ["min", "p5", "median", "p95", "max"]


def qstats(x, C):
    import numpy as np
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return [float("nan")] * 5
    q = np.quantile(x, [0.05, 0.5, 0.95], method=C["quantile_method"])
    return [float(x.min()), float(q[0]), float(q[1]), float(q[2]), float(x.max())]


def tablea_values(camp, C, rows_mask, temp_set, water_set):
    import numpy as np
    a = camp["a"]
    m = rows_mask
    tv = {"total_current_A": a["Itot"][m],
          "mean_stack_voltage_V": 0.5 * (a["u_stack_V_1"][m] + a["u_stack_V_2"][m]),
          "mean_temperature_C": np.mean(np.column_stack([a[c][m] for c in C["temperature_sets"][temp_set]]), axis=1),
          "mean_pressure_bar": np.mean(np.column_stack([a[c][m] for c in C["s4_pressure"]]), axis=1),
          "total_water_flow_lpm": a[C["water_sets"][water_set][0]][m] + a[C["water_sets"][water_set][1]][m],
          "h2_flow_m3h": a["yG"][m]}
    return {k: qstats(v, C) for k, v in tv.items()}


def _within(ours, pub, rel_tol, abs_tol):
    return (math.isfinite(ours) and abs(ours - pub) <= max(rel_tol * abs(pub), abs_tol))


def rounds_to(ours, pub, decimals: int) -> bool:
    """True if the reproduced value rounds (half-up, at the published number of decimals) to the published value.
    This is a stricter, tolerance-free descriptor of agreement; it still does not prove row-by-row identity."""
    if ours is None or not math.isfinite(ours):
        return False
    return abs(ours - pub) <= 0.5 * 10.0 ** (-decimals) + 1e-12


def n_check(n_ours, n_pub, C):
    t = C["tolerances"]
    d = abs(n_ours - n_pub)
    if d <= max(t["N_abs"], t["N_rel_pass"] * n_pub):
        return "PASS"
    if d <= t["N_rel_warn"] * n_pub:
        return "WARN"
    return "FAIL"


def r0_identify(camps, C, start_rule: str = "NONE_V1_0"):
    """Evaluate every pre-registered (temperature set, water set, reading) combination on CS1-CS4 under ONE start-up
    population rule and select the first one, in the fixed order, that reproduces the published eligible counts (D1)
    AND the temperature and water distributions (D2). Nothing here uses model predictions."""
    import numpy as np, pandas as pd
    cs = list(C["cs_campaigns"].keys())
    pub = C["published"]
    tol = C["tolerances"]
    temp_order = list(C["temperature_sets"].keys())
    water_order = list(C["water_sets"].keys())
    combos = []
    for wi, w in enumerate(water_order):           # order: (SYSTEM,VE), (ALT,VE), (SYSTEM,other), (ALT,other) ...
        for ts in temp_order:
            for rd in C["readings"]:
                combos.append((ts, w, rd["id"], wi))
    combos.sort(key=lambda c: (0 if c[3] == 0 else 1, c[3], temp_order.index(c[0]), [r["id"] for r in C["readings"]].index(c[2])))
    rows, details = [], {}
    for ts, w, rid, _ in combos:
        rd = next(r for r in C["readings"] if r["id"] == rid)
        rec = {"temp_set": ts, "water_set": w, "reading": rid}
        all_n, grp_ok = True, {v: True for v in TABLEA_VARS}
        det = []
        for k in cs:
            e1, e4, _X = eligibility(camps[k], C, rd, ts, w, "yG")
            keep, _h = start_keep(camps[k], e4, start_rule, C)
            mask = (e4 if rd["n_population"] == "S4" else e1) & keep
            n = int(mask.sum())
            st = n_check(n, pub["N"][k], C)
            rec[f"N_{k}"] = n
            rec[f"N_{k}_status"] = st
            all_n &= st == "PASS"
            vals = tablea_values(camps[k], C, mask, ts, w)
            for var in TABLEA_VARS:
                for si, sname in enumerate(STATS):
                    o, p_ = vals[var][si], pub["tableA"][k][var][si]
                    ok = _within(o, p_, tol["quantile_rel"], tol["quantile_abs"][var])
                    grp_ok[var] &= ok
                    det.append({"campaign": k, "variable": var, "statistic": sname, "published": p_, "reproduced": o,
                                "abs_difference": (o - p_) if math.isfinite(o) else None,
                                "tolerance": max(tol["quantile_rel"] * abs(p_), tol["quantile_abs"][var]),
                                "status": "PASS" if ok else "FAIL",
                                "rounds_to_published": rounds_to(o, p_, C["tableA_decimals"][var])})
        rec["D1_counts"] = "PASS" if all_n else "FAIL"
        for var in TABLEA_VARS:
            rec[f"D2_{var}"] = "PASS" if grp_ok[var] else "FAIL"
        rows.append(rec)
        details[(ts, w, rid)] = det
    pop = pd.DataFrame(rows)
    sel, rule = None, None
    for r in rows:
        if r["D1_counts"] == "PASS" and r["D2_mean_temperature_C"] == "PASS" and r["D2_total_water_flow_lpm"] == "PASS":
            sel, rule = r, "first combination passing D1 counts and D2 temperature + water distributions"
            break
    if sel is None:
        for r in rows:
            if r["D1_counts"] == "PASS":
                sel, rule = r, "no combination passed all identification checks; first combination passing D1 counts"
                break
    if sel is None:
        sel, rule = rows[0], "NO combination reproduced the published counts; primary mapping kept (flagged)"
    decision = {"temp_set": sel["temp_set"], "water_set": sel["water_set"], "reading": sel["reading"],
                "rule": rule, "beta_population": "E4", "start_rule": start_rule}
    comp = pd.DataFrame(details[(sel["temp_set"], sel["water_set"], sel["reading"])])
    # candidate summaries for the report (same reading as selected)
    cand = pop[pop["reading"] == sel["reading"]][["temp_set", "water_set", "D1_counts", "D2_mean_temperature_C",
                                                  "D2_total_water_flow_lpm"]].copy()
    # voltage diagnostic: power-supply voltage instead of stack voltage (never used as a predictor)
    rd = next(r for r in C["readings"] if r["id"] == sel["reading"])
    vdiag = []
    for k in cs:
        e1, e4, _ = eligibility(camps[k], C, rd, sel["temp_set"], sel["water_set"], "yG")
        keep, _h = start_keep(camps[k], e4, start_rule, C)
        mask = (e4 if rd["n_population"] == "S4" else e1) & keep
        a = camps[k]["a"]
        for nm, arr in (("Stackspannung (U-Stack, used)", 0.5 * (a["u_stack_V_1"] + a["u_stack_V_2"])),
                        ("Spannung Netzteil (U_Netz, diagnostic)", 0.5 * (a["U_netz_1_V"] + a["U_netz_2_V"]))):
            q = qstats(arr[mask], C)
            vdiag.append({"campaign": k, "channel": nm, **dict(zip(STATS, q)),
                          **{f"published_{s}": v for s, v in zip(STATS, pub["tableA"][k]["mean_stack_voltage_V"])}})
    # D3 guard limits over the selected population of all four campaigns
    imax, imin = -np.inf, np.inf
    for k in cs:
        e1, e4, _ = eligibility(camps[k], C, rd, sel["temp_set"], sel["water_set"], "yG")
        keep, _h = start_keep(camps[k], e4, start_rule, C)
        e4 = e4 & keep
        if e4.any():
            imax = max(imax, float(camps[k]["a"]["Itot"][e4].max()))
            imin = min(imin, float(camps[k]["a"]["Itot"][e4].min()))
    d3 = {"I_max_A": imax, "I_min_A": imin, "published_I_max_A": pub["guard_I_max_A"],
          "published_I_min_A_tableA1": pub["guard_I_min_A_tableA1"],
          "status": "PASS" if (abs(imax - pub["guard_I_max_A"]) <= tol["guard_abs_A"]) else "FAIL"}
    groups = {v: sel[f"D2_{v}"] for v in TABLEA_VARS}
    n_exact = int(comp["rounds_to_published"].sum())
    n_exact_counts = sum(int(sel[f"N_{k}"]) == int(pub["N"][k]) for k in cs)
    # V1.1: never "IDENTICAL" — matching counts and rounded statistics is numerical consistency, not row identity
    verdict = {"D1": sel["D1_counts"], "D2": groups, "D3": d3["status"],
               "counts_exact": f"{n_exact_counts}/{len(cs)}", "tableA_cells_rounding_exact": f"{n_exact}/{len(comp)}",
               "G1_POPULATION": ("MATCHES_PUBLISHED_DESCRIPTORS" if (sel["D1_counts"] == "PASS" and
                                 all(g == "PASS" for g in groups.values()) and d3["status"] == "PASS")
                                 else "NOT_MATCHED"),
               "row_level_identity": "NOT_VERIFIABLE (authors' row lists unavailable)"}
    return {"decision": decision, "population_table": pop, "tablea_comparison": comp, "candidates": cand,
            "voltage_diagnostic": pd.DataFrame(vdiag), "guard": d3, "verdict": verdict, "selected": sel}


def target_consistency(camps, labels):
    """Guerrero's label-based target (Eq. 1) versus V2's Faraday-verified target, per campaign."""
    import numpy as np, pandas as pd
    rows = []
    for k in labels:
        a = camps[k]["a"]
        both = np.isfinite(a["yG"]) & np.isfinite(a["yV2"])
        ratio = float(np.nanmedian(a["yG"][both] / np.where(a["yV2"][both] == 0, np.nan, a["yV2"][both]))) \
            if both.any() else float("nan")
        rows.append({"campaign": k, "part_id": camps[k]["part_id"], "date": camps[k]["date"],
                     "recorded_unit": camps[k]["unit_label"], "guerrero_c_u": camps[k]["c_u"],
                     "v2_unit_status": camps[k]["v2_unit_status"],
                     "rows_both_finite": int(both.sum()),
                     "identical_rows_fraction": float((a["yG"][both] == a["yV2"][both]).mean()) if both.any() else None,
                     "median_ratio_guerrero_over_v2": ratio})
    return pd.DataFrame(rows)


# =============================================================================
# 7. FOLD SET-UP (training data only) AND DETERMINISTIC ANCHORS (PSB, guard, MLR)
# =============================================================================
def beta_ls(I, y):
    """Guerrero Eq. 6: zero-intercept least squares beta_I = sum(I y) / sum(I^2)."""
    import numpy as np
    I = np.asarray(I, float); y = np.asarray(y, float)
    den = float(np.sum(I * I))
    return float(np.sum(I * y) / den) if den > 0 else float("nan")


def fold_setup(cds: dict, train_labels, eval_labels, decision: dict, C, check_disjoint=True):
    """Everything fitted here uses TRAINING campaigns only: predictor mean/std (z-score), beta_I, guard limits."""
    import numpy as np
    train_labels, eval_labels = list(train_labels), list(eval_labels)
    if check_disjoint and set(train_labels) & set(eval_labels):
        raise StopRun(f"STOP (leakage guard): evaluation campaigns {set(train_labels) & set(eval_labels)} are also in "
                      f"the training set.")
    if not train_labels:
        raise StopRun("STOP: empty training set.")
    Xtr = np.concatenate([cds[k].X[cds[k].e4] for k in train_labels])
    if len(Xtr) < 10:
        raise StopRun(f"STOP: too few training rows ({len(Xtr)}) in {train_labels}.")
    mu = Xtr.mean(0)
    sd = Xtr.std(0, ddof=1)
    sd[~np.isfinite(sd) | (sd < 1e-12)] = 1.0
    I4 = np.concatenate([cds[k].I[cds[k].e4] for k in train_labels])
    y4 = np.concatenate([cds[k].y[cds[k].e4] for k in train_labels])
    I1 = np.concatenate([cds[k].I[cds[k].e1] for k in train_labels])
    y1 = np.concatenate([cds[k].y[cds[k].e1] for k in train_labels])
    b4, b1 = beta_ls(I4, y4), beta_ls(I1, y1)
    beta = b4 if decision.get("beta_population", "E4") == "E4" else b1
    labels_all = list(dict.fromkeys(train_labels + eval_labels))
    offs, X_parts, y_parts, I_parts = {}, [], [], []
    o = 0
    for k in labels_all:
        offs[k] = o
        Xs = ((cds[k].X - mu) / sd).astype(np.float32)
        X_parts.append(Xs); y_parts.append(cds[k].y); I_parts.append(cds[k].I)
        o += cds[k].n
    return {"train": train_labels, "eval": eval_labels, "mu": mu, "sd": sd, "beta": beta, "beta_E4": b4,
            "beta_E1": b1, "I_min": float(I4.min()), "I_max": float(I4.max()), "offs": offs,
            "X": np.concatenate(X_parts), "y": np.concatenate(y_parts), "I": np.concatenate(I_parts),
            "n_train_rows": int(len(Xtr))}


def guard(I, imin, imax):
    """Guerrero Eq. 8: residual active only inside the training current support."""
    import numpy as np
    I = np.asarray(I, float)
    return ((I >= imin) & (I <= imax)).astype(float)


def ols_fit(X, y):
    import numpy as np
    A = np.column_stack([np.ones(len(X)), X])
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    return coef


def ols_predict(coef, X):
    import numpy as np
    return np.column_stack([np.ones(len(X)), X]) @ coef


def deterministic_anchors(cds: dict, C, decision: dict):
    """PSB coefficient per LOEO fold and for the full family; PSB LOEO error on three populations; MLR-S1/S4 LOEO."""
    import numpy as np, pandas as pd
    cs = list(C["cs_campaigns"].keys())
    rows, folds = [], {}
    for k in cs:
        tr = [c for c in cs if c != k]
        fs = fold_setup(cds, tr, [k], decision, C)
        folds[k] = fs
        cd = cds[k]
        I, y = cd.I, cd.y
        pred = fs["beta"] * I
        for popname, idx in (("common_targets", cd.common), ("E4_rows", np.flatnonzero(cd.e4)),
                             ("E1_rows", np.flatnonzero(cd.e1))):
            m = reg_metrics(y[idx], pred[idx])
            rows.append({"fold_heldout": k, "model": "PSB", "population": popname, **m})
        # MLR-S1 (I1, I2) on S1 rows; MLR-S4 on S4 rows; ordinary least squares with intercept
        a_tr = [cds[c] for c in tr]
        c1 = ols_fit(np.concatenate([np.column_stack([x.X[x.e1, 0], x.X[x.e1, 1]]) for x in a_tr]),
                     np.concatenate([x.y[x.e1] for x in a_tr]))
        p1 = ols_predict(c1, np.column_stack([cd.X[cd.e1, 0], cd.X[cd.e1, 1]]))
        rows.append({"fold_heldout": k, "model": "MLR_S1", "population": "E1_rows", **reg_metrics(cd.y[cd.e1], p1)})
        c4 = ols_fit(np.concatenate([x.X[x.e4] for x in a_tr]), np.concatenate([x.y[x.e4] for x in a_tr]))
        p4 = ols_predict(c4, cd.X[cd.e4])
        rows.append({"fold_heldout": k, "model": "MLR_S4", "population": "E4_rows", **reg_metrics(cd.y[cd.e4], p4)})
        # V1.1 population-sensitivity diagnostics (not binding): static models evaluated on the temporal common targets
        cm = cd.common
        rows.append({"fold_heldout": k, "model": "MLR_S1", "population": "common_targets",
                     **reg_metrics(cd.y[cm], ols_predict(c1, np.column_stack([cd.X[cm, 0], cd.X[cm, 1]])))})
        rows.append({"fold_heldout": k, "model": "MLR_S4", "population": "common_targets",
                     **reg_metrics(cd.y[cm], ols_predict(c4, cd.X[cm]))})
    tab = pd.DataFrame(rows)
    macro = tab.groupby(["model", "population"])["rmse"].mean().to_dict()
    full = fold_setup(cds, cs, [], decision, C, check_disjoint=False)
    pub, tol = C["published"], C["tolerances"]
    fb = {k: {"beta_E4": f["beta_E4"], "beta_E1": f["beta_E1"], "beta_used": f["beta"], "I_min": f["I_min"],
              "I_max": f["I_max"]} for k, f in folds.items()}
    lo, hi = pub["beta_fold_range"]

    def beta_ok(full_b, fold_bs):
        return (abs(full_b - pub["beta_full"]) <= tol["beta_abs"] and
                all(lo - tol["beta_abs"] <= b <= hi + tol["beta_abs"] for b in fold_bs))
    d4_e4 = beta_ok(full["beta_E4"], [f["beta_E4"] for f in folds.values()])
    d4_e1 = beta_ok(full["beta_E1"], [f["beta_E1"] for f in folds.values()])
    beta_pop = "E4" if d4_e4 or not d4_e1 else "E1"     # rule 4: E1 adopted only if E4 fails and E1 passes
    res = {"folds": fb, "full": {"beta_E4": full["beta_E4"], "beta_E1": full["beta_E1"], "I_min": full["I_min"],
                                 "I_max": full["I_max"]},
           "D4_beta_E4": "PASS" if d4_e4 else "FAIL", "D4_beta_E1": "PASS" if d4_e1 else "FAIL",
           "beta_population_adopted": beta_pop, "table": tab, "macro_rmse": {f"{a}|{b}": v for (a, b), v in macro.items()}}
    return res
# =============================================================================
# 7b. V1.1 FORENSIC INVESTIGATION (deterministic; no model training; nothing here uses an LSTM result)
# =============================================================================
ANCHOR_ROLES = {   # how each anchor relates to the post-hoc formulation of the start-up rule (disclosed in the report)
    "D1_counts": "DISCOVERY (used to formulate the rule)",
    "D2_tableA": "DISCOVERY (temperature/pressure minima suggested a common start-up interval)",
    "D7_phoebus_common": "CONFIRMATION (predicted by the rule, not used to formulate it)",
    "D4_beta": "CONFIRMATION (not used to formulate the rule)",
    "D6_mlr": "CONFIRMATION (not used to formulate the rule)",
    "D8_psb_ood": "CONFIRMATION (not used to formulate the rule)",
    "D9_psb_2018": "CONFIRMATION (not used to formulate the rule)",
}


def tablea_cells(camps, C, decision, cds):
    """All 120 Table A1/A2 cells for one population (cds[k].e4) with tolerance status and rounding exactness."""
    import pandas as pd
    pub, tol = C["published"], C["tolerances"]
    rows = []
    for k in C["cs_campaigns"]:
        vals = tablea_values(camps[k], C, cds[k].e4, decision["temp_set"], decision["water_set"])
        for var in TABLEA_VARS:
            for si, sname in enumerate(STATS):
                o, p_ = vals[var][si], pub["tableA"][k][var][si]
                rows.append({"campaign": k, "variable": var, "statistic": sname, "published": p_, "reproduced": o,
                             "difference": (o - p_) if math.isfinite(o) else None,
                             "within_tolerance": _within(o, p_, tol["quantile_rel"], tol["quantile_abs"][var]),
                             "rounds_to_published": rounds_to(o, p_, C["tableA_decimals"][var])})
    return pd.DataFrame(rows)


def published_2018_set(camps, labels, C):
    """Resolve the eleven Figure 10(a) campaigns (date + family) to V2 parts. Returns (table, {date: label})."""
    import pandas as pd
    rows, res = [], {}
    y18 = [k for k in labels if k.startswith("Y18_")]
    for date, fam in C["y2018_published_set"]:
        hits = [k for k in y18 if camps[k]["date"] == date and family_of(camps[k]["rel_path"], C) == fam]
        st = "RESOLVED" if len(hits) == 1 else ("NOT_FOUND" if not hits else f"AMBIGUOUS_{len(hits)}")
        rows.append({"figure10a_label": dt.date.fromisoformat(date).strftime("%d%b"), "date": date, "family": fam,
                     "status": st, "campaign": hits[0] if len(hits) == 1 else ";".join(hits),
                     "part_id": camps[hits[0]]["part_id"] if len(hits) == 1 else "",
                     "rel_path": camps[hits[0]]["rel_path"] if len(hits) == 1 else ""})
        if len(hits) == 1:
            res[date] = hits[0]
    return pd.DataFrame(rows), res


def _psb_rmse(cd, beta):
    import numpy as np
    idx = cd.common
    if len(idx) == 0:
        return float("nan")
    return float(np.sqrt(np.mean((cd.y[idx] - beta * cd.I[idx]) ** 2)))


def evaluate_population(camps, labels, C, base_decision, rule, pub18):
    """Every deterministic anchor for ONE start-up hypothesis (mapping fixed). Returns (summary row, Table A cells)."""
    import numpy as np
    cs, ph = list(C["cs_campaigns"]), list(C["phoebus_candidates"])
    dec = {**base_decision, "start_rule": rule, "beta_population": "E4"}
    cds = {k: CampData(camps[k], C, dec, "yG") for k in cs + ph}
    cds.update({lab: CampData(camps[lab], C, dec, "yV2") for lab in pub18.values()})
    pub, tol = C["published"], C["tolerances"]
    out = {"hypothesis": rule, "description": C["start_exclusion"]["hypotheses"][rule]}
    for k in cs:
        out[f"N_{k}"] = int(cds[k].e4.sum())
        out[f"N_{k}_minus_published"] = out[f"N_{k}"] - int(pub["N"][k])
    out["D1_counts_exact"] = all(out[f"N_{k}_minus_published"] == 0 for k in cs)
    cells = tablea_cells(camps, C, dec, cds)
    cells.insert(0, "hypothesis", rule)
    out["D2_cells_within_tolerance"] = f"{int(cells['within_tolerance'].sum())}/{len(cells)}"
    out["D2_cells_rounding_exact"] = f"{int(cells['rounds_to_published'].sum())}/{len(cells)}"
    out["D2_all_within_tolerance"] = bool(cells["within_tolerance"].all())
    det = deterministic_anchors({k: cds[k] for k in cs}, C, dec)
    full = det["full"]
    out["beta_full"] = full["beta_E4"]
    fb = [v["beta_E4"] for v in det["folds"].values()]
    out["beta_fold_min"], out["beta_fold_max"] = float(min(fb)), float(max(fb))
    out["D4_beta"] = det["D4_beta_E4"]
    out["guard_I_min_A"], out["guard_I_max_A"] = full["I_min"], full["I_max"]
    mr = det["macro_rmse"]
    out["PSB_LOEO_common"] = mr.get("PSB|common_targets")
    out["PSB_LOEO_rows"] = mr.get("PSB|E4_rows")
    out["MLR_S1_rows"] = mr.get("MLR_S1|E1_rows")
    out["MLR_S4_rows"] = mr.get("MLR_S4|E4_rows")
    out["MLR_S1_common"] = mr.get("MLR_S1|common_targets")
    out["MLR_S4_common"] = mr.get("MLR_S4|common_targets")
    rt = tol["deterministic_rmse_rel"]
    out["D5_PSB"] = _rel_status(out["PSB_LOEO_common"], pub["psb_loeo_rmse_derived"], rt)
    out["D6_MLR_S1"] = _rel_status(out["MLR_S1_rows"], pub["mlr_s1_rmse"], rt)
    out["D6_MLR_S4"] = _rel_status(out["MLR_S4_rows"], pub["mlr_s4_rmse"], rt)
    exact_ph, tol_ph = [], []
    prule = C["phoebus_rule"]
    for k in ph:
        cd = cds[k]
        I = cd.I[cd.common]
        out[f"common_{k}"] = int(len(cd.common))
        out[f"OOD_{k}"] = int((I > full["I_max"]).sum())
        m = I > full["I_max"]
        out[f"PSB_OOD_{k}"] = float(np.sqrt(np.mean((cd.y[cd.common][m] - full["beta_E4"] * I[m]) ** 2))) \
            if m.any() else float("nan")
        if out[f"common_{k}"] == pub["phoebus_common"] and out[f"OOD_{k}"] == pub["phoebus_ood"]:
            exact_ph.append(k)
        if abs(out[f"common_{k}"] - prule["common_targets"]) <= prule["tol_common_frac"] * prule["common_targets"] and \
                abs(out[f"OOD_{k}"] - prule["ood_targets"]) <= prule["tol_ood_frac"] * prule["ood_targets"]:
            tol_ph.append(k)
    out["D7_phoebus_exact_candidates"] = ";".join(exact_ph)
    out["D7_phoebus_counts_exact"] = len(exact_ph) == 1
    # D8 uses the V1.0 tolerance-based identification so that every hypothesis has a comparable OOD value
    phid = tol_ph[0] if len(tol_ph) == 1 else None
    out["PSB_OOD_identified"] = out.get(f"PSB_OOD_{phid}") if phid else float("nan")
    out["D8_PSB_OOD"] = _rel_status(out["PSB_OOD_identified"], pub["psb_phoebus_ood_rmse"], rt) if phid else "FAIL"
    v18 = [_psb_rmse(cds[lab], full["beta_E4"]) for lab in pub18.values()]
    out["y2018_published_set_campaigns"] = len(v18)
    out["PSB_2018_published_set"] = float(np.mean(v18)) if v18 and len(v18) == len(C["y2018_published_set"]) \
        else float("nan")
    out["D9_PSB_2018"] = _rel_status(out["PSB_2018_published_set"], pub["t2018"]["psb"], rt)
    out["accepted_by_count_rule"] = bool(out["D1_counts_exact"] and out["D7_phoebus_counts_exact"])
    return out, cells


def forensic_register(camps, labels, C, base_decision, pub18):
    """Evaluate EVERY registered hypothesis (successful and failed ones) and adopt one by the pre-declared count rule."""
    import pandas as pd
    rows, cells = [], []
    for rule in C["start_exclusion"]["hypotheses"]:
        o, c = evaluate_population(camps, labels, C, base_decision, rule, pub18)
        rows.append(o)
        cells.append(c)
    reg = pd.DataFrame(rows)
    accepted = reg[reg["accepted_by_count_rule"]]["hypothesis"].tolist()
    adopted = next((h for h in C["start_exclusion"]["preference"] if h in accepted), None)
    if adopted is None and accepted:
        adopted = accepted[0]
    sel = {"accepted": accepted, "adopted": adopted or "NONE_V1_0",
           "identified": adopted is not None,
           "aliases": [h for h in accepted if h != adopted],
           "rule": "accept if all four published CS counts AND the published PHOEBUS common/OOD counts are reproduced "
                   "exactly; adopt the first accepted hypothesis in the pre-declared preference order",
           "status": "IDENTIFIED_POST_HOC_BY_COUNTS" if adopted else "NOT_IDENTIFIED",
           "mechanism_note": ("Count-equivalent aliases cannot be distinguished on CS1-CS4/PHOEBUS (identical row sets);"
                              " the physical mechanism (elapsed-time cut vs fixed import offset) is NOT VERIFIABLE "
                              "without the authors' code.") if len([h for h in accepted if h != adopted]) else
                             "No count-equivalent alias among the registered hypotheses."}
    reg.insert(2, "status", ["ADOPTED" if h == sel["adopted"] and sel["identified"] else
                             ("ACCEPTED_ALIAS" if h in accepted else "REJECTED") for h in reg["hypothesis"]])
    return reg, pd.concat(cells, ignore_index=True), sel


def population_accounting(camps, cds10, cds11, C, row_acc):
    """Raw workbook rows -> V2 rows -> eligible -> start exclusion -> model windows -> targets, per campaign."""
    import numpy as np, pandas as pd
    ra = {} if row_acc is None else row_acc.set_index("part_id")["rows_read"].to_dict()
    rows = []
    for k, cd in cds11.items():
        c0 = cds10[k]
        cp = camps[k]
        brk = int(np.sum(np.abs(np.diff(cd.t) - np.median(np.diff(cd.t))) >
                         C["dt_tolerance_frac"] * np.median(np.diff(cd.t)))) if cd.n > 2 else 0
        rows.append({
            "campaign": k, "part_id": cp["part_id"], "date": cp["date"],
            "L1_raw_workbook_data_rows": ra.get(cp["part_id"]),
            "L2_v2_rows": int(cd.n),
            "L3_native_eligible_E1_target_current": int(c0.e1_base.sum()),
            "L4_model_eligible_E4_S4_finite_V10": int(c0.e4.sum()),
            "L5_start_rule": cd.start_rule,
            "L5_rows_removed_by_start_rule": int((cd.e4_base & ~cd.keep).sum()),
            "L6_model_eligible_V11": int(cd.e4.sum()),
            "L7_hybrid_window_ends_V10": int(len(c0.ends["hybrid"])), "L7_hybrid_window_ends_V11": int(len(cd.ends["hybrid"])),
            "L8_direct_window_ends_V10": int(len(c0.ends["direct"])), "L8_direct_window_ends_V11": int(len(cd.ends["direct"])),
            "L9_common_targets_V10": int(len(c0.common)), "L9_common_targets_V11": int(len(cd.common)),
            "L10_psb_mlr_fit_rows_when_training_V11": int(cd.e4.sum()),
            "L11_static_model_eval_rows_V11": int(cd.e4.sum()),
            "sampling_breaks_dt_rule": brk,
            "published_N": C["published"]["N"].get(k),
            "published_common_targets": C["published"]["phoebus_common"] if k == "PHOEBUS-1" else None})
    return pd.DataFrame(rows)


def excluded_rows_evidence(camps, cds11, C, beta):
    """Row-level evidence: every model-eligible (E4) row removed by the adopted start rule, with the measured
    values that show why it differs from steady operation (current step at start-up, H2 lag, cold, unpressurised)."""
    import numpy as np, pandas as pd
    out = []
    for k, cd in cds11.items():
        a = camps[k]["a"]
        idx = np.flatnonzero(cd.e4_base & ~cd.keep)
        if len(idx) == 0:
            continue
        T = np.mean(np.column_stack([a[c] for c in C["temperature_sets"]["SYSTEM"]]), axis=1)
        P = np.mean(np.column_stack([a[c] for c in C["s4_pressure"]]), axis=1)
        out.append(pd.DataFrame({"campaign": k, "part_id": camps[k]["part_id"], "excel_row": cd.excel_row[idx],
                                 "file_row_index": idx, "elapsed_s": cd.t[idx], "I1_A": a["I1_A"][idx],
                                 "I2_A": a["I2_A"][idx], "I_tot_A": cd.I[idx], "h2_m3h": cd.y[idx],
                                 "psb_beta_I_m3h": beta * cd.I[idx], "psb_residual_m3h": cd.y[idx] - beta * cd.I[idx],
                                 "mean_temperature_C": T[idx], "mean_pressure_bar": P[idx],
                                 "excluded_by": cd.start_rule}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def start_end_profiles(camps, cds10, cds11, C, labels_, n_head=160, n_tail=30):
    import numpy as np, pandas as pd
    out = []
    for k in labels_:
        a = camps[k]["a"]
        cd, c0 = cds11[k], cds10[k]
        T = np.mean(np.column_stack([a[c] for c in C["temperature_sets"]["SYSTEM"]]), axis=1)
        P = np.mean(np.column_stack([a[c] for c in C["s4_pressure"]]), axis=1)
        for part, idx in (("start", np.arange(0, min(n_head, cd.n))), ("end", np.arange(max(0, cd.n - n_tail), cd.n))):
            out.append(pd.DataFrame({"campaign": k, "segment": part, "file_row_index": idx, "excel_row": cd.excel_row[idx],
                                     "elapsed_s": cd.t[idx], "I_tot_A": cd.I[idx], "h2_m3h": cd.y[idx],
                                     "mean_temperature_C": T[idx], "mean_pressure_bar": P[idx],
                                     "eligible_V10": c0.e4[idx], "eligible_V11": cd.e4[idx],
                                     "target_V10": np.isin(idx, c0.common), "target_V11": np.isin(idx, cd.common)}))
    return pd.concat(out, ignore_index=True)


def cut_time_interval(cds11, C, labels_):
    """For the elapsed-time rule: the interval of cut values that gives exactly the same populations (all campaigns)."""
    import numpy as np
    lo, hi, per = -np.inf, np.inf, {}
    cut = C["start_exclusion"]["cut_s"]
    for k in labels_:
        cd = cds11[k]
        t = cd.t[cd.e4_base]
        below, above = t[t < cut], t[t >= cut]
        per[k] = {"last_eligible_time_below_cut_s": float(below.max()) if len(below) else None,
                  "first_eligible_time_at_or_above_cut_s": float(above.min()) if len(above) else None}
        if len(below):
            lo = max(lo, float(below.max()))
        if len(above):
            hi = min(hi, float(above.min()))
    return {"rule": "elapsed time >= cut", "cut_s": cut, "admissible_open_lower_s": lo, "admissible_closed_upper_s": hi,
            "interpretation": "any cut c with lower < c <= upper yields identical populations for these campaigns; "
                              "100 s is the round value inside this interval (not fitted)", "per_campaign": per}


def dt_tolerance_interval(cd, target_count, C):
    """Range of the (unreported) sampling-consistency tolerance for which this campaign has exactly target_count
    common targets. Monotone in the tolerance, found by bisection over the observed step ratios. Non-binding."""
    import numpy as np
    t = cd.t
    d = np.diff(t)
    med = float(np.median(d[np.isfinite(d) & (d > 0)]))
    ratios = np.unique(np.abs(d[np.isfinite(d)] - med) / med)
    K = cd.K["direct"]

    def count(tol):
        run = chain_runs(cd.e4_hist, t, tol)
        return int(((run >= K) & cd.e4).sum())
    cand = np.r_[0.0, ratios]
    vals = {}

    def c_at(i):
        if i not in vals:
            vals[i] = count(cand[i] + 1e-12)
        return vals[i]
    hi_i = len(cand) - 1
    if c_at(hi_i) < target_count or c_at(0) > target_count:
        return {"target": target_count, "found": False, "count_at_0.25": count(C["dt_tolerance_frac"])}
    a_, b_ = 0, hi_i                     # smallest index with count >= target
    while a_ < b_:
        m = (a_ + b_) // 2
        if c_at(m) >= target_count:
            b_ = m
        else:
            a_ = m + 1
    first = a_
    a_, b_ = first, hi_i                 # smallest index with count > target
    if c_at(hi_i) == target_count:
        last_exc = None
    else:
        while a_ < b_:
            m = (a_ + b_) // 2
            if c_at(m) > target_count:
                b_ = m
            else:
                a_ = m + 1
        last_exc = a_
    ok = c_at(first) == target_count
    return {"target": target_count, "found": bool(ok),
            "tolerance_lower_inclusive": float(cand[first]) if ok else None,
            "tolerance_upper_exclusive": float(cand[last_exc]) if (ok and last_exc is not None) else None,
            "configured_tolerance": C["dt_tolerance_frac"], "count_at_configured": count(C["dt_tolerance_frac"]),
            "note": "consistency check of the unreported tolerance; not used to choose it"}


def y2018_identification_table(camps, cds11, labels, C, elig18, pub_table):
    """Published (Figure 10a) set versus rule-based eligibility for every 2018 part; unexplained cases are flagged."""
    import pandas as pd
    e = elig18.set_index("campaign")
    inpub = set(pub_table.loc[pub_table["status"] == "RESOLVED", "campaign"])
    rows = []
    for k in [k for k in labels if k.startswith("Y18_")]:
        r = e.loc[k] if k in e.index else None
        fam = family_of(camps[k]["rel_path"], C)
        el = bool(r["eligible"]) if r is not None else False
        note = ""
        if k in inpub and not el:
            note = "in published set but NOT eligible under our reading (inconsistency)"
        elif k not in inpub and el and fam in ("Manual", "High-current", "Pressure-control") and \
                camps[k]["date"] <= max(d for d, _ in C["y2018_published_set"]):
            note = "eligible under all four published criteria and inside the published date window, but absent " \
                   "from Figure 10(a): reason NOT VERIFIABLE"
        rows.append({"campaign": k, "date": camps[k]["date"], "family": fam, "rel_path": camps[k]["rel_path"],
                     "in_published_figure10a_set": k in inpub, "eligible_rule_based": el,
                     "restricted_pool_V10": bool(r["restricted_pool"]) if r is not None else False,
                     "model_eligible_rows_V11": int(cds11[k].e4.sum()) if k in cds11 else None,
                     "common_targets_V11": int(len(cds11[k].common)) if k in cds11 else None, "note": note})
    return pd.DataFrame(rows)


def fig10a_comparison(cds10_18, cds11_18, beta10, beta11, pub18, C):
    """Per-campaign deterministic PSB RMSE (V1.0 and V1.1 populations) versus the digitised Figure 10(a) markers."""
    import pandas as pd
    dig, rel = C["fig10a_psb_digitised"], C["fig10a_digitisation_rel"]
    rows = []
    for date, lab in pub18.items():
        v10 = _psb_rmse(cds10_18[lab], beta10)
        v11 = _psb_rmse(cds11_18[lab], beta11)
        d = dig.get(date)
        clipped = date in C["fig10a_clipped_at_axis"]
        def ok(v):
            if d is None or not math.isfinite(v):
                return None
            return (v <= d * (1 + rel)) if clipped else abs(v / d - 1) <= rel
        rows.append({"date": date, "campaign": lab, "fig10a_digitised_psb": d, "marker_clipped_at_axis": clipped,
                     "psb_V10_population": v10, "psb_V11_population": v11,
                     "dev_V10_pct": 100 * (v10 / d - 1) if d else None, "dev_V11_pct": 100 * (v11 / d - 1) if d else None,
                     "V10_within_digitisation": ok(v10), "V11_within_digitisation": ok(v11)})
    return pd.DataFrame(rows)


def deterministic_gate(r0, det_status: dict, tests, C, sel, forced: bool):
    """Training is allowed only when the population is identified and every deterministic anchor passes."""
    hard_ok = all(t["status"] in ("PASS", "WARN") for t in tests) and not any(t["status"] == "FAIL" for t in tests)
    reasons = []
    if not sel["identified"]:
        reasons.append("start-up population rule NOT identified by the count test")
    if r0["verdict"]["G1_POPULATION"] != "MATCHES_PUBLISHED_DESCRIPTORS":
        reasons.append("population descriptors (D1/D2/D3) not matched")
    for k, v in det_status.items():
        if v != "PASS":
            reasons.append(f"{k} = {v}")
    if not hard_ok:
        reasons.append("a hard software test failed")
    passed = not reasons
    return {"status": "PASS" if passed else "FAIL", "reasons": reasons, "policy": C["deterministic_gate"]["policy"],
            "forced_training": bool(forced and not passed),
            "training_allowed": passed or forced or C["deterministic_gate"]["policy"] == "always_train",
            "anchors_checked": det_status}


# =============================================================================
# 8. LSTM MODELS — PUBLISHED ARCHITECTURE, MATLAB-DEFAULT TRAINING (EMULATED IN PYTORCH)
# =============================================================================
def make_net(n_in: int, hidden: int, dropout: float):
    import torch

    class GuerreroLSTM(torch.nn.Module):
        """sequenceInputLayer -> lstmLayer(hidden, OutputMode='last') -> dropoutLayer -> fullyConnectedLayer(1)."""

        def __init__(self):
            super().__init__()
            self.lstm = torch.nn.LSTM(n_in, hidden, num_layers=1, batch_first=True)
            self.drop = torch.nn.Dropout(dropout)
            self.fc = torch.nn.Linear(hidden, 1)

        def forward(self, x):
            out, _ = self.lstm(x)
            return self.fc(self.drop(out[:, -1, :])).squeeze(-1)

    return GuerreroLSTM()


def matlab_init_(net, gen):
    """MATLAB R2026a defaults: input weights Glorot-uniform (fan-in = inputs, fan-out = 4*hidden), recurrent weights
    orthogonal (QR of a standard-normal matrix), bias 'unit-forget-gate' (forget gate 1, others 0); fully connected
    weights Glorot-uniform, bias 0. PyTorch gate order (i, f, g, o) equals MATLAB's (input, forget, cell, output)."""
    import torch
    with torch.no_grad():
        H = net.lstm.hidden_size
        nin = net.lstm.input_size
        a = math.sqrt(6.0 / (nin + 4 * H))
        net.lstm.weight_ih_l0.copy_((torch.rand(4 * H, nin, generator=gen) * 2 - 1) * a)
        Z = torch.randn(4 * H, H, generator=gen)
        Q, R = torch.linalg.qr(Z)
        Q = Q * torch.sign(torch.diagonal(R)).unsqueeze(0)
        net.lstm.weight_hh_l0.copy_(Q)
        net.lstm.bias_ih_l0.zero_()
        net.lstm.bias_hh_l0.zero_()
        net.lstm.bias_ih_l0[H:2 * H] = 1.0
        b = math.sqrt(6.0 / (H + 1))
        net.fc.weight.copy_((torch.rand(1, H, generator=gen) * 2 - 1) * b)
        net.fc.bias.zero_()


def _learnable_groups(net):
    """MATLAB learnables: InputWeights, RecurrentWeights, Bias (one vector = PyTorch b_ih + b_hh), FC Weights, FC Bias."""
    return [[net.lstm.weight_ih_l0], [net.lstm.weight_hh_l0], [net.lstm.bias_ih_l0, net.lstm.bias_hh_l0],
            [net.fc.weight], [net.fc.bias]]


def _l2_params(net):
    """L2 regularisation applies to weights only (MATLAB L2Factor 1 for weights, BiasL2Factor 0)."""
    return [net.lstm.weight_ih_l0, net.lstm.weight_hh_l0, net.fc.weight]


def clip_per_learnable_(net, threshold: float):
    """MATLAB GradientThresholdMethod 'l2norm': each learnable is rescaled separately if its L2 norm > threshold."""
    import torch
    for grp in _learnable_groups(net):
        gs = [p.grad for p in grp if p.grad is not None]
        if not gs:
            continue
        nrm = torch.sqrt(sum((g.detach() ** 2).sum() for g in gs))
        if float(nrm) > threshold:
            for g in gs:
                g.mul_(threshold / float(nrm))


def gather_windows(Xdev, ends_dev, K: int):
    """Windows ending at the given rows: rows (end-K+1 ... end). Only past and present rows are used (causal)."""
    import torch
    offs = torch.arange(-K + 1, 1, device=Xdev.device)
    return Xdev[ends_dev.unsqueeze(1) + offs.unsqueeze(0)]


def predict_windows(net, Xdev, ends_np, K: int, device, bs: int):
    import numpy as np, torch
    net.eval()
    out = []
    with torch.no_grad():
        for k in range(0, len(ends_np), bs):
            e = torch.as_tensor(ends_np[k:k + bs], device=device, dtype=torch.long)
            out.append(net(gather_windows(Xdev, e, K)).float().cpu().numpy())
    return np.concatenate(out).astype(float) if out else np.zeros(0)


def train_lstm(job: dict, Xdev, target_np, device, ckdir: Path, interrupt_after=None):
    """Train one LSTM exactly per the pre-registered specification. job keys: K, hidden, dropout, seed, ends (np),
    epochs, batch, lr, betas, eps, l2, grad_threshold, shuffle ('once' | 'every_epoch'), drop_last, response_scaling
    ('none' | 'zscore'), run_hash. A RESUME.pt is written after every epoch; FINAL.pt at the end; both carry the run
    hash and are refused if it differs (no reuse of incompatible checkpoints)."""
    import numpy as np, torch
    ckdir.mkdir(parents=True, exist_ok=True)
    final, resume = ckdir / "FINAL.pt", ckdir / "RESUME.pt"
    seed = int(job["seed"])
    ends = np.asarray(job["ends"], np.int64)
    tgt_tr = target_np[ends]
    if not np.isfinite(tgt_tr).all():
        raise StopRun(f"STOP: non-finite training target in {ckdir.name}")
    if job["response_scaling"] == "zscore":
        r_mu, r_sd = float(tgt_tr.mean()), float(tgt_tr.std(ddof=1) or 1.0)
    else:
        r_mu, r_sd = 0.0, 1.0
    torch.manual_seed(seed)
    if device.type == "cuda":
        torch.cuda.manual_seed_all(seed)
    gen = torch.Generator().manual_seed(seed)
    net = make_net(Xdev.shape[1], job["hidden"], job["dropout"])
    matlab_init_(net, gen)
    net = net.to(device)
    opt = torch.optim.Adam(net.parameters(), lr=job["lr"], betas=tuple(job["betas"]), eps=job["eps"], weight_decay=0.0)
    hist, ep0 = [], 0
    if final.is_file():
        s = torch.load(final, map_location="cpu", weights_only=True)
        if s.get("run_hash") != job["run_hash"]:
            raise StopRun(f"STOP: incompatible checkpoint {final} (different configuration or data). Use a new run "
                          f"folder or delete this checkpoint.")
        net.load_state_dict(s["net"])
        return net, s["hist"], (s["r_mu"], s["r_sd"]), True
    if resume.is_file():
        s = torch.load(resume, map_location="cpu", weights_only=True)
        if s.get("run_hash") != job["run_hash"]:
            raise StopRun(f"STOP: incompatible resume checkpoint {resume}.")
        net.load_state_dict(s["net"]); opt.load_state_dict(s["opt"])
        torch.set_rng_state(s["rng"])
        if device.type == "cuda" and s.get("cuda_rng") is not None:
            torch.cuda.set_rng_state(s["cuda_rng"])
        ep0, hist = int(s["epoch"]), list(s["hist"])
    n, B = len(ends), int(job["batch"])
    nb = n // B if job["drop_last"] else int(math.ceil(n / B))
    if nb == 0:
        raise StopRun(f"STOP: fewer training windows ({n}) than one mini-batch ({B}) in {ckdir.name}")
    perm_once = np.random.RandomState(seed % (2 ** 32)).permutation(n)
    tgt_dev = torch.as_tensor((target_np - r_mu) / r_sd, device=device, dtype=torch.float32)
    l2p = _l2_params(net)
    for ep in range(ep0, int(job["epochs"])):
        order = perm_once if job["shuffle"] == "once" else \
            np.random.RandomState((seed * 1009 + ep) % (2 ** 32)).permutation(n)
        e_dev = torch.as_tensor(ends[order], device=device, dtype=torch.long)
        net.train()
        tot = torch.zeros((), device=device)
        for b in range(nb):
            eb = e_dev[b * B:(b + 1) * B]
            xb = gather_windows(Xdev, eb, job["K"])
            yb = tgt_dev[eb]
            opt.zero_grad(set_to_none=True)
            loss = 0.5 * torch.mean((net(xb) - yb) ** 2)          # MATLAB regressionLayer: half-MSE
            loss.backward()
            if job["l2"] > 0:                                      # L2 term enters the gradient before clipping
                for p in l2p:
                    p.grad.add_(p.detach(), alpha=job["l2"])
            clip_per_learnable_(net, job["grad_threshold"])
            opt.step()
            tot += loss.detach() * len(eb)
        tl = float(tot) / (nb * B if job["drop_last"] else n)
        if not math.isfinite(tl):
            raise StopRun(f"STOP: non-finite training loss in {ckdir.name} (epoch {ep + 1})")
        hist.append({"epoch": ep + 1, "train_half_mse_scaled": tl})
        st = {"run_hash": job["run_hash"], "net": net.state_dict(), "opt": opt.state_dict(),
              "rng": torch.get_rng_state(), "cuda_rng": torch.cuda.get_rng_state() if device.type == "cuda" else None,
              "epoch": ep + 1, "hist": hist}
        torch.save(st, str(resume) + ".tmp")
        os.replace(str(resume) + ".tmp", resume)
        if interrupt_after is not None and ep + 1 == interrupt_after:
            raise _Interrupt()
    torch.save({"run_hash": job["run_hash"], "net": net.state_dict(), "hist": hist, "r_mu": r_mu, "r_sd": r_sd},
               str(final) + ".tmp")
    os.replace(str(final) + ".tmp", final)
    try:
        resume.unlink()
    except OSError:
        pass
    return net, hist, (r_mu, r_sd), False


def eval_hash(eval_ends: dict) -> str:
    import numpy as np
    h = hashlib.sha256()
    for k in sorted(eval_ends):
        h.update(k.encode()); h.update(np.ascontiguousarray(np.asarray(eval_ends[k], np.int64)).tobytes())
    return h.hexdigest()


def data_fingerprint(fs, tr_ends) -> str:
    """V1.1 checkpoint provenance: SHA-256 of the exact standardised predictor matrix, target, current, training window
    ends and fitted backbone of a fold. Any change of population or preprocessing changes the hash, so an incompatible
    checkpoint can never be reused (V1.0 hashed only the configuration)."""
    import numpy as np
    h = hashlib.sha256()
    for arr in (fs["X"], fs["y"], fs["I"], np.asarray(tr_ends, np.int64), fs["mu"], fs["sd"]):
        h.update(np.ascontiguousarray(arr).tobytes())
    h.update(json.dumps([float(fs["beta"]), float(fs["I_min"]), float(fs["I_max"]), TRAIN_CODE_VERSION]).encode())
    return h.hexdigest()


class _Interrupt(Exception):
    """Raised only by the self-test to simulate a crash after a given epoch."""


def run_model_job(job, fs, device, ckdir: Path, eval_ends: dict, C):
    """Train (or reuse) one model and predict the requested evaluation rows. Returns predictions in physical units
    (hybrid: beta*I + guard*residual; direct: y). Predictions are cached in PRED.npz with the run hash."""
    import numpy as np, torch
    pf = ckdir / "PRED.npz"
    eh = eval_hash(eval_ends)
    if pf.is_file():
        z = np.load(pf, allow_pickle=False)
        # V1.1: cached predictions are reused only for the SAME trained model AND the SAME evaluation rows
        if str(z["run_hash"]) == job["run_hash"] and "eval_hash" in z.files and str(z["eval_hash"]) == eh and \
                all(f"p__{k}" in z.files for k in eval_ends):
            return {k: z[f"p__{k}"] for k in eval_ends}, True, json.loads(str(z["hist"]))
    Xdev = torch.as_tensor(np.nan_to_num(fs["X"], nan=0.0), device=device)
    target = fs["y"] - fs["beta"] * fs["I"] if job["residual"] else fs["y"].copy()
    net, hist, (r_mu, r_sd), _ = train_lstm(job, Xdev, target, device, ckdir)
    preds = {}
    for k, ends in eval_ends.items():
        raw = predict_windows(net, Xdev, ends, job["K"], device, C["infer_batch"]) * r_sd + r_mu
        if job["residual"]:
            Ie = fs["I"][ends]
            raw = fs["beta"] * Ie + guard(Ie, fs["I_min"], fs["I_max"]) * raw
        preds[k] = raw
    tmp = ckdir / "PRED.tmp.npz"
    np.savez_compressed(tmp, run_hash=np.array(job["run_hash"]), eval_hash=np.array(eh),
                        hist=np.array(json.dumps(hist)), **{f"p__{k}": v for k, v in preds.items()})
    os.replace(tmp, pf)
    del Xdev
    if device.type == "cuda":
        torch.cuda.empty_cache()
    return preds, False, hist


# =============================================================================
# 9. METRICS AND DYNAMIC DESCRIPTORS (Guerrero Eqs. 9, 10, 12a-e)
# =============================================================================
def reg_metrics(y, p) -> dict:
    """RMSE, MAE, R2, nRMSE (% of the measured range of the subset), cumulative bias (%), mean error."""
    import numpy as np
    y = np.asarray(y, float); p = np.asarray(p, float)
    ok = np.isfinite(y) & np.isfinite(p)
    y, p = y[ok], p[ok]
    n = int(len(y))
    if n == 0:
        return {"n": 0, "rmse": float("nan"), "mae": float("nan"), "r2": float("nan"), "nrmse_pct": float("nan"),
                "bias_pct": float("nan"), "mean_error": float("nan")}
    e = p - y
    ss = float(np.sum((y - y.mean()) ** 2))
    rng_ = float(y.max() - y.min())
    sy = float(np.sum(y))
    return {"n": n, "rmse": float(np.sqrt(np.mean(e ** 2))), "mae": float(np.mean(np.abs(e))),
            "r2": float(1.0 - np.sum(e ** 2) / ss) if ss > 0 else float("nan"),
            "nrmse_pct": float(100.0 * np.sqrt(np.mean(e ** 2)) / rng_) if rng_ > 0 else float("nan"),
            "bias_pct": float(100.0 * (np.sum(p) - sy) / sy) if abs(sy) > 1e-12 else float("nan"),
            "mean_error": float(np.mean(e))}


def d60(t, I, window_s: float):
    """Causal rolling standard deviation (ddof=1) of total current over (t - 60 s, t] (Guerrero Eq. 9), computed on
    the rows with finite current and time, in time order. Returns an array aligned with the input rows."""
    import numpy as np
    t = np.asarray(t, float); I = np.asarray(I, float)
    out = np.full(len(t), np.nan)
    ok = np.isfinite(t) & np.isfinite(I)
    idx = np.flatnonzero(ok)
    if len(idx) == 0:
        return out
    order = idx[np.argsort(t[idx], kind="mergesort")]
    ts, xs = t[order], I[order]
    cs1 = np.r_[0.0, np.cumsum(xs)]
    cs2 = np.r_[0.0, np.cumsum(xs * xs)]
    lo = np.searchsorted(ts, ts - window_s, side="right")      # first index with t > t_i - 60
    hi = np.arange(len(ts)) + 1
    n = hi - lo
    s1 = cs1[hi] - cs1[lo]
    s2 = cs2[hi] - cs2[lo]
    with np.errstate(invalid="ignore", divide="ignore"):
        var = (s2 - s1 * s1 / n) / (n - 1)
    var = np.where(n >= 2, np.maximum(var, 0.0), np.nan)
    out[order] = np.sqrt(var)
    return out


def regime_classes(d, C):
    """Campaign-relative classes over the evaluated targets: Stable <= P50 < Moderate <= P90 < Dynamic."""
    import numpy as np
    d = np.asarray(d, float)
    cls = np.full(len(d), "", dtype=object)
    f = np.isfinite(d)
    if f.sum() < 3:
        return cls
    p50, p90 = np.percentile(d[f], C["dynamics"]["regime_pct"], method=C["quantile_method"])
    cls[f & (d <= p50)] = "stable"
    cls[f & (d > p50) & (d <= p90)] = "moderate"
    cls[f & (d > p90)] = "dynamic"
    return cls


def detect_transitions(t, I, C):
    """Dominant current transitions (Guerrero Section 2.6): |dI| > max(median + 20 MAD, P99.9) of the sample-to-
    sample increments, with a 300 s refractory interval. Returns the transition times (s)."""
    import numpy as np
    t = np.asarray(t, float); I = np.asarray(I, float)
    ok = np.isfinite(t[1:]) & np.isfinite(t[:-1]) & np.isfinite(I[1:]) & np.isfinite(I[:-1])
    d = np.abs(np.diff(I))
    tt = t[1:]
    d, tt = d[ok], tt[ok]
    if len(d) < 10:
        return np.zeros(0)
    med = float(np.median(d))
    mad = float(np.median(np.abs(d - med)))
    thr = max(med + C["dynamics"]["transition_mad_k"] * mad,
              float(np.percentile(d, C["dynamics"]["transition_pct"], method=C["quantile_method"])))
    cand = np.flatnonzero(d > thr)
    out, last = [], -np.inf
    for i in cand:
        if tt[i] - last >= C["dynamics"]["refractory_s"]:
            out.append(tt[i])
            last = tt[i]
    return np.asarray(out, float)


def interval_labels(t_targets, trans_times, C):
    """Elapsed time since the most recent preceding transition, binned 0-10, 10-30, 30-60, 60-120, >=120 s."""
    import numpy as np
    t_targets = np.asarray(t_targets, float)
    lab = np.full(len(t_targets), "", dtype=object)
    if len(trans_times) == 0:
        return lab
    j = np.searchsorted(trans_times, t_targets, side="right") - 1
    has = j >= 0
    el = np.where(has, t_targets - trans_times[np.clip(j, 0, None)], np.nan)
    edges = C["dynamics"]["intervals_s"]
    names = [f"{int(edges[i])}-{int(edges[i + 1])}s" for i in range(len(edges) - 1)] + [f">={int(edges[-1])}s"]
    for i in range(len(edges)):
        lo = edges[i]
        hi = edges[i + 1] if i + 1 < len(edges) else np.inf
        lab[has & (el >= lo) & (el < hi)] = names[i]
    return lab


def subset_masks(cd, idx, C):
    """Boolean masks over the evaluated rows idx (local campaign indices) for the published regimes."""
    import numpy as np
    d = d60(cd.t, cd.I, C["dynamics"]["d60_window_s"])[idx]
    cls = regime_classes(d, C)
    trans = detect_transitions(cd.t, cd.I, C)
    itl = interval_labels(cd.t[idx], trans, C)
    masks = {"overall": np.ones(len(idx), bool)}
    for c in ("stable", "moderate", "dynamic"):
        masks[c] = cls == c
    for lab in sorted(set(itl) - {""}):
        masks[f"after_transition_{lab}"] = itl == lab
    return masks, len(trans)


def macro_over(df, keys, value="rmse"):
    """Equal-weight mean over campaigns (Guerrero macro-averaging) for each group of keys."""
    return df.groupby(keys, dropna=False)[value].mean().reset_index()


# =============================================================================
# 10. EXPERIMENTS — LOEO (R1b), FULL FAMILY + PHOEBUS (R1c), LOCKED 2018 (R1d), ALT-1 DIAGNOSTIC
# =============================================================================
def spec_variant(C, variant: str) -> dict:
    s = copy.deepcopy(C["spec"])
    if variant == "alt1":
        for k in ("response_scaling", "shuffle", "l2"):
            s[k] = C["alt1"][k]
    return s


def make_job(C, spec, model, seed, K, run_hash, ends):
    m = spec["models"][model]
    return {"model": model, "K": int(K), "hidden": m["hidden"], "residual": m["residual"], "dropout": spec["dropout"],
            "seed": int(seed), "ends": ends, "epochs": spec["epochs"], "batch": spec["batch"], "lr": spec["lr"],
            "betas": spec["betas"], "eps": spec["eps"], "l2": spec["l2"], "grad_threshold": spec["grad_threshold"],
            "shuffle": spec["shuffle"], "drop_last": spec["drop_last"], "response_scaling": spec["response_scaling"],
            "run_hash": run_hash}


def assert_ends_in(fs, ends, labels, cds, what):
    """Leakage guard: every window end must lie inside the rows of the allowed campaigns."""
    import numpy as np
    ok = np.zeros(len(ends), bool)
    for k in labels:
        o = fs["offs"][k]
        ok |= (ends >= o) & (ends < o + cds[k].n)
    if not ok.all():
        raise StopRun(f"STOP (leakage guard): {int((~ok).sum())} {what} window ends fall outside {labels}.")


def causality_probe(job, fs, device, ckdir: Path, C) -> dict:
    """Hard software test on a TRAINED model: changing every predictor row AFTER the prediction time must leave the
    prediction unchanged (the model uses only past and present measurements)."""
    import numpy as np, torch
    s = torch.load(ckdir / "FINAL.pt", map_location="cpu", weights_only=True)
    net = make_net(fs["X"].shape[1], job["hidden"], job["dropout"])
    net.load_state_dict(s["net"])
    net = net.to(device)
    ends = np.asarray(job["probe_ends"], np.int64)[:16]
    X0 = np.nan_to_num(fs["X"], nan=0.0)
    X0d = torch.as_tensor(X0, device=device)
    p0 = np.array([predict_windows(net, X0d, ends[i:i + 1], job["K"], device, 1)[0] for i in range(len(ends))])
    future_unchanged, present_used = True, True
    for i, e in enumerate(ends):             # each prediction time separately (same batch shape): ALL later rows perturbed
        X1 = X0.copy()
        X1[e + 1:] += 1000.0
        p1 = predict_windows(net, torch.as_tensor(X1, device=device), ends[i:i + 1], job["K"], device, 4096)
        future_unchanged &= bool(p1[0] == p0[i])
        X2 = X0.copy()
        X2[e] += 1000.0
        p2 = predict_windows(net, torch.as_tensor(X2, device=device), ends[i:i + 1], job["K"], device, 4096)
        present_used &= bool(p2[0] != p0[i])
    return {"model": job["model"], "windows": int(len(ends)), "future_rows_perturbed_prediction_unchanged":
            future_unchanged, "present_row_perturbed_prediction_changed": present_used,
            "status": "PASS" if (future_unchanged and present_used) else "FAIL"}


def run_loeo(cds, C, decision, device, ck_root: Path, base_hash: str, variant: str, prog, tests: list):
    """4 leave-one-experiment-out folds x 5 seeds x {hybrid, direct}; PSB is deterministic per fold."""
    import numpy as np, pandas as pd
    cs = list(C["cs_campaigns"].keys())
    spec = spec_variant(C, variant)
    rows, preds, fold_info = [], {}, {}
    for k in cs:
        tr = [c for c in cs if c != k]
        fs = fold_setup(cds, tr, [k], decision, C)
        cd = cds[k]
        off = fs["offs"][k]
        common = cd.common
        masks, ntrans = subset_masks(cd, common, C)
        fold_info[k] = {"beta": fs["beta"], "I_min": fs["I_min"], "I_max": fs["I_max"], "n_train_rows": fs["n_train_rows"],
                        "n_common_targets": int(len(common)), "transitions_detected": int(ntrans),
                        "train_windows": {m: int(sum(len(cds[l].ends[m]) for l in tr)) for m in cd.K}}
        psb = fs["beta"] * cd.I[common]
        preds[(k, "PSB", None)] = psb
        for sub, m in masks.items():
            rows.append({"variant": variant, "fold_heldout": k, "seed": None, "model": "PSB", "subset": sub,
                         **reg_metrics(cd.y[common][m], psb[m])})
        for seed in spec["seeds"]:
            for model in ("hybrid", "direct"):
                K = cd.K[model]
                tr_ends = np.concatenate([fs["offs"][l] + cds[l].ends[model] for l in tr]).astype(np.int64)
                assert_ends_in(fs, tr_ends, tr, cds, "training")
                ev = {"common": (off + common).astype(np.int64)}
                assert_ends_in(fs, ev["common"], [k], cds, "evaluation")
                rh = sha256_text(json.dumps([base_hash, variant, "LOEO", k, model, seed, spec, TRAIN_CODE_VERSION,
                                             data_fingerprint(fs, tr_ends)], sort_keys=True))
                job = make_job(C, spec, model, seed, K, rh, tr_ends)
                ckdir = ck_root / f"{variant}_LOEO_{k}_{model}_{seed}"
                t0 = time.time()
                p, reused, hist = run_model_job(job, fs, device, ckdir, ev, C)
                prog.tick(time.time() - t0, f"{variant} LOEO held-out {k} {model} seed {seed}", reused)
                if not any(t["name"].startswith(f"causality_probe_{model}") for t in tests) and \
                        (ckdir / "FINAL.pt").is_file():
                    job["probe_ends"] = ev["common"][:: max(1, len(ev["common"]) // 64)][:64]
                    pr = causality_probe(job, fs, device, ckdir, C)
                    tests.append({"name": f"causality_probe_{model}", "status": pr["status"], "detail": json.dumps(pr)})
                pc = p["common"]
                preds[(k, model, seed)] = pc
                for sub, m in masks.items():
                    rows.append({"variant": variant, "fold_heldout": k, "seed": seed, "model": model, "subset": sub,
                                 **reg_metrics(cd.y[common][m], pc[m])})
    return pd.DataFrame(rows), preds, fold_info


def _seed_key(series):
    """Seed label that is identical under pandas 2.x and 3.x (NaN seed = deterministic model -> "-1")."""
    import pandas as pd
    return pd.to_numeric(series, errors="coerce").fillna(-1).astype("int64").astype(str)


def summarise_seeded(tab, keys_extra=("subset",)):
    """Per seed: macro over campaigns; then mean and SD over seeds (Guerrero Section 2.8)."""
    t = tab.copy()
    t["seed_key"] = _seed_key(t["seed"])
    per_seed = t.groupby(["variant", "model", *keys_extra, "seed_key"], dropna=False)["rmse"].mean().reset_index()
    agg = per_seed.groupby(["variant", "model", *keys_extra], dropna=False)["rmse"].agg(["mean", "std", "count"]) \
        .reset_index().rename(columns={"mean": "macro_rmse_mean", "std": "macro_rmse_sd_over_seeds",
                                       "count": "n_seeds"})
    return agg, per_seed


def paired_fold_seed(tab):
    t = tab[(tab["subset"] == "overall") & tab["model"].isin(["hybrid", "direct"])]
    w = t.pivot_table(index=["variant", "fold_heldout", "seed"], columns="model", values="rmse").reset_index()
    w["hybrid_better"] = w["hybrid"] < w["direct"]
    w["reduction_pct"] = 100.0 * (1.0 - w["hybrid"] / w["direct"])
    return w


def run_full_family(cds, C, decision, device, ck_root: Path, base_hash: str, transfer_labels, prog):
    """Train on all four Current-Step campaigns (5 seeds x 2 models) and predict the transfer campaigns."""
    import numpy as np
    cs = list(C["cs_campaigns"].keys())
    spec = spec_variant(C, "primary")
    fs = fold_setup(cds, cs, transfer_labels, decision, C)
    out = {}
    for lab in transfer_labels:
        out[(lab, "PSB", None)] = fs["beta"] * cds[lab].I[cds[lab].common]
    for seed in spec["seeds"]:
        for model in ("hybrid", "direct"):
            K = cds[cs[0]].K[model]
            tr_ends = np.concatenate([fs["offs"][l] + cds[l].ends[model] for l in cs]).astype(np.int64)
            assert_ends_in(fs, tr_ends, cs, cds, "training")
            ev = {lab: (fs["offs"][lab] + cds[lab].common).astype(np.int64) for lab in transfer_labels
                  if len(cds[lab].common)}
            rh = sha256_text(json.dumps([base_hash, "primary", "FULL", model, seed, spec, sorted(transfer_labels),
                                         TRAIN_CODE_VERSION, data_fingerprint(fs, tr_ends)], sort_keys=True))
            job = make_job(C, spec, model, seed, K, rh, tr_ends)
            ckdir = ck_root / f"primary_FULL_{model}_{seed}"
            t0 = time.time()
            p, reused, _ = run_model_job(job, fs, device, ckdir, ev, C)
            prog.tick(time.time() - t0, f"full-family {model} seed {seed}", reused)
            for lab in transfer_labels:
                out[(lab, model, seed)] = p.get(lab, np.zeros(0))
    return out, {"beta": fs["beta"], "beta_E4": fs["beta_E4"], "beta_E1": fs["beta_E1"], "I_min": fs["I_min"],
                 "I_max": fs["I_max"], "n_train_rows": fs["n_train_rows"]}


def phoebus_analysis(cds, C, preds, full_info):
    import pandas as pd
    rule = C["phoebus_rule"]
    ident, rows = [], []
    for lab in C["phoebus_candidates"]:
        cd = cds[lab]
        I = cd.I[cd.common]
        n_c = int(len(cd.common))
        n_ood = int((I > full_info["I_max"]).sum())
        ok_c = abs(n_c - rule["common_targets"]) <= rule["tol_common_frac"] * rule["common_targets"]
        ok_o = abs(n_ood - rule["ood_targets"]) <= rule["tol_ood_frac"] * rule["ood_targets"]
        ident.append({"candidate": lab, "part_id": cd.part_id, "date": cd.date, "common_targets": n_c,
                      "published_common_targets": rule["common_targets"], "ood_targets_above_I_max": n_ood,
                      "published_ood_targets": rule["ood_targets"], "common_ok": ok_c, "ood_ok": ok_o,
                      "rows": cd.n, "E4_rows": int(cd.e4.sum()),
                      "R2_lenient_hybrid_window_ends": int(len(cd.ends_r2["hybrid"]))})
    idf = pd.DataFrame(ident)
    passing = idf[idf["common_ok"] & idf["ood_ok"]]["candidate"].tolist()
    identified = passing[0] if len(passing) == 1 else None
    for lab in C["phoebus_candidates"]:
        cd = cds[lab]
        if len(cd.common) == 0:
            continue
        idx = cd.common
        y, I = cd.y[idx], cd.I[idx]
        masks, _ = subset_masks(cd, idx, C)
        sub = {"overall": masks["overall"], "current_supported": (I >= full_info["I_min"]) & (I <= full_info["I_max"]),
               "high_current_OOD": I > full_info["I_max"], "below_support": I < full_info["I_min"],
               "dynamic": masks["dynamic"]}
        for (l2, model, seed), p in preds.items():
            if l2 != lab:
                continue
            for s, m in sub.items():
                rows.append({"campaign": lab, "identified_as_published_PHOEBUS": lab == identified, "model": model,
                             "seed": seed, "subset": s, **reg_metrics(y[m], p[m])})
    return idf, identified, pd.DataFrame(rows)


def family_of(rel_path: str, C):
    low = rel_path.lower().replace(" ", "")
    for key, fam in C["t2018"]["families"]:
        if key.replace(" ", "") in low:
            return fam
    return "Other"


def eligibility_2018(camps, cds, labels, C, decision):
    """Guerrero Section 2.7 eligibility: complete S4 + target available, recognised target unit, median sampling
    interval consistent with 2 s, >= 300 operating observations above 5 A."""
    import numpy as np, pandas as pd
    cols = s4_columns(C, decision["temp_set"], decision["water_set"])
    rows = []
    lo, hi = C["t2018"]["median_dt_range_s"]
    for lab in labels:
        cp, cd = camps[lab], cds[lab]
        a = cp["a"]
        avail = all(np.isfinite(a[c]).any() for c in cols) and np.isfinite(a["yV2"]).any()
        unit_ok = cp["c_u"] is not None
        dt_ok = math.isfinite(cp["median_dt"]) and lo <= cp["median_dt"] <= hi
        n_op = int(cd.e4.sum())
        fam = family_of(cp["rel_path"], C)
        folder_named = "/_LONGPATH/" not in "/" + cp["rel_path"]
        restricted = folder_named and fam in ("Manual", "High-current", "Pressure-control") and cp["date"] <= "2018-04-30"
        rows.append({"campaign": lab, "part_id": cp["part_id"], "date": cp["date"], "rel_path": cp["rel_path"],
                     "family": fam, "s4_and_target_available": avail, "recorded_unit": cp["unit_label"],
                     "unit_recognised": unit_ok, "v2_unit_status": cp["v2_unit_status"],
                     "median_dt_s": cp["median_dt"], "dt_consistent_2s": dt_ok, "operating_rows_E4": n_op,
                     "enough_rows": n_op >= C["t2018"]["min_rows_above_5A"],
                     "eligible": bool(avail and unit_ok and dt_ok and n_op >= C["t2018"]["min_rows_above_5A"]),
                     "restricted_pool": restricted, "common_targets": int(len(cd.common))})
    return pd.DataFrame(rows)


def t2018_metrics(cds, elig, preds, published_labels=()):
    """Per campaign and seed. Campaigns of the published Figure 10(a) set are always included (flagged), the
    rule-based eligible campaigns are the sensitivity sets."""
    import pandas as pd
    rows = []
    pub = set(published_labels)
    for _, r in elig[elig["eligible"] | elig["campaign"].isin(pub)].iterrows():
        lab = r["campaign"]
        cd = cds[lab]
        if len(cd.common) == 0:
            continue
        y = cd.y[cd.common]
        for (l2, model, seed), p in preds.items():
            if l2 == lab:
                rows.append({"campaign": lab, "family": r["family"], "restricted_pool": r["restricted_pool"],
                             "published_set": lab in pub, "eligible_rule_based": bool(r["eligible"]),
                             "model": model, "seed": seed, **reg_metrics(y, p)})
    return pd.DataFrame(rows)


def macro_2018(m18, pool_col=None):
    """Per seed macro over campaigns, then mean over seeds (PSB deterministic)."""
    import pandas as pd
    if m18.empty:
        return pd.DataFrame(columns=["scope", "model", "macro_rmse_mean", "macro_rmse_sd_over_seeds", "campaigns"])
    out = []
    scopes = []
    if "published_set" in m18.columns:
        pubset = m18[m18["published_set"]]
        scopes += [("published_figure10a_set", pubset)]
        scopes += [(f"published_set_family:{f}", g) for f, g in pubset.groupby("family")]
    rb = m18[m18["eligible_rule_based"]] if "eligible_rule_based" in m18.columns else m18
    scopes += [("all_eligible_rule_based", rb)]
    scopes += [(f"family:{f}", g) for f, g in rb.groupby("family")]
    scopes += [("restricted_pool", rb[rb["restricted_pool"]])]
    for name, g in scopes:
        if g.empty:
            continue
        for model, gm in g.groupby("model"):
            per_seed = gm.assign(seed_key=_seed_key(gm["seed"])).groupby("seed_key")["rmse"].mean()
            out.append({"scope": name, "model": model, "macro_rmse_mean": float(per_seed.mean()),
                        "macro_rmse_sd_over_seeds": float(per_seed.std(ddof=1)) if len(per_seed) > 1 else float("nan"),
                        "campaigns": int(gm["campaign"].nunique())})
    return pd.DataFrame(out)
# =============================================================================
# 11. ANCHORS, VERDICT LABELS, V1.0 / V1.1 / PUBLISHED COMPARISON, SPECIFICATION FROZEN FOR S15B-G2
# =============================================================================
def _rel_status(rep, pub, rel_tol):
    if rep is None or not isinstance(rep, (int, float)) or not math.isfinite(rep):
        return "FAIL"
    return "PASS" if abs(rep - pub) <= rel_tol * abs(pub) else "FAIL"


def compile_anchors(C, r0, det, detx, seeded=None, paired=None, ph_metrics=None, m18_macro=None):
    """All anchors. Deterministic anchors (D*) are available before training; stochastic anchors (S*) are NOT_RUN when
    the deterministic gate stopped the run. Tolerances are the pre-registered V1.0 tolerances (unchanged)."""
    import pandas as pd
    pub, tol = C["published"], C["tolerances"]
    A = []

    def add(aid, desc, published, reproduced, tolerance, status, kind, binding=True, note="", role=""):
        A.append({"anchor": aid, "description": desc, "published": published, "reproduced": reproduced,
                  "tolerance": tolerance, "status": status, "kind": kind, "binding": binding, "note": note,
                  "role_in_v11_rule_identification": role})
    sel = r0["selected"]
    comp = r0["tablea_comparison"]
    for k in C["cs_campaigns"]:
        n, p_ = int(sel[f"N_{k}"]), int(pub["N"][k])
        add(f"D1_{k}", f"Model-eligible observations {k}", p_, n, f"<= max({tol['N_abs']}, {tol['N_rel_pass']:.1%})",
            sel[f"N_{k}_status"], "deterministic", note="exact" if n == p_ else f"difference {n - p_:+d}",
            role=ANCHOR_ROLES["D1_counts"])
    for var in TABLEA_VARS:
        g = comp[comp["variable"] == var]
        worst = float((g["abs_difference"].abs() / g["tolerance"]).max()) if len(g) else float("nan")
        add(f"D2_{var}", f"Table A1/A2 {var} (5 statistics x 4 campaigns)", "Tables A1/A2", round(worst, 3),
            "worst |diff|/tolerance <= 1", sel[f"D2_{var}"], "deterministic",
            note=f"reproduced = worst |difference|/tolerance; cells rounding exactly to the published value: "
                 f"{int(g['rounds_to_published'].sum())}/{len(g)}", role=ANCHOR_ROLES["D2_tableA"])
    gd = r0["guard"]
    add("D3_guard_Imax", "Guard upper current limit, full CS family (A)", pub["guard_I_max_A"], gd["I_max_A"],
        f"+/-{tol['guard_abs_A']} A", gd["status"], "deterministic")
    bp = det["beta_population_adopted"]
    add("D4_beta_full", f"PSB beta_I full family ({bp} rows) and fold range", pub["beta_full"],
        det["full"][f"beta_{bp}"], f"+/-{tol['beta_abs']} (full and fold range "
                                   f"{pub['beta_fold_range'][0]}-{pub['beta_fold_range'][1]})",
        det[f"D4_beta_{bp}"], "deterministic", role=ANCHOR_ROLES["D4_beta"],
        note="fold values: " + ", ".join(f"{k} {v[f'beta_{bp}']:.6f}" for k, v in det["folds"].items()))
    v5 = det["macro_rmse"].get("PSB|common_targets", float("nan"))
    v5r = det["macro_rmse"].get("PSB|E4_rows", float("nan"))
    lo, hi = pub["psb_loeo_rmse_derived_interval"]
    add("D5_PSB_LOEO", "PSB LOEO macro RMSE on common targets (m3/h)", round(pub["psb_loeo_rmse_derived"], 4), v5,
        f"+/-{tol['deterministic_rmse_rel']:.0%}", _rel_status(v5, pub["psb_loeo_rmse_derived"],
                                                              tol["deterministic_rmse_rel"]), "deterministic",
        note=f"published value derived as 0.547/2.05 (rounding interval {lo:.4f}-{hi:.4f}; common targets inside: "
             f"{lo <= v5 <= hi}); PSB on its own eligible rows = {v5r:.4f}")
    for mname, key in (("MLR_S1", "mlr_s1_rmse"), ("MLR_S4", "mlr_s4_rmse")):
        pop = "E1_rows" if mname == "MLR_S1" else "E4_rows"
        v = det["macro_rmse"].get(f"{mname}|{pop}", float("nan"))
        vc = det["macro_rmse"].get(f"{mname}|common_targets", float("nan"))
        add(f"D6_{mname}", f"{mname} LOEO macro RMSE on its own eligible rows (m3/h)", pub[key], v,
            f"+/-{tol['deterministic_rmse_rel']:.0%}", _rel_status(v, pub[key], tol["deterministic_rmse_rel"]),
            "deterministic", note=f"diagnostic: on temporal common targets {vc:.4f}", role=ANCHOR_ROLES["D6_mlr"])
    ph_id = detx.get("ph_id")
    add("D7_PHOEBUS_identification", "PHOEBUS campaign identified by the count rule",
        f"{pub['phoebus_common']} common / {pub['phoebus_ood']} OOD targets",
        (f"{ph_id} ({detx['ph_counts'][ph_id][0]} common / {detx['ph_counts'][ph_id][1]} OOD)" if ph_id
         else "NOT_IDENTIFIED"),
        "exactly one candidate within +/-1 % / +/-2 %", "PASS" if ph_id else "FAIL", "deterministic",
        role=ANCHOR_ROLES["D7_phoebus_common"],
        note=("exact" if ph_id and tuple(detx["ph_counts"][ph_id]) == (pub["phoebus_common"], pub["phoebus_ood"])
              else ""))
    if ph_id:
        v = detx["psb_ood"]
        add("D8_PSB_PHOEBUS_OOD", "PSB (= PSB-ResLSTM-G under the guard) RMSE, PHOEBUS high-current OOD (m3/h)",
            pub["psb_phoebus_ood_rmse"], v, f"+/-{tol['deterministic_rmse_rel']:.0%}",
            _rel_status(v, pub["psb_phoebus_ood_rmse"], tol["deterministic_rmse_rel"]), "deterministic",
            role=ANCHOR_ROLES["D8_psb_ood"],
            note="Guerrero report 0.237 for PSB-ResLSTM-G; the guard makes it identical to PSB above I_max")
    else:
        add("D8_PSB_PHOEBUS_OOD", "PSB RMSE, PHOEBUS OOD subset", pub["psb_phoebus_ood_rmse"], None, "-",
            "FAIL", "deterministic", note="PHOEBUS not identified", role=ANCHOR_ROLES["D8_psb_ood"])
    v9 = detx.get("psb_2018_published", float("nan"))
    st9 = _rel_status(v9, pub["t2018"]["psb"], tol["deterministic_rmse_rel"]) \
        if detx.get("y18_set_status") == "IDENTIFIED_FROM_FIGURE_10A_LABELS" else "FAIL"
    add("D9_PSB_2018", "PSB locked-2018 macro RMSE, the 11 campaigns of Figure 10(a) (m3/h)", pub["t2018"]["psb"], v9,
        f"+/-{tol['deterministic_rmse_rel']:.0%}", st9, "deterministic", role=ANCHOR_ROLES["D9_psb_2018"],
        note=f"campaign set {detx.get('y18_set_status')}; V2 Faraday-verified target; binding from V1.1 "
             f"(stricter than V1.0, where it was reported only); rule-based 35-campaign value "
             f"{detx.get('psb_2018_rule_based', float('nan')):.4f} reported as sensitivity")

    trained = seeded is not None and len(seeded) > 0

    def sval(model, subset):
        g = seeded[(seeded["variant"] == "primary") & (seeded["model"] == model) & (seeded["subset"] == subset)]
        return (float(g["macro_rmse_mean"].iloc[0]), float(g["macro_rmse_sd_over_seeds"].iloc[0])) if len(g) else \
            (float("nan"), float("nan"))
    if not trained:
        for aid, desc in (("S1_hybrid_LOEO", "PSB-ResLSTM-G LOEO macro RMSE"), ("S2_direct_LOEO", "Direct LSTM-S4 LOEO"),
                          ("S3_hybrid_dynamic", "PSB-ResLSTM-G dynamic regime"), ("S4_pairs", "Fold-seed pairs"),
                          ("S5_transition_0_10s", "0-10 s after transitions")):
            add(aid, desc, "", None, "", "NOT_RUN", "stochastic", note="deterministic gate stopped the run before training")
        return pd.DataFrame(A)
    h, hsd = sval("hybrid", "overall")
    d, dsd = sval("direct", "overall")
    hd, _ = sval("hybrid", "dynamic")
    add("S1_hybrid_LOEO", "PSB-ResLSTM-G LOEO macro RMSE, mean over 5 seeds (m3/h)", pub["hybrid_loeo_rmse"], h,
        f"+/-{tol['hybrid_rmse_rel']:.0%}", _rel_status(h, pub["hybrid_loeo_rmse"], tol["hybrid_rmse_rel"]),
        "stochastic", note=f"SD over seeds {hsd:.4f}")
    add("S2_direct_LOEO", "Direct LSTM-S4 LOEO macro RMSE, mean over 5 seeds (m3/h)", pub["direct_loeo_rmse"], d,
        f"+/-{tol['direct_rmse_rel']:.0%}", _rel_status(d, pub["direct_loeo_rmse"], tol["direct_rmse_rel"]),
        "stochastic", note=f"SD over seeds {dsd:.4f}")
    add("S3_hybrid_dynamic", "PSB-ResLSTM-G dynamic-regime macro RMSE (m3/h)", pub["hybrid_dynamic_rmse"], hd,
        f"+/-{tol['dynamic_rmse_rel']:.0%}", _rel_status(hd, pub["hybrid_dynamic_rmse"], tol["dynamic_rmse_rel"]),
        "stochastic")
    pp = paired[paired["variant"] == "primary"]
    nb = int(pp["hybrid_better"].sum())
    add("S4_pairs", "Fold-seed pairs with hybrid RMSE < Direct RMSE", f"{pub['pairs_hybrid_better']}/{pub['pairs_total']}",
        f"{nb}/{len(pp)}", f">= {tol['pairs_min']}/20", "PASS" if nb >= tol["pairs_min"] else "FAIL", "stochastic",
        note=f"mean pairwise reduction {pp['reduction_pct'].mean():.1f} % (published {pub['mean_pairwise_reduction_pct']} %)")
    t010h, _ = sval("hybrid", "after_transition_0-10s")
    t010d, _ = sval("direct", "after_transition_0-10s")
    add("S5_transition_0_10s", "0-10 s after transitions: Direct < hybrid (direction)",
        f"Direct {pub['transition_0_10']['direct']} < hybrid {pub['transition_0_10']['hybrid']}",
        f"Direct {t010d:.3f} vs hybrid {t010h:.3f}", "direction reproduced",
        "PASS" if (math.isfinite(t010d) and math.isfinite(t010h) and t010d < t010h) else "FAIL", "stochastic")
    if ph_id and ph_metrics is not None and len(ph_metrics):
        def pv(model, subset):
            g = ph_metrics[(ph_metrics["campaign"] == ph_id) & (ph_metrics["model"] == model) &
                           (ph_metrics["subset"] == subset)]
            return float(g["rmse"].mean()) if len(g) else float("nan")
        ph_h, ph_d, ph_od = pv("hybrid", "overall"), pv("direct", "overall"), pv("direct", "high_current_OOD")
        s6 = (_rel_status(ph_h, pub["phoebus_hybrid"], tol["phoebus_hybrid_rel"]) == "PASS" and
              _rel_status(ph_d, pub["phoebus_direct"], tol["phoebus_direct_rel"]) == "PASS" and ph_h < ph_d)
        add("S6_PHOEBUS", "PHOEBUS overall RMSE hybrid / Direct, mean over seeds (m3/h)",
            f"{pub['phoebus_hybrid']} / {pub['phoebus_direct']}", f"{ph_h:.3f} / {ph_d:.3f}",
            f"+/-{tol['phoebus_hybrid_rel']:.0%} / +/-{tol['phoebus_direct_rel']:.0%}, hybrid < Direct",
            "PASS" if s6 else "FAIL", "stochastic", binding=False)
        add("S7_PHOEBUS_OOD_direct", "PHOEBUS OOD Direct RMSE (m3/h)", pub["phoebus_ood_direct"], ph_od,
            f"+/-{tol['phoebus_ood_direct_rel']:.0%}",
            _rel_status(ph_od, pub["phoebus_ood_direct"], tol["phoebus_ood_direct_rel"]), "stochastic", binding=False)
    if m18_macro is not None and len(m18_macro):
        g = m18_macro[m18_macro["scope"] == "published_figure10a_set"].set_index("model")["macro_rmse_mean"].to_dict()
        if all(k in g for k in ("PSB", "hybrid", "direct")):
            ok = g["PSB"] < g["hybrid"] < g["direct"]
            add("S8_2018_ordering", "Locked 2018 ordering PSB < hybrid < Direct (Figure 10a set)", "0.547 < 1.344 < 3.257",
                f"{g['PSB']:.3f} / {g['hybrid']:.3f} / {g['direct']:.3f}", "ordering", "PASS" if ok else "FAIL",
                "stochastic", binding=False)
            add("S9_2018_values", "Locked 2018 macro RMSE hybrid / Direct (Figure 10a set; reported)",
                f"{pub['t2018']['hybrid']} / {pub['t2018']['direct']}", f"{g['hybrid']:.3f} / {g['direct']:.3f}",
                "reported only (no pre-registered tolerance)", "REPORTED", "stochastic", binding=False)
    return pd.DataFrame(A)


def labels_from(anchors, r0, tests, sel, gate, y18_status):
    a = anchors.set_index("anchor")["status"].to_dict()
    det_ids = ["D4_beta_full", "D5_PSB_LOEO", "D6_MLR_S1", "D6_MLR_S4", "D7_PHOEBUS_identification",
               "D8_PSB_PHOEBUS_OOD", "D9_PSB_2018"]
    g1_det = "REPRODUCED_WITHIN_TOLERANCE" if all(a.get(i) == "PASS" for i in det_ids) else "NOT_REPRODUCED"
    s_ids = ["S1_hybrid_LOEO", "S2_direct_LOEO", "S3_hybrid_dynamic", "S4_pairs", "S5_transition_0_10s"]
    if any(a.get(i) == "NOT_RUN" for i in s_ids):
        g1_sto = "NOT_RUN"
    else:
        npass = sum(a.get(i) == "PASS" for i in s_ids)
        g1_sto = "CONSISTENT" if npass == len(s_ids) else ("PARTIALLY_CONSISTENT" if npass >= 3 else "NOT_CONSISTENT")
    hard_ok = not any(t["status"] == "FAIL" for t in tests)
    g1_pop = r0["verdict"]["G1_POPULATION"]
    transfer = {"PHOEBUS": "IDENTIFIED_BY_COUNT_RULE" if a.get("D7_PHOEBUS_identification") == "PASS" else "NOT_IDENTIFIED",
                "PHOEBUS_S6": a.get("S6_PHOEBUS", "NOT_AVAILABLE"),
                "PHOEBUS_S7": a.get("S7_PHOEBUS_OOD_direct", "NOT_AVAILABLE"),
                "Y2018_campaign_set": y18_status,
                "Y2018_candidate_pool_of_14": "NOT_VERIFIABLE (composition and the absence of eligible files such as "
                                              "2018-03-06 are not explained in the paper)",
                "Y2018_ordering": a.get("S8_2018_ordering", "NOT_AVAILABLE")}
    forced = bool(gate.get("forced_training"))
    g2 = ("ELIGIBLE_PENDING_INDEPENDENT_REVIEW" if (g1_pop == "MATCHES_PUBLISHED_DESCRIPTORS" and
                                                    g1_det == "REPRODUCED_WITHIN_TOLERANCE" and
                                                    g1_sto in ("CONSISTENT", "PARTIALLY_CONSISTENT") and hard_ok
                                                    and not forced) else "NOT_ELIGIBLE")
    wording = ("independent PyTorch reimplementation; " +
               ("published population descriptors matched (counts exact; not a row-level identity proof); "
                if g1_pop == "MATCHES_PUBLISHED_DESCRIPTORS" else "published population descriptors NOT matched; ") +
               ("deterministic components reproduced within pre-registered tolerances; "
                if g1_det == "REPRODUCED_WITHIN_TOLERANCE" else "deterministic components NOT reproduced; ") +
               {"CONSISTENT": "stochastic results consistent with the published values within pre-registered tolerances",
                "PARTIALLY_CONSISTENT": "stochastic results only partially consistent with the published values",
                "NOT_CONSISTENT": "stochastic results NOT consistent with the published values",
                "NOT_RUN": "stochastic models not retrained (deterministic gate)"}[g1_sto])
    return {"G1_POPULATION": g1_pop, "G1_DETERMINISTIC": g1_det, "G1_STOCHASTIC": g1_sto, "G1_TRANSFER": transfer,
            "PROTOCOL_IDENTIFICATION": {"start_rule": sel["adopted"], "status": sel["status"],
                                        "count_equivalent_aliases": sel["aliases"], "mechanism": sel["mechanism_note"],
                                        "disclosure": "rule formulated after V1.0 (post hoc); confirmed by anchors not "
                                                      "used to formulate it"},
            "ROW_LEVEL_IDENTITY": "NOT_VERIFIABLE (authors' row lists unavailable)",
            "DETERMINISTIC_GATE": gate["status"] + (" (training FORCED by the user)" if forced else ""),
            "HARD_TESTS": "PASS" if hard_ok else "FAIL", "G2_GATE": g2, "wording": wording,
            "never_claimed": "exact (row-by-row or numerical) reproduction of Guerrero's MATLAB results"}


def v10_v11_comparison(C, v10, v11):
    """Published vs V1.0 (reviewed baseline) vs V1.1, item by item (absolute deviation from the published value)."""
    import pandas as pd
    pub = C["published"]
    items = []

    def add(item, p_, a10, a11, note=""):
        def dev(v):
            try:
                return 100.0 * (float(v) / float(p_) - 1.0) if float(p_) != 0 else None
            except (TypeError, ValueError):
                return None
        d10, d11 = dev(a10), dev(a11)
        closer = None
        if d10 is not None and d11 is not None and all(map(math.isfinite, (d10, d11))):
            closer = "V1.1 closer" if abs(d11) < abs(d10) - 1e-9 else ("V1.0 closer" if abs(d10) < abs(d11) - 1e-9
                                                                     else "equal")
        items.append({"item": item, "published": p_, "V1_0": a10, "V1_1": a11, "dev_V1_0_pct": d10,
                      "dev_V1_1_pct": d11, "closer_to_published": closer, "note": note})
    for k in C["cs_campaigns"]:
        add(f"N {k}", pub["N"][k], v10["N"][k], v11.get("N", {}).get(k))
    add("PHOEBUS common targets", pub["phoebus_common"], v10["phoebus_common"], v11.get("phoebus_common"))
    add("PHOEBUS OOD targets", pub["phoebus_ood"], v10["phoebus_ood"], v11.get("phoebus_ood"))
    add("Table A cells rounding exactly", "120/120", v10["tableA_cells_rounding_exact"], v11.get("tableA_exact"))
    add("guard I_max (A)", pub["guard_I_max_A"], v10["guard_I_max_A"], v11.get("guard_I_max_A"))
    add("beta_I full family", pub["beta_full"], v10["beta_full"], v11.get("beta_full"))
    add("beta_I fold minimum", pub["beta_fold_range"][0], min(v10["beta_folds"].values()), v11.get("beta_fold_min"))
    add("beta_I fold maximum", pub["beta_fold_range"][1], max(v10["beta_folds"].values()), v11.get("beta_fold_max"))
    add("PSB LOEO (common targets)", round(pub["psb_loeo_rmse_derived"], 4), v10["psb_loeo_common"],
        v11.get("psb_loeo_common"), "published value derived (0.547/2.05)")
    add("PSB LOEO (own eligible rows)", round(pub["psb_loeo_rmse_derived"], 4), v10["psb_loeo_rows"],
        v11.get("psb_loeo_rows"), "diagnostic population")
    add("MLR-S1 LOEO", pub["mlr_s1_rmse"], v10["mlr_s1_rows"], v11.get("mlr_s1_rows"))
    add("MLR-S4 LOEO", pub["mlr_s4_rmse"], v10["mlr_s4_rows"], v11.get("mlr_s4_rows"))
    add("PSB PHOEBUS OOD", pub["psb_phoebus_ood_rmse"], v10["psb_phoebus_ood"], v11.get("psb_phoebus_ood"))
    add("PSB 2018 (Figure 10a set)", pub["t2018"]["psb"], v10["y2018_published_11"]["PSB"], v11.get("psb_2018_pub"))
    add("PSB 2018 (rule-based set)", pub["t2018"]["psb"], v10["y2018_rule_based_35"]["PSB"], v11.get("psb_2018_rule"),
        "sensitivity set (not Guerrero's)")
    add("PSB-ResLSTM-G LOEO", pub["hybrid_loeo_rmse"], v10["hybrid_loeo"], v11.get("hybrid_loeo"))
    add("Direct LSTM LOEO", pub["direct_loeo_rmse"], v10["direct_loeo"], v11.get("direct_loeo"))
    add("PSB-ResLSTM-G dynamic", pub["hybrid_dynamic_rmse"], v10["hybrid_dynamic"], v11.get("hybrid_dynamic"))
    add("pairs hybrid better", pub["pairs_hybrid_better"], v10["pairs_hybrid_better"], v11.get("pairs_hybrid_better"))
    add("mean pairwise reduction (%)", pub["mean_pairwise_reduction_pct"], v10["mean_pairwise_reduction_pct"],
        v11.get("mean_pairwise_reduction_pct"))
    add("Direct 0-10 s after transitions", pub["transition_0_10"]["direct"], v10["transition_0_10"]["direct"],
        v11.get("t010_direct"))
    add("hybrid 0-10 s after transitions", pub["transition_0_10"]["hybrid"], v10["transition_0_10"]["hybrid"],
        v11.get("t010_hybrid"))
    add("PHOEBUS hybrid overall", pub["phoebus_hybrid"], v10["phoebus_hybrid"], v11.get("phoebus_hybrid"))
    add("PHOEBUS Direct overall", pub["phoebus_direct"], v10["phoebus_direct"], v11.get("phoebus_direct"))
    add("PHOEBUS Direct OOD", pub["phoebus_ood_direct"], v10["phoebus_ood_direct"], v11.get("phoebus_ood_direct"))
    add("2018 hybrid (Figure 10a set)", pub["t2018"]["hybrid"], v10["y2018_published_11"]["hybrid"],
        v11.get("hybrid_2018_pub"))
    add("2018 Direct (Figure 10a set)", pub["t2018"]["direct"], v10["y2018_published_11"]["direct"],
        v11.get("direct_2018_pub"))
    return pd.DataFrame(items)


def frozen_spec_for_g2(C, decision, run_info, sel):
    return {"purpose": "Guerrero specification frozen BEFORE S15B-G2; ALT-1 is never selected for G2.",
            "model": "PSB-ResLSTM-G (primary) with PSB backbone; Direct LSTM-S4 only as G1 reproduction anchor",
            "spec": C["spec"], "K": {m: k_of(v["history_s"], C) for m, v in C["spec"]["models"].items()},
            "identification": decision,
            "s4_columns_in_order": s4_columns(C, decision["temp_set"], decision["water_set"]),
            "history_rule": "R1: K contiguous Guerrero-eligible rows (I_tot > 5 A, finite S4 and target, target >= "
                            "-0.02 m3/h, start-up rule applied), |dt - median dt| <= 0.25 median dt, within one file",
            "guard": "residual active only for I_min_train <= I_tot <= I_max_train (training rows of each fold)",
            "normalisation": "z-score of the 14 predictors from training rows only (ddof = 1); response unscaled",
            "native_reproduction_population_rule": {
                "start_rule": sel["adopted"], "status": sel["status"], "aliases": sel["aliases"],
                "scope": "NATIVE REPRODUCTION ONLY. Guerrero's campaigns overlap our P2/P4 test partitions; the start-up "
                         "rows are physically real operation. In S15B-G2 they remain part of the evaluation population "
                         "unless a separate, pre-registered G2 decision says otherwise, and results must be reported "
                         "both with and without them. This rule must not be applied silently to G5 or to G2 targets."},
            "target_in_G2": "frozen V2 h2_out_m3h (same as G5); in G1 Guerrero Eq. 1 is used (identical for CS/PHOEBUS)",
            "run": run_info}


# =============================================================================
# 12. FIGURES, REPORT, RECEIPT AND REVIEW ZIP
# =============================================================================
def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
                         "axes.edgecolor": COL["muted"], "axes.labelcolor": COL["measured"],
                         "xtick.color": COL["muted"], "ytick.color": COL["muted"], "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.color": COL["grid"],
                         "grid.linewidth": 0.6, "legend.frameon": False, "savefig.facecolor": "white"})
    return plt


def _save(fig, path_png: Path, dpi: int, figs: list):
    fig.savefig(path_png, dpi=dpi, bbox_inches="tight")
    try:
        fig.savefig(path_png.with_suffix(".tiff"), dpi=dpi, bbox_inches="tight", pil_kwargs={"compression": "tiff_lzw"})
    except Exception:
        pass
    figs.append(path_png.name)


def fig_anchors(run_dir, C, anchors, figs):
    plt = _plt()
    tol = C["tolerances"]
    tolmap = {"D1": 100 * tol["N_rel_pass"], "D5": 100 * tol["deterministic_rmse_rel"],
              "D6": 100 * tol["deterministic_rmse_rel"], "D8": 100 * tol["deterministic_rmse_rel"],
              "D9": 100 * tol["deterministic_rmse_rel"],
              "S1": 100 * tol["hybrid_rmse_rel"], "S2": 100 * tol["direct_rmse_rel"],
              "S3": 100 * tol["dynamic_rmse_rel"], "S7": 100 * tol["phoebus_ood_direct_rel"]}
    rows = []
    for _, r in anchors.iterrows():
        pre = r["anchor"].split("_")[0]
        try:
            pub, rep = float(r["published"]), float(r["reproduced"])
        except (TypeError, ValueError):
            continue
        if pre not in tolmap and pre not in ("D3", "D4") or not (math.isfinite(pub) and math.isfinite(rep)) or pub == 0:
            continue
        t = tolmap.get(pre, 100 * (tol["guard_abs_A"] / pub if pre == "D3" else tol["beta_abs"] / pub))
        rows.append((r["anchor"], 100 * (rep / pub - 1), t, r["status"]))
    if not rows:
        return
    rows = rows[::-1]
    fig, ax = plt.subplots(figsize=(7.2, 0.32 * len(rows) + 1.2))
    lim = 50.0
    for i, (name, dev, t, st) in enumerate(rows):
        ax.barh(i, 2 * t, left=-t, height=0.55, color=COL["grid"], edgecolor="none", zorder=1)
        x = max(-lim, min(lim, dev))
        ok = st == "PASS"
        ax.plot(x, i, marker="o" if ok else "X", ms=7, color=COL["pass"] if ok else COL["fail"], zorder=3,
                markeredgecolor="white", markeredgewidth=0.8)
        ax.text(lim * 1.04, i, f"{dev:+.2f} %  {'PASS' if ok else 'FAIL'}", va="center", fontsize=7.5,
                color=COL["measured"])
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], fontsize=7.5)
    ax.set_xlim(-lim, lim)
    ax.axvline(0, color=COL["muted"], lw=0.8)
    ax.set_xlabel("Deviation from the published value (%) — grey band = pre-registered tolerance (display clipped at ±50 %)")
    ax.set_title("S15B-G1 V1.1: reproduced versus published anchors (Guerrero et al. 2026)", loc="left")
    _save(fig, run_dir / "FIG_G1_1_ANCHORS.png", C["fig_dpi"], figs)
    plt.close(fig)


def fig_paired(run_dir, C, paired, figs):
    plt = _plt()
    pp = paired[paired["variant"] == "primary"]
    if pp.empty:
        return
    fig, ax = plt.subplots(figsize=(4.6, 4.4))
    markers = ["o", "s", "^", "D", "v", "P"]
    for i, (fold, g) in enumerate(pp.groupby("fold_heldout")):
        ax.plot(g["direct"], g["hybrid"], ls="none", marker=markers[i % len(markers)], ms=6, color=COL["psb"],
                markeredgecolor="white", markeredgewidth=0.6, label=f"held-out {fold}")
    lo = min(pp["direct"].min(), pp["hybrid"].min()) * 0.9
    hi = max(pp["direct"].max(), pp["hybrid"].max()) * 1.1
    ax.plot([lo, hi], [lo, hi], color=COL["muted"], lw=0.8, ls="--", label="equal RMSE")
    ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
    ax.set_xlabel("Direct LSTM-S4 RMSE (m³/h)")
    ax.set_ylabel("PSB-ResLSTM-G RMSE (m³/h)")
    nb = int(pp["hybrid_better"].sum())
    ax.set_title(f"Paired fold–seed RMSE (hybrid lower in {nb}/{len(pp)})", loc="left")
    ax.legend(fontsize=7.5, loc="upper left")
    _save(fig, run_dir / "FIG_G1_2_PAIRED_FOLD_SEED.png", C["fig_dpi"], figs)
    plt.close(fig)


def _ens(preds, lab, model, seeds):
    import numpy as np
    arrs = [preds[(lab, model, s)] for s in seeds if (lab, model, s) in preds and len(preds[(lab, model, s)])]
    return np.mean(np.vstack(arrs), axis=0) if arrs else None


def fig_transition(run_dir, C, cds, preds, figs):
    import numpy as np
    plt = _plt()
    best = None
    for k in C["cs_campaigns"]:
        cd = cds[k]
        tr = detect_transitions(cd.t, cd.I, C)
        for tt in tr:
            i = int(np.searchsorted(cd.t, tt))
            if 0 < i < cd.n:
                jump = abs(cd.I[i] - cd.I[i - 1]) if np.isfinite(cd.I[i]) and np.isfinite(cd.I[i - 1]) else 0
                if best is None or jump > best[2]:
                    best = (k, tt, jump)
    if best is None:
        return
    k, tt, _ = best
    cd = cds[k]
    idx = cd.common
    tw = (cd.t[idx] >= tt - 120) & (cd.t[idx] <= tt + 300)
    if tw.sum() < 5:
        return
    seeds = C["spec"]["seeds"]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 5.0), sharex=True, gridspec_kw={"height_ratios": [1, 2]})
    rows_all = (cd.t >= tt - 120) & (cd.t <= tt + 300)
    a1.plot(cd.t[rows_all] - tt, cd.I[rows_all], color=COL["measured"], lw=1.2)
    a1.set_ylabel("Total current (A)")
    a1.set_title(f"Largest Current-Step transition (held-out {k}); predictions from LOEO folds", loc="left")
    x = cd.t[idx][tw] - tt
    a2.plot(x, cd.y[idx][tw], color=COL["measured"], lw=1.6, label="Measured H₂ (FI-24)")
    for model, col, lab in (("PSB", COL["psb"], "PSB"), ("direct", COL["direct"], "Direct LSTM-S4 (5-seed mean)"),
                            ("hybrid", COL["hybrid"], "PSB-ResLSTM-G (5-seed mean)")):
        p = preds.get((k, "PSB", None)) if model == "PSB" else _ens(preds, k, model, seeds)
        if p is not None:
            a2.plot(x, p[tw], color=col, lw=1.3, label=lab)
    a2.axvspan(0, 10, color=COL["grid"], alpha=0.6, lw=0)
    a2.set_xlabel("Time from detected transition (s); shaded = first 10 s")
    a2.set_ylabel("H₂ outlet flow (m³/h)")
    a2.legend(fontsize=7.5, loc="best")
    _save(fig, run_dir / "FIG_G1_3_TRANSITION_EXAMPLE.png", C["fig_dpi"], figs)
    plt.close(fig)


def fig_phoebus(run_dir, C, cds, preds, ph_id, full_info, figs):
    import numpy as np
    plt = _plt()
    lab = ph_id or next((l for l in C["phoebus_candidates"] if len(cds[l].common)), None)
    if lab is None:
        return
    cd = cds[lab]
    idx = cd.common
    t = (cd.t[idx] - cd.t[idx][0]) / 3600.0
    ood = cd.I[idx] > full_info["I_max"]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 5.0), sharex=True, gridspec_kw={"height_ratios": [1, 2]})
    a1.plot(t, cd.I[idx], color=COL["measured"], lw=0.9)
    a1.axhline(full_info["I_max"], color=COL["muted"], lw=0.8, ls="--")
    a1.text(t[0], full_info["I_max"], f"  development support limit {full_info['I_max']:.1f} A", va="bottom",
            fontsize=7.5, color=COL["muted"])
    a1.set_ylabel("Total current (A)")
    status = "identified" if lab == ph_id else "NOT identified by the count rule"
    a1.set_title(f"{lab} cross-profile test ({status}); models trained on CS1–CS4", loc="left")
    for ax in (a1, a2):
        on = np.flatnonzero(np.diff(np.r_[0, ood.astype(int), 0]) != 0).reshape(-1, 2) if ood.any() else []
        for s, e in on:
            ax.axvspan(t[s], t[min(e, len(t) - 1)], color=COL["grid"], alpha=0.5, lw=0)
    a2.plot(t, cd.y[idx], color=COL["measured"], lw=1.2, label="Measured H₂ (FI-24)")
    seeds = C["spec"]["seeds"]
    for model, col, l in (("PSB", COL["psb"], "PSB"), ("direct", COL["direct"], "Direct LSTM-S4 (5-seed mean)"),
                          ("hybrid", COL["hybrid"], "PSB-ResLSTM-G (5-seed mean)")):
        p = preds.get((lab, "PSB", None)) if model == "PSB" else _ens(preds, lab, model, seeds)
        if p is not None:
            a2.plot(t, p, color=col, lw=0.9, label=l)
    a2.set_xlabel("Time (h); shaded = high-current out-of-distribution rows")
    a2.set_ylabel("H₂ outlet flow (m³/h)")
    a2.legend(fontsize=7.5, loc="best")
    _save(fig, run_dir / "FIG_G1_4_PHOEBUS.png", C["fig_dpi"], figs)
    plt.close(fig)


# ---------------------------------------------------------------------------------------------------------------------
# V1.1 forensic figures (one y-axis per panel; status colours only for PASS/FAIL; text in neutral ink)
# ---------------------------------------------------------------------------------------------------------------------
def fig_start_window(run_dir, C, camps, cds10, cds11, labs, figs):
    import numpy as np
    plt = _plt()
    labs = [l for l in labs if l in cds11]
    if not labs:
        return
    cut = C["start_exclusion"]["cut_s"]
    vars_ = [("I_tot", "Total current (A)"), ("h2", "H₂ outlet flow (m³/h)"), ("T", "Mean temperature (°C)"),
             ("p", "Mean pressure (bar)")]
    fig, axes = plt.subplots(len(vars_), len(labs), figsize=(2.15 * len(labs) + 0.8, 7.4), sharex=True, squeeze=False)
    pub = C["published"]["tableA"]
    for j, k in enumerate(labs):
        a = camps[k]["a"]
        cd, c0 = cds11[k], cds10[k]
        m = np.isfinite(cd.t) & (cd.t <= 220)
        T = np.mean(np.column_stack([a[c] for c in C["temperature_sets"]["SYSTEM"]]), axis=1)
        P = np.mean(np.column_stack([a[c] for c in C["s4_pressure"]]), axis=1)
        series = {"I_tot": cd.I, "h2": cd.y, "T": T, "p": P}
        for i, (key, lab) in enumerate(vars_):
            ax = axes[i][j]
            ax.axvspan(0, cut, color=COL["excluded"], lw=0, zorder=0)
            ax.plot(cd.t[m], series[key][m], color=COL["measured"], lw=1.1, zorder=2)
            e0 = m & c0.e4 & ~cd.e4
            ax.plot(cd.t[e0], series[key][e0], ls="none", marker="o", ms=2.4, color=COL["fail"], zorder=3)
            ax.axvline(cut, color=COL["muted"], lw=0.8, ls="--", zorder=1)
            if k in pub and key in ("T", "p"):
                v = pub[k]["mean_temperature_C" if key == "T" else "mean_pressure_bar"][0]
                ax.axhline(v, color=COL["v11"], lw=0.9, ls=":", zorder=1)
                ax.text(3, v, f" published min {v:g}", ha="left", va="bottom", fontsize=6.3, color=COL["measured"],
                        zorder=4)
            if j == 0:
                ax.set_ylabel(lab, fontsize=8)
            if i == 0:
                ax.set_title(k, loc="left", fontsize=9)
            if i == len(vars_) - 1:
                ax.set_xlabel("Elapsed time (s)")
    fig.suptitle("Start of every campaign: shaded = first 100 s excluded by the identified rule; red dots = rows that "
                 "were model-eligible in V1.0 and are removed in V1.1", x=0.01, ha="left", fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    _save(fig, run_dir / "FIG_V11_1_START_WINDOW.png", C["fig_dpi"], figs)
    plt.close(fig)


def fig_hypothesis_matrix(run_dir, C, reg, figs):
    plt = _plt()
    if reg is None or reg.empty:
        return
    cols = [("D1 CS1", lambda r: r["N_CS1_minus_published"], lambda r: r["N_CS1_minus_published"] == 0, "{:+d}"),
            ("D1 CS2", lambda r: r["N_CS2_minus_published"], lambda r: r["N_CS2_minus_published"] == 0, "{:+d}"),
            ("D1 CS3", lambda r: r["N_CS3_minus_published"], lambda r: r["N_CS3_minus_published"] == 0, "{:+d}"),
            ("D1 CS4", lambda r: r["N_CS4_minus_published"], lambda r: r["N_CS4_minus_published"] == 0, "{:+d}"),
            ("D7 PHOEBUS", lambda r: r["D7_phoebus_exact_candidates"] or "none", lambda r: r["D7_phoebus_counts_exact"],
             "{}"),
            ("D2 cells exact", lambda r: r["D2_cells_rounding_exact"], lambda r: r["D2_all_within_tolerance"], "{}"),
            ("D4 beta", lambda r: r["beta_full"], lambda r: r["D4_beta"] == "PASS", "{:.6f}"),
            ("D6 MLR-S1", lambda r: r["MLR_S1_rows"], lambda r: r["D6_MLR_S1"] == "PASS", "{:.4f}"),
            ("D6 MLR-S4", lambda r: r["MLR_S4_rows"], lambda r: r["D6_MLR_S4"] == "PASS", "{:.4f}"),
            ("D8 PSB OOD", lambda r: r["PSB_OOD_identified"], lambda r: r["D8_PSB_OOD"] == "PASS", "{:.4f}"),
            ("D9 PSB 2018", lambda r: r["PSB_2018_published_set"], lambda r: r["D9_PSB_2018"] == "PASS", "{:.4f}")]
    n, m = len(reg), len(cols)
    fig, ax = plt.subplots(figsize=(1.02 * m + 3.4, 0.42 * n + 1.5))
    for i, (_, r) in enumerate(reg.iterrows()):
        for j, (name, fv, fok, fmt) in enumerate(cols):
            try:
                ok = bool(fok(r))
                v = fv(r)
                txt = fmt.format(v) if not (isinstance(v, float) and not math.isfinite(v)) else "n/a"
            except Exception:
                ok, txt = False, "n/a"
            ax.add_patch(plt.Rectangle((j, n - 1 - i), 0.96, 0.9, color="#dff3e2" if ok else "#f7dcdc", lw=0))
            ax.text(j + 0.48, n - 1 - i + 0.45, txt, ha="center", va="center", fontsize=6.8, color=COL["measured"])
    ax.set_xlim(0, m)
    ax.set_ylim(0, n)
    ax.set_xticks([j + 0.48 for j in range(m)])
    ax.set_xticklabels([c[0] for c in cols], rotation=35, ha="right", fontsize=7.5)
    ax.set_yticks([n - 1 - i + 0.45 for i in range(n)])
    ax.set_yticklabels([f"{h} [{s}]" for h, s in zip(reg["hypothesis"], reg["status"])], fontsize=7.5)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title("Hypothesis register: green = anchor matched (counts exact / within tolerance), red = not matched.\n"
                 "D1 and D2 were used to formulate the rule; D4, D6, D7, D8, D9 are confirmation anchors.",
                 loc="left", fontsize=8.5)
    _save(fig, run_dir / "FIG_V11_2_HYPOTHESIS_REGISTER.png", C["fig_dpi"], figs)
    plt.close(fig)


def fig_v10_v11(run_dir, C, comp, figs):
    import numpy as np
    plt = _plt()
    d = comp[pd_numeric_ok(comp["dev_V1_1_pct"]) | pd_numeric_ok(comp["dev_V1_0_pct"])].copy()
    if d.empty:
        return
    d = d.iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.4, 0.3 * len(d) + 1.3))
    lim = 30.0
    for i, (_, r) in enumerate(d.iterrows()):
        for col, key, mk, lab in ((COL["v10"], "dev_V1_0_pct", "o", "V1.0"), (COL["v11"], "dev_V1_1_pct", "o", "V1.1")):
            v = r[key]
            if v is None or not np.isfinite(float(v)):
                continue
            x = max(-lim, min(lim, float(v)))
            ax.plot(x, i, marker=mk, ms=6.5 if lab == "V1.1" else 8, ls="none",
                    markerfacecolor=col if lab == "V1.1" else "white", markeredgecolor=col, markeredgewidth=1.4,
                    zorder=3 if lab == "V1.1" else 2)
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], ls="none", marker="o", ms=8, markerfacecolor="white", markeredgecolor=COL["v10"],
                      markeredgewidth=1.4, label="V1.0"),
               Line2D([], [], ls="none", marker="o", ms=6.5, color=COL["v11"], label="V1.1")]
    ax.axvline(0, color=COL["muted"], lw=0.8)
    ax.set_yticks(range(len(d)))
    ax.set_yticklabels(d["item"], fontsize=7.3)
    ax.set_xlim(-lim, lim)
    ax.set_xlabel("Deviation from the published value (%) — display clipped at ±30 %")
    ax.legend(handles=handles, fontsize=7.5, loc="lower right")
    ax.set_title("Published versus V1.0 (open grey) and V1.1 (filled blue)", loc="left")
    _save(fig, run_dir / "FIG_V11_3_V10_V11_PUBLISHED.png", C["fig_dpi"], figs)
    plt.close(fig)


def pd_numeric_ok(s):
    import pandas as pd, numpy as np
    v = pd.to_numeric(s, errors="coerce")
    return v.notna() & np.isfinite(v)


def fig_2018_fig10a(run_dir, C, f10, figs):
    import numpy as np
    plt = _plt()
    if f10 is None or f10.empty:
        return
    import pandas as pd
    d = f10.iloc[::-1].reset_index(drop=True).copy()
    for c in ("fig10a_digitised_psb", "psb_V10_population", "psb_V11_population"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    fig, ax = plt.subplots(figsize=(6.6, 0.36 * len(d) + 1.3))
    y = np.arange(len(d))
    ax.plot(d["fig10a_digitised_psb"], y, ls="none", marker="o", ms=9, markerfacecolor="white",
            markeredgecolor=COL["measured"], markeredgewidth=1.4, label="Guerrero Fig. 10(a), digitised", zorder=2)
    ax.plot(d["psb_V10_population"], y, ls="none", marker="x", ms=6, color=COL["v10"], mew=1.5,
            label="V1.0 population", zorder=3)
    ax.plot(d["psb_V11_population"], y, ls="none", marker="o", ms=4.2, color=COL["v11"], label="V1.1 population",
            zorder=4)
    ax.set_xscale("log")
    ticks = [0.1, 0.2, 0.5, 1.0, 2.0]
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{t:g}" for t in ticks])
    ax.set_yticks(y)
    ax.set_yticklabels([dt.date.fromisoformat(x).strftime("%d%b") for x in d["date"]], fontsize=8)
    ax.set_xlabel("PSB RMSE per 2018 campaign (m³/h, log scale)")
    ax.legend(fontsize=7.5, loc="upper right")
    ax.set_title("Locked 2018 campaigns of Figure 10(a): deterministic PSB check", loc="left")
    _save(fig, run_dir / "FIG_V11_4_2018_FIG10A_PSB.png", C["fig_dpi"], figs)
    plt.close(fig)


def md_table(df, cols=None, floatfmt="{:.4g}", max_rows=200):
    import pandas as pd
    if df is None or len(df) == 0:
        return "_(no rows)_\n"
    d = df[[c for c in cols if c in df.columns]] if cols else df
    d = d.head(max_rows)

    def f(v):
        if isinstance(v, float):
            return "" if not math.isfinite(v) else floatfmt.format(v)
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return ""
        return str(v).replace("|", "/")
    lines = ["| " + " | ".join(str(c) for c in d.columns) + " |", "|" + "---|" * len(d.columns)]
    for _, r in d.iterrows():
        lines.append("| " + " | ".join(f(v) for v in r.tolist()) + " |")
    return "\n".join(lines) + "\n"


ASSUMPTIONS = [
    ("Start-up population rule (exclude elapsed time < 100 s before sequence construction)",
     "IDENTIFIED POST HOC by the pre-declared count test; not described in the paper; mechanism (time cut vs fixed "
     "48-row import offset) NOT VERIFIABLE; native-reproduction rule only (not a G2 exclusion)"),
    ("One LSTM layer; sequence-to-one ('last') output", "ASSUMPTION (screening architecture; layer count of the final model not restated)"),
    ("Loss = half mean squared error (MATLAB regressionLayer)", "ASSUMPTION (MATLAB default)"),
    ("L2 regularisation 1e-4 on weights only, added to the gradient before clipping", "ASSUMPTION (MATLAB default)"),
    ("Shuffle 'once' before training; incomplete final mini-batch discarded every epoch", "ASSUMPTION (MATLAB default)"),
    ("Initialisation Glorot / orthogonal / unit-forget-gate; FC Glorot, bias 0", "ASSUMPTION (MATLAB default)"),
    ("Gradient clipping: L2 norm per learnable parameter, threshold 1", "PUBLISHED threshold; per-learnable method = MATLAB default"),
    ("Response (residual) not standardised", "ASSUMPTION (MATLAB default)"),
    ("All 40 epochs run, no validation, no early stopping", "ASSUMPTION (LOEO has no validation set)"),
    ("Predictor z-score from training eligible rows, ddof = 1", "AMBIGUOUS in the paper; reading chosen"),
    ("History rule R1: |dt - median| <= 0.25 median", "UNREPORTED tolerance; the published PHOEBUS count bounds it "
                                                       "(see F_CUT_AND_TOLERANCE_INTERVALS.json)"),
    ("Static models (PSB-in-backbone excepted) evaluated on their own eligible rows; LSTMs on common targets",
     "SUPPORTED by MLR-S4 (0.246 on own rows vs 0.245 on common targets)"),
    ("Sensor mapping (system temperatures, make-up water flows) and eligibility reading", "IDENTIFIED by the R0 rule (target-free)"),
    ("PyTorch random streams differ from MATLAB", "exact LSTM reproduction IMPOSSIBLE"),
    ("2018 campaign set", "IDENTIFIED from the Figure 10(a) labels (dates + family separators); the 14-candidate pool "
                          "is NOT VERIFIABLE"),
    ("2018 target unit", "V2 Faraday-verified conversion (Guerrero's per-campaign PSB values are only reproduced with it; "
                         "literal Eq. 1 would mis-scale label-conflict files)"),
]


def _f4(v):
    return "n/a" if v is None else f"{float(v):.4f}"


def write_report(run_dir, C, ctx):
    """Human-readable V1.1 report: forensic root cause, register, accounting, anchors, comparisons, limitations."""
    import pandas as pd
    L, A, r0 = ctx["labels"], ctx["anchors"], ctx["r0"]
    sel, reg = ctx["sel"], ctx["register"]
    ci = ctx["cut_interval"]
    tol_iv = ctx.get("tol_interval") or {}
    pub = C["published"]
    adopted_row = reg[reg["hypothesis"] == sel["adopted"]]
    ar = adopted_row.iloc[0].to_dict() if len(adopted_row) else {}
    v10row = reg[reg["hypothesis"] == "NONE_V1_0"].iloc[0].to_dict() if (reg["hypothesis"] == "NONE_V1_0").any() else {}
    lines = [
        "# S15B-G1 V1.1 — Guerrero et al. (2026): forensic investigation and high-fidelity reproduction\n",
        f"Script {SCRIPT_NAME} v{VERSION}; configuration `{ctx['config_hash'][:12]}`; created {now_utc()}; runtime "
        f"{ctx['runtime_s'] / 60:.1f} min; device {ctx['device']}.\n",
        "**No experimental reproduction is claimed until this package has been independently reviewed by Claude and "
        "ChatGPT. A numerical match within tolerance is not proof of row-by-row identity.**\n",
        "## 1. Labels\n",
        f"- G1_POPULATION = **{L['G1_POPULATION']}** (row-level identity: {L['ROW_LEVEL_IDENTITY']})\n"
        f"- G1_DETERMINISTIC = **{L['G1_DETERMINISTIC']}**\n- G1_STOCHASTIC = **{L['G1_STOCHASTIC']}**\n"
        f"- PROTOCOL_IDENTIFICATION = **{L['PROTOCOL_IDENTIFICATION']['status']}** (start rule "
        f"`{L['PROTOCOL_IDENTIFICATION']['start_rule']}`; aliases {L['PROTOCOL_IDENTIFICATION']['count_equivalent_aliases']})\n"
        f"- PHOEBUS = {L['G1_TRANSFER']['PHOEBUS']}; 2018 set = {L['G1_TRANSFER']['Y2018_campaign_set']}\n"
        f"- DETERMINISTIC_GATE = **{L['DETERMINISTIC_GATE']}**; hard tests = **{L['HARD_TESTS']}**\n"
        f"- S15B-G2 gate = **{L['G2_GATE']}**\n",
        f"Wording allowed by these labels: *{L['wording']}*. Never claimed: {L['never_claimed']}.\n",
        "## 2. Root cause of the V1.0 discrepancies (deterministic evidence)\n",
        f"- **Adopted rule:** `{sel['adopted']}` — {C['start_exclusion']['hypotheses'].get(sel['adopted'], '')}. "
        f"Status {sel['status']}. {sel['mechanism_note']}\n",
        f"- **Counts (D1, discovery):** V1.0 {[v10row.get(f'N_{k}') for k in C['cs_campaigns']]} -> V1.1 "
        f"{[ar.get(f'N_{k}') for k in C['cs_campaigns']]}; published {[pub['N'][k] for k in C['cs_campaigns']]}.\n",
        f"- **PHOEBUS common targets (D7, confirmation):** V1.0 {v10row.get('common_PHOEBUS-1')} -> V1.1 "
        f"{ar.get('common_PHOEBUS-1')}; published {pub['phoebus_common']} (OOD {ar.get('OOD_PHOEBUS-1')} vs "
        f"{pub['phoebus_ood']}). The excluded rows must not serve as window history (hypothesis H6 fails).\n",
        f"- **Table A1/A2 (D2, discovery):** cells rounding exactly to the published value V1.0 "
        f"{v10row.get('D2_cells_rounding_exact')} -> V1.1 {ar.get('D2_cells_rounding_exact')}; cells within the "
        f"pre-registered tolerance V1.0 {v10row.get('D2_cells_within_tolerance')} -> V1.1 "
        f"{ar.get('D2_cells_within_tolerance')}. The low V1.0 temperature and pressure minima were the cold, "
        f"unpressurised start-up rows.\n",
        f"- **beta_I (D4, confirmation):** V1.0 {v10row.get('beta_full', float('nan')):.6f} -> V1.1 "
        f"{ar.get('beta_full', float('nan')):.6f} (published {pub['beta_full']}); fold range V1.1 "
        f"{ar.get('beta_fold_min', float('nan')):.6f}-{ar.get('beta_fold_max', float('nan')):.6f} (published "
        f"{pub['beta_fold_range'][0]}-{pub['beta_fold_range'][1]}).\n",
        f"- **MLR (D6, confirmation):** S1 {v10row.get('MLR_S1_rows', float('nan')):.4f} -> "
        f"{ar.get('MLR_S1_rows', float('nan')):.4f} (0.264); S4 {v10row.get('MLR_S4_rows', float('nan')):.4f} -> "
        f"{ar.get('MLR_S4_rows', float('nan')):.4f} (0.246). On temporal common targets MLR-S4 would be "
        f"{ar.get('MLR_S4_common', float('nan')):.4f}: static models were evaluated on their own eligible rows.\n",
        f"- **PSB PHOEBUS OOD (D8):** {v10row.get('PSB_OOD_identified', float('nan')):.4f} -> "
        f"{ar.get('PSB_OOD_identified', float('nan')):.4f} (0.237). **PSB 2018, Figure 10(a) set (D9):** "
        f"{v10row.get('PSB_2018_published_set', float('nan')):.4f} -> {ar.get('PSB_2018_published_set', float('nan')):.4f} "
        f"(0.547).\n",
        f"- **Cut-time interval:** any elapsed-time cut in ({ci.get('admissible_open_lower_s')}, "
        f"{ci.get('admissible_closed_upper_s')}] s gives identical populations; 100 s is the round value inside it "
        f"(not fitted).\n",
        f"- **Sampling tolerance (unreported):** the published PHOEBUS count holds for tolerances in "
        f"[{_f4(tol_iv.get('tolerance_lower_inclusive'))}, {_f4(tol_iv.get('tolerance_upper_exclusive'))}) of the "
        f"median step; "
        f"V1.0/V1.1 use {C['dt_tolerance_frac']} (inside the interval: "
        f"{bool(tol_iv.get('found')) and (tol_iv.get('tolerance_lower_inclusive') or 0) <= C['dt_tolerance_frac'] < (tol_iv.get('tolerance_upper_exclusive') or 9e9)}).\n",
        "- **Identification versus calibration:** the rule was selected by integer counts only (D1, D7). No RMSE "
        "entered the selection. D4, D6, D8 and D9 were not used to formulate it.\n",
        "## 3. Hypothesis register (all hypotheses, including the rejected ones)\n",
        md_table(reg, ["hypothesis", "status", "N_CS1", "N_CS2", "N_CS3", "N_CS4", "common_PHOEBUS-1", "OOD_PHOEBUS-1",
                       "D2_cells_rounding_exact", "D2_cells_within_tolerance", "beta_full", "beta_fold_min",
                       "beta_fold_max", "PSB_LOEO_common", "PSB_LOEO_rows", "MLR_S1_rows", "MLR_S4_rows",
                       "MLR_S4_common", "PSB_OOD_identified", "PSB_2018_published_set", "accepted_by_count_rule"],
                 floatfmt="{:.6g}"),
        "\nHypothesis descriptions:\n",
        "".join(f"- `{k}`: {v}\n" for k, v in C["start_exclusion"]["hypotheses"].items()),
        "## 4. Population accounting per campaign\n",
        md_table(ctx["accounting"]),
        f"\nRow-level evidence: F_EXCLUDED_ROWS_EVIDENCE.csv ({ctx['n_excluded']} rows; all with elapsed time < "
        f"{C['start_exclusion']['cut_s']:g} s; the current is already at start-up level while H2 flow, pressure and "
        f"temperature are still ramping).\n",
        "## 5. Table A1/A2: published versus V1.1 (V1.0 cells in the register file)\n",
        md_table(r0["tablea_comparison"], ["campaign", "variable", "statistic", "published", "reproduced", "status",
                                           "rounds_to_published"], floatfmt="{:.5g}", max_rows=130),
        "## 6. PSB and MLR population sensitivity (V1.0 vs V1.1 populations)\n",
        md_table(ctx["sensitivity"], floatfmt="{:.6g}"),
        "## 7. PHOEBUS verification\n", md_table(ctx["ph_ident"]),
        "## 8. Locked 2018 campaigns\n",
        "Published (Figure 10a) set resolved to V2 parts:\n", md_table(ctx["pub18_table"]),
        "\nDeterministic per-campaign PSB check against the digitised Figure 10(a) markers (non-binding):\n",
        md_table(ctx["fig10a"], floatfmt="{:.4f}"),
        "\nAll 2018 parts (published set versus rule-based eligibility; unexplained cases flagged):\n",
        md_table(ctx["y18_ident"][["campaign", "date", "family", "in_published_figure10a_set", "eligible_rule_based",
                                   "restricted_pool_V10", "model_eligible_rows_V11", "note"]]),
        "## 9. Anchors (published versus V1.1; pre-registered V1.0 tolerances unchanged)\n",
        md_table(A, ["anchor", "published", "reproduced", "tolerance", "status", "kind", "binding",
                     "role_in_v11_rule_identification", "note"]),
        "## 10. Published versus V1.0 versus V1.1\n",
        md_table(ctx["comparison"], floatfmt="{:.6g}"),
    ]
    if ctx.get("decomposition") is not None and len(ctx["decomposition"]):
        lines += ["\nEvaluation-population decomposition (V1.0 5-seed ensemble means evaluated on the V1.1 targets):\n",
                  md_table(ctx["decomposition"], floatfmt="{:.5f}")]
    if ctx.get("seeded") is not None and len(ctx["seeded"]):
        lines += ["## 11. LOEO stochastic summary (macro over 4 held-out campaigns; mean ± SD over 5 seeds)\n",
                  md_table(ctx["seeded"][ctx["seeded"]["subset"].isin(["overall", "dynamic", "stable", "moderate",
                                                                      "after_transition_0-10s"])]),
                  "\nPaired fold-seed comparison:\n", md_table(ctx["paired"]),
                  "\n2018 macro RMSE by scope:\n", md_table(ctx.get("m18_macro")),
                  "\nALT-1: " + ctx.get("alt1_note", "") + "\n", md_table(ctx.get("alt1_summary"))]
    else:
        lines += ["## 11. Stochastic models\n", "Not retrained: the deterministic gate stopped the run before training "
                  "(see F_DETERMINISTIC_GATE.json). This is a diagnostic package.\n"]
    lines += [
        "## 12. Deterministic gate\n", "```\n" + json.dumps(ctx["gate"], indent=2) + "\n```\n",
        "## 13. Integrity, provenance and environment\n",
        f"- Supplementary dataset: {ctx['supp_note']}\n",
        f"- V1.0 baseline: {ctx['v10'].get('source')}; provenance OK = {ctx['v10'].get('provenance_ok')}; "
        f"cross-check {ctx['v10'].get('crosscheck')}\n",
        f"- Protected files outside the V1.1 output folder unchanged: **{ctx['protected']['unchanged']}** "
        f"({ctx['protected']['files_checked']} files; this includes the V1.0 results and the reused supplement). "
        f"Frozen S15/S15A hashes identical: **{ctx['protected_hash_same']}**.\n",
        f"- Environment notes: {'; '.join(ENV_NOTES)}. Preflight: {ctx.get('preflight', {}).get('status', 'skipped')}.\n",
        f"- Run lock: {ctx.get('lock_note') or 'no stale lock found'}.\n",
        "\nHard software tests:\n", md_table(ctx["tests_df"]),
        "## 14. Assumptions\n",
        md_table(pd.DataFrame(ASSUMPTIONS, columns=["item", "status"])),
        "## 15. Limitations and recommended interpretation\n",
        "- The start-up exclusion is not described in Guerrero et al.; it is inferred from their published counts and "
        "statistics. Report it as an identified, undocumented preprocessing step of the original study.\n"
        "- Elapsed-time cut and fixed 48-row offset are indistinguishable on all campaigns used; on 2018-02-16 they "
        "differ by 48 rows and change PSB RMSE by about 0.1 % (below what Figure 10a resolves).\n"
        "- One Table A cell (CS4 minimum mean stack voltage) does not round to the published value (difference "
        "about 0.005 V; the next-lowest observation rounds correctly). Unresolved; immaterial to every model anchor.\n"
        "- The composition of Guerrero's 14 audited 2018 candidates and the absence of eligible files (e.g. "
        "2018-03-06) from Figure 10(a) cannot be explained from the paper.\n"
        "- PyTorch reimplementation of a MATLAB model: LSTM numbers can only be consistent within tolerance.\n"
        "- Guerrero's development campaigns lie in our P2/P4 test folds. The start-up exclusion is a NATIVE "
        "REPRODUCTION rule; it must not become a G2 evaluation exclusion without a separate pre-registered decision "
        "(see G1_FROZEN_SPEC_FOR_G2.json).\n"
        "- G5 is not part of this stage; no statement about G5 (offline or causal) is made here.\n",
        f"\n{STATUS_LINES}\n"]
    (run_dir / "S15B_G1_V1_1_REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def make_zip(run_dir: Path, supp_dir, C, script_path: Path):
    zpath = run_dir / C["zip_name"]
    base = "S15B_G1_V1_1_GUERRERO_REPRODUCTION_REVIEW/"
    tmp = Path(str(zpath) + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(run_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in (".csv", ".json", ".md", ".png", ".gz") and p.name != zpath.name:
                z.write(p, base + p.name)
        if supp_dir is not None:
            for n in ("SUPP_RECEIPT.json", "SUPP_REPORT.md", "ALIGNMENT_CHECK.csv", "ROW_ACCOUNTING.csv"):
                p = Path(supp_dir) / n
                if p.is_file():
                    z.write(p, base + "SUPPLEMENT_V1_0_REUSED/" + n)
        if script_path.is_file():
            z.write(script_path, base + "SCRIPT_COPY_" + SCRIPT_NAME)
    os.replace(tmp, zpath)
    return zpath
# =============================================================================
# 13. ORCHESTRATION
# =============================================================================
def window_integrity(cds) -> dict:
    """Hard test: every row of every model window is a history-eligible row of the same campaign, contiguous in file
    order (no gap, no file boundary), and every window ends on a target-eligible row."""
    import numpy as np
    bad = 0
    total = 0
    for lab, cd in cds.items():
        for m, ends in cd.ends.items():
            K = cd.K[m]
            if len(ends) == 0:
                continue
            rows = ends[:, None] + np.arange(-K + 1, 1)[None, :]
            ok = (rows >= 0).all(axis=1)
            rr = np.clip(rows, 0, cd.n - 1)
            ok &= cd.e4_hist[rr].all(axis=1) & (cd.run_r1[ends] >= K) & cd.e4[ends]
            bad += int((~ok).sum())
            total += int(len(ends))
    return {"name": "window_rows_all_eligible_and_contiguous", "status": "PASS" if bad == 0 else "FAIL",
            "detail": f"{total} windows checked, {bad} invalid"}


def start_rule_test(cds, C) -> dict:
    """Hard test: the adopted start rule removes only start-up rows (elapsed time below the cut) and windows never use
    a removed row as history."""
    import numpy as np
    bad_rows, bad_hist = 0, 0
    for cd in cds.values():
        removed = cd.e4_base & ~cd.keep
        if cd.start_rule in ("H1a_ELAPSED_GE_100S",):
            bad_rows += int((cd.t[removed] >= C["start_exclusion"]["cut_s"]).sum())
        if not cd.history_uses_excluded:
            for m, ends in cd.ends.items():
                if len(ends):
                    rows = np.clip(ends[:, None] + np.arange(-cd.K[m] + 1, 1)[None, :], 0, cd.n - 1)
                    bad_hist += int((~cd.keep[rows]).any(axis=1).sum())
    ok = bad_rows == 0 and bad_hist == 0
    return {"name": "start_rule_removes_only_startup_rows_and_no_history_leak", "status": "PASS" if ok else "FAIL",
            "detail": f"removed rows at/after the cut: {bad_rows}; windows using a removed row: {bad_hist}"}


def sensitivity_table(reg):
    """PSB / MLR / beta under the V1.0 and the adopted V1.1 populations, on both evaluation populations."""
    import pandas as pd
    keep = ["hypothesis", "status", "beta_full", "beta_fold_min", "beta_fold_max", "PSB_LOEO_common", "PSB_LOEO_rows",
            "MLR_S1_rows", "MLR_S1_common", "MLR_S4_rows", "MLR_S4_common", "PSB_OOD_identified",
            "PSB_2018_published_set"]
    d = reg[reg["status"].isin(["ADOPTED", "ACCEPTED_ALIAS"]) | (reg["hypothesis"] == "NONE_V1_0")]
    return pd.DataFrame(d[[c for c in keep if c in d.columns]])


def evaluation_decomposition(v10, cds11, C, ens11):
    """V1.0 5-seed ensemble means (from the V1.0 results file) evaluated on the V1.1 common targets: separates the
    effect of the evaluation population from the effect of retraining. Ensemble means only (approximation)."""
    import numpy as np, pandas as pd
    fp = v10.get("ensemble_predictions")
    if not fp:
        return None
    old = pd.read_csv(fp)
    rows = []
    for k in C["cs_campaigns"]:
        o = old[old["campaign"] == k]
        cd = cds11[k]
        t11 = np.round(cd.t[cd.common], 3)
        o = o.assign(tk=np.round(o["elapsed_s"].to_numpy(float), 3))
        m = o[o["tk"].isin(set(t11.tolist()))]
        rec = {"campaign": k, "V1_0_targets": int(len(o)), "V1_1_targets": int(len(t11)),
               "V1_1_targets_found_in_V1_0": int(len(m))}
        for col, nm in (("psb", "PSB"), ("hybrid_mean5", "hybrid"), ("direct_mean5", "direct")):
            rec[f"{nm}_V10_models_V10_targets"] = float(np.sqrt(np.mean((o[col] - o["y_m3h"]) ** 2)))
            rec[f"{nm}_V10_models_V11_targets"] = float(np.sqrt(np.mean((m[col] - m["y_m3h"]) ** 2))) if len(m) else None
            if ens11 is not None and (k, nm) in ens11:
                rec[f"{nm}_V11_models_V11_targets"] = ens11[(k, nm)]
        rows.append(rec)
    d = pd.DataFrame(rows)
    mac = {"campaign": "MACRO"}
    for c in d.columns:
        if c != "campaign":
            mac[c] = float(pd.to_numeric(d[c], errors="coerce").mean())
    return pd.concat([d, pd.DataFrame([mac])], ignore_index=True)


def run_pipeline(root: Path, args, C, script_path: Path):
    t_start = time.time()
    check_dependencies()
    preflight = {"status": "skipped (--skip-preflight)"}
    if not getattr(args, "skip_preflight", False):
        log("Preflight: importing numpy, pandas, pyarrow, openpyxl, torch, matplotlib in a separate test process ...")
        preflight = env_preflight(bool(args.cpu))
        log(f"      PASS ({preflight['seconds']} s): numpy {preflight['numpy']}, torch {preflight['torch']}"
            f"{', CUDA LSTM OK' if 'torch_cuda_lstm' in preflight else ''}")
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")  # deterministic cuBLAS (set before CUDA starts)
    import numpy as np, pandas as pd, torch
    root = Path(root).resolve()
    paths = locate_inputs(root, C)
    device = torch.device("cuda" if (torch.cuda.is_available() and not args.cpu) else "cpu")
    if device.type == "cuda":
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
    workers = int(args.workers) if args.workers else max(1, min(6, (os.cpu_count() or 2) - 1))
    chash = config_hash(C)
    out_base = root / C["out_dir_name"]
    run_dir = out_base / f"RUN_{chash[:12]}"
    ck = run_dir / "CKPT"
    supp_base = root / C["supp_dir_name"]
    with RunLock(out_base / "ACTIVE_RUN.lock", args.force_unlock) as lock:
        run_dir.mkdir(parents=True, exist_ok=True)
        log("=" * 100)
        log(f"S15B-G1 V1.1  Guerrero et al. (2026) forensic investigation + reproduction   v{VERSION}   config {chash[:12]}")
        log(f"root {root}")
        log(f"device {device}{' (' + torch.cuda.get_device_name(0) + ')' if device.type == 'cuda' else ''}; "
            f"output {run_dir}")
        for n_ in ENV_NOTES:
            log(f"environment: {n_}")
        if lock.note:
            log(f"run lock: {lock.note}")
        log("=" * 100)
        supp_exists = (supp_base / C["supp_reuse"]["dir"]).is_dir()
        excl = [C["out_dir_name"]] + ([] if supp_exists else [C["supp_dir_name"]])
        snap0 = protected_snapshot(root, excl)
        ph0 = protected_hashes(root, C)
        tests = []

        log("[1/10] Frozen-input integrity (SHA-256 of V2 tables, reports and every raw workbook) ...")
        pins = verify_pins(paths, C)
        v2parts = load_v2_parts(paths)
        rawchk = verify_raw(paths, C, v2parts, workers)
        env = environment_report(str(device))
        env["env_notes"] = ENV_NOTES
        env["env_values"] = {k: os.environ.get(k) for k in list(ENV_DEFAULTS) + ["KMP_DUPLICATE_LIB_OK",
                                                                               "CUBLAS_WORKSPACE_CONFIG"]}
        env["preflight"] = preflight
        s15 = ph0.get("JULICH3_S15_UNIFIED_DIGITAL_TWIN.py")
        env["s15_script_matches_pin"] = (s15 == C["s15_script_sha256"]) if s15 else None
        write_json(run_dir / "INPUT_PINS.json", {"v2": pins, "raw": rawchk, "protected_hashes_before": ph0})
        write_json(run_dir / "ENVIRONMENT.json", env)
        tests.append({"name": "frozen_input_pins", "status": "PASS", "detail": "V2 tables and reports match pins"})
        tests.append({"name": "raw_release_fingerprint", "status": "PASS",
                      "detail": f"{rawchk['files_found']} files; {rawchk['v2_sources_checked']} V2 sources verified"})
        log(f"      PASS: V2 pins, raw fingerprint ({rawchk['files_found']} files, {rawchk['hash_seconds']} s)")

        log("[2/10] Supplementary S4 channels: verify and REUSE the V1.0 dataset (no workbook is re-read) ...")
        supp = verify_supplement_reuse(paths, C, supp_base)
        if supp is not None:
            ra = supp.pop("row_accounting")
            write_json(run_dir / "SUPPLEMENT_REUSE_VERIFICATION.json", supp)
            npass = sum(c["status"] == "PASS" for c in supp["checks"])
            tests.append({"name": "supplement_reused_and_verified", "status": "PASS",
                          "detail": f"{npass}/{len(supp['checks'])} checks; SHA {supp['supp_rows_sha256'][:16]}; "
                                    f"alignment {supp['alignment']}; {supp['rows']} rows keyed identically to V2"})
            supp_note = (f"V1.0 dataset {Path(supp['dir']).name} REUSED after {npass}/{len(supp['checks'])} checks "
                         f"(SHA-256 {supp['supp_rows_sha256']}; {supp['alignment'].get('checked')} alignment "
                         f"comparisons identical; no workbook re-read)")
            log(f"      PASS: {supp_note}")
        else:
            log("      supplement folder not found: running the unchanged V1.0 G0 extraction as a fallback ...")
            supp = run_g0(paths, C, v2parts, workers, supp_base)
            same_pin = supp["supp_rows_sha256"] == C["supp_reuse"]["supp_rows_sha256"]
            tests.append({"name": "g0_alignment_identical_to_v2", "status": "PASS",
                          "detail": json.dumps(supp.get("alignment", {}))})
            tests.append({"name": "supplement_sha_equals_v10_pin", "status": "PASS" if same_pin else "WARN",
                          "detail": f"{supp['supp_rows_sha256'][:16]} (V1.0 pin {C['supp_reuse']['supp_rows_sha256'][:16]}); "
                                    "a different library version can change parquet bytes without changing values"})
            ra = None
            p_ra = Path(supp["dir"]) / "ROW_ACCOUNTING.csv"
            if p_ra.is_file():
                ra = pd.read_csv(p_ra)
            supp_note = f"extracted by the V1.0 G0 code (fallback); SHA {supp['supp_rows_sha256']}"
        supp_dir = Path(supp["dir"])

        log("[3/10] V1.0 baseline (read-only, immutable) ...")
        v10 = load_v10_baseline(root, C)
        write_json(run_dir / "V10_BASELINE_PROVENANCE.json", {k: v for k, v in v10.items() if k != "values"})
        cc_ok = all(v10["crosscheck"].values()) if v10["crosscheck"] else None
        st = "PASS" if (v10["found"] and v10["provenance_ok"] and cc_ok) else "WARN"
        tests.append({"name": "v10_baseline_provenance", "status": st,
                      "detail": f"found={v10['found']}, provenance_ok={v10['provenance_ok']}, crosscheck_ok={cc_ok}"})
        log(f"      {st}: {v10['source']}")

        log("[4/10] Assembling campaigns (Guerrero preprocessing; no S15 rules, no repair, no imputation) ...")
        labels = campaign_labels(C, v2parts)
        camps = load_campaigns(paths, C, supp_dir, labels)
        tests.append({"name": "campaign_identity_cs_phoebus", "status": "PASS",
                      "detail": json.dumps({k: labels[k] for k in list(C["cs_campaigns"]) + list(C["phoebus_candidates"])})})
        cs = list(C["cs_campaigns"].keys())
        ph = list(C["phoebus_candidates"].keys())
        y18 = [k for k in labels if k.startswith("Y18_")]
        tc = target_consistency(camps, cs + ph + y18)
        write_csv(tc, run_dir / "TARGET_CONSISTENCY.csv")
        tcc = tc[tc["campaign"].isin(cs + ph)]
        same = bool((tcc["identical_rows_fraction"].fillna(0) == 1.0).all())
        tests.append({"name": "guerrero_target_equals_v2_target_cs_phoebus", "status": "PASS" if same else "FAIL",
                      "detail": "Eq. 1 (recorded label) and V2 conversion identical on every CS/PHOEBUS row" if same
                      else "differences found; see TARGET_CONSISTENCY.csv"})
        pub18_table, pub18 = published_2018_set(camps, labels, C)
        y18_status = ("IDENTIFIED_FROM_FIGURE_10A_LABELS" if len(pub18) == len(C["y2018_published_set"])
                      else "NOT_RESOLVED")
        write_csv(pub18_table, run_dir / "F_2018_PUBLISHED_SET_RESOLUTION.csv")
        log(f"      2018 Figure 10(a) set: {len(pub18)}/{len(C['y2018_published_set'])} campaigns resolved ({y18_status})")

        log("[5/10] FORENSIC hypothesis register (deterministic; every hypothesis on every anchor) ...")
        r0_v10 = r0_identify({k: camps[k] for k in cs}, C, "NONE_V1_0")
        base_dec = {k: r0_v10["decision"][k] for k in ("temp_set", "water_set", "reading")}
        reg, reg_cells, sel = forensic_register(camps, labels, C, base_dec, pub18)
        write_csv(reg, run_dir / "F_HYPOTHESIS_REGISTER.csv")
        write_csv(reg_cells, run_dir / "F_HYPOTHESIS_TABLE_A_CELLS.csv")
        write_json(run_dir / "F_START_RULE_SELECTION.json", sel)
        for _, r in reg.iterrows():
            log(f"      {r['hypothesis']:<28} {r['status']:<15} N {[int(r[f'N_{k}']) for k in cs]} PHOEBUS-1 "
                f"{int(r['common_PHOEBUS-1'])} | TableA exact {r['D2_cells_rounding_exact']} | beta {r['beta_full']:.6f}")
        log(f"      adopted: {sel['adopted']} ({sel['status']}); aliases {sel['aliases']}")

        log("[6/10] Deterministic reproduction under the adopted population (R0, PSB, MLR, PHOEBUS, 2018) ...")
        r0 = r0_identify({k: camps[k] for k in cs}, C, sel["adopted"])
        decision = dict(r0["decision"])
        write_csv(r0["population_table"], run_dir / "R0_POPULATION_CHECK.csv")
        write_csv(r0["tablea_comparison"], run_dir / "R0_TABLE_A_COMPARISON.csv")
        write_csv(r0["candidates"], run_dir / "R0_CHANNEL_CANDIDATES.csv")
        write_csv(r0["voltage_diagnostic"], run_dir / "R0_VOLTAGE_DIAGNOSTIC.csv")

        def build_cds(dec):
            d = {k: CampData(camps[k], C, dec, "yG") for k in cs + ph}
            d.update({k: CampData(camps[k], C, dec, "yV2") for k in y18})
            return d
        cds = build_cds(decision)
        dec10 = {**decision, "start_rule": "NONE_V1_0"}
        cds10 = build_cds(dec10)
        det = deterministic_anchors({k: cds[k] for k in cs}, C, decision)
        if det["beta_population_adopted"] != decision["beta_population"]:
            decision["beta_population"] = det["beta_population_adopted"]
            det = deterministic_anchors({k: cds[k] for k in cs}, C, decision)
        write_json(run_dir / "R0_DECISION.json", {**decision, "r0_verdict": r0["verdict"], "guard": r0["guard"]})
        write_csv(det["table"], run_dir / "R1_DETERMINISTIC_ANCHORS.csv")
        write_json(run_dir / "R1_BETA_AND_GUARD.json", {k: v for k, v in det.items() if k != "table"})
        tests.append(window_integrity(cds))
        tests.append(start_rule_test({k: cds[k] for k in cs + ph}, C))
        for t_ in tests[-2:]:
            if t_["status"] != "PASS":
                raise StopRun(f"STOP: {t_['name']} failed: {t_['detail']}")
        beta_full = det["full"]["beta_" + decision["beta_population"]]
        imax = det["full"]["I_max"]
        rule = C["phoebus_rule"]
        ph_rows, ph_counts, passing = [], {}, []
        for lab in ph:
            cd = cds[lab]
            I = cd.I[cd.common]
            n_c, n_o = int(len(cd.common)), int((I > imax).sum())
            ph_counts[lab] = (n_c, n_o)
            ok_c = abs(n_c - rule["common_targets"]) <= rule["tol_common_frac"] * rule["common_targets"]
            ok_o = abs(n_o - rule["ood_targets"]) <= rule["tol_ood_frac"] * rule["ood_targets"]
            ph_rows.append({"candidate": lab, "part_id": cd.part_id, "date": cd.date, "common_targets": n_c,
                            "published_common_targets": rule["common_targets"], "ood_targets_above_I_max": n_o,
                            "published_ood_targets": rule["ood_targets"], "common_ok": ok_c, "ood_ok": ok_o,
                            "exact": (n_c, n_o) == (rule["common_targets"], rule["ood_targets"]),
                            "rows": cd.n, "E4_rows_V11": int(cd.e4.sum()), "common_targets_V10": int(len(cds10[lab].common))})
            if ok_c and ok_o:
                passing.append(lab)
        ph_ident = pd.DataFrame(ph_rows)
        ph_id = passing[0] if len(passing) == 1 else None
        psb_ood = float("nan")
        if ph_id:
            cd = cds[ph_id]
            I = cd.I[cd.common]
            mo = I > imax
            psb_ood = float(np.sqrt(np.mean((cd.y[cd.common][mo] - beta_full * I[mo]) ** 2)))
        write_csv(ph_ident, run_dir / "R1_PHOEBUS_IDENTIFICATION.csv")
        elig18 = eligibility_2018(camps, cds, y18, C, decision)
        write_csv(elig18, run_dir / "R1_2018_ELIGIBILITY.csv")
        psb18_pub = float(np.mean([_psb_rmse(cds[l], beta_full) for l in pub18.values()])) \
            if len(pub18) == len(C["y2018_published_set"]) else float("nan")
        rb = [r["campaign"] for _, r in elig18.iterrows() if r["eligible"] and r["common_targets"] > 0]
        psb18_rule = float(np.mean([_psb_rmse(cds[l], beta_full) for l in rb])) if rb else float("nan")
        beta10 = float(reg.loc[reg["hypothesis"] == "NONE_V1_0", "beta_full"].iloc[0])
        f10 = fig10a_comparison(cds10, cds, beta10, beta_full, pub18, C)
        write_csv(f10, run_dir / "F_2018_FIG10A_PSB_COMPARISON.csv")
        y18_ident = y2018_identification_table(camps, cds, labels, C, elig18, pub18_table)
        write_csv(y18_ident, run_dir / "F_2018_IDENTIFICATION.csv")
        accounting = population_accounting(camps, cds10, {k: cds[k] for k in cs + ph + list(pub18.values())}, C, ra)
        write_csv(accounting, run_dir / "F_POPULATION_ACCOUNTING.csv")
        evid = excluded_rows_evidence(camps, {k: cds[k] for k in cs + ph + list(pub18.values())}, C, beta_full)
        write_csv(evid, run_dir / "F_EXCLUDED_ROWS_EVIDENCE.csv")
        prof = start_end_profiles(camps, cds10, cds, C, cs + ph)
        prof.to_csv(run_dir / "F_START_END_PROFILES.csv.gz", index=False, compression="gzip")
        cut_iv = cut_time_interval(cds, C, cs + ph)
        tol_iv = dt_tolerance_interval(cds[ph_id], C["published"]["phoebus_common"], C) if ph_id else {}
        write_json(run_dir / "F_CUT_AND_TOLERANCE_INTERVALS.json", {"cut_time": cut_iv, "sampling_tolerance": tol_iv})
        sens = sensitivity_table(reg)
        write_csv(sens, run_dir / "F_PSB_MLR_POPULATION_SENSITIVITY.csv")
        detx = {"ph_id": ph_id, "ph_counts": ph_counts, "psb_ood": psb_ood, "psb_2018_published": psb18_pub,
                "psb_2018_rule_based": psb18_rule, "y18_set_status": y18_status}
        anchors_det = compile_anchors(C, r0, det, detx)
        a_ = anchors_det.set_index("anchor")["status"].to_dict()
        det_status = {k: a_.get(k) for k in ("D1_CS1", "D1_CS2", "D1_CS3", "D1_CS4", "D3_guard_Imax", "D4_beta_full",
                                             "D5_PSB_LOEO", "D6_MLR_S1", "D6_MLR_S4", "D7_PHOEBUS_identification",
                                             "D8_PSB_PHOEBUS_OOD", "D9_PSB_2018")}
        gate = deterministic_gate(r0, det_status, tests, C, sel, bool(getattr(args, "force_training", False)))
        write_json(run_dir / "F_DETERMINISTIC_GATE.json", gate)
        log(f"      population {r0['verdict']['G1_POPULATION']} (counts exact {r0['verdict']['counts_exact']}, Table A "
            f"cells rounding exactly {r0['verdict']['tableA_cells_rounding_exact']}); beta {beta_full:.6f}; "
            f"PHOEBUS {ph_id}; PSB 2018 (Fig. 10a set) {psb18_pub:.4f}")
        log(f"      DETERMINISTIC GATE: {gate['status']}" + (f" — {gate['reasons']}" if gate["reasons"] else ""))

        seeded = paired = ph_metrics = m18 = m18_macro = None
        alt1_note, alt1_summary, ph_summary = "ALT-1 not run.", None, None
        loeo_preds, full_preds, full_info, ens11 = {}, {}, None, None
        trained = False
        if not gate["training_allowed"]:
            log(f"[7/10] STOP BEFORE TRAINING (deterministic gate {gate['status']}). A diagnostic review package is "
                "written; no GPU training is started (use --force-training only if you deliberately want it).")
        else:
            trained = True
            if gate["forced_training"]:
                log("      WARNING: training FORCED although the deterministic gate failed (recorded in the labels).")
            base_hash = sha256_text(json.dumps([chash, supp["supp_rows_sha256"], C["pins"], decision, TRAIN_CODE_VERSION],
                                               sort_keys=True))
            t18 = [l for l in dict.fromkeys(list(pub18.values()) + rb) if len(cds[l].common)]
            n_train = 2 * len(C["spec"]["seeds"]) * (len(cs) + 1)
            alt_policy = C["alt1"]["policy"]
            prog = Progress(n_train + (2 * len(C["spec"]["seeds"]) * len(cs) if alt_policy == "always" else 0), "training")
            log(f"[7/10] Retraining (all {n_train} runs are required: every training population changed). "
                f"PSB-ResLSTM-G and Direct LSTM-S4: {len(cs)} LOEO folds x {len(C['spec']['seeds'])} seeds ...")
            loeo_tab, loeo_preds, fold_info = run_loeo({k: cds[k] for k in cs}, C, decision, device, ck, base_hash,
                                                       "primary", prog, tests)
            seeded, per_seed = summarise_seeded(loeo_tab)
            paired = paired_fold_seed(loeo_tab)
            write_csv(loeo_tab, run_dir / "R1_LSTM_FOLD_SEED_METRICS.csv")
            write_csv(seeded, run_dir / "R1_MACRO_SUMMARY.csv")
            write_csv(per_seed, run_dir / "R1_PER_SEED_MACRO.csv")
            write_csv(paired, run_dir / "R1_PAIRED_FOLD_SEED.csv")
            write_json(run_dir / "R1_FOLD_INFO.json", fold_info)
            ens_rows, ens11 = [], {}
            for k in cs:
                cd = cds[k]
                idx = cd.common
                hy = _ens(loeo_preds, k, "hybrid", C["spec"]["seeds"])
                di = _ens(loeo_preds, k, "direct", C["spec"]["seeds"])
                ps = loeo_preds[(k, "PSB", None)]
                ens_rows.append(pd.DataFrame({"campaign": k, "elapsed_s": cd.t[idx], "I_tot_A": cd.I[idx],
                                              "y_m3h": cd.y[idx], "psb": ps, "hybrid_mean5": hy, "direct_mean5": di}))
                for nm, pr in (("PSB", ps), ("hybrid", hy), ("direct", di)):
                    ens11[(k, nm)] = float(np.sqrt(np.mean((pr - cd.y[idx]) ** 2)))
            pd.concat(ens_rows).to_csv(run_dir / "R1_LOEO_PREDICTIONS_ENSEMBLE.csv.gz", index=False, compression="gzip")
            g = seeded[seeded["subset"] == "overall"].set_index("model")["macro_rmse_mean"].to_dict()
            log(f"      LOEO macro RMSE: PSB {det['macro_rmse']['PSB|common_targets']:.4f}, hybrid "
                f"{g.get('hybrid', float('nan')):.4f}, Direct {g.get('direct', float('nan')):.4f} m3/h "
                f"(published 0.267 / 0.156 / 0.172)")

            log(f"[8/10] Full-family training and transfer: PHOEBUS candidates + {len(t18)} 2018 campaigns "
                f"({len(pub18)} of Figure 10a + rule-based sensitivity set) ...")
            transfer = [l for l in ph if len(cds[l].common)] + t18
            full_preds, full_info = run_full_family(cds, C, decision, device, ck, base_hash, transfer, prog)
            if abs(full_info["beta"] - beta_full) > 1e-15 or abs(full_info["I_max"] - imax) > 1e-12:
                raise StopRun("STOP: full-family backbone differs from the deterministic stage (internal consistency).")
            _pi, ph_id_chk, ph_metrics = phoebus_analysis(cds, C, {k: v for k, v in full_preds.items() if k[0] in ph},
                                                          full_info)
            if ph_id_chk != ph_id:
                raise StopRun("STOP: PHOEBUS identification differs between the deterministic and training stages.")
            write_csv(ph_metrics, run_dir / "R1_PHOEBUS_METRICS.csv")
            bad_guard = 0
            for l in transfer:
                I = cds[l].I[cds[l].common]
                outside = (I < full_info["I_min"]) | (I > full_info["I_max"])
                for s in C["spec"]["seeds"]:
                    p = full_preds.get((l, "hybrid", s))
                    if p is not None and len(p):
                        bad_guard += int((p[outside] != full_preds[(l, "PSB", None)][outside]).sum())
            tests.append({"name": "guard_hybrid_equals_psb_outside_support", "status": "PASS" if bad_guard == 0 else "FAIL",
                          "detail": f"{bad_guard} rows differ"})
            m18 = t2018_metrics(cds, elig18, {k: v for k, v in full_preds.items() if k[0] in t18}, list(pub18.values()))
            m18_macro = macro_2018(m18)
            write_csv(m18, run_dir / "R1_2018_METRICS.csv")
            write_csv(m18_macro, run_dir / "R1_2018_MACRO.csv")
            ph_summary = ph_metrics.groupby(["campaign", "identified_as_published_PHOEBUS", "model", "subset"],
                                            dropna=False)["rmse"].agg(["mean", "std", "count"]).reset_index() \
                if len(ph_metrics) else pd.DataFrame()
            write_csv(ph_summary, run_dir / "R1_PHOEBUS_SUMMARY.csv")
            pre = compile_anchors(C, r0, det, detx, seeded, paired, ph_metrics, m18_macro)
            pre_labels = labels_from(pre, r0, tests, sel, gate, y18_status)
            run_alt = alt_policy == "always" or (alt_policy == "if_primary_fails" and
                                                 pre_labels["G1_STOCHASTIC"] != "CONSISTENT")
            if run_alt:
                log("[9/10] ALT-1 reproduction DIAGNOSTIC (z-scored response, shuffle every epoch, no L2); never used "
                    "for G2 ...")
                if alt_policy != "always":
                    prog.total += 2 * len(C["spec"]["seeds"]) * len(cs)
                alt_tab, _, _ = run_loeo({k: cds[k] for k in cs}, C, decision, device, ck, base_hash, "alt1", prog, [])
                alt_seeded, _ = summarise_seeded(alt_tab)
                write_csv(alt_tab, run_dir / "R1_ALT1_DIAGNOSTIC_FOLD_SEED.csv")
                write_csv(alt_seeded, run_dir / "R1_ALT1_DIAGNOSTIC_SUMMARY.csv")
                write_csv(paired_fold_seed(alt_tab), run_dir / "R1_ALT1_DIAGNOSTIC_PAIRED.csv")
                alt1_summary = alt_seeded[alt_seeded["subset"].isin(["overall", "dynamic"])]
                alt1_note = ("ALT-1 was run because the primary stochastic label was " + pre_labels["G1_STOCHASTIC"] +
                             ". It is a reproduction DIAGNOSTIC only and is never selected for S15B-G2.")
            else:
                log("[9/10] ALT-1 diagnostic not required (policy: " + alt_policy + ")")
                alt1_note = f"ALT-1 not run (policy {alt_policy}; primary stochastic label {pre_labels['G1_STOCHASTIC']})."

        log("[10/10] Verdicts, comparisons, figures, report, receipt and review ZIP ...")
        snap1 = protected_snapshot(root, excl)
        prot = protected_diff(snap0, snap1)
        ph1 = protected_hashes(root, C)
        same_h = ph0 == ph1
        write_json(run_dir / "PROTECTED_FILES_CHECK.json", {**prot, "hashes_before": ph0, "hashes_after": ph1,
                                                            "hashes_identical": same_h, "excluded_top_folders": excl})
        tests.append({"name": "protected_files_unchanged_incl_v10_results_and_supplement",
                      "status": "PASS" if prot["unchanged"] else "FAIL",
                      "detail": f"created {prot['n_created']}, modified {prot['n_modified']}, deleted {prot['n_deleted']}"})
        tests.append({"name": "frozen_s15_s15a_hashes_unchanged", "status": "PASS" if same_h else "FAIL",
                      "detail": json.dumps({k: (v[:12] if v else None) for k, v in ph1.items()})})
        anchors = compile_anchors(C, r0, det, detx, seeded, paired, ph_metrics, m18_macro) if trained else anchors_det
        labels_ = labels_from(anchors, r0, tests, sel, gate, y18_status)
        ar = reg[reg["hypothesis"] == sel["adopted"]].iloc[0]
        v11 = {"N": {k: int(r0["selected"][f"N_{k}"]) for k in cs},
               "phoebus_common": ph_counts.get(ph_id or "PHOEBUS-1", (None, None))[0],
               "phoebus_ood": ph_counts.get(ph_id or "PHOEBUS-1", (None, None))[1],
               "tableA_exact": r0["verdict"]["tableA_cells_rounding_exact"], "guard_I_max_A": r0["guard"]["I_max_A"],
               "beta_full": beta_full, "beta_fold_min": float(ar["beta_fold_min"]),
               "beta_fold_max": float(ar["beta_fold_max"]),
               "psb_loeo_common": det["macro_rmse"]["PSB|common_targets"], "psb_loeo_rows": det["macro_rmse"]["PSB|E4_rows"],
               "mlr_s1_rows": det["macro_rmse"]["MLR_S1|E1_rows"], "mlr_s4_rows": det["macro_rmse"]["MLR_S4|E4_rows"],
               "psb_phoebus_ood": psb_ood, "psb_2018_pub": psb18_pub, "psb_2018_rule": psb18_rule}
        if trained:
            def sv(model, subset):
                g = seeded[(seeded["model"] == model) & (seeded["subset"] == subset)]
                return float(g["macro_rmse_mean"].iloc[0]) if len(g) else None
            pp = paired[paired["variant"] == "primary"]
            v11.update({"hybrid_loeo": sv("hybrid", "overall"), "direct_loeo": sv("direct", "overall"),
                        "hybrid_dynamic": sv("hybrid", "dynamic"), "pairs_hybrid_better": int(pp["hybrid_better"].sum()),
                        "mean_pairwise_reduction_pct": float(pp["reduction_pct"].mean()),
                        "t010_direct": sv("direct", "after_transition_0-10s"),
                        "t010_hybrid": sv("hybrid", "after_transition_0-10s")})
            if ph_id is not None and ph_metrics is not None and len(ph_metrics):
                def pv(model, subset):
                    g = ph_metrics[(ph_metrics["campaign"] == ph_id) & (ph_metrics["model"] == model) &
                                   (ph_metrics["subset"] == subset)]
                    return float(g["rmse"].mean()) if len(g) else None
                v11.update({"phoebus_hybrid": pv("hybrid", "overall"), "phoebus_direct": pv("direct", "overall"),
                            "phoebus_ood_direct": pv("direct", "high_current_OOD")})
            gm = m18_macro[m18_macro["scope"] == "published_figure10a_set"].set_index("model")["macro_rmse_mean"].to_dict() \
                if m18_macro is not None and len(m18_macro) else {}
            v11.update({"hybrid_2018_pub": gm.get("hybrid"), "direct_2018_pub": gm.get("direct")})
        comparison = v10_v11_comparison(C, v10["values"], v11)
        write_csv(comparison, run_dir / "V10_V11_PUBLISHED_COMPARISON.csv")
        decomposition = evaluation_decomposition(v10, cds, C, ens11) if trained else None
        if decomposition is not None:
            write_csv(decomposition, run_dir / "R1_EVALUATION_POPULATION_DECOMPOSITION.csv")
        tests_df = pd.DataFrame(tests)
        write_csv(anchors, run_dir / "G1_ANCHORS.csv")
        write_csv(tests_df, run_dir / "TESTS.csv")
        write_json(run_dir / "G1_LABELS.json", labels_)
        run_info = {"config_hash": chash, "run_dir": run_dir.name, "supp_sha256": supp["supp_rows_sha256"],
                    "trained": trained}
        write_json(run_dir / "G1_FROZEN_SPEC_FOR_G2.json", frozen_spec_for_g2(C, decision, run_info, sel))
        figs = []
        fig_jobs = [(fig_start_window, (run_dir, C, camps, cds10, cds, cs + ph[:1], figs)),
                    (fig_hypothesis_matrix, (run_dir, C, reg, figs)),
                    (fig_v10_v11, (run_dir, C, comparison, figs)),
                    (fig_2018_fig10a, (run_dir, C, f10, figs)),
                    (fig_anchors, (run_dir, C, anchors, figs))]
        if trained:
            fig_jobs += [(fig_paired, (run_dir, C, paired, figs)),
                         (fig_transition, (run_dir, C, cds, loeo_preds, figs)),
                         (fig_phoebus, (run_dir, C, cds, full_preds, ph_id, full_info, figs))]
        for fn, fa in fig_jobs:
            try:
                fn(*fa)
            except Exception as e:   # a figure failure never invalidates numerical results; it is reported
                tests.append({"name": f"figure_{fn.__name__}", "status": "WARN", "detail": repr(e)[:300]})
        runtime = time.time() - t_start
        ctx = {"labels": labels_, "anchors": anchors, "r0": r0, "decision": decision, "config_hash": chash,
               "runtime_s": runtime, "device": str(device), "sel": sel, "register": reg, "cut_interval": cut_iv,
               "tol_interval": tol_iv, "accounting": accounting, "n_excluded": int(len(evid)), "sensitivity": sens,
               "ph_ident": ph_ident, "pub18_table": pub18_table, "fig10a": f10, "y18_ident": y18_ident,
               "comparison": comparison, "decomposition": decomposition, "seeded": seeded, "paired": paired,
               "m18_macro": m18_macro, "alt1_note": alt1_note, "alt1_summary": alt1_summary, "gate": gate,
               "supp_note": supp_note, "v10": v10, "protected": prot, "protected_hash_same": same_h,
               "preflight": preflight, "lock_note": lock.note, "tests_df": pd.DataFrame(tests)}
        write_report(run_dir, C, ctx)
        write_csv(pd.DataFrame(tests), run_dir / "TESTS.csv")
        receipt = {"script": SCRIPT_NAME, "version": VERSION, "script_sha256": sha256_file(script_path),
                   "train_code_version": TRAIN_CODE_VERSION, "config_hash": chash, "config": C,
                   "created_utc": now_utc(), "runtime_s": round(runtime, 1), "environment": env,
                   "inputs": {"v2": pins, "raw": rawchk},
                   "supplement": {k: v for k, v in supp.items() if k not in ("checks", "row_accounting")},
                   "v10_baseline": {k: v for k, v in v10.items() if k != "values"}, "start_rule_selection": sel,
                   "decision": decision, "deterministic_gate": gate, "labels": labels_, "figures": figs,
                   "trained": trained, "tests": tests,
                   "protected": {k: prot[k] for k in ("unchanged", "files_checked", "n_created", "n_modified",
                                                      "n_deleted")}, "status_lines": STATUS_LINES}
        write_json(run_dir / "S15B_G1_V1_1_RECEIPT.json", receipt)
        zp = make_zip(run_dir, supp_dir, C, script_path)
        log("=" * 100)
        log(f"G1_POPULATION {labels_['G1_POPULATION']} | G1_DETERMINISTIC {labels_['G1_DETERMINISTIC']} | "
            f"G1_STOCHASTIC {labels_['G1_STOCHASTIC']} | gate {labels_['DETERMINISTIC_GATE']} | hard tests "
            f"{labels_['HARD_TESTS']} | G2 gate {labels_['G2_GATE']}")
        nfail = int((anchors["status"] == "FAIL").sum())
        log(f"anchors: {int((anchors['status'] == 'PASS').sum())} PASS, {nfail} FAIL, "
            f"{int((anchors['status'] == 'NOT_RUN').sum())} NOT_RUN (see G1_ANCHORS.csv)")
        log(f"review ZIP: {zp}")
        log(f"runtime {runtime / 60:.1f} min.  {STATUS_LINES}")
        log("No experimental reproduction is claimed until the review ZIP has been independently reviewed.")
        log("=" * 100)
        return {"run_dir": run_dir, "zip": zp, "labels": labels_, "anchors": anchors, "tests": tests,
                "trained": trained, "register": reg, "gate": gate}


def main():
    ap = argparse.ArgumentParser(description="S15B-G1 V1.1: forensic investigation and reproduction of Guerrero et al. (2026)")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent),
                    help="repository root containing FEKKSS_RAW and FEKKSS_CLEAN_V2 (default: script folder)")
    ap.add_argument("--cpu", action="store_true", help="do not use the GPU")
    ap.add_argument("--workers", type=int, default=0, help="Excel reader processes (only if the supplement must be rebuilt)")
    ap.add_argument("--force-unlock", action="store_true", help="remove a lock file even if its process seems alive")
    ap.add_argument("--force-training", action="store_true",
                    help="train even if the deterministic gate fails (recorded; makes the G2 gate NOT_ELIGIBLE)")
    ap.add_argument("--skip-preflight", action="store_true", help="skip the separate-process library preflight")
    ap.add_argument("--self-test", action="store_true", help="run the synthetic software tests only")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):  # Windows: never crash on a non-cp1252 character when output is redirected
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    if a.self_test:
        return self_test()
    try:
        res = run_pipeline(Path(a.root), a, copy.deepcopy(CONFIG), Path(__file__).resolve())
    except StopRun as e:
        log(str(e))
        log("The run stopped at a hard gate. Nothing has been labelled as reproduced. Fix the cause and rerun; "
            "completed checkpoints are reused.")
        return 2
    except KeyboardInterrupt:
        log("Interrupted by the user. Rerun the same command to resume from the last checkpoints.")
        return 130
    if not res.get("trained"):
        log("Exit code 3: stopped before training by the deterministic gate (diagnostic package written).")
        return 3
    return 0


# =============================================================================
# 14. SELF-TEST (synthetic data ONLY; software verification, never scientific evidence)
# =============================================================================
_SYN_COLS = [  # (label, alias, unit, key)
    ("Datum", "Datum", "jjjjmmdd", "date"), ("Uhrzeit", "Zeit", "hh:mm:ss", "clock"),
    ("Zeit fortlaufend", "t", "s", "t_s"), ("Zeit fortlaufend", "t", "h", "t_h"),
    ("Strom Stack 1", "I_Stack-1", "[A]", "I1"), ("Strom Stack 2", "I_Stack-2", "[A]", "I2"),
    ("Stackspannung Stack 1", "U-Stack-1", "[V]", "U1"), ("Stackspannung Stack 2", "U-Stack-2", "[V]", "U2"),
    ("Spannung Netzteil Stack 1", "U_Netz-1", "[V]", "UN1"), ("Spannung Netzteil Stack 2", "U_Netz-2", "[V]", "UN2"),
    ("Temperatur Anodenaustritt Stack 1", "TICAS+12", "[°C]", "Tao1"),
    ("Temperatur Anodenaustritt Stack 2", "TICAS+13", "[°C]", "Tao2"),
    ("Temperatur Anodeneintritt", "TIC11a/b", "[°C]", "Tai"), ("Temperatur Anodenaustritt", "TICAS+12/13", "[°C]", "Tao"),
    ("Temperatur Kathodeneintritt", "TIC21a/b", "[°C]", "Tci"), ("Temperatur Kathodenaustritt", "TICAS+22/23", "[°C]", "Tco"),
    ("Temperatur Anodeneintritt Stack 1", "TIC11a", "[°C]", "Tai1"),
    ("Temperatur Kathodeneintritt Stack 1", "TIC21a", "[°C]", "Tci1"),
    ("Temperatur Kathodenaustritt Stack 1", "TICAS+22", "[°C]", "Tco1"),
    ("Druck Anode", "PIACS+11", "[bar]", "pa"), ("Druck Kathode", "PIACS+21", "[bar]", "pc"),
    ("Druck Anode Stack 1", "PIACS+12", "[bar]", "pa1"), ("Druck Kathode Stack 1", "PIACS+22", "[bar]", "pc1"),
    ("Volumenstrom VE-Wasser Kathode", "FIC-26", "[l/min]", "vec"), ("Volumenstrom VE-Wasser Anode", "FIC-31", "[l/min]", "vea"),
    ("Volumenstrom Anode Stack 1", "FIAS-12", "[l/min]", "fa1"), ("Volumenstrom Kathode Stack 1", "FIAS-22", "[l/min]", "fc1"),
]


def _syn_signals(n, seed, levels, *, gap_at=None, off_periods=(), ve_nan_from=None, dt_s=2.0):
    import numpy as np
    rng = np.random.default_rng(seed)
    t = np.arange(n) * dt_s
    if gap_at is not None:
        t[gap_at:] += 20.0
    seg = max(1, n // len(levels))
    I = np.repeat(levels, seg)[:n]
    I = np.r_[I, np.full(n - len(I), levels[-1])]
    for a, b in off_periods:
        I[a:b] = 0.0
    Ilag = np.zeros(n)
    for i in range(1, n):
        Ilag[i] = Ilag[i - 1] + (I[i] - Ilag[i - 1]) * (dt_s / 20.0)
    beta = 0.011178
    y = beta * Ilag + rng.normal(0, 0.02, n)
    T = 65.0 - 30.0 * np.exp(-t / 600.0) + rng.normal(0, 0.05, n)
    p = 4.46 + rng.normal(0, 0.01, n)
    ve = np.where(rng.random(n) < 0.08, 1.2, 0.005) + rng.normal(0, 0.0005, n)
    sig = {"I1": I / 2, "I2": I / 2, "U1": 41.0 + 0.012 * I, "U2": 41.0 + 0.012 * I, "UN1": 43.0 + 0.012 * I,
           "UN2": 43.0 + 0.012 * I, "Tao1": T, "Tao2": T + 0.1, "Tai": T - 2, "Tao": T + 0.05, "Tci": T - 2.5,
           "Tco": T + 0.2, "Tai1": T - 2.1, "Tci1": T - 2.6, "Tco1": T + 0.25, "pa": p - 0.5, "pc": p + 0.5,
           "pa1": p - 0.5, "pc1": p + 0.5, "vec": ve, "vea": ve * 0.9, "fa1": 8 + 0 * t, "fc1": 9 + 0 * t,
           "h2": y, "t_s": t}
    if ve_nan_from is not None:
        sig["vec"] = sig["vec"].copy()
        sig["vec"][ve_nan_from:] = np.nan
    # recorded plant values have finite decimals; rounding makes the Excel write/read round trip exact, as it is for
    # the real workbooks (V2 and G0 both read the same cells with the same reader)
    return {k: np.round(np.asarray(v, float), 6) for k, v in sig.items()}


def _syn_workbook(path: Path, date: str, sig: dict, *, gas_unit="[m³/h]", gas_scale=1.0, shift=False, blank_at=None):
    import openpyxl, numpy as np
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Messdaten"
    ws.cell(1, 1, "Kennung des Teststandes:"); ws.cell(1, 2, "synthetic")
    ws.cell(1, 3, "Datum Messungsbeginn:"); ws.cell(1, 4, dt.datetime.fromisoformat(date))
    cols = list(_SYN_COLS) + [("Volumenstrom H2-Auslass", "FI-24", gas_unit, "h2")]
    if shift:
        cols = cols[:4] + [("Eingangsleistung", "", "[kW]", "none")] + cols[4:]
    for j, (a_, b_, c_, _k) in enumerate(cols, 1):
        ws.cell(50, j, a_); ws.cell(51, j, b_); ws.cell(52, j, c_)
    n = len(sig["t_s"])
    row = 53
    excel_rows = []
    for i in range(n):
        if blank_at is not None and i == blank_at:
            row += 1                                # an entirely empty worksheet row (skipped by V2)
        for j, (_a, _b, _c, key) in enumerate(cols, 1):
            if key == "date":
                v = int(date.replace("-", ""))
            elif key == "clock":
                v = None
            elif key == "t_h":
                v = float(sig["t_s"][i]) / 3600.0
            elif key == "h2":
                v = float(sig["h2"][i]) / gas_scale
            elif key == "none":
                v = 1.0
            else:
                v = sig[key][i]
                v = None if (isinstance(v, float) and not np.isfinite(v)) else float(v)
            if v is not None:
                ws.cell(row, j, v)
        excel_rows.append(row)
        row += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return excel_rows


def _syn_root(td: Path):
    """Synthetic repository with the real folder layout: FEKKSS_RAW + FEKKSS_CLEAN_V2 (V2 tables built directly
    from the generated values, i.e. independently of the G0 Excel reader) + protected files."""
    import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
    raw = td / "FEKKSS_RAW" / "OFFICIAL_FEKKSS"
    specs = [  # (folder, file, date, n, seed, levels, kwargs, wb kwargs)
        ("2020-11-16_CS", "2020-11-16_Data_measured_Kombi-Current-Step Response_65.C_60min_1.xlsx", "2020-11-16", 900, 1,
         [70, 300, 560, 700, 120, 400], {"gap_at": 450}, {"blank_at": 300}),
        ("2020-11-18_CS", "2020-11-18_Data_measured_Kombi-Current-Step Response_65.C_60min_2.xlsx", "2020-11-18", 900, 2,
         [66, 250, 600, 740, 90, 350], {}, {"shift": True}),
        ("2020-11-19_CS", "2020-11-19_Data_measured_Kombi-Current-Step Response_65.C_60min_3.xlsx", "2020-11-19", 900, 3,
         [66, 320, 520, 735, 200, 450], {}, {}),
        ("2020-11-23_CS", "2020-11-23_Data_measured_Kombi-Current-Step Response_65.C_60min_4.xlsx", "2020-11-23", 900, 4,
         [66, 280, 580, 745, 150, 500], {"ve_nan_from": 600}, {}),
        ("2020-11-03_Kombi-PV-Profile_PHOEBUS-1", "2020-11-03_Data_measured_Kombi-PV-Profile_PHOEBUS-1.xlsx", "2020-11-03",
         700, 5, [100, 500, 900, 850, 300], {}, {}),
        ("2020-11-05_Kombi-PV-Profile_PHOEBUS-2", "2020-11-05_Data_measured_Kombi-PV-Profile_PHOEBUS-2.xlsx", "2020-11-05",
         500, 6, [150, 700, 300], {}, {}),
        ("2018-02-06_Startup-phase", "2018-02-06_Data_startup-phase_manual-mode.xlsx", "2018-02-06", 700, 7,
         [80, 300, 500], {"off_periods": [(0, 40), (350, 380)]}, {}),
        ("2018-02-20_Startup-phase_upto_2A-cm2", "2018-02-20_Data_startup-phase_upto_2A.xlsx", "2018-02-20", 600, 8,
         [200, 600, 700], {}, {"gas_unit": "[l/min]", "gas_scale": 1.0}),
        ("2018-03-14_Startup-phase_ pressure-control-loop", "2018-03-14_Data_startup-phase_pcl.xlsx", "2018-03-14", 80, 9,
         [100, 200], {}, {}),
    ]
    sysrows, stkrows, rmrows, files = [], [], [], []
    for folder, fname, date, n, seed, levels, kw, wkw in specs:
        sig = _syn_signals(n, seed, np.asarray(levels, float), **kw)
        p = raw / folder / fname
        ers = _syn_workbook(p, date, sig, **wkw)
        sha = sha256_file(p)
        pid = sha[:12] + "_S0"
        rp = rel(p, td / "FEKKSS_RAW")
        files.append((pid, folder, fname))
        unit = norm_unit(wkw.get("gas_unit", "[m³/h]"))
        factor = 1.0                     # values are always m3/h in the synthetic files (label conflict for l/min)
        status = "RECORDED_UNIT_FARADAY_CONSISTENT" if unit == "m³/h" else "LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT"
        er = np.asarray(ers, np.int64)
        h2raw = sig["h2"] / wkw.get("gas_scale", 1.0)
        sysrows.append(pd.DataFrame({"part_id": pid, "source_sha256": sha, "rel_path": rp, "sheet": "Messdaten",
                                     "excel_row": er, "date": date, "elapsed_s": sig["t_s"], "I1_A": sig["I1"],
                                     "I2_A": sig["I2"], "h2_out_raw": h2raw, "h2_out_m3h": h2raw * factor,
                                     "h2_unit_status": status, "p_anode1_bar": sig["pa1"], "p_cathode1_bar": sig["pc1"],
                                     "p_anode_sys_bar": sig["pa"], "p_cathode_sys_bar": sig["pc"]}))
        for s in (1, 2):
            stkrows.append(pd.DataFrame({"part_id": pid, "excel_row": er, "stack": s, "u_stack_V": sig[f"U{s}"],
                                         "T_anode_out_C": sig[f"Tao{s}"], "flow_anode_lpm": sig["fa1"],
                                         "flow_cathode_lpm": sig["fc1"], "flow_anode_share_lpm": sig["fa1"],
                                         "flow_cathode_share_lpm": sig["fc1"]}))
        for role, un in (("I_A_1", "a"), ("T_anode_out_C_1", "°c"), ("h2_out_raw", unit)):
            rmrows.append({"part_id": pid, "rel_path": rp, "role": role, "status": "FOUND", "col_letter": "",
                           "label": "", "alias": "", "unit_raw": "", "unit_norm": un,
                           "unit_status": "EXPECTED" if un != "l/min" else "ACCEPTED_VARIANT"})
    rel_dir = td / "FEKKSS_CLEAN_V2" / "RELEASE_31ca56cffbf4"
    rep_dir = td / "FEKKSS_CLEAN_V2" / "REPORTS"
    rel_dir.mkdir(parents=True, exist_ok=True); rep_dir.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(pd.concat(sysrows, ignore_index=True), preserve_index=False),
                   str(rel_dir / "SYSTEM_ROWS.parquet"))
    pq.write_table(pa.Table.from_pandas(pd.concat(stkrows, ignore_index=True), preserve_index=False),
                   str(rel_dir / "STACK_ROWS.parquet"))
    pd.DataFrame(rmrows).to_csv(rep_dir / "ROLE_MAPPING.csv", index=False)
    pd.DataFrame({"part_id": [f[0] for f in files], "label": "synthetic"}).to_csv(rep_dir / "COLUMN_DICTIONARY.csv",
                                                                               index=False)
    outs = {n: {"sha256": sha256_file(rel_dir / n)} for n in ("SYSTEM_ROWS.parquet", "STACK_ROWS.parquet")}
    write_json(rel_dir / "RELEASE_COMPLETE.json", {"outputs": outs})
    (td / "JULICH3_S15_UNIFIED_DIGITAL_TWIN.py").write_text("# synthetic placeholder for the protected S15 script\n")
    (td / "results" / "unified_twin").mkdir(parents=True, exist_ok=True)
    (td / "results" / "unified_twin" / "S15_RECEIPT.json").write_text("{}")
    inv = [sha256_file(p) for p in walk_files(td / "FEKKSS_RAW")]
    C = copy.deepcopy(CONFIG)
    C["pins"].update({"SYSTEM_ROWS.parquet": outs["SYSTEM_ROWS.parquet"]["sha256"],
                      "STACK_ROWS.parquet": outs["STACK_ROWS.parquet"]["sha256"],
                      "ROLE_MAPPING.csv": sha256_file(rep_dir / "ROLE_MAPPING.csv"),
                      "COLUMN_DICTIONARY.csv": sha256_file(rep_dir / "COLUMN_DICTIONARY.csv"),
                      "raw_release_fingerprint": sha256_text("\n".join(sorted(inv))), "raw_file_count": len(inv),
                      "v2_parts": len(files)})
    C["cs_campaigns"] = {f"CS{i + 1}": (files[i][0], f"65.C_60min_{i + 1}") for i in range(4)}
    C["phoebus_candidates"] = {"PHOEBUS-1": (files[4][0], "PHOEBUS-1"), "PHOEBUS-2": (files[5][0], "PHOEBUS-2")}
    C["spec"].update({"epochs": 3, "batch": 32, "seeds": [11, 12]})
    C["t2018"]["min_rows_above_5A"] = 100
    C["fig_dpi"] = 60
    C["alt1"]["policy"] = "always"
    key = g0_extract_key(C)
    C["supp_reuse"] = {"dir": f"SUPP_{key[:12]}", "key": key, "supp_rows_sha256": "unknown-before-first-extraction",
                       "rows": int(sum(len(x) for x in sysrows)), "parts": len(files), "alignment_checked": 3 * len(files)}
    C["v10_baseline"].update({"run_dir": "RUN_synthetic_v10", "script_sha256": "synthetic", "config_hash": "synthetic"})
    C["y2018_published_set"] = [["2018-02-06", "Manual"], ["2018-02-20", "High-current"]]
    return C


def _syn_published(td: Path, C):
    """Synthetic 'published' values computed from the synthetic data under H1a, so that the deterministic gate can pass
    and the training path is exercised. Software test only."""
    import numpy as np
    paths = locate_inputs(td, C)
    v2p = load_v2_parts(paths)
    labels = campaign_labels(C, v2p)
    camps = load_campaigns(paths, C, td / C["supp_dir_name"] / C["supp_reuse"]["dir"], labels)
    cs, ph = list(C["cs_campaigns"]), list(C["phoebus_candidates"])
    dec = {"temp_set": "SYSTEM", "water_set": "VE_MAKEUP", "reading": "A_published",
           "start_rule": "H1a_ELAPSED_GE_100S", "beta_population": "E4"}
    cds = {k: CampData(camps[k], C, dec, "yG") for k in cs + ph}
    _t, pub18 = published_2018_set(camps, labels, C)
    cds.update({l: CampData(camps[l], C, dec, "yV2") for l in pub18.values()})
    P = copy.deepcopy(C["published"])
    P["N"] = {k: int(cds[k].e4.sum()) for k in cs}
    P["tableA"] = {k: {var: [round(v, C["tableA_decimals"][var]) for v in vals]
                       for var, vals in tablea_values(camps[k], C, cds[k].e4, "SYSTEM", "VE_MAKEUP").items()} for k in cs}
    det = deterministic_anchors({k: cds[k] for k in cs}, C, dec)
    b = det["full"]["beta_E4"]
    fb = [v["beta_E4"] for v in det["folds"].values()]
    P.update({"beta_full": round(b, 6), "beta_fold_range": [round(min(fb), 6), round(max(fb), 6)],
              "guard_I_max_A": round(det["full"]["I_max"], 3)})
    psb = det["macro_rmse"]["PSB|common_targets"]
    P["psb_loeo_rmse_derived"] = psb
    P["psb_loeo_rmse_derived_interval"] = [psb * 0.999, psb * 1.001]
    P["mlr_s1_rmse"] = round(det["macro_rmse"]["MLR_S1|E1_rows"], 6)
    P["mlr_s4_rmse"] = round(det["macro_rmse"]["MLR_S4|E4_rows"], 6)
    cd = cds["PHOEBUS-1"]
    I = cd.I[cd.common]
    mo = I > det["full"]["I_max"]
    P["phoebus_common"], P["phoebus_ood"] = int(len(cd.common)), int(mo.sum())
    P["psb_phoebus_ood_rmse"] = round(float(np.sqrt(np.mean((cd.y[cd.common][mo] - b * I[mo]) ** 2))), 6)
    P["t2018"]["psb"] = round(float(np.mean([_psb_rmse(cds[l], b) for l in pub18.values()])), 6)
    C2 = copy.deepcopy(C)
    C2["published"] = P
    C2["phoebus_rule"].update({"common_targets": P["phoebus_common"], "ood_targets": P["phoebus_ood"]})
    return C2


def _syn_fake_v10(td: Path, C):
    """A read-only 'V1.0' result folder (receipt, anchors, ensemble predictions) to exercise the baseline loader, the
    evaluation-population decomposition and the immutability check."""
    import numpy as np, pandas as pd
    B = C["v10_baseline"]
    d = td / B["out_dir_name"] / B["run_dir"]
    d.mkdir(parents=True, exist_ok=True)
    write_json(d / "S15B_G1_RECEIPT.json", {"script_sha256": B["script_sha256"], "config_hash": B["config_hash"],
                                            "version": "1.0.0"})
    ref = B["reference"]
    rows = [{"anchor": f"D1_{k}", "reproduced": v} for k, v in ref["N"].items()]
    rows += [{"anchor": "D4_beta_full", "reproduced": ref["beta_full"]},
             {"anchor": "S1_hybrid_LOEO", "reproduced": ref["hybrid_loeo"]},
             {"anchor": "S2_direct_LOEO", "reproduced": ref["direct_loeo"]},
             {"anchor": "D6_MLR_S1", "reproduced": ref["mlr_s1_rows"]},
             {"anchor": "D6_MLR_S4", "reproduced": ref["mlr_s4_rows"]}]
    pd.DataFrame(rows).to_csv(d / "G1_ANCHORS.csv", index=False)
    sysd = pd.read_parquet(td / "FEKKSS_CLEAN_V2" / "RELEASE_31ca56cffbf4" / "SYSTEM_ROWS.parquet")
    ens = []
    rng = np.random.default_rng(3)
    for k, (pid, _n) in C["cs_campaigns"].items():
        g = sysd[sysd["part_id"] == pid].sort_values("excel_row").iloc[30:]
        I = (g["I1_A"] + g["I2_A"]).to_numpy()
        y = g["h2_out_m3h"].to_numpy()
        ens.append(pd.DataFrame({"campaign": k, "elapsed_s": g["elapsed_s"].to_numpy(), "I_tot_A": I, "y_m3h": y,
                                 "psb": 0.0111 * I, "hybrid_mean5": y + rng.normal(0, 0.05, len(y)),
                                 "direct_mean5": y + rng.normal(0, 0.06, len(y))}))
    pd.concat(ens).to_csv(d / "R1_LOEO_PREDICTIONS_ENSEMBLE.csv.gz", index=False, compression="gzip")
    return d


def _st_check(res, name, cond, detail=""):
    res.append({"test": name, "status": "PASS" if cond else "FAIL", "detail": str(detail)[:300]})
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {detail if not cond else ''}", flush=True)


def _unit_tests(res):
    import numpy as np, torch
    C = copy.deepcopy(CONFIG)
    _st_check(res, "norm_label_unit", norm_label("  Temperatur\xa0Anodeneintritt ") == "temperatur anodeneintritt"
              and norm_unit("[°C]") == "°c" and norm_unit("[m³/h]") == "m³/h")
    _st_check(res, "k_of_16_31", k_of(30.0, C) == 16 and k_of(60.0, C) == 31)
    ok = np.array([1, 1, 1, 0, 1, 1, 1, 1], bool)
    t = np.array([0, 2, 4, 6, 8, 10, 14, 16], float)            # step 10->14 is a gap (4 s)
    _st_check(res, "chain_runs", list(chain_runs(ok, t, 0.25)) == [1, 2, 3, 0, 1, 2, 1, 2])
    I = np.linspace(50, 700, 200); y = 0.011178 * I
    _st_check(res, "beta_ls_exact", abs(beta_ls(I, y) - 0.011178) < 1e-12)
    X = np.random.default_rng(0).normal(size=(100, 3)); yy = 1.5 + X @ np.array([0.2, -0.3, 0.7])
    _st_check(res, "ols_exact", np.allclose(ols_fit(X, yy), [1.5, 0.2, -0.3, 0.7]))
    m = reg_metrics([1, 2, 3, 4], [1, 2, 3, 5])
    _st_check(res, "reg_metrics", abs(m["rmse"] - 0.5) < 1e-12 and abs(m["mae"] - 0.25) < 1e-12 and
              abs(m["bias_pct"] - 10.0) < 1e-9 and abs(m["r2"] - (1 - 1 / 5)) < 1e-12 and abs(m["nrmse_pct"] - 50 / 3) < 1e-9)
    _st_check(res, "quantile_hazen", abs(qstats([1, 2, 3, 4], C)[2] - 2.5) < 1e-12)
    tt = np.arange(0, 200, 2.0); II = np.where(tt < 100, 100.0, 500.0)
    dd = d60(tt, II, 60.0)
    brute = [np.std(II[(tt > tt[i] - 60) & (tt <= tt[i])], ddof=1) if ((tt > tt[i] - 60) & (tt <= tt[i])).sum() > 1
             else np.nan for i in range(len(tt))]
    _st_check(res, "d60_matches_bruteforce", np.allclose(dd, brute, equal_nan=True))
    tl = np.arange(0, 40000, 2.0)
    Il = 100.0 + np.random.default_rng(1).normal(0, 0.5, len(tl))
    Il = Il + np.where(tl >= 10000, 400.0, 0.0) - np.where(tl >= 10100, 200.0, 0.0) + np.where(tl >= 30000, 300.0, 0.0)
    tr = detect_transitions(tl, Il, C)          # 10100 s step is inside the 300 s refractory interval
    _st_check(res, "transition_detection_refractory", len(tr) == 2 and abs(tr[0] - 10000) < 1e-9 and
              abs(tr[1] - 30000) < 1e-9, tr)
    lab = interval_labels(np.array([9990.0, 10005.0, 10025.0, 10070.0, 10300.0]), tr, C)
    _st_check(res, "interval_labels", list(lab) == ["", "0-10s", "10-30s", "60-120s", ">=120s"], list(lab))
    g = guard(np.array([10.0, 50.0, 800.0]), 37.35, 762.188)
    _st_check(res, "guard", list(g) == [0.0, 1.0, 0.0])
    torch.manual_seed(0)
    net = make_net(14, 64, 0.1)
    matlab_init_(net, torch.Generator().manual_seed(3))
    Whh = net.lstm.weight_hh_l0.detach()
    bih, bhh, wih = net.lstm.bias_ih_l0.detach(), net.lstm.bias_hh_l0.detach(), net.lstm.weight_ih_l0.detach()
    _st_check(res, "matlab_init", float(bih[64:128].min()) == 1.0 and float(bih[:64].abs().max()) == 0.0 and
              float(bhh.abs().max()) == 0.0 and torch.allclose(Whh.T @ Whh, torch.eye(64), atol=1e-5) and
              float(wih.abs().max()) <= math.sqrt(6 / (14 + 256)) + 1e-7)
    for p in net.parameters():
        p.grad = torch.ones_like(p) * 10.0
    clip_per_learnable_(net, 1.0)
    norms = [float(torch.sqrt(sum((p.grad ** 2).sum() for p in grp))) for grp in _learnable_groups(net)]
    _st_check(res, "clip_per_learnable", all(abs(n - 1.0) < 1e-5 for n in norms), norms)
    Xd = torch.randn(300, 14)
    ends = np.array([100, 150, 200])
    p0 = predict_windows(net, Xd, ends[:1], 16, torch.device("cpu"), 64)
    X1 = Xd.clone(); X1[101:] += 100.0
    p1 = predict_windows(net, X1, ends[:1], 16, torch.device("cpu"), 64)
    X2 = Xd.clone(); X2[100] += 5.0
    p2 = predict_windows(net, X2, ends[:1], 16, torch.device("cpu"), 64)
    _st_check(res, "causality_window", p1[0] == p0[0] and p2[0] != p0[0])
    with tempfile_dir() as td:
        fp = Path(td) / "ptr.parquet"
        fp.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 10\n")
        _st_check(res, "lfs_pointer_detected", is_lfs_pointer(fp))
        # checkpoint resume equivalence and incompatible-checkpoint refusal
        rng = np.random.default_rng(5)
        Xn = rng.normal(size=(600, 14)).astype(np.float32)
        tgt = rng.normal(size=600)
        job = {"model": "hybrid", "K": 16, "hidden": 8, "residual": True, "dropout": 0.1, "seed": 7,
               "ends": np.arange(20, 600), "epochs": 4, "batch": 64, "lr": 1e-3, "betas": [0.9, 0.999], "eps": 1e-8,
               "l2": 1e-4, "grad_threshold": 1.0, "shuffle": "once", "drop_last": True, "response_scaling": "none",
               "run_hash": "H1"}
        Xt = torch.as_tensor(Xn)
        net_a, _, _, _ = train_lstm(job, Xt, tgt, torch.device("cpu"), Path(td) / "a")
        try:
            train_lstm(job, Xt, tgt, torch.device("cpu"), Path(td) / "b", interrupt_after=2)
        except _Interrupt:
            pass
        net_b, _, _, _ = train_lstm(job, Xt, tgt, torch.device("cpu"), Path(td) / "b")
        same = all(torch.equal(a, b) for a, b in zip(net_a.state_dict().values(), net_b.state_dict().values()))
        _st_check(res, "checkpoint_resume_identical", same)
        try:
            train_lstm(dict(job, run_hash="H2"), Xt, tgt, torch.device("cpu"), Path(td) / "a")
            refused = False
        except StopRun:
            refused = True
        _st_check(res, "incompatible_checkpoint_refused", refused)
    # ---------------- V1.1 unit tests ----------------
    _st_check(res, "v11_supplement_key_unchanged_from_v10", g0_extract_key(CONFIG) == CONFIG["supp_reuse"]["key"],
              g0_extract_key(CONFIG)[:12])
    _st_check(res, "v11_env_safe_openmp_settings", os.environ.get("MKL_THREADING_LAYER") is not None and
              os.environ.get("KMP_DUPLICATE_LIB_OK", "").upper() not in ("TRUE", "1"),
              {k: os.environ.get(k) for k in list(ENV_DEFAULTS) + ["KMP_DUPLICATE_LIB_OK"]})
    n = 120
    t = np.r_[0.3, 6.0 + 2.0 * np.arange(n - 1)]
    camp = {"a": {"t": t, "excel_row": np.arange(53, 53 + n),
                  **{c: np.full(n, 4.46) for c in C["s4_pressure"]}}}
    e4 = np.ones(n, bool); e4[:5] = False
    k1, _ = start_keep(camp, e4, "H1a_ELAPSED_GE_100S", C)
    k2, _ = start_keep(camp, e4, "H1b_FIRST_48_DATA_ROWS", C)
    k3, _ = start_keep(camp, e4, "H2_FIRST_43_ELIGIBLE", C)
    k4, h4 = start_keep(camp, e4, "H6_TARGETS_ONLY_AFTER_100S", C)
    _st_check(res, "v11_start_rules", int((~k1).sum()) == int((t < 100).sum()) and int((~k2).sum()) == 48 and
              int((e4 & ~k3).sum()) == 43 and h4 and np.array_equal(k4, k1))
    camp2 = {"a": {"t": 5230.0 + 2.0 * np.arange(n), "excel_row": np.arange(53, 53 + n)}}
    a1, _ = start_keep(camp2, e4, "H1a_ELAPSED_GE_100S", C)
    b1, _ = start_keep(camp2, e4, "H1b_FIRST_48_DATA_ROWS", C)
    _st_check(res, "v11_time_and_row_rules_differ_when_clock_starts_late", a1.all() and int((~b1).sum()) == 48)
    _st_check(res, "v11_rounds_to", rounds_to(26.131, 26.13, 2) and not rounds_to(41.98495, 41.99, 2) and
              rounds_to(41.98676, 41.99, 2) and rounds_to(0.0005, 0.000, 3) is True)
    _st_check(res, "v11_pid_alive", pid_alive(os.getpid()) and not pid_alive(2 ** 22 + 12345))
    with tempfile_dir() as td2:
        lp = Path(td2) / "ACTIVE_RUN.lock"
        lp.write_text(f"pid={2 ** 22 + 12345} host={platform.node()} started=x")
        with RunLock(lp, False) as lk:
            stale_ok = "stale" in lk.note
        lp.write_text(f"pid={os.getpid()} host={platform.node()} started=x")
        try:
            with RunLock(lp, False):
                live_refused = False
        except StopRun:
            live_refused = True
        _st_check(res, "v11_stale_lock_removed_live_lock_refused", stale_ok and live_refused)
    fs = {"X": np.zeros((10, 3), np.float32), "y": np.zeros(10), "I": np.ones(10), "mu": np.zeros(3), "sd": np.ones(3),
          "beta": 0.0111, "I_min": 1.0, "I_max": 2.0}
    h1 = data_fingerprint(fs, np.arange(5))
    fs2 = dict(fs, y=np.r_[np.zeros(9), 1e-9])
    _st_check(res, "v11_data_fingerprint_sensitive", h1 != data_fingerprint(fs2, np.arange(5)) and
              h1 != data_fingerprint(fs, np.arange(1, 6)) and h1 == data_fingerprint(fs, np.arange(5)))
    _st_check(res, "v11_eval_hash_sensitive", eval_hash({"c": np.arange(5)}) != eval_hash({"c": np.arange(1, 6)}))


class tempfile_dir:
    def __enter__(self):
        import tempfile
        self._d = tempfile.mkdtemp(prefix="s15b_g1_")
        return self._d

    def __exit__(self, *a):
        shutil.rmtree(self._d, ignore_errors=True)


def self_test():
    import pandas as pd
    t0 = time.time()
    res = []
    print("S15B-G1 V1.1 SELF-TEST (synthetic data only; software verification, never scientific evidence)", flush=True)
    check_dependencies()
    print("Unit tests:", flush=True)
    _unit_tests(res)
    script = Path(__file__).resolve()
    with tempfile_dir() as td:
        td = Path(td)
        print("Integration test A: no supplement (G0 fallback), real published values -> deterministic gate must FAIL "
              "and stop before training:", flush=True)
        C = _syn_root(td)
        args = argparse.Namespace(cpu=True, workers=2, force_unlock=False, force_training=False, skip_preflight=False)
        outA = run_pipeline(td, args, C, script)
        rdA = outA["run_dir"]
        needA = ["S15B_G1_V1_1_REPORT.md", "S15B_G1_V1_1_RECEIPT.json", "G1_ANCHORS.csv", "G1_LABELS.json", "TESTS.csv",
                 "F_HYPOTHESIS_REGISTER.csv", "F_POPULATION_ACCOUNTING.csv", "F_DETERMINISTIC_GATE.json",
                 "V10_V11_PUBLISHED_COMPARISON.csv", "F_2018_IDENTIFICATION.csv", "PROTECTED_FILES_CHECK.json",
                 C["zip_name"]]
        _st_check(res, "A_diagnostic_outputs_written", all((rdA / n).is_file() for n in needA),
                  [n for n in needA if not (rdA / n).is_file()])
        labA = json.loads((rdA / "G1_LABELS.json").read_text(encoding="utf-8"))
        _st_check(res, "A_gate_failed_no_training", (not outA["trained"]) and labA["G1_STOCHASTIC"] == "NOT_RUN" and
                  labA["DETERMINISTIC_GATE"].startswith("FAIL") and not (rdA / "CKPT").exists() and
                  labA["G2_GATE"] == "NOT_ELIGIBLE", labA)
        regA = pd.read_csv(rdA / "F_HYPOTHESIS_REGISTER.csv")
        _st_check(res, "A_register_complete_none_accepted", len(regA) == len(C["start_exclusion"]["hypotheses"]) and
                  not regA["accepted_by_count_rule"].any())
        supp_dirs = list((td / C["supp_dir_name"]).glob("SUPP_*"))
        al = pd.read_csv(supp_dirs[0] / "ALIGNMENT_CHECK.csv")
        _st_check(res, "A_g0_fallback_alignment_identical", (al["status"] == "IDENTICAL").all() and len(al) == 3 * 9)
        # pin the synthetic supplement exactly as the real V1.0 supplement is pinned
        rec = read_json(supp_dirs[0] / "SUPP_RECEIPT.json")
        C["supp_reuse"].update({"supp_rows_sha256": rec["supp_rows_sha256"], "rows": rec["rows"], "parts": rec["parts"],
                                "alignment_checked": rec["alignment"]["checked"]})
        print("Integration test B: supplement reused + verified, synthetic 'published' values -> rule H1a identified, "
              "gate PASS, training, V1.0 baseline read-only:", flush=True)
        CB = _syn_published(td, C)
        v10dir = _syn_fake_v10(td, CB)
        v10_hash0 = {p.name: sha256_file(p) for p in v10dir.iterdir()}
        outB = run_pipeline(td, args, CB, script)
        rdB = outB["run_dir"]
        labB = json.loads((rdB / "G1_LABELS.json").read_text(encoding="utf-8"))
        regB = pd.read_csv(rdB / "F_HYPOTHESIS_REGISTER.csv").set_index("hypothesis")
        _st_check(res, "B_rule_H1a_adopted_H1c_alias_others_rejected",
                  regB.loc["H1a_ELAPSED_GE_100S", "status"] == "ADOPTED" and
                  regB.loc["H1c_RELATIVE_100S", "status"] == "ACCEPTED_ALIAS" and
                  all(regB.loc[h, "status"] == "REJECTED" for h in ("NONE_V1_0", "H1b_FIRST_48_DATA_ROWS",
                                                                    "H2_FIRST_43_ELIGIBLE", "H5_86S_AFTER_SWITCH_ON",
                                                                    "H6_TARGETS_ONLY_AFTER_100S")),
                  regB["status"].to_dict())
        _st_check(res, "B_gate_pass_and_trained", outB["trained"] and labB["DETERMINISTIC_GATE"] == "PASS" and
                  labB["G1_POPULATION"] == "MATCHES_PUBLISHED_DESCRIPTORS" and
                  labB["G1_DETERMINISTIC"] == "REPRODUCED_WITHIN_TOLERANCE" and labB["G1_STOCHASTIC"] != "NOT_RUN", labB)
        tstB = pd.read_csv(rdB / "TESTS.csv")
        _st_check(res, "B_hard_tests_pass", tstB[tstB["status"] == "FAIL"].empty,
                  tstB[tstB["status"] == "FAIL"].to_dict("records"))
        _st_check(res, "B_supplement_reuse_verified", "supplement_reused_and_verified" in set(tstB["name"]) and
                  len(list((td / C["supp_dir_name"]).glob("SUPP_*"))) == 1)
        needB = ["R1_LSTM_FOLD_SEED_METRICS.csv", "R1_EVALUATION_POPULATION_DECOMPOSITION.csv", "R1_2018_MACRO.csv",
                 "F_EXCLUDED_ROWS_EVIDENCE.csv", "F_CUT_AND_TOLERANCE_INTERVALS.json", "R1_ALT1_DIAGNOSTIC_SUMMARY.csv",
                 "FIG_V11_1_START_WINDOW.png", "FIG_V11_2_HYPOTHESIS_REGISTER.png", "FIG_V11_3_V10_V11_PUBLISHED.png",
                 "FIG_G1_4_PHOEBUS.png", "G1_FROZEN_SPEC_FOR_G2.json"]
        _st_check(res, "B_outputs_written", all((rdB / n).is_file() for n in needB),
                  [n for n in needB if not (rdB / n).is_file()])
        ev = pd.read_csv(rdB / "F_EXCLUDED_ROWS_EVIDENCE.csv")
        _st_check(res, "B_excluded_rows_all_before_cut", len(ev) > 0 and bool((ev["elapsed_s"] < 100).all()))
        acc = pd.read_csv(rdB / "F_POPULATION_ACCOUNTING.csv").set_index("campaign")
        _st_check(res, "B_accounting_consistent", all(acc.loc[k, "L6_model_eligible_V11"] == CB["published"]["N"][k] and
                                                      acc.loc[k, "L4_model_eligible_E4_S4_finite_V10"] -
                                                      acc.loc[k, "L5_rows_removed_by_start_rule"] ==
                                                      acc.loc[k, "L6_model_eligible_V11"] for k in CB["cs_campaigns"]))
        spec = read_json(rdB / "G1_FROZEN_SPEC_FOR_G2.json")
        _st_check(res, "B_g2_spec_marks_rule_native_only",
                  "NATIVE REPRODUCTION ONLY" in spec["native_reproduction_population_rule"]["scope"])
        m18 = pd.read_csv(rdB / "R1_2018_MACRO.csv")
        _st_check(res, "B_2018_published_set_scope", (m18["scope"] == "published_figure10a_set").any())
        _st_check(res, "B_v10_baseline_untouched", {p.name: sha256_file(p) for p in v10dir.iterdir()} == v10_hash0 and
                  bool(read_json(rdB / "PROTECTED_FILES_CHECK.json")["unchanged"]))
        with zipfile.ZipFile(rdB / CB["zip_name"]) as z:
            names = z.namelist()
        _st_check(res, "B_zip_contents", any(n.endswith("S15B_G1_V1_1_REPORT.md") for n in names) and
                  any(n.endswith("F_HYPOTHESIS_REGISTER.csv") for n in names) and
                  not any(n.endswith(".pt") or n.endswith(".tiff") for n in names))
        t_r = time.time()
        outC = run_pipeline(td, args, CB, script)
        sameC = outC["anchors"][["anchor", "status", "reproduced"]].astype(str).equals(
            outB["anchors"][["anchor", "status", "reproduced"]].astype(str))
        _st_check(res, "C_rerun_reuses_checkpoints_identical_results", sameC, f"{time.time() - t_r:.1f} s")
        # a corrupted (edited) supplement report must stop the run without modifying anything
        sd = td / C["supp_dir_name"] / C["supp_reuse"]["dir"]
        alp = sd / "ALIGNMENT_CHECK.csv"
        txt = alp.read_text(encoding="utf-8")
        alp.write_text(txt.replace("IDENTICAL", "MISMATCH", 1), encoding="utf-8")
        try:
            run_pipeline(td, args, CB, script)
            caught = False
        except StopRun as e:
            caught = "does not verify" in str(e)
        alp.write_text(txt, encoding="utf-8")
        _st_check(res, "D_corrupted_supplement_stops_run", caught)
        # alignment proof (G0 fallback) must catch a single corrupted V2 value
        sysf = td / "FEKKSS_CLEAN_V2" / "RELEASE_31ca56cffbf4" / "SYSTEM_ROWS.parquet"
        d = pd.read_parquet(sysf)
        d.loc[d.index[10], "h2_out_raw"] = d.loc[d.index[10], "h2_out_raw"] + 1e-6
        d.to_parquet(sysf, index=False)
        C3 = copy.deepcopy(CB)
        C3["pins"]["SYSTEM_ROWS.parquet"] = sha256_file(sysf)
        k3 = g0_extract_key(C3)
        C3["supp_reuse"].update({"key": k3, "dir": f"SUPP_{k3[:12]}"})
        write_json(sysf.parent / "RELEASE_COMPLETE.json",
                   {"outputs": {"SYSTEM_ROWS.parquet": {"sha256": C3["pins"]["SYSTEM_ROWS.parquet"]},
                                "STACK_ROWS.parquet": {"sha256": C3["pins"]["STACK_ROWS.parquet"]}}})
        try:
            run_pipeline(td, args, C3, script)
            caught = False
        except StopRun as e:
            caught = "alignment" in str(e).lower()
        _st_check(res, "E_alignment_mismatch_stops_run", caught)
        C4 = copy.deepcopy(CB)
        C4["pins"]["STACK_ROWS.parquet"] = "0" * 64
        try:
            run_pipeline(td, args, C4, script)
            caught = False
        except StopRun as e:
            caught = "pin" in str(e).lower() or "changed" in str(e).lower() or "key" in str(e).lower()
        _st_check(res, "F_wrong_pin_stops_run", caught)
        try:
            fold_setup({"A": None}, ["A"], ["A"], {}, C)
            caught = False
        except StopRun:
            caught = True
        _st_check(res, "G_leakage_guard_overlap_refused", caught)
    n_fail = sum(r["status"] == "FAIL" for r in res)
    print(f"SELF-TEST {'PASSED' if n_fail == 0 else 'FAILED'}: {len(res) - n_fail}/{len(res)} checks in "
          f"{time.time() - t0:.0f} s (synthetic data only; no scientific claim)", flush=True)
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
