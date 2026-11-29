#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
JULICH3_S15B_GUERRERO_REPRODUCTION.py — S15B-G0 + S15B-G1                                       Version 1.0.0

PURPOSE (beginner summary)
  Independent reproduction of the published hydrogen-flow model of
    Guerrero-Rodriguez, Ramirez-Rivera & Ramos Ciprian (2026), "Dynamic PEM Hydrogen Prediction Across Operating
    Domains: Cross-Campaign Transferability and Applicability-Aware Modeling", Hydrogen 7, 154,
    doi:10.3390/hydrogen7040154
  on the same public Juelich FEKKSS data, BEFORE any comparison with our frozen G5 model (that is S15B-G2, not here).

  The script runs two stages automatically, in one command:
    G0  Supplementary sensor extraction. Six of Guerrero's 14 "S4" predictors are not in FEKKSS_CLEAN_V2
        (four system-level process temperatures and two make-up water flows). They are read label-by-label from the
        original Excel workbooks (read-only) into a separate, frozen dataset FEKKSS_S4_SUPPLEMENT_V1 that is keyed to
        the V2 rows. Three channels already in V2 are re-read and must be IDENTICAL to V2 on every row (alignment proof).
    G1  Reproduction of Guerrero's published protocol:
          R0  population and sensor-mapping identification against Guerrero's Tables A1/A2 (target-free except the
              published H2 quantiles); deterministic, pre-registered decision order.
          R1a deterministic anchors: PSB coefficient beta_I, guard limits, PSB and MLR leave-one-experiment-out errors.
          R1b PSB-ResLSTM-G (30 s, 64 units) and Direct LSTM-S4 (60 s, 64 units), 4 LOEO folds x 5 published seeds.
          R1c full-family training (4 Current-Step campaigns) and PHOEBUS cross-profile test (campaign identified by a
              pre-registered count rule) .
          R1d locked 2018 cross-era test re-created by Guerrero's published eligibility rules (campaign set NOT
              VERIFIABLE; labelled).
        Results are compared with the published values under pre-registered tolerances and labelled.

WHAT THIS SCRIPT DOES NOT DO
  - No G5, no G2 benchmark, no Franic, no Sakas, no architecture search, no hyper-parameter tuning.
  - ALT-1 (one pre-registered alternative training bundle) is run ONLY as a reproduction DIAGNOSTIC when the primary
    stochastic anchors fail; it never changes the specification frozen for S15B-G2.
  - It never modifies FEKKSS_RAW, FEKKSS_CLEAN_V2, S15 or S15A files. A before/after snapshot of every file outside
    the two output folders proves this (PROTECTED_FILES_CHECK.json).
  - No Health Index, SOH or RUL values: HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED;
    RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.

EXACTNESS (what can and cannot be claimed)
  Data population, PSB and MLR are closed-form and can be reproduced exactly. The LSTMs were trained in MATLAB R2026a;
  PyTorch uses different random-number streams, so an exact numerical reproduction of the LSTM results is impossible.
  The best achievable label is "independent reimplementation; stochastic results consistent within pre-registered
  tolerances". Unreported training details follow MATLAB defaults and are listed as ASSUMPTIONS in the report.

USAGE (Windows, Anaconda Prompt, from the repository root, e.g. D:\\JULICH_REPRO_TEST)
  conda activate helsinki_hres
  python JULICH3_S15B_GUERRERO_REPRODUCTION.py --root .
  Options: --cpu (no GPU)  --workers N (Excel reader processes)  --force-unlock  --self-test (synthetic tests only)

OUTPUTS
  <root>\\FEKKSS_S4_SUPPLEMENT_V1\\SUPP_<hash>\\   frozen supplementary dataset (+ completeness/alignment reports)
  <root>\\S15B_GUERRERO_REPRODUCTION\\RUN_<hash>\\  results, figures, report, receipt, checkpoints
  <root>\\S15B_GUERRERO_REPRODUCTION\\RUN_<hash>\\S15B_G1_GUERRERO_REPRODUCTION_REVIEW.zip   compact review package
"""
from __future__ import annotations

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
import sys
import time
import zipfile
from pathlib import Path

VERSION = "1.0.0"
SCRIPT_NAME = "JULICH3_S15B_GUERRERO_REPRODUCTION.py"
EXTRACT_VERSION = "G0-X1.0.0"   # change only if the Excel extraction logic changes

# =============================================================================
# 1. CENTRAL CONFIGURATION  (any change -> new configuration hash -> new run folder; nothing is overwritten)
# =============================================================================
CONFIG = {
    # ---------------- folders (relative to --root) ----------------
    "raw_dir": "FEKKSS_RAW",
    "clean_dir": "FEKKSS_CLEAN_V2",
    "release_name": "RELEASE_31ca56cffbf4",
    "supp_dir_name": "FEKKSS_S4_SUPPLEMENT_V1",
    "out_dir_name": "S15B_GUERRERO_REPRODUCTION",
    "zip_name": "S15B_G1_GUERRERO_REPRODUCTION_REVIEW.zip",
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
    # files that must be byte-identical before and after this run (reported; never written by this script)
    "protected_hashes": ["JULICH3_S15_UNIFIED_DIGITAL_TWIN.py", "results/unified_twin/S15_RECEIPT.json",
                         "results/unified_twin/SCENARIO_PLANT_RULES_P2.json",
                         "checks/S15A_TURBULENCE_ROBUSTNESS_2026-11-27.md"],
    "s15_script_sha256": "05aa7255b122a2b6fdc8ae05b9bda77db8c96e44ed55f688d46ebcdb886c1911",
    # ---------------- G0: label-based extraction ----------------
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
    # pre-registered eligibility readings, tried in this order (identification against published counts only)
    "readings": [
        {"id": "A_published", "current_op": "gt", "target_floor": True, "n_population": "S4"},
        {"id": "B_current_ge", "current_op": "ge", "target_floor": True, "n_population": "S4"},
        {"id": "C_S1_population", "current_op": "gt", "target_floor": True, "n_population": "S1"},
        {"id": "D_no_target_floor", "current_op": "gt", "target_floor": False, "n_population": "S4"},
    ],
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
    # ---------------- published model specification (Guerrero Tables 4, Section 2.3-2.5) ----------------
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
    # ---------------- 2018 locked test (published eligibility, Section 2.7) ----------------
    "t2018": {"min_rows_above_5A": 300, "median_dt_range_s": [1.9, 2.1],
              "families": [["upto_2a", "High-current"], ["pressure-control", "Pressure-control"],
                           ["temperature-control", "Temperature-control (not in Guerrero families)"],
                           ["heating-up", "Heating-up (not in Guerrero families)"],
                           ["emergency-stop", "Emergency-stop (not in Guerrero families)"],
                           ["startup-phase", "Manual"]],
              "restricted_pool_note": "folder-named Feb-Apr 2018 campaigns of the three Guerrero families"},
    # ---------------- PHOEBUS identification rule (pre-registered, target-free) ----------------
    "phoebus_rule": {"common_targets": 13978, "tol_common_frac": 0.01, "ood_targets": 4167, "tol_ood_frac": 0.02},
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
        "mlr_s1_rmse": 0.264, "mlr_s4_rmse": 0.246,
        "phoebus_common": 13978, "phoebus_ood": 4167, "psb_phoebus_ood_rmse": 0.237,
        "hybrid_loeo_rmse": 0.156, "direct_loeo_rmse": 0.172, "hybrid_dynamic_rmse": 0.317,
        "pairs_hybrid_better": 20, "pairs_total": 20, "mean_pairwise_reduction_pct": 10.4,
        "transition_0_10": {"direct": 0.706, "hybrid": 0.794},
        "phoebus_hybrid": 0.361, "phoebus_direct": 0.931, "phoebus_ood_direct": 1.559,
        "t2018": {"psb": 0.547, "hybrid": 1.344, "direct": 3.257, "campaigns": 11,
                  "families": {"Manual": 4, "High-current": 2, "Pressure-control": 5}},
        "inflation_2018": {"psb": 2.05, "hybrid": 8.64, "direct": 18.94},
    },
    # ---------------- pre-registered tolerances ----------------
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
       "pass": "#0aac23", "fail": "#dc3c3d", "warn": "#fbb315", "grid": "#d9d9d9", "muted": "#666666"}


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


class RunLock:
    """Prevents two simultaneous runs writing into the same output folder."""

    def __init__(self, path: Path, force: bool):
        self.path, self.force, self.fd = Path(path), force, None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and self.force:
            self.path.unlink()
        try:
            self.fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(self.fd, f"pid={os.getpid()} started={now_utc()}".encode())
        except FileExistsError:
            raise StopRun(f"STOP: another run seems active (lock file {self.path}). "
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


class CampData:
    """Model-ready arrays of one campaign under ONE identification decision (reading, temperature set, water set)."""

    def __init__(self, camp, C, decision: dict, target: str = "yG"):
        import numpy as np
        rd = next(r for r in C["readings"] if r["id"] == decision["reading"])
        self.label, self.part_id, self.date = camp["label"], camp["part_id"], camp["date"]
        self.e1, self.e4, self.X = eligibility(camp, C, rd, decision["temp_set"], decision["water_set"], target)
        a = camp["a"]
        self.y = a[target].copy()
        self.I = a["Itot"].copy()
        self.t = a["t"].copy()
        self.n = len(self.y)
        tol = C["dt_tolerance_frac"]
        self.run_r1 = chain_runs(self.e4, self.t, tol)
        hist_ok = np.isfinite(self.X).all(axis=1) & np.isfinite(self.y)
        self.run_r2 = chain_runs(hist_ok, self.t, tol)
        self.K = {m: k_of(v["history_s"], C) for m, v in C["spec"]["models"].items()}
        self.ends = {m: np.flatnonzero(self.run_r1 >= k) for m, k in self.K.items()}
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


def n_check(n_ours, n_pub, C):
    t = C["tolerances"]
    d = abs(n_ours - n_pub)
    if d <= max(t["N_abs"], t["N_rel_pass"] * n_pub):
        return "PASS"
    if d <= t["N_rel_warn"] * n_pub:
        return "WARN"
    return "FAIL"


def r0_identify(camps, C):
    """Evaluate every pre-registered (temperature set, water set, reading) combination on CS1-CS4 and select the first
    one, in the fixed order, that reproduces the published eligible counts (D1) AND the temperature and water
    distributions (D2). Nothing here uses model predictions."""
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
            mask = e4 if rd["n_population"] == "S4" else e1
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
                                "status": "PASS" if ok else "FAIL"})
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
                "rule": rule, "beta_population": "E4"}
    comp = pd.DataFrame(details[(sel["temp_set"], sel["water_set"], sel["reading"])])
    # candidate summaries for the report (same reading as selected)
    cand = pop[pop["reading"] == sel["reading"]][["temp_set", "water_set", "D1_counts", "D2_mean_temperature_C",
                                                  "D2_total_water_flow_lpm"]].copy()
    # voltage diagnostic: power-supply voltage instead of stack voltage (never used as a predictor)
    rd = next(r for r in C["readings"] if r["id"] == sel["reading"])
    vdiag = []
    for k in cs:
        e1, e4, _ = eligibility(camps[k], C, rd, sel["temp_set"], sel["water_set"], "yG")
        mask = e4 if rd["n_population"] == "S4" else e1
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
        if e4.any():
            imax = max(imax, float(camps[k]["a"]["Itot"][e4].max()))
            imin = min(imin, float(camps[k]["a"]["Itot"][e4].min()))
    d3 = {"I_max_A": imax, "I_min_A": imin, "published_I_max_A": pub["guard_I_max_A"],
          "published_I_min_A_tableA1": pub["guard_I_min_A_tableA1"],
          "status": "PASS" if (abs(imax - pub["guard_I_max_A"]) <= tol["guard_abs_A"]) else "FAIL"}
    groups = {v: sel[f"D2_{v}"] for v in TABLEA_VARS}
    verdict = {"D1": sel["D1_counts"], "D2": groups, "D3": d3["status"],
               "G1_DATA": "IDENTICAL" if (sel["D1_counts"] == "PASS" and all(g == "PASS" for g in groups.values())
                                          and d3["status"] == "PASS") else "NOT_IDENTICAL"}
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


class _Interrupt(Exception):
    """Raised only by the self-test to simulate a crash after a given epoch."""


def run_model_job(job, fs, device, ckdir: Path, eval_ends: dict, C):
    """Train (or reuse) one model and predict the requested evaluation rows. Returns predictions in physical units
    (hybrid: beta*I + guard*residual; direct: y). Predictions are cached in PRED.npz with the run hash."""
    import numpy as np, torch
    pf = ckdir / "PRED.npz"
    if pf.is_file():
        z = np.load(pf, allow_pickle=False)
        if str(z["run_hash"]) == job["run_hash"] and all(f"p__{k}" in z.files for k in eval_ends):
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
    np.savez_compressed(tmp, run_hash=np.array(job["run_hash"]), hist=np.array(json.dumps(hist)),
                        **{f"p__{k}": v for k, v in preds.items()})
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
                rh = sha256_text(json.dumps([base_hash, variant, "LOEO", k, model, seed, spec], sort_keys=True))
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
            rh = sha256_text(json.dumps([base_hash, "primary", "FULL", model, seed, spec, sorted(transfer_labels)],
                                        sort_keys=True))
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


def t2018_metrics(cds, elig, preds):
    import pandas as pd
    rows = []
    for _, r in elig[elig["eligible"]].iterrows():
        lab = r["campaign"]
        cd = cds[lab]
        if len(cd.common) == 0:
            continue
        y = cd.y[cd.common]
        for (l2, model, seed), p in preds.items():
            if l2 == lab:
                rows.append({"campaign": lab, "family": r["family"], "restricted_pool": r["restricted_pool"],
                             "model": model, "seed": seed, **reg_metrics(y, p)})
    return pd.DataFrame(rows)


def macro_2018(m18, pool_col=None):
    """Per seed macro over campaigns, then mean over seeds (PSB deterministic)."""
    import pandas as pd
    if m18.empty:
        return pd.DataFrame(columns=["scope", "model", "macro_rmse_mean", "macro_rmse_sd_over_seeds", "campaigns"])
    out = []
    scopes = [("all_eligible", m18)]
    scopes += [(f"family:{f}", g) for f, g in m18.groupby("family")]
    scopes += [("restricted_pool", m18[m18["restricted_pool"]])]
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
# 11. ANCHORS, VERDICT LABELS AND THE SPECIFICATION FROZEN FOR S15B-G2
# =============================================================================
def _rel_status(rep, pub, rel_tol):
    if rep is None or not math.isfinite(rep):
        return "FAIL"
    return "PASS" if abs(rep - pub) <= rel_tol * abs(pub) else "FAIL"


def compile_anchors(C, r0, det, seeded, paired, ph_ident, ph_id, ph_metrics, m18_macro, loeo_psb_macro):
    import pandas as pd
    pub, tol = C["published"], C["tolerances"]
    A = []

    def add(aid, desc, published, reproduced, tolerance, status, kind, binding=True, note=""):
        A.append({"anchor": aid, "description": desc, "published": published, "reproduced": reproduced,
                  "tolerance": tolerance, "status": status, "kind": kind, "binding": binding, "note": note})
    sel = r0["selected"]
    for k in C["cs_campaigns"]:
        add(f"D1_{k}", f"Eligible observations {k}", pub["N"][k], sel[f"N_{k}"],
            f"<= max({tol['N_abs']}, {tol['N_rel_pass']:.1%})", sel[f"N_{k}_status"], "deterministic")
    comp = r0["tablea_comparison"]
    for var in TABLEA_VARS:
        g = comp[comp["variable"] == var]
        worst = float((g["abs_difference"].abs() / g["tolerance"]).max()) if len(g) else float("nan")
        add(f"D2_{var}", f"Table A1/A2 {var} (5 statistics x 4 campaigns)", "Tables A1/A2",
            round(worst, 3), "worst |diff|/tolerance <= 1", sel[f"D2_{var}"], "deterministic",
            note="reproduced = worst ratio of |difference| to tolerance")
    gd = r0["guard"]
    add("D3_guard_Imax", "Guard upper current limit, full CS family (A)", pub["guard_I_max_A"], gd["I_max_A"],
        f"+/-{tol['guard_abs_A']} A", gd["status"], "deterministic")
    bp = det["beta_population_adopted"]
    add("D4_beta_full", f"PSB beta_I full family ({bp} rows)", pub["beta_full"], det["full"][f"beta_{bp}"],
        f"+/-{tol['beta_abs']}", det[f"D4_beta_{bp}"], "deterministic",
        note="fold values: " + ", ".join(f"{k} {v[f'beta_{bp}']:.6f}" for k, v in det["folds"].items()))
    add("D5_PSB_LOEO", "PSB LOEO macro RMSE on common targets (m3/h)", round(pub["psb_loeo_rmse_derived"], 4),
        loeo_psb_macro, f"+/-{tol['deterministic_rmse_rel']:.0%}",
        _rel_status(loeo_psb_macro, pub["psb_loeo_rmse_derived"], tol["deterministic_rmse_rel"]), "deterministic",
        note="published value derived as 0.547 / 2.05 (Guerrero Section 3.7)")
    for mname, key in (("MLR_S1", "mlr_s1_rmse"), ("MLR_S4", "mlr_s4_rmse")):
        pop = "E1_rows" if mname == "MLR_S1" else "E4_rows"
        v = det["macro_rmse"].get(f"{mname}|{pop}", float("nan"))
        add(f"D6_{mname}", f"{mname} LOEO macro RMSE (m3/h)", pub[key], v, f"+/-{tol['deterministic_rmse_rel']:.0%}",
            _rel_status(v, pub[key], tol["deterministic_rmse_rel"]), "deterministic")
    add("D7_PHOEBUS_identification", "PHOEBUS campaign identified by the count rule",
        f"{pub['phoebus_common']} common / {pub['phoebus_ood']} OOD targets", ph_id or "NOT_IDENTIFIED",
        "exactly one candidate within +/-1 % / +/-2 %", "PASS" if ph_id else "FAIL", "deterministic")
    if ph_id:
        g = ph_metrics[(ph_metrics["campaign"] == ph_id) & (ph_metrics["model"] == "PSB") &
                       (ph_metrics["subset"] == "high_current_OOD")]
        v = float(g["rmse"].iloc[0]) if len(g) else float("nan")
        add("D8_PSB_PHOEBUS_OOD", "PSB RMSE, PHOEBUS high-current OOD subset (m3/h)", pub["psb_phoebus_ood_rmse"], v,
            f"+/-{tol['deterministic_rmse_rel']:.0%}", _rel_status(v, pub["psb_phoebus_ood_rmse"],
                                                                   tol["deterministic_rmse_rel"]), "deterministic")
    else:
        add("D8_PSB_PHOEBUS_OOD", "PSB RMSE, PHOEBUS OOD subset", pub["psb_phoebus_ood_rmse"], None, "-",
            "NOT_APPLICABLE", "deterministic", binding=False, note="PHOEBUS not identified")
    v18 = m18_macro[(m18_macro["scope"] == "all_eligible") & (m18_macro["model"] == "PSB")]["macro_rmse_mean"]
    add("D9_PSB_2018", "PSB locked-2018 macro RMSE (rule-based campaign set)", pub["t2018"]["psb"],
        float(v18.iloc[0]) if len(v18) else None, "reported only", "REPORTED", "deterministic", binding=False,
        note="2018 campaign set NOT VERIFIABLE; V2 Faraday-verified target")

    def sval(model, subset):
        g = seeded[(seeded["variant"] == "primary") & (seeded["model"] == model) & (seeded["subset"] == subset)]
        return (float(g["macro_rmse_mean"].iloc[0]), float(g["macro_rmse_sd_over_seeds"].iloc[0])) if len(g) else \
            (float("nan"), float("nan"))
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
    if ph_id:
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
    g = m18_macro[m18_macro["scope"] == "all_eligible"].set_index("model")["macro_rmse_mean"].to_dict() \
        if len(m18_macro) else {}
    if all(k in g for k in ("PSB", "hybrid", "direct")):
        ok = g["PSB"] < g["hybrid"] < g["direct"]
        add("S8_2018_ordering", "Locked 2018 ordering PSB < hybrid < Direct", "0.547 < 1.344 < 3.257",
            f"{g['PSB']:.3f} / {g['hybrid']:.3f} / {g['direct']:.3f}", "ordering", "PASS" if ok else "FAIL",
            "stochastic", binding=False, note="rule-based 2018 set (NOT VERIFIABLE)")
    return pd.DataFrame(A)


def labels_from(anchors, r0, tests):
    a = anchors.set_index("anchor")["status"].to_dict()
    det_ids = ["D4_beta_full", "D5_PSB_LOEO", "D6_MLR_S1", "D6_MLR_S4"]
    if a.get("D7_PHOEBUS_identification") == "PASS":
        det_ids.append("D8_PSB_PHOEBUS_OOD")
    g1_det = "REPRODUCED" if all(a.get(i) == "PASS" for i in det_ids) else "NOT_REPRODUCED"
    s_ids = ["S1_hybrid_LOEO", "S2_direct_LOEO", "S3_hybrid_dynamic", "S4_pairs", "S5_transition_0_10s"]
    npass = sum(a.get(i) == "PASS" for i in s_ids)
    g1_sto = "CONSISTENT" if npass == len(s_ids) else ("PARTIALLY_CONSISTENT" if npass >= 3 else "NOT_CONSISTENT")
    hard_ok = all(t["status"] == "PASS" for t in tests)
    g1_data = r0["verdict"]["G1_DATA"]
    transfer = {"PHOEBUS": "IDENTIFIED" if a.get("D7_PHOEBUS_identification") == "PASS" else "NOT_IDENTIFIED",
                "PHOEBUS_S6": a.get("S6_PHOEBUS", "NOT_APPLICABLE"),
                "PHOEBUS_S7": a.get("S7_PHOEBUS_OOD_direct", "NOT_APPLICABLE"),
                "Y2018_ordering": a.get("S8_2018_ordering", "NOT_AVAILABLE"),
                "Y2018_campaign_set": "NOT_VERIFIABLE (rule-based re-creation)"}
    g2 = ("ELIGIBLE_PENDING_INDEPENDENT_REVIEW" if (g1_data == "IDENTICAL" and g1_det == "REPRODUCED" and hard_ok)
          else "NOT_ELIGIBLE")
    wording = ("independent PyTorch reimplementation; " +
               ("data population reproduced exactly; " if g1_data == "IDENTICAL" else "data population NOT reproduced exactly; ") +
               ("deterministic components reproduced; " if g1_det == "REPRODUCED" else "deterministic components NOT reproduced; ") +
               {"CONSISTENT": "stochastic results consistent with the published values within pre-registered tolerances",
                "PARTIALLY_CONSISTENT": "stochastic results only partially consistent with the published values",
                "NOT_CONSISTENT": "stochastic results NOT consistent with the published values"}[g1_sto])
    return {"G1_DATA": g1_data, "G1_DETERMINISTIC": g1_det, "G1_STOCHASTIC": g1_sto, "G1_TRANSFER": transfer,
            "HARD_TESTS": "PASS" if hard_ok else "FAIL", "G2_GATE": g2, "wording": wording,
            "never_claimed": "exact reproduction of the published LSTM numbers (different framework and RNG)"}


def frozen_spec_for_g2(C, decision, run_info):
    return {"purpose": "Guerrero specification frozen BEFORE S15B-G2; ALT-1 is never selected for G2.",
            "model": "PSB-ResLSTM-G (primary) with PSB backbone; Direct LSTM-S4 only as G1 reproduction anchor",
            "spec": C["spec"], "K": {m: k_of(v["history_s"], C) for m, v in C["spec"]["models"].items()},
            "identification": decision,
            "s4_columns_in_order": s4_columns(C, decision["temp_set"], decision["water_set"]),
            "history_rule": "R1: K contiguous Guerrero-eligible rows (I_tot > 5 A, finite S4 and target, target >= "
                            "-0.02 m3/h), |dt - median dt| <= 0.25 median dt, within one file",
            "guard": "residual active only for I_min_train <= I_tot <= I_max_train (training rows of each fold)",
            "normalisation": "z-score of the 14 predictors from training rows only (ddof = 1); response unscaled",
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
    ax.set_title("S15B-G1: reproduced versus published anchors (Guerrero et al. 2026)", loc="left")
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


def md_table(df, cols=None, floatfmt="{:.4g}", max_rows=200):
    import pandas as pd
    if df is None or len(df) == 0:
        return "_(no rows)_\n"
    d = df[cols] if cols else df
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
    ("One LSTM layer; sequence-to-one ('last') output", "ASSUMPTION (screening architecture; layer count of the final model not restated)"),
    ("Loss = half mean squared error (MATLAB regressionLayer)", "ASSUMPTION (MATLAB default)"),
    ("L2 regularisation 1e-4 on weights only, added to the gradient before clipping", "ASSUMPTION (MATLAB default)"),
    ("Shuffle 'once' before training; incomplete final mini-batch discarded every epoch", "ASSUMPTION (MATLAB default)"),
    ("Initialisation Glorot / orthogonal / unit-forget-gate; FC Glorot, bias 0", "ASSUMPTION (MATLAB default)"),
    ("Gradient clipping: L2 norm per learnable parameter, threshold 1", "PUBLISHED threshold; per-learnable method = MATLAB default"),
    ("Response (residual) not standardised", "ASSUMPTION (MATLAB default)"),
    ("All 40 epochs run, no validation, no early stopping", "ASSUMPTION (LOEO has no validation set)"),
    ("Predictor z-score from training eligible rows, ddof = 1", "AMBIGUOUS in the paper; reading chosen"),
    ("History rule R1: K contiguous eligible rows; |dt - median| <= 0.25 median", "AMBIGUOUS / UNREPORTED tolerance"),
    ("Sensor mapping and eligibility reading", "IDENTIFIED by the pre-registered R0 rule (target-free)"),
    ("PyTorch random streams differ from MATLAB", "exact LSTM reproduction IMPOSSIBLE"),
    ("2018 campaign set", "NOT VERIFIABLE; re-created by the published eligibility rules"),
    ("2018 target unit", "V2 Faraday-verified conversion used (literal Eq. 1 would mis-scale label-conflict files); diagnostic reported"),
]


def write_report(run_dir, C, ctx):
    """Human-readable report with every anchor, label, decision, assumption and limitation."""
    L = ctx["labels"]
    A = ctx["anchors"]
    r0 = ctx["r0"]
    lines = ["# S15B-G1 — Guerrero et al. (2026) PSB-ResLSTM-G: independent reproduction\n",
             f"Script {SCRIPT_NAME} v{VERSION}; configuration `{ctx['config_hash'][:12]}`; created {now_utc()}; "
             f"runtime {ctx['runtime_s'] / 60:.1f} min; device {ctx['device']}.\n",
             "**No experimental reproduction is claimed until this package has been independently reviewed.**\n",
             "## Labels\n",
             f"- G1_DATA = **{L['G1_DATA']}**\n- G1_DETERMINISTIC = **{L['G1_DETERMINISTIC']}**\n"
             f"- G1_STOCHASTIC = **{L['G1_STOCHASTIC']}**\n- Hard software tests = **{L['HARD_TESTS']}**\n"
             f"- PHOEBUS = {L['G1_TRANSFER']['PHOEBUS']}; 2018 campaign set = {L['G1_TRANSFER']['Y2018_campaign_set']}\n"
             f"- S15B-G2 gate = **{L['G2_GATE']}**\n",
             f"Wording allowed by these labels: *{L['wording']}*. Never claimed: {L['never_claimed']}.\n",
             "## Anchors (published versus reproduced)\n",
             md_table(A, ["anchor", "description", "published", "reproduced", "tolerance", "status", "kind", "binding",
                          "note"]),
             "## R0 identification (pre-registered order; no model output used)\n",
             f"Selected: temperature set **{r0['decision']['temp_set']}**, water set **{r0['decision']['water_set']}**, "
             f"eligibility reading **{r0['decision']['reading']}**, PSB population **{ctx['decision']['beta_population']}**. "
             f"Rule: {r0['decision']['rule']}.\n",
             md_table(r0["population_table"].head(12)),
             "\nCandidate sensor mappings (same reading):\n", md_table(r0["candidates"]),
             "\nVoltage channel diagnostic:\n", md_table(ctx["r0"]["voltage_diagnostic"]),
             "\nGuerrero target (Eq. 1, recorded label) versus V2 Faraday-verified target:\n",
             md_table(ctx["target_consistency"]),
             "## LOEO summary (macro over 4 held-out campaigns; mean ± SD over 5 seeds)\n",
             md_table(ctx["seeded"][ctx["seeded"]["subset"].isin(["overall", "dynamic", "stable", "moderate"])]),
             "\nPSB and MLR deterministic anchors (per fold):\n", md_table(ctx["det"]["table"]),
             "\nPaired fold–seed comparison:\n", md_table(ctx["paired"]),
             "## PHOEBUS identification and transfer\n", md_table(ctx["ph_ident"]),
             "\n", md_table(ctx["ph_summary"]),
             "## Locked 2018 re-creation (campaign set NOT VERIFIABLE)\n",
             md_table(ctx["elig18"][["campaign", "date", "family", "s4_and_target_available", "recorded_unit",
                                     "v2_unit_status", "median_dt_s", "operating_rows_E4", "eligible",
                                     "restricted_pool"]]),
             f"\nEligible campaigns: {int(ctx['elig18']['eligible'].sum())} (published: 11; families "
             f"{C['published']['t2018']['families']}).\n", md_table(ctx["m18_macro"]),
             "\nLiteral Eq. 1 target diagnostic (PSB only):\n", md_table(ctx["lit18"]),
             "## ALT-1 diagnostic\n", ctx["alt1_note"] + "\n", md_table(ctx.get("alt1_summary")),
             "## Hard software tests\n", md_table(ctx["tests_df"]),
             "## Protected files\n",
             f"Files outside the two output folders unchanged: **{ctx['protected']['unchanged']}** "
             f"({ctx['protected']['files_checked']} files checked; created {ctx['protected']['n_created']}, modified "
             f"{ctx['protected']['n_modified']}, deleted {ctx['protected']['n_deleted']}). "
             f"Frozen S15/S15A file hashes identical before/after: **{ctx['protected_hash_same']}**.\n",
             "## Assumptions (Guerrero details not reported; MATLAB defaults emulated)\n",
             md_table(__import__("pandas").DataFrame(ASSUMPTIONS, columns=["item", "status"])),
             "## Limitations\n",
             "- PyTorch reimplementation of a MATLAB model; LSTM numbers cannot match exactly.\n"
             "- Guerrero's development campaigns (2020-11-16/18/19/23) lie in our P2/P4 test folds; nothing here is "
             "used to select or tune anything for S15B-G2 (ALT-1 is never selected).\n"
             "- The 2018 campaign list and Guerrero's handling of 2018 unit-label conflicts are not reported.\n"
             "- Table A1/A2 statistics are assumed to be: mean of the two stack voltages, mean of the four S3 "
             "temperatures, mean of the four S4 pressures, sum of the two water flows.\n"
             "- G5 is not part of this stage; no statement about G5 (offline or causal) is made here.\n",
             f"\n{STATUS_LINES}\n"]
    (run_dir / "S15B_G1_REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def make_zip(run_dir: Path, supp_dir: Path, C, script_path: Path):
    zpath = run_dir / C["zip_name"]
    base = "S15B_G1_GUERRERO_REPRODUCTION_REVIEW/"
    tmp = Path(str(zpath) + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(run_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in (".csv", ".json", ".md", ".png", ".gz"):
                z.write(p, base + p.name)
        for n in ("SUPP_RECEIPT.json", "SUPP_REPORT.md", "ALIGNMENT_CHECK.csv", "CHANNEL_COMPLETENESS_BY_PART.csv",
                  "LABEL_ALIAS_LOG.csv", "ROW_ACCOUNTING.csv"):
            p = supp_dir / n
            if p.is_file():
                z.write(p, base + "SUPPLEMENT/" + n)
        if script_path.is_file():
            z.write(script_path, base + "SCRIPT_COPY_" + SCRIPT_NAME)
    os.replace(tmp, zpath)
    return zpath


# =============================================================================
# 13. ORCHESTRATION
# =============================================================================
def window_integrity(cds) -> dict:
    """Hard test: every rows of every model window are Guerrero-eligible rows of the same campaign, contiguous in
    file order (no gap, no file boundary)."""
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
            ok &= cd.e4[rr].all(axis=1) & (cd.run_r1[ends] >= K)
            bad += int((~ok).sum())
            total += int(len(ends))
    return {"name": "window_rows_all_eligible_and_contiguous", "status": "PASS" if bad == 0 else "FAIL",
            "detail": f"{total} windows checked, {bad} invalid"}


def run_pipeline(root: Path, args, C, script_path: Path):
    t_start = time.time()
    check_dependencies()
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")  # deterministic cuBLAS (set before CUDA starts)
    import pandas as pd, torch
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
    with RunLock(out_base / "ACTIVE_RUN.lock", args.force_unlock):
        run_dir.mkdir(parents=True, exist_ok=True)
        log("=" * 100)
        log(f"S15B-G0 + G1  Guerrero et al. (2026) reproduction   v{VERSION}   config {chash[:12]}")
        log(f"root {root}")
        log(f"device {device}{' (' + torch.cuda.get_device_name(0) + ')' if device.type == 'cuda' else ''}; "
            f"Excel reader processes {workers}; output {run_dir}")
        log("=" * 100)
        snap0 = protected_snapshot(root, [C["out_dir_name"], C["supp_dir_name"]])
        ph0 = protected_hashes(root, C)
        tests = []

        log("[1/9] Frozen-input integrity (SHA-256 of V2 tables, reports and every raw workbook) ...")
        pins = verify_pins(paths, C)
        v2parts = load_v2_parts(paths)
        rawchk = verify_raw(paths, C, v2parts, workers)
        env = environment_report(str(device))
        s15 = ph0.get("JULICH3_S15_UNIFIED_DIGITAL_TWIN.py")
        env["s15_script_matches_pin"] = (s15 == C["s15_script_sha256"]) if s15 else None
        write_json(run_dir / "INPUT_PINS.json", {"v2": pins, "raw": rawchk, "protected_hashes_before": ph0})
        write_json(run_dir / "ENVIRONMENT.json", env)
        tests.append({"name": "frozen_input_pins", "status": "PASS", "detail": "V2 tables and reports match pins"})
        tests.append({"name": "raw_release_fingerprint", "status": "PASS",
                      "detail": f"{rawchk['files_found']} files; {rawchk['v2_sources_checked']} V2 sources verified"})
        log(f"      PASS: V2 pins, raw fingerprint ({rawchk['files_found']} files, {rawchk['hash_seconds']} s)")

        log("[2/9] G0 supplementary extraction (label-based, read-only) and alignment proof ...")
        supp = run_g0(paths, C, v2parts, workers, supp_base)
        supp_dir = Path(supp["dir"])
        tests.append({"name": "g0_alignment_identical_to_v2", "status": "PASS",
                      "detail": json.dumps(supp.get("alignment", {}))})

        log("[3/9] Assembling campaigns (Guerrero preprocessing: no S15 rules, no repair, no imputation) ...")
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

        log("[4/9] R0 population and sensor-mapping identification (Tables A1/A2; no model output used) ...")
        r0 = r0_identify(camps, C)
        decision = dict(r0["decision"])
        write_csv(r0["population_table"], run_dir / "R0_POPULATION_CHECK.csv")
        write_csv(r0["tablea_comparison"], run_dir / "R0_TABLE_A_COMPARISON.csv")
        write_csv(r0["candidates"], run_dir / "R0_CHANNEL_CANDIDATES.csv")
        write_csv(r0["voltage_diagnostic"], run_dir / "R0_VOLTAGE_DIAGNOSTIC.csv")
        log(f"      selected: temperatures {decision['temp_set']}, water {decision['water_set']}, reading "
            f"{decision['reading']}; D1 {r0['verdict']['D1']}; D3 {r0['verdict']['D3']}; G1_DATA {r0['verdict']['G1_DATA']}")
        for k in cs:
            log(f"      {k}: N = {r0['selected'][f'N_{k}']:,} (published {C['published']['N'][k]:,}) "
                f"{r0['selected'][f'N_{k}_status']}")

        def build_cds(dec):
            d = {k: CampData(camps[k], C, dec, "yG") for k in cs + ph}
            d.update({k: CampData(camps[k], C, dec, "yV2") for k in y18})
            return d
        log("[5/9] Deterministic anchors (beta_I, guard, PSB, MLR) ...")
        cds = build_cds(decision)
        det = deterministic_anchors(cds, C, decision)
        if det["beta_population_adopted"] != decision["beta_population"]:
            decision["beta_population"] = det["beta_population_adopted"]
            log(f"      rule 4: PSB population switched to {decision['beta_population']} (E4 failed, E1 passed)")
            det = deterministic_anchors(cds, C, decision)
        write_json(run_dir / "R0_DECISION.json", {**decision, "r0_verdict": r0["verdict"], "guard": r0["guard"]})
        write_csv(det["table"], run_dir / "R1_DETERMINISTIC_ANCHORS.csv")
        write_json(run_dir / "R1_BETA_AND_GUARD.json", {k: v for k, v in det.items() if k != "table"})
        log(f"      beta_I full family = {det['full']['beta_' + decision['beta_population']]:.6f} "
            f"(published {C['published']['beta_full']}); guard I_max = {r0['guard']['I_max_A']:.3f} A")
        tests.append(window_integrity(cds))
        if tests[-1]["status"] != "PASS":
            raise StopRun(f"STOP: window integrity test failed: {tests[-1]['detail']}")
        base_hash = sha256_text(json.dumps([chash, supp["supp_rows_sha256"], C["pins"], decision], sort_keys=True))

        elig18 = eligibility_2018(camps, cds, y18, C, decision)
        write_csv(elig18, run_dir / "R1_2018_ELIGIBILITY.csv")
        t18 = [r["campaign"] for _, r in elig18.iterrows() if r["eligible"] and r["common_targets"] > 0]
        n_train = 2 * len(C["spec"]["seeds"]) * (len(cs) + 1)
        alt_policy = C["alt1"]["policy"]
        prog = Progress(n_train + (2 * len(C["spec"]["seeds"]) * len(cs) if alt_policy == "always" else 0), "training")

        log(f"[6/9] PSB-ResLSTM-G and Direct LSTM-S4: {len(cs)} LOEO folds x {len(C['spec']['seeds'])} seeds ...")
        loeo_tab, loeo_preds, fold_info = run_loeo(cds, C, decision, device, ck, base_hash, "primary", prog, tests)
        seeded, per_seed = summarise_seeded(loeo_tab)
        paired = paired_fold_seed(loeo_tab)
        write_csv(loeo_tab, run_dir / "R1_LSTM_FOLD_SEED_METRICS.csv")
        write_csv(seeded, run_dir / "R1_MACRO_SUMMARY.csv")
        write_csv(per_seed, run_dir / "R1_PER_SEED_MACRO.csv")
        write_csv(paired, run_dir / "R1_PAIRED_FOLD_SEED.csv")
        write_json(run_dir / "R1_FOLD_INFO.json", fold_info)
        ens_rows = []
        for k in cs:
            cd = cds[k]
            idx = cd.common
            hy = _ens(loeo_preds, k, "hybrid", C["spec"]["seeds"])
            di = _ens(loeo_preds, k, "direct", C["spec"]["seeds"])
            ens_rows.append(pd.DataFrame({"campaign": k, "elapsed_s": cd.t[idx], "I_tot_A": cd.I[idx], "y_m3h": cd.y[idx],
                                          "psb": loeo_preds[(k, "PSB", None)], "hybrid_mean5": hy, "direct_mean5": di}))
        pd.concat(ens_rows).to_csv(run_dir / "R1_LOEO_PREDICTIONS_ENSEMBLE.csv.gz", index=False, compression="gzip")
        psb_macro = float(loeo_tab[(loeo_tab["model"] == "PSB") & (loeo_tab["subset"] == "overall")]["rmse"].mean())
        g = seeded[seeded["subset"] == "overall"].set_index("model")["macro_rmse_mean"].to_dict()
        log(f"      LOEO macro RMSE: PSB {psb_macro:.4f}, hybrid {g.get('hybrid', float('nan')):.4f}, "
            f"Direct {g.get('direct', float('nan')):.4f} m3/h (published 0.267 / 0.156 / 0.172)")

        log(f"[7/9] Full-family training and transfer: PHOEBUS candidates + {len(t18)} eligible 2018 campaigns ...")
        transfer = [l for l in ph if len(cds[l].common)] + t18
        full_preds, full_info = run_full_family(cds, C, decision, device, ck, base_hash, transfer, prog)
        ph_ident, ph_id, ph_metrics = phoebus_analysis(cds, C, {k: v for k, v in full_preds.items() if k[0] in ph},
                                                       full_info)
        write_csv(ph_ident, run_dir / "R1_PHOEBUS_IDENTIFICATION.csv")
        write_csv(ph_metrics, run_dir / "R1_PHOEBUS_METRICS.csv")
        bad_guard = 0
        for l in ph + t18:
            if l not in transfer:
                continue
            I = cds[l].I[cds[l].common]
            outside = (I < full_info["I_min"]) | (I > full_info["I_max"])
            for s in C["spec"]["seeds"]:
                p = full_preds.get((l, "hybrid", s))
                if p is not None and len(p):
                    bad_guard += int((p[outside] != full_preds[(l, "PSB", None)][outside]).sum())
        tests.append({"name": "guard_hybrid_equals_psb_outside_support", "status": "PASS" if bad_guard == 0 else "FAIL",
                      "detail": f"{bad_guard} rows differ"})
        m18 = t2018_metrics(cds, elig18, {k: v for k, v in full_preds.items() if k[0] in t18})
        m18_macro = macro_2018(m18)
        write_csv(m18, run_dir / "R1_2018_METRICS.csv")
        write_csv(m18_macro, run_dir / "R1_2018_MACRO.csv")
        lit = []
        for l in t18:
            cdg = CampData(camps[l], C, decision, "yG")
            if len(cdg.common):
                lit.append({"campaign": l, "recorded_unit": camps[l]["unit_label"], "c_u": camps[l]["c_u"],
                            "v2_unit_status": camps[l]["v2_unit_status"], "common_targets": int(len(cdg.common)),
                            **reg_metrics(cdg.y[cdg.common], full_info["beta"] * cdg.I[cdg.common])})
        lit18 = pd.DataFrame(lit)
        if len(lit18):
            lit18 = pd.concat([lit18, pd.DataFrame([{"campaign": "MACRO (literal Eq. 1 target, PSB)",
                                                     "rmse": float(lit18["rmse"].mean())}])], ignore_index=True)
        write_csv(lit18, run_dir / "R1_2018_LITERAL_EQ1_DIAGNOSTIC.csv")
        if ph_id:
            log(f"      PHOEBUS identified as {ph_id}")
        else:
            log("      PHOEBUS NOT identified by the pre-registered count rule (both candidates reported, unlabelled)")
        ph_summary = ph_metrics.groupby(["campaign", "identified_as_published_PHOEBUS", "model", "subset"],
                                        dropna=False)["rmse"].agg(["mean", "std", "count"]).reset_index() \
            if len(ph_metrics) else pd.DataFrame()

        anchors = compile_anchors(C, r0, det, seeded, paired, ph_ident, ph_id, ph_metrics, m18_macro, psb_macro)
        pre_labels = labels_from(anchors, r0, tests)
        alt1_note, alt1_summary = "ALT-1 not run (primary stochastic anchors consistent).", None
        run_alt = alt_policy == "always" or (alt_policy == "if_primary_fails" and pre_labels["G1_STOCHASTIC"] != "CONSISTENT")
        if run_alt:
            log("[8/9] ALT-1 reproduction DIAGNOSTIC (z-scored response, shuffle every epoch, no L2); never used for G2 ...")
            if alt_policy != "always":
                prog.total += 2 * len(C["spec"]["seeds"]) * len(cs)
            alt_tab, _, _ = run_loeo(cds, C, decision, device, ck, base_hash, "alt1", prog, [])
            alt_seeded, _ = summarise_seeded(alt_tab)
            alt_paired = paired_fold_seed(alt_tab)
            write_csv(alt_tab, run_dir / "R1_ALT1_DIAGNOSTIC_FOLD_SEED.csv")
            write_csv(alt_seeded, run_dir / "R1_ALT1_DIAGNOSTIC_SUMMARY.csv")
            write_csv(alt_paired, run_dir / "R1_ALT1_DIAGNOSTIC_PAIRED.csv")
            alt1_summary = alt_seeded[alt_seeded["subset"].isin(["overall", "dynamic"])]
            alt1_note = ("ALT-1 was run because the primary stochastic label was " + pre_labels["G1_STOCHASTIC"] +
                         ". It is a reproduction DIAGNOSTIC only and is never selected for S15B-G2.")
        else:
            log("[8/9] ALT-1 diagnostic not required (policy: " + alt_policy + ")")

        log("[9/9] Verdicts, figures, report, receipt and review ZIP ...")
        snap1 = protected_snapshot(root, [C["out_dir_name"], C["supp_dir_name"]])
        prot = protected_diff(snap0, snap1)
        ph1 = protected_hashes(root, C)
        same_h = ph0 == ph1
        write_json(run_dir / "PROTECTED_FILES_CHECK.json", {**prot, "hashes_before": ph0, "hashes_after": ph1,
                                                            "hashes_identical": same_h})
        tests.append({"name": "protected_files_unchanged", "status": "PASS" if prot["unchanged"] else "FAIL",
                      "detail": f"created {prot['n_created']}, modified {prot['n_modified']}, deleted {prot['n_deleted']}"})
        tests.append({"name": "frozen_s15_s15a_hashes_unchanged", "status": "PASS" if same_h else "FAIL",
                      "detail": json.dumps({k: (v[:12] if v else None) for k, v in ph1.items()})})
        labels_ = labels_from(anchors, r0, tests)
        tests_df = pd.DataFrame(tests)
        write_csv(anchors, run_dir / "G1_ANCHORS.csv")
        write_csv(tests_df, run_dir / "TESTS.csv")
        write_json(run_dir / "G1_LABELS.json", labels_)
        run_info = {"config_hash": chash, "run_dir": run_dir.name, "supp_sha256": supp["supp_rows_sha256"]}
        write_json(run_dir / "G1_FROZEN_SPEC_FOR_G2.json", frozen_spec_for_g2(C, decision, run_info))
        figs = []
        for fn, fa in ((fig_anchors, (run_dir, C, anchors, figs)), (fig_paired, (run_dir, C, paired, figs)),
                       (fig_transition, (run_dir, C, cds, loeo_preds, figs)),
                       (fig_phoebus, (run_dir, C, cds, full_preds, ph_id, full_info, figs))):
            try:
                fn(*fa)
            except Exception as e:   # a figure failure never invalidates numerical results; it is reported
                tests.append({"name": f"figure_{fn.__name__}", "status": "WARN", "detail": repr(e)[:300]})
        runtime = time.time() - t_start
        ctx = {"labels": labels_, "anchors": anchors, "r0": r0, "decision": decision, "config_hash": chash,
               "runtime_s": runtime, "device": str(device), "target_consistency": tc, "seeded": seeded, "det": det,
               "paired": paired, "ph_ident": ph_ident, "ph_summary": ph_summary, "elig18": elig18,
               "m18_macro": m18_macro, "lit18": lit18, "alt1_note": alt1_note, "alt1_summary": alt1_summary,
               "tests_df": pd.DataFrame(tests), "protected": prot, "protected_hash_same": same_h}
        write_report(run_dir, C, ctx)
        receipt = {"script": SCRIPT_NAME, "version": VERSION, "script_sha256": sha256_file(script_path),
                   "config_hash": chash, "config": C, "created_utc": now_utc(), "runtime_s": round(runtime, 1),
                   "environment": env, "inputs": {"v2": pins, "raw": rawchk}, "supplement": supp,
                   "decision": decision, "labels": labels_, "figures": figs,
                   "tests": tests, "protected": {k: prot[k] for k in ("unchanged", "files_checked", "n_created",
                                                                      "n_modified", "n_deleted")},
                   "status_lines": STATUS_LINES}
        write_json(run_dir / "S15B_G1_RECEIPT.json", receipt)
        zp = make_zip(run_dir, supp_dir, C, script_path)
        log("=" * 100)
        log(f"G1_DATA {labels_['G1_DATA']} | G1_DETERMINISTIC {labels_['G1_DETERMINISTIC']} | "
            f"G1_STOCHASTIC {labels_['G1_STOCHASTIC']} | hard tests {labels_['HARD_TESTS']} | G2 gate {labels_['G2_GATE']}")
        nfail = int((anchors["status"] == "FAIL").sum())
        log(f"anchors: {int((anchors['status'] == 'PASS').sum())} PASS, {nfail} FAIL (see G1_ANCHORS.csv)")
        log(f"review ZIP: {zp}")
        log(f"runtime {runtime / 60:.1f} min.  {STATUS_LINES}")
        log("No experimental reproduction is claimed until the review ZIP has been independently reviewed.")
        log("=" * 100)
        return {"run_dir": run_dir, "zip": zp, "labels": labels_, "anchors": anchors, "tests": tests}


def main():
    ap = argparse.ArgumentParser(description="S15B-G0/G1: independent reproduction of Guerrero et al. (2026)")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent),
                    help="repository root containing FEKKSS_RAW and FEKKSS_CLEAN_V2 (default: script folder)")
    ap.add_argument("--cpu", action="store_true", help="do not use the GPU")
    ap.add_argument("--workers", type=int, default=0, help="Excel reader processes (default: CPU count - 1, max 6)")
    ap.add_argument("--force-unlock", action="store_true", help="remove a stale lock file from a crashed run")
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
        run_pipeline(Path(a.root), a, copy.deepcopy(CONFIG), Path(__file__).resolve())
    except StopRun as e:
        log(str(e))
        log("The run stopped at a hard gate. Nothing has been labelled as reproduced. Fix the cause and rerun; "
            "completed checkpoints are reused.")
        return 2
    except KeyboardInterrupt:
        log("Interrupted by the user. Rerun the same command to resume from the last checkpoints.")
        return 130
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
    return C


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


class tempfile_dir:
    def __enter__(self):
        import tempfile
        self._d = tempfile.mkdtemp(prefix="s15b_g1_")
        return self._d

    def __exit__(self, *a):
        shutil.rmtree(self._d, ignore_errors=True)


def self_test():
    import numpy as np, pandas as pd
    t0 = time.time()
    res = []
    print("S15B-G1 SELF-TEST (synthetic data only; software verification, never scientific evidence)", flush=True)
    check_dependencies()
    print("Unit tests:", flush=True)
    _unit_tests(res)
    script = Path(__file__).resolve()
    with tempfile_dir() as td:
        td = Path(td)
        print("Integration test (synthetic repository with the real folder layout):", flush=True)
        C = _syn_root(td)
        args = argparse.Namespace(cpu=True, workers=2, force_unlock=False)
        out1 = run_pipeline(td, args, C, script)
        rd = out1["run_dir"]
        need = ["S15B_G1_REPORT.md", "S15B_G1_RECEIPT.json", "G1_ANCHORS.csv", "G1_LABELS.json", "TESTS.csv",
                "G1_FROZEN_SPEC_FOR_G2.json", "R0_TABLE_A_COMPARISON.csv", "R1_LSTM_FOLD_SEED_METRICS.csv",
                "R1_PHOEBUS_IDENTIFICATION.csv", "R1_2018_ELIGIBILITY.csv", "PROTECTED_FILES_CHECK.json",
                C["zip_name"], "R1_ALT1_DIAGNOSTIC_SUMMARY.csv"]
        _st_check(res, "outputs_written", all((rd / n).is_file() for n in need), [n for n in need if not (rd / n).is_file()])
        tst = pd.read_csv(rd / "TESTS.csv")
        hard = tst[tst["status"] == "FAIL"]
        _st_check(res, "pipeline_hard_tests_pass", hard.empty, hard.to_dict("records"))
        supp_dirs = list((td / C["supp_dir_name"]).glob("SUPP_*"))
        al = pd.read_csv(supp_dirs[0] / "ALIGNMENT_CHECK.csv")
        _st_check(res, "g0_alignment_identical", (al["status"] == "IDENTICAL").all() and len(al) == 3 * 9)
        sp = pd.read_parquet(supp_dirs[0] / "SUPP_ROWS.parquet")
        _st_check(res, "g0_shifted_layout_and_blank_row", sp["T_an_in_sys_C"].notna().mean() > 0.99 and
                  len(sp) == sum(pd.read_parquet(td / "FEKKSS_CLEAN_V2" / "RELEASE_31ca56cffbf4" /
                                                 "SYSTEM_ROWS.parquet").groupby("part_id").size()))
        el = pd.read_csv(rd / "R1_2018_ELIGIBILITY.csv")
        _st_check(res, "t2018_eligibility_rules", int(el["eligible"].sum()) == 2 and
                  set(el["family"]) == {"Manual", "High-current", "Pressure-control"}, el[["family", "eligible"]].to_dict("records"))
        m18 = pd.read_csv(rd / "R1_2018_MACRO.csv")
        psb18 = m18[(m18["scope"] == "all_eligible") & (m18["model"] == "PSB")]["macro_rmse_mean"]
        _st_check(res, "t2018_psb_macro_finite", len(psb18) == 1 and bool(np.isfinite(psb18.iloc[0])),
                  psb18.tolist())
        lab = json.loads((rd / "G1_LABELS.json").read_text(encoding="utf-8"))
        _st_check(res, "labels_present", all(k in lab for k in ("G1_DATA", "G1_DETERMINISTIC", "G1_STOCHASTIC", "G2_GATE")))
        with zipfile.ZipFile(rd / C["zip_name"]) as z:
            names = z.namelist()
        _st_check(res, "zip_contents", any(n.endswith("S15B_G1_REPORT.md") for n in names) and
                  any("SUPPLEMENT/SUPP_RECEIPT.json" in n for n in names) and not any(n.endswith(".pt") for n in names))
        prot = json.loads((rd / "PROTECTED_FILES_CHECK.json").read_text(encoding="utf-8"))
        _st_check(res, "protected_files_unchanged", prot["unchanged"] and prot["hashes_identical"])
        # identification path: set the PHOEBUS rule to the synthetic counts of PHOEBUS-1 -> new run, supplement reused
        idf = pd.read_csv(rd / "R1_PHOEBUS_IDENTIFICATION.csv").set_index("candidate")
        C2 = copy.deepcopy(C)
        C2["phoebus_rule"].update({"common_targets": int(idf.loc["PHOEBUS-1", "common_targets"]),
                                   "ood_targets": int(idf.loc["PHOEBUS-1", "ood_targets_above_I_max"])})
        C2["alt1"]["policy"] = "never"
        out2 = run_pipeline(td, args, C2, script)
        a2 = out2["anchors"].set_index("anchor")
        _st_check(res, "phoebus_identified_path", a2.loc["D7_PHOEBUS_identification", "reproduced"] == "PHOEBUS-1" and
                  "D8_PSB_PHOEBUS_OOD" in a2.index and (out2["run_dir"] / "FIG_G1_4_PHOEBUS.png").is_file())
        _st_check(res, "supplement_reused", len(list((td / C["supp_dir_name"]).glob("SUPP_*"))) == 1)
        # identical configuration again: every training must be reused and results identical
        t_r = time.time()
        out3 = run_pipeline(td, args, C2, script)
        same = out3["anchors"][["anchor", "status"]].equals(out2["anchors"][["anchor", "status"]])
        _st_check(res, "rerun_reuses_checkpoints_identical_results", same, f"{time.time() - t_r:.1f} s")
        # alignment proof must catch a single corrupted V2 value (new pins -> new supplement key)
        sysf = td / "FEKKSS_CLEAN_V2" / "RELEASE_31ca56cffbf4" / "SYSTEM_ROWS.parquet"
        d = pd.read_parquet(sysf)
        d.loc[d.index[10], "h2_out_raw"] = d.loc[d.index[10], "h2_out_raw"] + 1e-6
        d.to_parquet(sysf, index=False)
        C3 = copy.deepcopy(C2)
        C3["pins"]["SYSTEM_ROWS.parquet"] = sha256_file(sysf)
        write_json(sysf.parent / "RELEASE_COMPLETE.json",
                   {"outputs": {"SYSTEM_ROWS.parquet": {"sha256": C3["pins"]["SYSTEM_ROWS.parquet"]},
                                "STACK_ROWS.parquet": {"sha256": C3["pins"]["STACK_ROWS.parquet"]}}})
        try:
            run_pipeline(td, args, C3, script)
            caught = False
        except StopRun as e:
            caught = "alignment" in str(e).lower()
        _st_check(res, "alignment_mismatch_stops_run", caught)
        # a wrong pin must stop the run before anything is computed
        C4 = copy.deepcopy(C2)
        C4["pins"]["STACK_ROWS.parquet"] = "0" * 64
        try:
            run_pipeline(td, args, C4, script)
            caught = False
        except StopRun as e:
            caught = "pin" in str(e).lower() or "changed" in str(e).lower()
        _st_check(res, "wrong_pin_stops_run", caught)
        # leakage guard
        try:
            fold_setup({"A": None}, ["A"], ["A"], {}, C)
            caught = False
        except StopRun:
            caught = True
        _st_check(res, "leakage_guard_overlap_refused", caught)
    n_fail = sum(r["status"] == "FAIL" for r in res)
    print(f"SELF-TEST {'PASSED' if n_fail == 0 else 'FAILED'}: {len(res) - n_fail}/{len(res)} checks in "
          f"{time.time() - t0:.0f} s (synthetic data only; no scientific claim)", flush=True)
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
