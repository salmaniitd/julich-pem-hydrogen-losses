#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
JULICH3_S11_WIND_TWIN_FORECAST_STUDY.py - Julich_3, Step 11: the VALIDATED digital twin of the Juelich 100 kW PEM
electrolyser (Step 10: set-point pressure + physics build-up, temperature hybrid, gas hybrid G5) operated with WIND
power at Juelich in 2024-2025: baseline start/stop operation, stop strategies (VENT / HOLD / timer) and operation
informed by ARCHIVED WEATHER FORECASTS (Open-Meteo previous-runs API, issued before the hour they forecast).
                                                                                                  Version 1.0.0
STUDY STEPS AND PRE-REGISTERED GATES (CONFIG['gates_s11']; fixed before any real run)
  T  Twin reproduction: Step-10 twin retrained here (same folds, seeds, rules). Coupled replay on P2 unseen days,
     H2: R2 >= 0.6, total ratio 0.8-1.25. FAIL -> STOP (nothing below is computed).
  W1 Data: NASA POWER hourly 2024-2025 >= 99 % valid; Open-Meteo forecast (day-ahead) >= 95 % of hours valid;
     DWD 10-min (calibration 2018-2020 / check 2021-2023) >= 80 %. All files frozen by SHA-256.
  W2 Downscaling method check (Step 8 method, DWD 2021-2023): crossings and calm-spell ratios in [0.7, 1.43],
     residual std ratio in [0.8, 1.25].
  W3 Inputs inside the twin's experience: each twin input in simulated start windows <= 5 % outside the 0.5-99.5 %
     range of TRAINING START-WINDOW rows (not all rows). Otherwise FLAGGED and stated next to every result.
  S  Strategy differences (net H2 delivered = H2 produced - H2 vented at stops): a strategy is BETTER than another
     only if the day-block bootstrap 95 % CI of the difference (3 turbulence seeds pooled) excludes 0.
  F  Forecast value: a forecast strategy is USEFUL if its net-H2 gain over TIMER_900 (same operation family) has a
     CI excluding 0 AND removes >= 5 % of the H2 that TIMER_900 still vents. The weather forecast ADDS VALUE only if,
     in addition, it beats the persistence forecast of the same strategy (CI excluding 0).
  Safety: holds are trusted only up to 900 s (longest hold with H2-in-O2 evidence). ALWAYS_HOLD is reported as
     NOT VERIFIED (extrapolation), never recommended.

OPERATION (pre-registered)
  Actual wind: NASA POWER hourly WS10M/WS50M -> 30 m hub (power-law shear) -> Step-8 downscaling (10-min AR(1)
  calibrated on DWD 2018-2020 + IEC 61400-1 turbulence). Turbine: generic curve, rated = plant max stack power.
  Controller: power set point every 60 s = mean available power of the last interval; minimum ON time 600 s and
  minimum OFF time 300 s (during a forced minimum-on period below plant minimum, the deficit is imported from the
  grid and reported); pressure set point = training median operating pressure (constant).
  Strategies:
    base operation : ALWAYS_VENT | ALWAYS_HOLD | TIMER_900 | F1_NWP | F1_PERSIST | F1_ORACLE
      (F1_x: at a stop, vent at once if forecast x says the next hour's turbine power < plant minimum, else hold
       and vent at 900 s)
    gated operation: F2_NWP | F2_PERSIST | F2_ORACLE (start ONLY if forecast x says the coming hour's turbine power
       >= plant minimum; stop policy as F1_x) - trades production for fewer starts.
  NWP = Open-Meteo day-ahead forecast (wind_speed_10m_previous_day1, issued ~24-48 h before the hour);
  PERSIST = last completed hour of actual wind; ORACLE = actual future wind (upper bound, not achievable).

TWIN USE
  Every stop: vented / leaked gas = alpha V (p_abs/T_gas at stop - after the off period) with the train-only
  V, alpha; stop pressure from the validated build-up physics (set point + k T F / (V c)).
  Sampled starts (per year, per operation): full twin (pressure build-up, temperature hybrid, G5) -> H2 not
  delivered in the first 300 s and delivery delay.

LIMITS
  Results are SCENARIOS for this plant. Sub-10-min turbulence is an assumption (sensitivity runs). Cooling while off
  had no skill in Step 9 (sensitivity: start temperature = stop temperature). H2-in-O2 not modelled.
  Standalone; reads Julich_3/FEKKSS_CLEAN_V2 (SHA verified) and the frozen wind/forecast files only.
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
    "out_dir_name": "S11_WIND_TWIN_FORECAST_STUDY",
    "zip_name": "S11_WIND_TWIN_FORECAST_STUDY_REVIEW.zip",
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
    "protocols_run": ["P2_session_holdout"],
    "p1_fractions": [0.8, 0.1, 0.1], "p2_fractions": [0.70, 0.15, 0.15], "val_fraction_of_train_groups": 0.15,
    "chronological_train_max_year": 2020, "years": [2018, 2019, 2020, 2021, 2023], "split_seed": 20261110,
    "policy": {"vent_max_ratio": 0.3, "hold_min_ratio": 0.7, "min_stop_pressure_bar": 0.5},
    "penalty": {"window_s": 300.0, "min_coverage": 0.6, "delivery_fraction": 0.9},
    "turbine": {"rated_power_quantile": 0.99, "cut_in_ms": 3.0, "rated_ms": 11.5, "cut_out_ms": 25.0},
    "dispatch": {"min_current_quantile": 0.01, "max_current_quantile": 0.99, "ramp_quantile": 0.99, "p_of_i_bins": 20,
                 "interval_s": 60.0, "min_on_s": 600.0, "min_off_s": 300.0},
    "wind": {
        "input_dir_name": "WIND_INPUT_JULICH_S11",
        "site": {"name": "Forschungszentrum Juelich", "lat": 50.905, "lon": 6.412},
        "period": ["2024-01-01", "2025-12-31"],
        "nasa_url": "https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=WS10M,WS50M&community=RE"
                    "&longitude={lon}&latitude={lat}&start={y}0101&end={y}1231&format=JSON&time-standard=UTC",
        "dwd_base": "https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/10_minutes/wind/historical/",
        "dwd_years": [2018, 2025], "dwd_max_km": 50.0, "dwd_min_coverage": 0.8, "nasa_min_coverage": 0.99,
        "calibration_years": [2018, 2019, 2020], "check_years": [2021, 2022, 2023],
        "forecast_url": "https://previous-runs-api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                        "&hourly={vars}&start_date={a}&end_date={b}&wind_speed_unit=ms&timezone=GMT",
        "forecast_vars": {"day_ahead": "wind_speed_10m_previous_day1", "intraday": "wind_speed_10m"},
        "forecast_min_coverage": 0.95, "http_timeout_s": 120, "http_retries": 3,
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
    "scenario": {"seeds": [1, 2, 3], "twin_sample_starts_per_year": 600, "hold_max_s": 900.0,
                 "held_pressure_min_bar": 0.5, "max_days": None, "ood_quantiles": [0.005, 0.995],
                 "sensitivity": [{"name": "MIN_ONOFF_SHORT", "min_on_s": 300.0, "min_off_s": 150.0},
                                 {"name": "MIN_ONOFF_LONG", "min_on_s": 1800.0, "min_off_s": 900.0},
                                 {"name": "NO_SUB10MIN_TURBULENCE", "iec_iref": 0.0},
                                 {"name": "IREF_0.16", "iec_iref": 0.16},
                                 {"name": "INTRADAY_FORECAST", "forecast": "intraday"},
                                 {"name": "START_T_EQUALS_STOP_T", "no_cooling": True},
                                 {"name": "DWD_MEASURED_WIND", "source": "dwd"}]},
    "gates_s11": {"ood_max_fraction": 0.05, "forecast_min_gain_of_timer_vented": 0.05, "n_boot": 1000},
    "n_bootstrap": 1000, "seed": 20261110,
}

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
STACK_COLS = ["part_id", "stack", "excel_row", "date", "abs_time", "elapsed_s", "campaign", "j_Acm2", "j_set_Acm2",
              "u_cell_mV", "T_anode_out_C", "flow_anode_lpm", "flow_cathode_lpm", "load_h_015",
              "s_since_state_change", "is_on", "starts_cum", "start_event", "stop_event",
              "f_gap_before", "f_time_nonincreasing", "f_j_unverified",
              "f_j_I_mismatch", "f_u_missing", "f_u_out_of_range_on", "f_T_out_of_range"]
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
STRATEGIES = ["ALWAYS_VENT", "ALWAYS_HOLD", "TIMER_900", "F1_NWP", "F1_PERSIST", "F1_ORACLE",
              "F2_NWP", "F2_PERSIST", "F2_ORACLE"]
BASE_STRATEGIES = STRATEGIES[:6]
GATED = {"F2_NWP": "NWP", "F2_PERSIST": "PERSIST", "F2_ORACLE": "ORACLE"}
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
    st = pq.read_table(str(rel / "STACK_ROWS.parquet"), columns=STACK_COLS).to_pandas()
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
            "u_mV"] + DEFECT_FLAGS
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
             "jsum_lpf300", "jsum_dev60", "file_median_dt_s", "dpdt_cat_bar_s", "dpdt_an_bar_s", "P_kW"] + \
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


def parse_forecast_json(path, var):
    """Open-Meteo hourly JSON: hourly.time (ISO, GMT) and hourly.<var>; units checked (m/s or km/h)."""
    import numpy as np, pandas as pd
    j = json.loads(Path(path).read_text(encoding="utf-8"))
    if "hourly" not in j or var not in j["hourly"]:
        raise SystemExit(f"STOP: forecast file {path} has no hourly '{var}' (keys: {list(j.get('hourly', {}).keys())[:8]}). "
                         f"Response head: {str(j)[:300]}")
    u = j.get("hourly_units", {}).get(var, "m/s")
    f = 1.0 if u in ("m/s", "ms") else (1 / 3.6 if u in ("km/h", "kmh") else None)
    if f is None:
        raise SystemExit(f"STOP: unknown forecast unit '{u}' in {path}")
    t = pd.to_datetime(pd.Series(j["hourly"]["time"]), utc=True)
    v = np.array([np.nan if x is None else float(x) for x in j["hourly"][var]]) * f
    return pd.DataFrame({"hour_start_s": (t.astype("int64") // 10**9).to_numpy(), "ws10_fc": v})


def _months(a, b):
    import pandas as pd
    m = pd.period_range(a[:7], b[:7], freq="M")
    return [(str(p.start_time.date()), str(p.end_time.date()), str(p)) for p in m]


def acquire_wind(root: Path, offline: bool):
    """Returns (manifest, NASA hourly 2024-2025, DWD 10-min 2018-2025, forecasts dict, station, manifest SHA).
    First run: download and freeze; later runs: verify every file against the manifest (mismatch -> STOP)."""
    import re, numpy as np, pandas as pd
    w = CONFIG["wind"]
    wdir = root / w["input_dir_name"]; raw = wdir / "raw"; raw.mkdir(parents=True, exist_ok=True)
    man_p = wdir / "WIND_MANIFEST.json"
    y0, y1 = int(w["period"][0][:4]), int(w["period"][1][:4])
    d0, d1 = w["dwd_years"]
    fvars = ",".join(sorted(set(w["forecast_vars"].values())))
    if man_p.is_file():
        man = json.loads(man_p.read_text())
        for f in man["files"]:
            p = raw / f["name"]
            if not p.is_file() or sha256_file(p) != f["sha256"]:
                raise SystemExit(f"STOP: frozen wind file missing or changed: {p} (expected SHA {f['sha256'][:16]})")
        log(f"   wind and forecast inputs verified against frozen manifest ({len(man['files'])} files)")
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
        for y in range(y0, y1 + 1):
            p = get(f"NASA_POWER_HOURLY_{y}.json", w["nasa_url"].format(lat=w["site"]["lat"], lon=w["site"]["lon"], y=y),
                    "NASA POWER hourly (MERRA-2)")
            parse_nasa_json(p)
        for a, b, tag in _months(w["period"][0], w["period"][1]):
            p = get(f"OPENMETEO_PREVRUNS_{tag}.json",
                    w["forecast_url"].format(lat=w["site"]["lat"], lon=w["site"]["lon"], vars=fvars, a=a, b=b),
                    "Open-Meteo previous-runs API (archived forecasts)")
            for v in w["forecast_vars"].values():
                parse_forecast_json(p, v)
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
               "forecast_vars": w["forecast_vars"], "dwd_station": station, "dwd_candidates_tried": tried,
               "files": files, "note": "frozen inputs; never edit; delete the whole folder to re-download"}
        write_json(man_p, man)
        log(f"   inputs downloaded and FROZEN: {len(files)} files; DWD station {station['name']} ({station['dist_km']:.1f} km)")
    t0, t1 = _period_s()
    nasa = pd.concat([parse_nasa_json(raw / f["name"]) for f in man["files"] if f["name"].startswith("NASA_POWER")])
    nasa = nasa.drop_duplicates("hour_start_s").sort_values("hour_start_s")
    nasa = nasa[(nasa["hour_start_s"] >= t0) & (nasa["hour_start_s"] < t1)].reset_index(drop=True)
    fc = {}
    for k, v in man["forecast_vars"].items():
        F = pd.concat([parse_forecast_json(raw / f["name"], v) for f in man["files"] if f["name"].startswith("OPENMETEO_")])
        F = F.drop_duplicates("hour_start_s").sort_values("hour_start_s")
        fc[k] = F[(F["hour_start_s"] >= t0) & (F["hour_start_s"] < t1)].reset_index(drop=True)
    dz = [raw / f["name"] for f in man["files"] if f["name"].endswith(".zip")]
    dwd = pd.concat([parse_dwd_zip(p) for p in dz]).drop_duplicates("t_end_s").sort_values("t_end_s").reset_index(drop=True)
    ya = int(pd.Timestamp(f"{d0}-01-01", tz="UTC").value // 10**9); yb = int(pd.Timestamp(f"{d1 + 1}-01-01", tz="UTC").value // 10**9)
    dwd = dwd[(dwd["t_end_s"] > ya) & (dwd["t_end_s"] <= yb)].reset_index(drop=True)
    return man, nasa, dwd, fc, man["dwd_station"], sha256_file(man_p)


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
    objs = {"T_models": tmodels, "T_selected": tsel, "k": {}}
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
        for kk in np.linspace(lo, hi, int(nk)):
            r_ = reg_metrics(trs[y], ramp_sim(trs, sd, rs, kk, "TSEL"))["rmse"]
            if np.isfinite(r_) and (best is None or r_ < best[1]):
                best = (float(kk), r_)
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
    kcols = ["part_id", "excel_row", "p0_cat", "p0_an", "T0", "has_prev_stop", "has_setpoint"] + \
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
        E["session"] = E["event_id"].map(dict(zip(e_, X["session"].to_numpy())))
        E["has_prev_stop"] = E["event_id"].map(dict(zip(e_, X["has_prev_stop"].to_numpy())))
        E["has_setpoint"] = E["event_id"].map(dict(zip(e_, X["has_setpoint"].to_numpy())))
        E["usable"] = E["covered_s"] / W >= c["penalty"]["min_coverage"]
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
# 15. WIND OPERATION WITH MINIMUM ON/OFF TIMES AND FORECAST GATING
# =============================================================================
def hourly_power_lookup(hour_s, U_hub, P_rated):
    """Hourly turbine power from an hourly hub-wind series (forecast or actual)."""
    import numpy as np
    return np.asarray(hour_s, float), turbine_power(np.nan_to_num(U_hub, nan=0.0), P_rated)


def operate2(tq, U, R, prm, gating, fc_hour):
    """Pre-registered controller: set point every interval = mean available power of the previous interval; start
    only if that power >= plant minimum, the minimum OFF time has passed and the start gate allows it; stop when the
    power is below the minimum and the minimum ON time has passed (deficit while forced on is imported and reported).
    gating: None | 'NWP' | 'PERSIST' | 'ORACLE' (coming hour's turbine power >= plant minimum)."""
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
    nh = max(1, int(round(3600.0 / interval)))
    if gating is None:
        allowed = np.ones(nb, bool)
    elif gating == "NWP":
        hs, Ph = fc_hour
        allowed = np.interp(np.floor(tb / 3600.0) * 3600.0, hs, Ph) >= Pmin
    elif gating == "PERSIST":
        hidx = np.floor((tb - tb[0]) / 3600.0).astype(int)
        hm = np.bincount(hidx, weights=Pav) / np.maximum(np.bincount(hidx), 1)
        prev = np.r_[0.0, hm[:-1]]
        allowed = prev[hidx] >= Pmin
    elif gating == "ORACLE":
        cs = np.r_[0.0, np.cumsum(Pav)]
        hi = np.minimum(np.arange(nb) + nh, nb)
        allowed = (cs[hi] - cs[np.arange(nb)]) / np.maximum(hi - np.arange(nb), 1) >= Pmin
    else:
        raise ValueError(gating)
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
            if desire[k] and allowed[k] and dur >= n_off:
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
           "starts_skipped_by_gate": int(np.sum(desire & ~allowed & ~np.r_[False, desire[:-1]])),
           "Pav_b": Pav, "tb": tb, "hours": float(n * dt / 3600.0), "t0": float(tb[0])}
    return ops


def stop_forecast_long(S, ops, R, kind, fc_hour):
    """Per stop: does forecast `kind` say the calm will last (coming hour's turbine power < plant minimum)?"""
    import numpy as np
    if len(S["L_on_s"]) == 0:
        return np.zeros(0, bool)
    Pmin = R["P_min_kW"]
    if kind == "NWP":
        hs, Ph = fc_hour
        return np.interp(np.floor((S["t_stop"] + 1800.0) / 3600.0) * 3600.0, hs, Ph) < Pmin
    if kind == "PERSIST":
        Pav, tb = ops["Pav_b"], ops["tb"]
        hidx = np.floor((tb - tb[0]) / 3600.0).astype(int)
        hm = np.bincount(hidx, weights=Pav) / np.maximum(np.bincount(hidx), 1)
        hstop = np.floor((S["t_stop"] - tb[0]) / 3600.0).astype(int)
        return np.where(hstop >= 1, hm[np.clip(hstop - 1, 0, len(hm) - 1)], 0.0) < Pmin
    if kind == "ORACLE":
        return S["t_off_s"] > CONFIG["scenario"]["hold_max_s"]
    raise ValueError(kind)


def chains2(S, R, rs, k_side, policies, rng, no_cooling, t0):
    """Temperature chain and, per strategy, the pressure chain of both gas sides with the VALIDATED build-up physics
    (set point + k T F / (V c)); vented / leaked gas per stop = alpha V (p_abs/T_gas at stop - after the off time).
    policies: {strategy: (kind, fc_long)} with kind in VENT | HOLD | TIMER | FC."""
    import numpy as np
    c = CONFIG; pa = c["p_atm_bar"]; sc = c["scenario"]; hmax = sc["hold_max_s"]
    n = len(S["L_on_s"])
    out = {"T_start": np.empty(n), "T_stop": np.empty(n), "T_end": np.empty(n),
           "day_stop": np.floor((S["t_stop"] - t0) / 86400.0).astype(int) if n else np.zeros(0, int)}
    tau_h = R["heating"].get("tau_s")
    Tt = T_op_of_I(R, S["I_mean_A"])
    Tp = R["cooling"]["T_amb_C"]
    for i in range(n):
        out["T_start"][i] = Tp
        Ts = Tt[i] - (Tt[i] - Tp) * math.exp(-S["L_on_s"][i] / tau_h) if tau_h else Tt[i]
        out["T_stop"][i] = Ts
        Tp = Ts if no_cooling else float(T_after(R, Ts, S["t_off_s"][i]))
        out["T_end"][i] = Tp
    uv, uh = rng.random(n), rng.random(n)
    for side, gas in (("cat", "h2"), ("an", "o2")):
        r = rs[gas]
        pset = R[f"p_set_{side}_bar"]
        F = N_CELLS * S["I_mean_A"] / (2 * FARADAY) * VM_STP * 3600.0 * (1.0 if side == "cat" else 0.5)
        rate = k_side[side] * gas_T_kelvin(out["T_stop"], r["gas_T_mode"]) * F / (r["V_m3"] * STORAGE_C)
        va = np.asarray(R[f"vent_end_bar_{side}"]); hr = np.asarray(R[f"hold_ratio_{side}"])
        pv = va[np.minimum((uv * len(va)).astype(int), len(va) - 1)]
        rh = hr[np.minimum((uh * len(hr)).astype(int), len(hr) - 1)]
        Tg0 = gas_T_kelvin(out["T_stop"], r["gas_T_mode"]); Tg1 = gas_T_kelvin(out["T_end"], r["gas_T_mode"])
        for s, (kind, fcl) in policies.items():
            p0s, pst, pen, held, held_x = np.empty(n), np.empty(n), np.empty(n), np.zeros(n), np.zeros(n)
            p0 = float(pv[0]) if n else 0.0
            for i in range(n):
                p0s[i] = p0
                ps = pset if p0 >= pset else min(pset, p0 + rate[i] * S["L_on_s"][i])
                pst[i] = ps
                to = S["t_off_s"][i]
                if kind == "VENT":
                    ht = 0.0
                elif kind == "HOLD":
                    ht = to
                elif kind == "TIMER":
                    ht = min(to, hmax)
                else:
                    ht = 0.0 if fcl[i] else min(to, hmax)
                p0 = ps if to <= 0 else (ps * rh[i] if ht >= to else pv[i])
                pen[i] = p0
                if ht > 0 and ps >= sc["held_pressure_min_bar"]:
                    held[i] = min(ht, hmax); held_x[i] = max(ht - hmax, 0.0)
            lost = r["alpha"] * r["V_m3"] * STORE_NM3 * ((pst + pa) / Tg0 - (pen + pa) / Tg1)
            out[(s, side)] = {"p0": p0s, "held_s": held, "held_beyond_s": held_x}
            out[(s, gas, "lost")] = np.maximum(lost, 0.0)
    return out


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


def run_scenario2(name, prm, seed, src, R, twin, pt_objs, fc_hour, bounds):
    """One realisation: base operation (6 strategies) + 3 gated operations; physics accounting on every stop; full
    twin on sampled starts; daily series for the paired day-block bootstrap."""
    import numpy as np, pandas as pd
    c = CONFIG; sc = c["scenario"]
    rng = np.random.default_rng(seed * 7919 + sum(map(ord, name)))
    t0p, t1p = _period_s()
    years = list(range(int(c["wind"]["period"][0][:4]), int(c["wind"]["period"][1][:4]) + 1))
    rs = {g: twin[g]["rs"] for g in c["gas_targets"]}
    k_side = pt_objs["k"]
    daily, yearly, samples = [], [], []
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
        rng_ops = np.random.default_rng(seed * 104729 + y)
        for gating in (None, "NWP", "PERSIST", "ORACLE"):
            ops = operate2(tq, U, R, prm, gating, fc_hour)
            S = ops["seg"]; n = len(S["L_on_s"])
            if gating is None:
                pol = {"ALWAYS_VENT": ("VENT", None), "ALWAYS_HOLD": ("HOLD", None), "TIMER_900": ("TIMER", None)}
                for kind in ("NWP", "PERSIST", "ORACLE"):
                    pol[f"F1_{kind}"] = ("FC", stop_forecast_long(S, ops, R, kind, fc_hour))
            else:
                pol = {f"F2_{gating}": ("FC", stop_forecast_long(S, ops, R, gating, fc_hour))}
            CH = chains2(S, R, rs, k_side, pol, np.random.default_rng(rng_ops.integers(1 << 31)), bool(prm.get("no_cooling")), ops["t0"])
            nd = len(ops["day_faraday_h2"])
            for s in pol:
                lost_h2 = np.bincount(np.clip(CH["day_stop"], 0, nd - 1), weights=CH[(s, "h2", "lost")], minlength=nd) if n else np.zeros(nd)
                st_d = np.bincount(np.clip(np.floor((S["t_start"] - ops["t0"]) / 86400.0).astype(int), 0, nd - 1), minlength=nd) if n else np.zeros(nd)
                daily.append(pd.DataFrame({"run": name, "seed": seed, "year": y, "day": np.arange(nd), "strategy": s,
                                           "prod_h2_Nm3": rs["h2"]["alpha"] * ops["day_faraday_h2"], "vented_h2_Nm3": lost_h2,
                                           "starts": st_d}))
                yearly.append({"run": name, "seed": seed, "year": y, "strategy": s, "days": (b - a) / 86400.0,
                               "starts": n, "on_hours": ops["on_hours"],
                               "prod_h2_Nm3": rs["h2"]["alpha"] * ops["faraday_h2_Nm3"],
                               "vented_h2_Nm3": float(CH[(s, "h2", "lost")].sum()),
                               "vented_o2_Nm3": float(CH[(s, "o2", "lost")].sum()),
                               "held_h_le_900s": float(CH[(s, "cat")]["held_s"].sum() / 3600.0),
                               "held_h_beyond_900s": float(CH[(s, "cat")]["held_beyond_s"].sum() / 3600.0),
                               "grid_import_kWh": ops["grid_import_kWh"], "wind_energy_kWh": ops["wind_energy_kWh"],
                               "wind_energy_used_kWh": ops["wind_energy_used_kWh"],
                               "starts_skipped_by_gate": ops["starts_skipped_by_gate"],
                               "median_off_s": float(np.median(S["t_off_s"][~S["censored"]])) if n > 1 else float("nan"),
                               "fraction_off_le_900s": float(np.mean(S["t_off_s"][~S["censored"]] <= 900.0)) if n > 1 else float("nan"),
                               **{f"wind_{k}": v for k, v in winfo.items()}})
            # ---- full twin on a random sample of starts of this operation ----
            npad = int(math.ceil(c["replay"]["pad_s"] / ops["dt"])); nW = int(round(c["penalty"]["window_s"] / ops["dt"]))
            r0 = S["start_b"] * ops["nI"]
            cand = np.flatnonzero((r0 - npad >= 0) & (r0 + nW + npad <= ops["n"]))
            if len(cand):
                pick = np.sort(rng.choice(cand, min(sc["twin_sample_starts_per_year"], len(cand)), replace=False))
                Wd = extract_windows(ops, pick)
                for s in pol:
                    p0 = {sd: CH[(s, sd)]["p0"][pick] for sd in ("cat", "an")}
                    R2 = window_twin(Wd, R, pt_objs, CH["T_start"][pick], p0, twin, k_side)
                    rec = {"run": name, "seed": seed, "year": y, "strategy": s, "weight": len(cand) / len(pick),
                           "p0_cat_bar": p0["cat"], "T0_C": CH["T_start"][pick]}
                    for gas in c["gas_targets"]:
                        pen, df = R2[gas]
                        rec[f"{gas}_penalty_Nm3"] = pen["penalty_Nm3"].to_numpy(float)
                        rec[f"{gas}_delivery_s"] = pen["t_delivery_s"].to_numpy(float)
                        if s in ("ALWAYS_VENT", "TIMER_900") and gas == "h2":
                            for f_, k_ in ood_counts(df, bounds["h2"]).items():
                                ood[f_] = ood.get(f_, 0) + k_
                            ood["rows"] += len(df)
                    samples.append(pd.DataFrame(rec))
            del ops
        del U
    return pd.concat(daily, ignore_index=True), pd.DataFrame(yearly), \
        (pd.concat(samples, ignore_index=True) if samples else pd.DataFrame()), ood


def summarise_run(DY, YR, SM):
    """Per strategy: per-year averages; net H2 delivered = produced - vented; twin start penalty and delay."""
    import numpy as np, pandas as pd
    rows = []
    for s, g in YR.groupby("strategy"):
        yrs = g.groupby(["seed", "year"])["days"].first().sum() / 365.25 / max(g["seed"].nunique(), 1)
        nseed = max(g["seed"].nunique(), 1)
        prod = g["prod_h2_Nm3"].sum() / nseed; vent = g["vented_h2_Nm3"].sum() / nseed
        r = {"strategy": s, "starts_per_day": g["starts"].sum() / (g["days"].sum()),
             "production_Nm3_per_year": prod / yrs, "vented_Nm3_per_year": vent / yrs,
             "vented_fraction_of_production": vent / prod if prod > 0 else np.nan,
             "net_delivered_Nm3_per_year": (prod - vent) / yrs,
             "held_h_per_year_le_900s": g["held_h_le_900s"].sum() / nseed / yrs,
             "held_h_per_year_beyond_900s_NOT_VERIFIED": g["held_h_beyond_900s"].sum() / nseed / yrs,
             "grid_import_kWh_per_year": g["grid_import_kWh"].sum() / nseed / yrs,
             "wind_energy_used_fraction": g["wind_energy_used_kWh"].sum() / max(g["wind_energy_kWh"].sum(), 1e-9),
             "starts_skipped_by_gate_per_year": g["starts_skipped_by_gate"].sum() / nseed / yrs}
        x = SM[SM["strategy"] == s] if len(SM) else SM
        if len(x):
            w = x["weight"].to_numpy(float)
            for gas in ("h2", "o2"):
                pen = x[f"{gas}_penalty_Nm3"].to_numpy(float); dl = x[f"{gas}_delivery_s"].to_numpy(float)
                ok = np.isfinite(pen)
                r[f"twin_{gas}_penalty_per_start_Nm3"] = float(np.sum(w[ok] * pen[ok]) / np.sum(w[ok])) if ok.any() else np.nan
                okd = np.isfinite(dl)
                r[f"twin_{gas}_delay_s"] = float(np.sum(w[okd] * dl[okd]) / np.sum(w[okd])) if okd.any() else np.nan
            r["twin_h2_penalty_per_start_g"] = r["twin_h2_penalty_per_start_Nm3"] * H2_KG_PER_NM3 * 1000
        rows.append(r)
    return pd.DataFrame(rows).set_index("strategy").reindex([s for s in STRATEGIES if s in set(YR["strategy"])]).reset_index()


def paired_boot(DY, a, b, rng, nb):
    """Day-block bootstrap (days x seeds pooled) of the per-year difference in net H2 delivered, a - b."""
    import numpy as np
    A = DY[DY["strategy"] == a].set_index(["seed", "year", "day"])
    B = DY[DY["strategy"] == b].set_index(["seed", "year", "day"])
    idx = A.index.intersection(B.index)
    if len(idx) < 5:
        return None
    da = (A.loc[idx, "prod_h2_Nm3"] - A.loc[idx, "vented_h2_Nm3"]).to_numpy()
    db = (B.loc[idx, "prod_h2_Nm3"] - B.loc[idx, "vented_h2_Nm3"]).to_numpy()
    d = da - db
    nseed = len(set(i[0] for i in idx))
    scale = 365.25 / (len(d) / nseed)                        # per-year, averaged over seeds
    bs = np.array([rng.choice(d, len(d)).sum() for _ in range(nb)]) / nseed * scale
    return {"diff_Nm3_per_year": float(d.sum() / nseed * scale), "ci95": [float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))],
            "days": int(len(d) / nseed), "seeds": nseed}


def strategy_gates(DY, SUM, rng):
    """S and F gates (pre-registered)."""
    c = CONFIG["gates_s11"]
    nb = c["n_boot"]
    pairs = [("TIMER_900", "ALWAYS_VENT"), ("ALWAYS_HOLD", "TIMER_900"),
             ("F1_NWP", "TIMER_900"), ("F1_PERSIST", "TIMER_900"), ("F1_ORACLE", "TIMER_900"),
             ("F2_NWP", "TIMER_900"), ("F2_PERSIST", "TIMER_900"), ("F2_ORACLE", "TIMER_900"),
             ("F1_NWP", "F1_PERSIST"), ("F2_NWP", "F2_PERSIST")]
    G = {}
    for a, b in pairs:
        r = paired_boot(DY, a, b, rng, nb)
        if r:
            r["status"] = "BETTER" if r["ci95"][0] > 0 else ("WORSE" if r["ci95"][1] < 0 else "NO_DIFFERENCE")
        G[f"{a}_minus_{b}"] = r
    s = SUM.set_index("strategy")
    tv = float(s.loc["TIMER_900", "vented_Nm3_per_year"]) if "TIMER_900" in s.index else float("nan")
    F = {}
    for fs in ("F1_NWP", "F2_NWP", "F1_ORACLE", "F2_ORACLE", "F1_PERSIST", "F2_PERSIST"):
        g = G.get(f"{fs}_minus_TIMER_900")
        if not g:
            continue
        useful = g["ci95"][0] > 0 and g["diff_Nm3_per_year"] >= c["forecast_min_gain_of_timer_vented"] * tv
        F[fs] = {"gain_vs_timer_Nm3_per_year": g["diff_Nm3_per_year"], "ci95": g["ci95"],
                 "gain_as_fraction_of_timer_vented": g["diff_Nm3_per_year"] / tv if tv > 0 else None,
                 "status": "USEFUL" if useful else "NOT_USEFUL"}
    for fam in ("F1", "F2"):
        p = G.get(f"{fam}_NWP_minus_{fam}_PERSIST")
        if f"{fam}_NWP" in F:
            F[f"{fam}_NWP"]["beats_persistence"] = bool(p and p["ci95"][0] > 0)
            F[f"{fam}_NWP"]["weather_forecast_adds_value"] = F[f"{fam}_NWP"]["status"] == "USEFUL" and bool(p and p["ci95"][0] > 0)
    return G, F


def forecast_skill(nasa_hub, fc_hub, P_rated, P_min):
    """Information: hourly hub-wind error of the archived forecast vs NASA 'actual', and the hit rate of the
    decision 'turbine power >= plant minimum' (forecast vs persistence)."""
    import numpy as np
    hs, U = nasa_hub
    fh, fU = fc_hub
    m = dict(zip(fh.astype(np.int64).tolist(), fU.tolist()))
    f = np.array([m.get(int(h), np.nan) for h in hs])
    ok = np.isfinite(f) & np.isfinite(U)
    act = turbine_power(U, P_rated) >= P_min
    fc = turbine_power(np.nan_to_num(f), P_rated) >= P_min
    pers = np.r_[False, act[:-1]]
    return {"hours": int(ok.sum()), "mae_ms": float(np.mean(np.abs(f[ok] - U[ok]))) if ok.any() else None,
            "bias_ms": float(np.mean(f[ok] - U[ok])) if ok.any() else None,
            "pearson_r": float(np.corrcoef(f[ok], U[ok])[0, 1]) if ok.sum() > 10 else None,
            "decision_hit_rate_forecast": float(np.mean(fc[ok] == act[ok])) if ok.any() else None,
            "decision_hit_rate_persistence": float(np.mean(pers[ok] == act[ok])) if ok.any() else None,
            "fraction_hours_power_ge_minimum_actual": float(np.mean(act[ok])) if ok.any() else None}

# =============================================================================
# 16. ORCHESTRATION
# =============================================================================
def _scenario_cached(out, ch, tag, fn):
    import pandas as pd
    d = out / "scenarios"; d.mkdir(exist_ok=True)
    done = d / f"{tag}.DONE.json"
    names = ("DAILY", "YEARS", "SAMPLES")
    if not (done.is_file() and json.loads(done.read_text()).get("config_sha256") == ch):
        t0 = time.time()
        DY, YR, SM, ood = fn()
        for k, df in zip(names, (DY, YR, SM)):
            write_csv(df, d / f"{tag}_{k}.csv")
        write_json(done, {"config_sha256": ch, "ood": ood, "seconds": round(time.time() - t0, 1)})
        log(f"   scenario {tag}: {int(YR.groupby('year')['starts'].first().sum()) if len(YR) else 0} base starts, {time.time() - t0:.0f} s")
    else:
        log(f"   reuse scenario {tag}")
    out_ = []
    for k in names:
        p = d / f"{tag}_{k}.csv"
        out_.append(pd.read_csv(p) if p.is_file() and p.stat().st_size > 0 else pd.DataFrame())
    return out_[0], out_[1], out_[2], json.loads(done.read_text())["ood"]


def _prepare_population(rel, out, rinfo):
    import pandas as pd
    key = rinfo["config_sha256"][:12]
    pf = {k: out / f"{k}_{key}.parquet" for k in ("POP_VOLT_S3_FOLDS_ONLY", "GAS_FRAME")}
    csvs = ("A1_SYSTEM_START_EVENTS", "B0_SYSTEM_STOP_EVENTS", "INPUT_REPAIR_REPORT", "ANALYSER_BASELINE_BY_SESSION",
            "SAMPLING_INTERVAL_BY_SESSION")
    if all(p.is_file() for p in pf.values()) and (out / "POPULATION.json").is_file() and all((out / f"{k}.csv").is_file() for k in csvs):
        popS3, G = pd.read_parquet(pf["POP_VOLT_S3_FOLDS_ONLY"]), pd.read_parquet(pf["GAS_FRAME"])
        SE, SP, REP, B, SAMP = (pd.read_csv(out / f"{k}.csv") for k in csvs)
        pop = json.loads((out / "POPULATION.json").read_text())
        log(f"   reusing population checkpoints (gas {len(G):,} rows; starts {len(SE)}; stops {len(SP)})")
        return popS3, G, SE, SP, pop
    st, sy, REP = stack_frame(rel)
    popS3, rep3 = voltage_population(st, "S3")
    G, SE, SP, B, ginfo, SAMP = gas_frame(st, sy)
    del st, sy
    pop = {"S3_for_folds": rep3, "gas": {k: v for k, v in ginfo.items() if k not in ("grid_flow",)}}
    popS3[["session", "year", "stack", "part_id", "excel_row"]].to_parquet(pf["POP_VOLT_S3_FOLDS_ONLY"], index=False)
    G.to_parquet(pf["GAS_FRAME"], index=False)
    for k, d in zip(csvs, (SE, SP, REP, B, SAMP)):
        write_csv(d, out / f"{k}.csv")
    write_json(out / "POPULATION.json", pop)
    return popS3, G, SE, SP, pop


def run_all(root: Path, args):
    import numpy as np, pandas as pd, torch
    t_start = time.time()
    c = CONFIG; sc = c["scenario"]
    rel, rinfo = locate_and_verify(root / c["clean_dir_name"], args.release or c["expected_release_config_prefix"])
    log(f"[1/8] Release verified: {rel.name}")
    log("[2/8] Wind and forecast inputs (download once, then frozen) ...")
    man, nasa, dwd, fc, station, man_sha = acquire_wind(root, bool(getattr(args, "offline", False)))
    t0p, t1p = _period_s()
    nh = (t1p - t0p) / 3600.0
    W1 = {"nasa_hourly_coverage_2024_2025": float((np.isfinite(nasa["ws10m"]) & np.isfinite(nasa["ws50m"])).sum() / nh),
          "forecast_coverage": {k: float(np.isfinite(v["ws10_fc"]).sum() / nh) for k, v in fc.items()},
          "dwd_station": station, "manifest_sha256": man_sha, "files": len(man["files"])}
    yr_d = pd.to_datetime(dwd["t_end_s"] - 600, unit="s", utc=True).dt.year.to_numpy()
    W1["dwd_10min_coverage_2018_2023"] = float(np.isfinite(dwd["ff"].to_numpy()[yr_d <= 2023]).sum() / (6 * 365.25 * 144))
    W1["dwd_10min_coverage_2024_2025"] = float(np.isfinite(dwd["ff"].to_numpy()[yr_d >= 2024]).sum() / (nh * 6))
    w1ok = (W1["nasa_hourly_coverage_2024_2025"] >= c["wind"]["nasa_min_coverage"] and
            W1["forecast_coverage"]["day_ahead"] >= c["wind"]["forecast_min_coverage"] and
            W1["dwd_10min_coverage_2018_2023"] >= c["wind"]["dwd_min_coverage"])
    W1["status"] = "PASS" if w1ok else "FAIL"
    if not w1ok:
        raise SystemExit(f"STOP: W1 data gate failed: {W1}")
    log(f"   W1 PASS: NASA {W1['nasa_hourly_coverage_2024_2025']:.1%}, forecast {W1['forecast_coverage']['day_ahead']:.1%}, "
        f"DWD {W1['dwd_10min_coverage_2018_2023']:.1%} ({station['name']})")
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
    log("[3/8] Plant data population ...")
    popS3, G, SE, SP, pop = _prepare_population(rel, out, rinfo)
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
    log("[4/8] Gate T: retrain the Step-10 twin (P2) and reproduce its validation ...")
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
    verdict = {"T_twin_reproduction": GT, "W1_data": W1, "W2_downscaling": W2,
               "not_established": {"HEALTH_INDEX": "NOT_ESTABLISHED", "SOH": "NOT_ESTABLISHED",
                                   "RUL_STATUS": "NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA"}}
    tabs = {}
    if GT["status"] == "PASS":
        R = store["twin_rules"]; twin = store["twin"]; pt_objs = store["twin_pt"]
        write_json(out / "SCENARIO_PLANT_RULES_P2.json", {k: v for k, v in R.items() if k not in ("I_grid_A", "P_grid_kW")})
        # ---- OOD reference = TRAINING START-WINDOW rows (P2 train sessions) ----
        train_s = set(FOLDS[(FOLDS["protocol"] == "P2_session_holdout") & (FOLDS["role"] == "train")]["session"])
        el = set(SE.loc[SE["start_window_eligible"].astype(bool), "sys_event_id"]) if len(SE) else set()
        mw = G["session"].isin(train_s) & G["sys_event_id"].isin(el) & (G["t_since_sys_start_s"] < c["penalty"]["window_s"])
        qlo, qhi = sc["ood_quantiles"]
        bounds = {}
        for gas in c["gas_targets"]:
            feats = GAS_FEATS["dyn"] + [f"D_{gas}_{twin[gas]['rs']['index']}"]
            bounds[gas] = {f: (float(np.nanquantile(G.loc[mw, f], qlo)), float(np.nanquantile(G.loc[mw, f], qhi))) for f in feats}
        # ---- sources: actual wind (NASA / DWD) and forecasts at hub height ----
        hs, U, a_, a_med = hub_hourly(nasa)
        hub = (c["downscale"]["hub_height_m"] / 10.0) ** a_med
        dh_s, dh_v = dwd_hourly(dwd)
        base = {"hour_s": hs, "U_hub": U, "cal": cal}
        SRC = {"nasa": {**base, "kind": "nasa"},
               "dwd": {**base, "kind": "dwd", "dwd_t_end": dwd["t_end_s"].to_numpy(np.int64).astype(float),
                       "dwd_ff_hub": dwd["ff"].to_numpy(float) * hub}}
        FC = {k: hourly_power_lookup(v["hour_start_s"].to_numpy(float), v["ws10_fc"].to_numpy(float) * hub, R["P_rated_turbine_kW"])
              for k, v in fc.items()}
        verdict["forecast_skill_day_ahead"] = forecast_skill((hs.astype(float), U), (fc["day_ahead"]["hour_start_s"].to_numpy(float),
                                                              fc["day_ahead"]["ws10_fc"].to_numpy(float) * hub),
                                                             R["P_rated_turbine_kW"], R["P_min_kW"])
        verdict["forecast_skill_intraday"] = forecast_skill((hs.astype(float), U), (fc["intraday"]["hour_start_s"].to_numpy(float),
                                                             fc["intraday"]["ws10_fc"].to_numpy(float) * hub),
                                                            R["P_rated_turbine_kW"], R["P_min_kW"])
        verdict["sources"] = {"median_shear_exponent": a_med, "hub_scale_from_10m": hub, "mean_U_hub_nasa_ms": float(np.nanmean(U)),
                              "plant_P_min_kW": R["P_min_kW"], "plant_P_max_kW": R["P_max_kW"],
                              "turbine_rated_kW": R["P_rated_turbine_kW"], "pressure_setpoint_bar": [R["p_set_cat_bar"], R["p_set_an_bar"]]}
        log("[5/8] W6 scenarios 2024-2025 (3 seeds + sensitivities) ...")
        runs = [("PRIMARY", {}, s_, "nasa", "day_ahead") for s_ in sc["seeds"]]
        for sv in sc["sensitivity"]:
            runs.append((sv["name"], {k: v for k, v in sv.items() if k not in ("name", "source", "forecast")}, sc["seeds"][0],
                         sv.get("source", "nasa"), sv.get("forecast", "day_ahead")))
        ALL = {"DAILY": [], "YEARS": [], "SAMPLES": []}; OOD = []
        for name, prm, seed, sname, fname in runs:
            prm = {**prm, **({"max_days": sc["max_days"]} if sc.get("max_days") else {})}
            tag = f"{name}_seed{seed}"
            DY, YR, SM, ood = _scenario_cached(out, ch, tag, lambda: run_scenario2(name, prm, seed, SRC[sname], R, twin,
                                                                                 pt_objs, FC[fname], bounds))
            for k, df in zip(("DAILY", "YEARS", "SAMPLES"), (DY, YR, SM)):
                ALL[k].append(df)
            if ood.get("rows"):
                OOD.append({"run": name, "seed": seed, "rows": ood["rows"],
                            **{k: v / ood["rows"] for k, v in ood.items() if k != "rows"}})
        DY, YR, SM = (pd.concat(ALL[k], ignore_index=True) for k in ("DAILY", "YEARS", "SAMPLES"))
        OD = pd.DataFrame(OOD)
        write_csv(YR, out / "W6_SCENARIO_YEARS.csv"); write_csv(OD, out / "W3_OOD_FRACTIONS.csv")
        log("[6/8] Strategy and forecast gates (paired day-block bootstrap) ...")
        rng = np.random.default_rng(c["seed"])
        summaries, gates = [], {}
        for name in [r_[0] for r_ in runs if r_[0] == "PRIMARY"][:1] + [r_[0] for r_ in runs if r_[0] != "PRIMARY"]:
            SUM = summarise_run(DY[DY["run"] == name], YR[YR["run"] == name], SM[SM["run"] == name] if len(SM) else SM)
            summaries.append(SUM.assign(run=name))
            G_, F_ = strategy_gates(DY[DY["run"] == name], SUM, rng)
            gates[name] = {"pairs": G_, "forecast": F_}
        SUMS = pd.concat(summaries, ignore_index=True)
        write_csv(SUMS, out / "W6_STRATEGY_SUMMARY.csv")
        prim = SUMS[SUMS["run"] == "PRIMARY"]
        flagged = []
        if len(OD):
            op = OD[OD["run"] == "PRIMARY"]
            flagged = [k for k in op.columns if k not in ("run", "seed", "rows") and float(op[k].max()) > c["gates_s11"]["ood_max_fraction"]]
        verdict["W3_inputs_in_experience"] = {"status": "OK" if not flagged else "FLAGGED", "flagged_inputs": flagged,
                                              "reference": "training start-window rows (P2 train sessions)"}
        verdict["S_F_gates"] = gates
        verdict["primary_summary"] = {r_["strategy"]: {k: (float(v) if isinstance(v, (int, float, np.floating)) and np.isfinite(v) else None)
                                                       for k, v in r_.items() if k not in ("strategy", "run")}
                                      for _, r_ in prim.iterrows()}
        tabs = {"SUMS": SUMS, "YR": YR, "DY": DY}
        verdict["label"] = ("SCENARIO results for this plant with the validated twin" +
                            ("" if not flagged else f"; inputs outside training start-window range FLAGGED: {flagged}"))
    else:
        verdict["label"] = "STOPPED: twin reproduction gate failed - no wind results computed (agreed stop rule)"
    log("[7/8] Figures and report ...")
    figs = figures(verdict, E, tabs, out)
    import pyarrow, scipy
    receipt = {"script": Path(__file__).name, "version": VERSION, "config_sha256": ch, "config": CONFIG,
               "created_utc": now_utc(), "runtime_s": round(time.time() - t_start, 1), "python": sys.version.split()[0],
               "platform": platform.platform(), "torch": torch.__version__, "device": str(device),
               "numpy": np.__version__, "pandas": pd.__version__, "pyarrow": pyarrow.__version__, "scipy": scipy.__version__,
               "release": rinfo, "population": pop, "p2_fold_fingerprint_sha256": fold_fp, "wind_manifest_sha256": man_sha,
               "verdict": verdict, "script_sha256": sha256_file(Path(__file__))}
    write_json(out / "S11_RECEIPT.json", receipt)
    (out / "S11_REPORT.md").write_text(report(receipt, figs, tabs), encoding="utf-8")
    log("[8/8] Review ZIP ...")
    z = root / c["zip_name"]; tmp = Path(str(z) + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(out.iterdir()):
            if p.is_file() and p.suffix in (".csv", ".json", ".md", ".png") and p.stat().st_size < 60e6:
                zf.write(p, "S11_WIND_TWIN_FORECAST_STUDY_REVIEW/" + p.name)
        zf.write(root / c["wind"]["input_dir_name"] / "WIND_MANIFEST.json", "S11_WIND_TWIN_FORECAST_STUDY_REVIEW/WIND_MANIFEST.json")
        zf.write(Path(__file__), "S11_WIND_TWIN_FORECAST_STUDY_REVIEW/SCRIPT_COPY_" + Path(__file__).name)
    os.replace(tmp, z)
    log(f"DONE in {time.time() - t_start:.0f}s. Results: {out} | Review ZIP: {z}")
    return {"status": "PASS", "out": str(out), "zip": str(z), "verdict": verdict}


# =============================================================================
# 17. FIGURES AND REPORT
# =============================================================================
def figures(V, E, tabs, out: Path):
    import numpy as np, pandas as pd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    figs = []

    def save(fig, name):
        fig.tight_layout(); fig.savefig(out / f"{name}.png", dpi=150); plt.close(fig); figs.append(f"{name}.png")
    try:
        g = E[E["usable"] & E["has_setpoint"].astype(bool)]
        fig, axs = plt.subplots(1, 2, figsize=(10, 4))
        for ax, t in zip(axs, ("h2", "o2")):
            x = g[g["target"] == t]
            ax.scatter(1000 * x["penalty_measured_Nm3"], 1000 * x["penalty_SETPOINT_PHYSICS_Nm3"], s=14, color="#2a6f97")
            lim = [min(0, 1000 * x["penalty_measured_Nm3"].min()), 1000 * max(x["penalty_measured_Nm3"].max(), 1e-3)]
            ax.plot(lim, lim, "k--", lw=0.8); ax.set_xlabel(f"measured {t.upper()} start penalty [NL]"); ax.set_ylabel("twin [NL]")
            ax.set_title(f"Gate T: twin reproduction, unseen days - {t.upper()}", fontsize=9)
        save(fig, "FIG_S11_1_TWIN_REPRODUCTION")
    except Exception as e:
        log(f"   figure warning: {e}")
    if not tabs:
        return figs
    S = tabs["SUMS"]
    try:
        p = S[S["run"] == "PRIMARY"].set_index("strategy").reindex(STRATEGIES)
        fig, axs = plt.subplots(1, 3, figsize=(15, 4.2))
        x = np.arange(len(p))
        axs[0].bar(x, 100 * p["vented_fraction_of_production"], color="#c0504d")
        axs[0].set_ylabel("H2 vented at stops, % of production"); axs[0].set_title("H2 lost by strategy", fontsize=9)
        axs[1].bar(x, p["net_delivered_Nm3_per_year"], color="#2a6f97")
        lo = np.nanmin(p["net_delivered_Nm3_per_year"]); hi = np.nanmax(p["net_delivered_Nm3_per_year"])
        axs[1].set_ylim(lo - 0.05 * (hi - lo + 1), hi + 0.05 * (hi - lo + 1))
        axs[1].set_ylabel("net H2 delivered [Nm3/year]"); axs[1].set_title("Produced minus vented", fontsize=9)
        axs[2].bar(x - 0.2, p["starts_per_day"], 0.4, color="#888888", label="starts/day")
        ax2 = axs[2].twinx(); ax2.bar(x + 0.2, p["held_h_per_year_le_900s"], 0.4, color="#9bbb59", label="h/yr held <= 900 s")
        axs[2].set_ylabel("starts per day"); ax2.set_ylabel("hours per year at held pressure")
        axs[2].set_title("Cycling and pressure-hold exposure", fontsize=9)
        for ax in axs:
            ax.set_xticks(x); ax.set_xticklabels(p.index, rotation=40, ha="right", fontsize=7)
        save(fig, "FIG_S11_2_STRATEGIES_PRIMARY")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        G = V["S_F_gates"]["PRIMARY"]["pairs"]
        ks = [k for k, v in G.items() if v]
        fig, ax = plt.subplots(figsize=(8, 0.45 * len(ks) + 1.2))
        for i, k in enumerate(ks):
            v = G[k]
            col = "#2a6f97" if v["status"] == "BETTER" else ("#c0504d" if v["status"] == "WORSE" else "#888888")
            ax.errorbar(v["diff_Nm3_per_year"], i, xerr=[[v["diff_Nm3_per_year"] - v["ci95"][0]], [v["ci95"][1] - v["diff_Nm3_per_year"]]],
                        fmt="o", color=col)
        ax.axvline(0, color="k", lw=0.8); ax.set_yticks(range(len(ks))); ax.set_yticklabels(ks, fontsize=7)
        ax.set_xlabel("difference in net H2 delivered [Nm3/year], 95 % CI (day-block bootstrap)")
        ax.set_title("Gate S/F: paired strategy differences (primary)", fontsize=9)
        save(fig, "FIG_S11_3_PAIRED_DIFFERENCES")
    except Exception as e:
        log(f"   figure warning: {e}")
    try:
        t = S[S["strategy"].isin(["ALWAYS_VENT", "TIMER_900", "F2_NWP"])].pivot_table(index="run", columns="strategy",
                                                                                     values="vented_fraction_of_production")
        st = S[S["strategy"] == "ALWAYS_VENT"].set_index("run")["starts_per_day"]
        fig, axs = plt.subplots(1, 2, figsize=(12, 4))
        y = np.arange(len(t))
        axs[0].barh(y, st.reindex(t.index), color="#888888"); axs[0].set_yticks(y); axs[0].set_yticklabels(t.index, fontsize=7)
        axs[0].set_xlabel("starts per day (base operation)")
        for i, (k, col) in enumerate((("ALWAYS_VENT", "#c0504d"), ("TIMER_900", "#2a6f97"), ("F2_NWP", "#9bbb59"))):
            if k in t:
                axs[1].barh(y + (i - 1) * 0.27, 100 * t[k], 0.27, color=col, label=k)
        axs[1].set_yticks(y); axs[1].set_yticklabels([]); axs[1].set_xlabel("H2 vented, % of production"); axs[1].legend(fontsize=7)
        fig.suptitle("Sensitivity runs", fontsize=10)
        save(fig, "FIG_S11_4_SENSITIVITY")
    except Exception as e:
        log(f"   figure warning: {e}")
    return figs


def md_table(df):
    if df is None or len(df) == 0:
        return "(no rows)"
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(f"{v:.4g}" if isinstance(v, float) else str(v) for v in r) + " |")
    return "\n".join(out)


def report(rec, figs, tabs):
    V = rec["verdict"]
    L = [f"# Step 11 - wind-powered digital twin: start/stop, vent/hold and forecast-informed operation  |  {rec['script']} v{rec['version']}", "",
         f"Config `{rec['config_sha256'][:12]}`, device {rec['device']}, runtime {rec['runtime_s']} s, wind manifest "
         f"`{rec['wind_manifest_sha256'][:12]}`, P2 fold fingerprint `{rec['p2_fold_fingerprint_sha256'][:12]}`.", "",
         f"**{V['label']}**", "", "## Gate T - twin reproduction", "```", json.dumps(_clean(V["T_twin_reproduction"]), indent=1, default=_jd), "```",
         "## W1 data / W2 downscaling", "```", json.dumps(_clean({"W1": V["W1_data"], "W2_status": V["W2_downscaling"]["status"],
                                                                "W2_ratios": V["W2_downscaling"].get("ratio_method_over_measured")}),
                                                         indent=1, default=_jd), "```"]
    if tabs:
        S = tabs["SUMS"]
        cols = ["strategy", "starts_per_day", "production_Nm3_per_year", "vented_Nm3_per_year", "vented_fraction_of_production",
                "net_delivered_Nm3_per_year", "twin_h2_penalty_per_start_g", "twin_h2_delay_s", "held_h_per_year_le_900s",
                "held_h_per_year_beyond_900s_NOT_VERIFIED", "grid_import_kWh_per_year"]
        L += ["## W6 strategies - primary (3 seeds pooled)", md_table(S[S["run"] == "PRIMARY"][[k for k in cols if k in S.columns]]), "",
              "## Gates S and F (paired day-block bootstrap, 95 % CI)", "```",
              json.dumps(_clean(V["S_F_gates"]), indent=1, default=_jd), "```",
              "## W3 inputs inside the twin's experience", "```", json.dumps(_clean(V["W3_inputs_in_experience"]), indent=1, default=_jd), "```",
              "## Forecast skill (information)", "```", json.dumps(_clean({"day_ahead": V["forecast_skill_day_ahead"],
                                                                           "intraday": V["forecast_skill_intraday"]}), indent=1, default=_jd), "```",
              "## Sensitivity runs", md_table(S[S["run"] != "PRIMARY"][[k for k in ["run"] + cols if k in S.columns]])]
    L += ["", "## Limitations (fixed text)",
          "- SCENARIOS for this plant only (its pressure, temperature and load range); results scale with the wind and control assumptions.",
          "- Actual wind = NASA POWER reanalysis + validated 10-min downscaling + IEC sub-10-min turbulence (assumption; sensitivity runs).",
          "- Forecast = Open-Meteo archived previous-runs forecast (best-match model); it was issued before the hour it forecasts.",
          "- HOLD trusted only up to 900 s (H2-in-O2 evidence); ALWAYS_HOLD beyond 900 s is NOT VERIFIED.",
          "- The twin is validated for start-level quantities (penalty, delay), not second-by-second flow during the pressure ramp.",
          "- Cooling while off had no skill in Step 9 (sensitivity START_T_EQUALS_STOP_T). Standby / balance-of-plant power not modelled.",
          "- HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.", "",
          "## Figures"] + [f"- {f}" for f in figs]
    return "\n".join(L)


# =============================================================================
# 18. SELF-TEST (synthetic data only - never used for research claims)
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
                    "T_anode_out_C": T + rng.normal(0, 0.02, n), "flow_anode_lpm": 10.0, "flow_cathode_lpm": 5.0}))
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
        out.append(d)
    ST = pd.concat(out, ignore_index=True)
    for f in [c_ for c_ in STACK_COLS if c_.startswith("f_")]:
        ST[f] = False
    ST = ST[STACK_COLS]
    ST.to_parquet(rel / "STACK_ROWS.parquet", index=False)
    pd.concat(sy_rows, ignore_index=True).to_parquet(rel / "SYSTEM_ROWS.parquet", index=False)
    write_json(rel / "RELEASE_COMPLETE.json", {"config_sha256": CONFIG["expected_release_config_prefix"] + "abcdef",
                                                 "outputs": {p.name: {"sha256": sha256_file(p)} for p in rel.glob("*.parquet")}})
    return rel, ST


def _synthetic_wind(root: Path):
    """Synthetic NASA (2024-2025), Open-Meteo monthly JSON (forecast = actual 10 m wind + noise) and a DWD station
    with 10-min data 2018-2025 generated by the same process as the downscaling method."""
    import numpy as np, pandas as pd
    rng = np.random.default_rng(9)
    w = CONFIG["wind"]
    raw = root / w["input_dir_name"] / "raw"; raw.mkdir(parents=True)
    t0 = int(pd.Timestamp("2018-01-01", tz="UTC").value // 10**9); t1 = int(pd.Timestamp("2026-01-01", tz="UTC").value // 10**9)
    hs = np.arange(t0, t1, 3600, dtype=np.int64)
    w10 = 7.5 * np.exp(ar1(len(hs), 0.97, 0.45, rng) - 0.1)
    yrs = pd.to_datetime(hs, unit="s", utc=True).year.to_numpy()
    for y in (2024, 2025):
        m = yrs == y
        keys = pd.to_datetime(hs[m], unit="s", utc=True).strftime("%Y%m%d%H")
        (raw / f"NASA_POWER_HOURLY_{y}.json").write_text(json.dumps({"header": {"fill_value": -999.0}, "properties": {"parameter": {
            "WS10M": dict(zip(keys, np.round(w10[m], 2).tolist())), "WS50M": dict(zip(keys, np.round(1.35 * w10[m], 2).tolist()))}}}))
    for a, b, tag in _months(w["period"][0], w["period"][1]):
        ta = int(pd.Timestamp(a, tz="UTC").value // 10**9); tb_ = int(pd.Timestamp(b, tz="UTC").value // 10**9) + 86400
        m = (hs >= ta) & (hs < tb_)
        times = pd.to_datetime(hs[m], unit="s", utc=True).strftime("%Y-%m-%dT%H:%M").tolist()
        da = np.maximum(w10[m] + rng.normal(0, 1.0, m.sum()), 0); it = np.maximum(w10[m] + rng.normal(0, 0.5, m.sum()), 0)
        (raw / f"OPENMETEO_PREVRUNS_{tag}.json").write_text(json.dumps({
            "hourly_units": {"wind_speed_10m": "m/s", "wind_speed_10m_previous_day1": "m/s"},
            "hourly": {"time": times, "wind_speed_10m": np.round(it, 2).tolist(),
                       "wind_speed_10m_previous_day1": np.round(da, 2).tolist()}}))
    st = ("Stations_id von_datum bis_datum Stationshoehe geoBreite geoLaenge Stationsname Bundesland Abgabe\n"
          "----------- --------- --------- ------------- --------- --------- ---------------- ---------- --------\n"
          "00100 19900101 20261231            50     50.000    8.000 Far Away     Hessen  Frei\n"
          "00200 19900101 20261231            90     50.950    6.300 Near Station   Nordrhein-Westfalen  Frei\n")
    (raw / "DWD_10MIN_WIND_STATIONS.txt").write_bytes(st.encode("latin-1"))
    zn = "10minutenwerte_wind_00200_20180101_20251231_hist.zip"
    (raw / "DWD_10MIN_WIND_HISTORICAL_INDEX.html").write_text(f'<a href="{zn}">{zn}</a>', encoding="latin-1")
    te = np.arange(t0 + 600, t1 + 1, 600, dtype=np.int64)
    lin = interp_hourly(hs, w10 * 0.9, te - 300.0)
    ff = np.maximum(lin * (1 + ar1(len(te), 0.5, 0.12, rng)), 0.0)
    ff[rng.random(len(te)) < 0.02] = -999
    md = pd.to_datetime(te, unit="s", utc=True).strftime("%Y%m%d%H%M")
    txt = "STATIONS_ID;MESS_DATUM;  QN;FF_10;DD_10;eor\n" + "".join(f"200;{a};    3;{b:.1f};180;eor\n" for a, b in zip(md, ff))
    with zipfile.ZipFile(raw / zn, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("produkt_zehn_min_ff_20180101_20251231_00200.txt", txt)


def _self_test_units(res):
    import numpy as np, pandas as pd
    # controller: minimum on/off times are respected, gate blocks starts
    R = {"P_rated_turbine_kW": 100.0, "P_min_kW": 30.0, "P_max_kW": 100.0, "I_min_A": 200.0, "I_max_A": 1000.0,
         "I_grid_A": [200.0, 1000.0], "P_grid_kW": [30.0, 100.0], "ramp_Acm2_s": 0.05, "I_ref_A": 600.0}
    tq = np.arange(0, 6 * 3600, 2.0)
    U = np.where((tq // 240) % 2 == 0, 12.0, 2.0)            # wind toggles every 4 min
    ops = operate2(tq, U, R, {"min_on_s": 600.0, "min_off_s": 300.0}, None, None)
    S = ops["seg"]
    res["controller_min_on_respected"] = len(S["L_on_s"]) > 0 and bool(np.all(S["L_on_s"][~S["censored"]] >= 600.0 - 1e-6))
    res["controller_min_off_respected"] = bool(np.all(S["t_off_s"][~S["censored"]] >= 300.0 - 1e-6))
    ops2 = operate2(tq, U, R, {"min_on_s": 600.0, "min_off_s": 300.0}, "NWP", (np.arange(0, 7 * 3600, 3600.0), np.zeros(7)))
    res["forecast_gate_blocks_all_starts"] = len(ops2["seg"]["L_on_s"]) == 0 and ops2["starts_skipped_by_gate"] > 0
    # strategy identities with the validated build-up physics
    Rr = {"heating": {"tau_s": 600.0}, "cooling": {"tau_s": 1800.0, "T_amb_C": 20.0}, "T_op_I_grid_A": [100.0, 1000.0],
          "T_op_grid_C": [60.0, 60.0], "p_set_cat_bar": 5.0, "p_set_an_bar": 2.0,
          "vent_end_bar_cat": [0.2, 0.3], "vent_end_bar_an": [0.1], "hold_ratio_cat": [0.95, 0.98], "hold_ratio_an": [0.97]}
    rng = np.random.default_rng(0); k = 300
    Sx = {"L_on_s": rng.uniform(600, 3000, k), "t_off_s": rng.choice([300, 600, 1200, 5000], k).astype(float),
          "I_mean_A": rng.uniform(300, 900, k), "t_stop": np.cumsum(rng.uniform(1000, 6000, k))}
    rs = {"h2": {"alpha": 0.95, "V_m3": 0.013, "gas_T_mode": "stack_outlet"}, "o2": {"alpha": 0.93, "V_m3": 0.012, "gas_T_mode": "stack_outlet"}}
    pol = {"ALWAYS_VENT": ("VENT", None), "TIMER_900": ("TIMER", None), "ALWAYS_HOLD": ("HOLD", None),
           "F1_ORACLE": ("FC", Sx["t_off_s"] > 900.0)}
    CH = chains2(Sx, Rr, rs, {"cat": 0.65, "an": 0.65}, pol, np.random.default_rng(1), False, 0.0)
    lv = {s: CH[(s, "h2", "lost")].sum() for s in pol}
    res["oracle_vents_same_gas_as_timer"] = abs(lv["F1_ORACLE"] - lv["TIMER_900"]) < 1e-9 * max(lv["ALWAYS_VENT"], 1)
    res["hold_le_timer_le_vent"] = lv["ALWAYS_HOLD"] <= lv["TIMER_900"] + 1e-12 <= lv["ALWAYS_VENT"] + 1e-9
    res["oracle_holds_less_than_timer"] = CH[("F1_ORACLE", "cat")]["held_s"].sum() <= CH[("TIMER_900", "cat")]["held_s"].sum()
    # paired bootstrap: identical strategies -> zero difference, CI contains 0
    DY = pd.DataFrame({"seed": 1, "year": 2024, "day": np.tile(np.arange(50), 2), "strategy": ["A"] * 50 + ["B"] * 50,
                       "prod_h2_Nm3": np.tile(rng.uniform(10, 20, 50), 2), "vented_h2_Nm3": np.tile(rng.uniform(0, 1, 50), 2)})
    b = paired_boot(DY, "A", "B", rng, 200)
    res["paired_bootstrap_zero_for_identical"] = abs(b["diff_Nm3_per_year"]) < 1e-9 and b["ci95"][0] <= 0 <= b["ci95"][1]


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
                               "sensitivity": [{"name": "INTRADAY_FORECAST", "forecast": "intraday"},
                                               {"name": "DWD_MEASURED_WIND", "source": "dwd"},
                                               {"name": "START_T_EQUALS_STOP_T", "no_cooling": True}]})
    CONFIG["gates_s11"].update({"n_boot": 200})
    try:
        _self_test_units(res)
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
            S = pd.read_csv(out / "W6_STRATEGY_SUMMARY.csv")
            p = S[S["run"] == "PRIMARY"].set_index("strategy")
            res["all_strategies_present"] = set(STRATEGIES) <= set(p.index) and S["run"].nunique() == 4
            res["timer_vents_less_than_always_vent"] = p.loc["TIMER_900", "vented_Nm3_per_year"] < p.loc["ALWAYS_VENT", "vented_Nm3_per_year"]
            res["twin_penalty_vent_exceeds_timer"] = p.loc["ALWAYS_VENT", "twin_h2_penalty_per_start_Nm3"] > p.loc["TIMER_900", "twin_h2_penalty_per_start_Nm3"]
            res["gated_operation_skips_starts"] = p.loc["F2_ORACLE", "starts_per_day"] <= p.loc["TIMER_900", "starts_per_day"]
            g = V["S_F_gates"]["PRIMARY"]
            res["gates_computed_with_ci"] = g["pairs"]["TIMER_900_minus_ALWAYS_VENT"] is not None and "F1_NWP" in g["forecast"]
            res["F1_oracle_equals_timer_in_net_h2"] = abs(g["pairs"]["F1_ORACLE_minus_TIMER_900"]["diff_Nm3_per_year"]) < 1e-6
            res["ood_reference_is_start_windows"] = V["W3_inputs_in_experience"]["reference"].startswith("training start-window")
            T = pd.read_csv(out / "TASKS_AND_LEAKAGE_CHECKS.csv"); ran = T[T["status"] == "RUN"]
            res["held_out_tasks_leakage_free"] = len(ran) >= 2 and bool((ran["session_overlap_train_test"] == 0).all())
            res["figures_written"] = len(list(out.glob("FIG_S11_*.png"))) >= 4
            res["report_and_zip_written"] = (out / "S11_REPORT.md").is_file() and (root / CONFIG["zip_name"]).is_file()
            t0 = time.time(); r2 = run_all(root, A)
            res["resume_reuses_runs_identically"] = (time.time() - t0) < 0.7 * t_first + 30 and \
                json.dumps(_clean(r2["verdict"]["primary_summary"])) == json.dumps(_clean(V["primary_summary"]))
            wf = root / CONFIG["wind"]["input_dir_name"] / "raw" / "OPENMETEO_PREVRUNS_2024-03.json"
            orig = wf.read_bytes(); wf.write_bytes(orig + b" ")
            try:
                run_all(root, A); res["tampered_forecast_file_rejected"] = False
            except SystemExit:
                res["tampered_forecast_file_rejected"] = True
            wf.write_bytes(orig)
            b = bytearray((rel / "STACK_ROWS.parquet").read_bytes()); b[-64] ^= 0xFF
            (rel / "STACK_ROWS.parquet").write_bytes(bytes(b))
            try:
                run_all(root, A); res["tampered_release_rejected"] = False
            except SystemExit:
                res["tampered_release_rejected"] = True
    finally:
        CONFIG.clear(); CONFIG.update(saved)
    res = {k: bool(v) for k, v in res.items()}
    print(json.dumps(res, indent=2))
    ok = all(res.values())
    print(f"SELF-TEST: {'PASS' if ok else 'FAIL'} ({sum(res.values())}/{len(res)})")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="Julich_3 Step 11: wind-powered digital twin with forecast-informed operation")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--release", default=None)
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--offline", action="store_true", help="use only files already in WIND_INPUT_JULICH_S11/raw")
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

