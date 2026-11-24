#!/usr/bin/env python
"""Regenerate the manuscript figures from bundled frozen inputs. Run in helsinki_hres:
    python Reproduce_S13_style_S15.py
Original chart geometry and plotting routines from SCRIPT_COPY_JULICH3_S13_PUBLICATION_FIGURES_TABLES.py.
No model fitting, wind downloads or training are performed.
"""
from __future__ import annotations

import argparse, hashlib, io, json, math, os, sys, time, traceback, zipfile
from pathlib import Path

# All settings below affect artwork only. Panel layouts, colours and data selections follow S13.
FONT_GAIN_PT = 1.15
MIN_LABEL_PT = 6.35
HEIGHT_FACTOR = 1.09
PNG_DPI = 400
TIFF_DPI = 600
PANEL_GAP = 1.0
def pt(original):
    return max(MIN_LABEL_PT, original + FONT_GAIN_PT)
VERSION = "S13 design / S15 frozen results"
MM = 1.0 / 25.4
W_SINGLE, W_ONEHALF, W_DOUBLE = 90 * MM, 140 * MM, 190 * MM
H2_KG_PER_NM3 = 2.01588e-3 / 0.022414
O2_KG_PER_NM3 = 31.998e-3 / 0.022414

CONFIG = {
    "inputs": {"S6": "S6_START_MODEL_READINESS_REVIEW.zip", "S7": "S7_START_PENALTY_APPLICATION_REVIEW.zip",
               "S10": "S10_TWIN_SETPOINT_PRESSURE_REVIEW.zip", "S11": "S11_WIND_TWIN_FORECAST_STUDY_REVIEW.zip",
               "S12": "S12_HOLD_TIME_ROBUSTNESS_REVIEW.zip"},
    # SHA-256 of the review ZIPs reviewed in the project (claude/JULICH3_STEP*.md). A different file is accepted but
    # flagged in PROVENANCE.json and on screen (results then come from a different run than the reviewed one).
    "reviewed_zip_sha256_prefix": {"S6": "1b1f187b852869bc", "S7": "4c6537c51e7a62a6", "S10": "4296a745fc1d1175",
                                   "S11": "9a41858b44382009", "S12": "ced252814bae9a83"},
    "required_s12_version": "1.0.1",
    "out_dir_name": "S13_PUBLICATION",
    "dpi_tiff": 600, "dpi_png_preview": 300,
    "sources": ["NASA", "DWD", "NASA_QM"],
    "dwd_sensitivity": ["DWD_MIN_ONOFF_SHORT", "DWD_MIN_ONOFF_LONG", "DWD_NO_SUB10MIN_TURBULENCE"],
    "evidence_hold_s": 900.0, "h2_in_o2_alarm_molpct": 2.0, "h2_lower_flammability_molpct": 4.0,
}

OK = {"black": "#000000", "orange": "#E69F00", "sky": "#56B4E9", "green": "#009E73", "yellow": "#F0E442",
      "blue": "#0072B2", "verm": "#D55E00", "purple": "#CC79A7", "grey": "#8C8C8C", "light": "#D9D9D9"}
SRC_COL = {"NASA": OK["verm"], "DWD": OK["blue"], "NASA_QM": OK["green"]}
SRC_LAB = {"NASA": "NASA POWER (reanalysis)", "DWD": "DWD measured (25 km)", "NASA_QM": "NASA mapped to DWD"}
RUN_LAB = {"NASA": "NASA POWER", "DWD": "DWD measured", "NASA_QM": "NASA mapped to DWD",
           "DWD_MIN_ONOFF_SHORT": "DWD, min on/off 300/150 s", "DWD_MIN_ONOFF_LONG": "DWD, min on/off 1800/900 s",
           "DWD_NO_SUB10MIN_TURBULENCE": "DWD, no sub-10-min turbulence",
           "DWD_RETENTION_LOOSE_CRITERION": "DWD, loose retention criterion"}
RUN_COL = {**SRC_COL, "DWD_MIN_ONOFF_SHORT": OK["sky"], "DWD_MIN_ONOFF_LONG": OK["purple"],
           "DWD_NO_SUB10MIN_TURBULENCE": OK["orange"], "DWD_RETENTION_LOOSE_CRITERION": OK["grey"]}
POL_COL = {"VENT": OK["verm"], "HOLD": OK["blue"], "PARTIAL": OK["orange"], "NONE": OK["grey"], "NOT_CLASSIFIABLE": OK["grey"]}


# =============================================================================
# 1. UTILITIES
# =============================================================================
def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class Zips:
    """Read-only access to the frozen review ZIPs by step key and file base name."""

    def __init__(self, root: Path, inputs: dict):
        self.z, self.info = {}, {}
        for k, name in inputs.items():
            p = root / name
            if not p.is_file():
                raise SystemExit(f"STOP: missing input {p}. Place the review ZIP of step {k} in {root}.")
            self.z[k] = zipfile.ZipFile(p)
            self.info[k] = {"file": name, "sha256": sha256_file(p), "bytes": p.stat().st_size,
                            "members": len(self.z[k].namelist())}

    def _name(self, k, base):
        for n in self.z[k].namelist():
            if n.split("/")[-1] == base:
                return n
        raise SystemExit(f"STOP: {base} not found in the {k} review ZIP")

    def has(self, k, base):
        return any(n.split("/")[-1] == base for n in self.z[k].namelist())

    def csv(self, k, base, **kw):
        import pandas as pd
        with self.z[k].open(self._name(k, base)) as f:
            return pd.read_csv(f, **kw)

    def json(self, k, base):
        with self.z[k].open(self._name(k, base)) as f:
            return json.load(f)

    def text(self, k, base):
        with self.z[k].open(self._name(k, base)) as f:
            return f.read().decode("utf-8", "replace")


def parse_ci(v):
    if isinstance(v, (list, tuple)):
        return [float(x) if x is not None else float("nan") for x in v]
    if isinstance(v, str) and v.startswith("["):
        return [float(x) if x is not None else float("nan") for x in json.loads(v.replace("None", "null").replace("nan", "null"))]
    return [float("nan"), float("nan")]


def f_(x, d=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "–"
    if not math.isfinite(x):
        return "–"
    return f"{x:,.{d}f}"


def ci_(v, d=2):
    a, b = parse_ci(v)
    return f"[{f_(a, d)}, {f_(b, d)}]"


def hold_label(h):
    h = float(h)
    if math.isinf(h):
        return "∞"
    return "0" if h == 0 else f"{h / 60:g}"


# =============================================================================
# 2. FIGURE STYLE AND EXPORT (TIFF 600 dpi RGB LZW + vector PDF + PNG preview)
# =============================================================================
def setup_style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    names = {f.name for f in font_manager.fontManager.ttflist}
    fam = next((n for n in ("Arial", "Liberation Sans", "Helvetica", "DejaVu Sans") if n in names), "DejaVu Sans")
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": [fam, "DejaVu Sans"], "font.size": pt(7),
        "axes.labelsize": pt(7), "axes.titlesize": pt(7), "xtick.labelsize": pt(6.5), "ytick.labelsize": pt(6.5),
        "legend.fontsize": pt(6), "legend.frameon": False, "axes.linewidth": 0.6, "lines.linewidth": 1.0,
        "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.minor.width": 0.4, "ytick.minor.width": 0.4,
        "xtick.major.size": 2.5, "ytick.major.size": 2.5, "xtick.minor.size": 1.5, "ytick.minor.size": 1.5,
        "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42, "ps.fonttype": 42,
        "mathtext.default": "regular", "savefig.bbox": "tight", "savefig.pad_inches": 0.045, "figure.dpi": 100,
        "axes.unicode_minus": True, "hatch.linewidth": 0.5})
    return fam


def panel(ax, s, x=-0.16, y=1.04):
    ax.text(x, y, f"({s})", transform=ax.transAxes, fontsize=pt(8), fontweight="bold", va="bottom", ha="left")


def plain_log(ax, ticks, axis="y"):
    """Log axis with plain decimal tick labels (0.1, 0.2, 0.5, 1, ...) instead of powers of ten."""
    from matplotlib.ticker import FixedLocator, FixedFormatter, NullLocator
    a = ax.yaxis if axis == "y" else ax.xaxis
    a.set_major_locator(FixedLocator(ticks)); a.set_major_formatter(FixedFormatter([f"{t:g}" for t in ticks]))
    a.set_minor_locator(NullLocator())


def no_spines(ax):
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks([]); ax.set_yticks([])


# =============================================================================
# 3. DATA ASSEMBLY AND INTEGRITY CHECKS
# =============================================================================
def assemble(Z):
    import numpy as np, pandas as pd
    D = {}
    s12_code = Z.text("S12", "SCRIPT_COPY_JULICH3_S12_HOLD_TIME_ROBUSTNESS.py")
    ver = next((l.split('"')[1] for l in s12_code.splitlines() if l.startswith("VERSION = ")), None)
    if ver != CONFIG["required_s12_version"]:
        raise SystemExit(f"STOP: S12 review ZIP is v{ver}; the FINAL run v{CONFIG['required_s12_version']} is required")
    D["s12_version"] = ver
    D["R12"] = Z.json("S12", "S12_RECEIPT.json"); D["V12"] = D["R12"]["verdict"]
    D["R11"] = Z.json("S11", "S11_RECEIPT.json"); D["V11"] = D["R11"]["verdict"]
    D["R10"] = Z.json("S10", "S10_RECEIPT.json")
    D["R7"] = Z.json("S7", "S7_RECEIPT.json"); D["R6"] = Z.json("S6", "S6_RECEIPT.json")
    D["SUM"] = Z.csv("S12", "H_HOLD_TIME_SUMMARY.csv")
    D["YR"] = Z.csv("S12", "H_SCENARIO_YEARS.csv")
    D["E12"] = Z.csv("S12", "T_COUPLED_REPLAY_EVENTS.csv")
    D["RS12"] = Z.csv("S12", "T_COUPLED_REPLAY_SUMMARY.csv")
    D["PT12"] = Z.csv("S12", "T_PT_SUBMODEL_METRICS.csv")
    D["RT_tr"] = Z.csv("S12", "D_RETENTION_STOPS_TRAIN.csv")
    D["RT_te"] = Z.csv("S12", "D_RETENTION_STOPS_HELD_OUT.csv")
    D["RT_lo"] = Z.csv("S12", "D_RETENTION_STOPS_TRAIN_LOOSE_CRITERION.csv")
    D["DRAWS"] = Z.csv("S12", "U_PARAMETER_DRAWS.csv")
    D["QM"] = Z.csv("S12", "WQ_QUANTILE_MAP.csv")
    D["OOD"] = Z.csv("S12", "W3_OOD_FRACTIONS.csv")
    D["A1"] = Z.csv("S12", "A1_SYSTEM_START_EVENTS.csv")
    D["B0"] = Z.csv("S12", "B0_SYSTEM_STOP_EVENTS.csv")
    D["RULES"] = Z.json("S12", "SCENARIO_PLANT_RULES_P2.json")
    D["FOLDS"] = Z.csv("S12", "LANE_B_DATE_FOLDS.csv")
    D["PT10"] = Z.csv("S10", "PT_SUBMODEL_METRICS.csv")
    D["RS10"] = Z.csv("S10", "COUPLED_REPLAY_SUMMARY.csv")
    D["WIN10"] = Z.csv("S10", "P2_TEST_START_WINDOWS_WITH_PREDICTIONS.csv")
    D["TWP10"] = Z.csv("S10", "TWIN_PARAMETERS_TRAIN_ONLY_BY_FOLD.csv")
    D["S11SUM"] = Z.csv("S11", "W6_STRATEGY_SUMMARY.csv")
    D["S11YR"] = Z.csv("S11", "W6_SCENARIO_YEARS.csv")
    D["A2"] = Z.csv("S6", "A2_SUMMARY_ENSEMBLES.csv")
    D["A3"] = Z.csv("S6", "A3_STORAGE_GRID_TRAIN_ONLY.csv")
    D["B0b"] = Z.csv("S7", "B0b_STOP_POLICY_ALL_STOPS.csv")
    D["B2"] = Z.csv("S7", "B2_START_PENALTIES_HELD_OUT.csv")
    D["B3"] = Z.csv("S7", "B3_STARTS_LINKED_TO_PRECEDING_STOPS.csv")
    for k in ("SUM",):
        for c in [c for c in D[k].columns if c.endswith("ci95")]:
            D[k][c] = D[k][c].apply(parse_ci)
    checks = {}
    # (1) the S12 twin is the S10 twin: identical P2 replay agreement
    a = D["RS12"]; b = D["RS10"]
    key = (a["protocol"] == "P2_session_holdout") & (a["variant"] == "SETPOINT_PHYSICS") & (a["subset"] == "starts_with_setpoint")
    kb = (b["protocol"] == "P2_session_holdout") & (b["variant"] == "SETPOINT_PHYSICS") & (b["subset"] == "starts_with_setpoint")
    x = a[key].set_index("target")[["r2", "total_ratio", "starts"]]; y = b[kb].set_index("target")[["r2", "total_ratio", "starts"]]
    checks["S12_twin_equals_S10_twin_P2"] = bool(np.allclose(x.loc[["h2", "o2"]].to_numpy(float), y.loc[["h2", "o2"]].to_numpy(float), atol=1e-9))
    # (2) per-start savings recomputed from the yearly scenario table
    YR = D["YR"]; S = D["SUM"]; ok = True
    for g, yy in YR.groupby("group"):
        st = yy[yy["strategy"] == "ALWAYS_VENT"]["starts"].sum()
        vv = yy[yy["strategy"] == "ALWAYS_VENT"]["vented_h2_Nm3"].sum()
        vt = yy[yy["strategy"] == "TIMER_900"]["vented_h2_Nm3"].sum()
        rec = (vv - vt) / st * H2_KG_PER_NM3 * 1000
        rep = float(S[(S["group"] == g) & (S["strategy"] == "TIMER_900")]["saved_vs_vent_g_per_start"].iloc[0])
        ok &= abs(rec - rep) <= 1e-6 * max(1, abs(rep))
    checks["per_start_saving_recomputed_from_yearly_table"] = bool(ok)
    # (3) production identical across strategies within a run (same operation, only the stop policy differs)
    checks["production_identical_across_hold_policies"] = bool(
        (YR.groupby(["group", "seed", "year"])["prod_h2_Nm3"].nunique() == 1).all())
    # (4) intervals ordered and contain finite numbers
    cs = S["saved_combined_ci95"].apply(lambda v: v[0] <= v[1] if all(map(math.isfinite, v)) else False)
    checks["combined_intervals_ordered"] = bool(cs.all())
    # (5) twin gate passed and run-level gates exist
    checks["S12_gate_T_PASS"] = D["V12"]["T_twin_reproduction"]["status"] == "PASS"
    checks["S11_gate_T_PASS"] = D["V11"]["T_twin_reproduction"]["status"] == "PASS"
    bad = [k for k, v in checks.items() if not v]
    if bad:
        raise SystemExit(f"STOP: integrity checks failed: {bad}")
    D["checks"] = checks
    # convenient derived numbers
    D["beta_cat"] = float(D["DRAWS"].loc[D["DRAWS"]["draw"] == 0, "beta_cat"].iloc[0])
    D["p_set"] = (float(D["RULES"]["p_set_cat_bar"]), float(D["RULES"]["p_set_an_bar"]))
    D["train_sessions"] = int(D["V12"]["U_parameter_draws"]["train_sessions"])
    return D


# =============================================================================
# 4. MAIN FIGURES
# =============================================================================
def fig02_measured(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    B0b, B2, B3 = D["B0b"], D["B2"], D["B3"]
    fig, axs = plt.subplots(2, 2, figsize=(W_DOUBLE, 120 * MM * HEIGHT_FACTOR))
    ax = axs[0, 0]
    x = B0b[B0b["policy_cat"].isin(["VENT", "HOLD", "PARTIAL"])]
    bins = np.linspace(0, 1.15, 24)
    for pol in ("VENT", "PARTIAL", "HOLD"):
        v = x[x["policy_cat"] == pol]["pressure_ratio_cat"].clip(upper=1.14)
        ax.hist(v, bins=bins, color=POL_COL[pol], alpha=0.85, label=f"{pol.lower()} (n = {len(v)})", edgecolor="white", lw=0.3)
    ax.axvspan(0, 0.3, color=POL_COL["VENT"], alpha=0.06); ax.axvspan(0.7, 1.15, color=POL_COL["HOLD"], alpha=0.06)
    ax.set_xlabel("cathode pressure ratio after the stop, $p_{end}/p_{stop}$ (–)"); ax.set_ylabel("stops")
    ax.legend(loc="upper center"); panel(ax, "a", -0.13)
    ax = axs[0, 1]
    p = B2[(B2["protocol"] == "P4_leave_year_out") & (B2["target"] == "h2") & B2["usable"].astype(bool)].drop_duplicates("event_id").copy()
    p["pol"] = p["policy_cat"].fillna("NONE")
    m, s = 1000 * p["penalty_measured_Nm3"].to_numpy(float), 1000 * p["penalty_storage_term_Nm3"].to_numpy(float)
    okm = np.isfinite(m) & np.isfinite(s)
    r2 = 1 - np.sum((m[okm] - s[okm]) ** 2) / np.sum((m[okm] - m[okm].mean()) ** 2)
    rr = np.corrcoef(m[okm], s[okm])[0, 1]
    for pol, lab in (("NONE", "no logged preceding stop"), ("VENT", "after a vented stop"), ("HOLD", "after a held stop")):
        q = p[p["pol"] == pol]
        ax.scatter(1000 * q["penalty_storage_term_Nm3"], 1000 * q["penalty_measured_Nm3"], s=7, color=POL_COL[pol],
                   alpha=0.8, lw=0, label=f"{lab} (n = {len(q)})")
    lo_ = min(-5, np.nanmin(s), np.nanmin(m)); hi_ = max(np.nanmax(s), np.nanmax(m))
    lim = [lo_ - 0.06 * (hi_ - lo_), hi_ + 0.06 * (hi_ - lo_)]
    ax.plot(lim, lim, color="k", lw=0.6, ls="--")
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel("storage physics only: $\\beta\\,\\Delta(p/T)$ in the first 300 s (NL H$_2$)")
    ax.set_ylabel("measured start-up H$_2$ deficit (NL)")
    ax.text(0.03, 0.97, f"no fitted parameter\nPearson r = {rr:.2f}, R² = {r2:.2f}\nn = {okm.sum()} starts (all years held out)",
            transform=ax.transAxes, va="top", fontsize=pt(6))
    ax.legend(loc="lower right"); panel(ax, "b", -0.17)
    ax = axs[1, 0]
    groups = [("VENT", "after vent"), ("HOLD", "after hold"), ("NONE", "no logged stop")]
    data = [1000 * p[p["pol"] == g]["penalty_measured_Nm3"].dropna().to_numpy() for g, _ in groups]
    bp = ax.boxplot(data, widths=0.5, patch_artist=True, showfliers=False, medianprops={"color": "k", "lw": 0.8},
                    whiskerprops={"lw": 0.6}, capprops={"lw": 0.6}, boxprops={"lw": 0.6})
    for patch, (g, _) in zip(bp["boxes"], groups):
        patch.set_facecolor(POL_COL[g] + "55"); patch.set_edgecolor(POL_COL[g])
    rng = np.random.default_rng(1)
    for i, (dd, (g, _)) in enumerate(zip(data, groups)):
        ax.scatter(i + 1 + rng.uniform(-0.15, 0.15, len(dd)), dd, s=4, color=POL_COL[g], alpha=0.6, lw=0)
        ax.text(i + 1, ax.get_ylim()[1] if False else np.nanmax(dd) * 1.05 + 3, f"median {np.median(dd):.0f} NL\n(≈{np.median(dd) * H2_KG_PER_NM3:.1f} g)",
                ha="center", fontsize=pt(5.6))
    ax.set_xticks([1, 2, 3]); ax.set_xticklabels([l for _, l in groups])
    ax.set_ylabel("measured start-up H$_2$ deficit (NL)"); panel(ax, "c", -0.13)
    ax = axs[1, 1]
    q = B3.dropna(subset=["h2_in_o2_peak_baseline_corrected_molpct"])
    for pol in ("HOLD", "VENT", "PARTIAL"):
        z = q[q["policy_cat"] == pol]
        if len(z):
            ax.scatter(z["off_time_s"] / 60, z["h2_in_o2_peak_baseline_corrected_molpct"], s=12, color=POL_COL[pol],
                       label=f"restart after {pol.lower()} (n = {len(z)})", lw=0, alpha=0.85)
    ax.axhline(CONFIG["h2_in_o2_alarm_molpct"], color=OK["verm"], ls="--", lw=0.7)
    ax.text(0.5, CONFIG["h2_in_o2_alarm_molpct"] * 1.08, "2 mol% plant alarm level (information)", fontsize=pt(5.6), color=OK["verm"])
    ax.axvline(CONFIG["evidence_hold_s"] / 60, color="#555555", ls=":", lw=0.7)
    ax.text(CONFIG["evidence_hold_s"] / 60 + 0.4, 0.5, "longest hold with\nanalyser data", fontsize=pt(5.6), color="#555555")
    ax.set_yscale("log"); ax.set_ylim(0.03, 6); plain_log(ax, [0.05, 0.1, 0.2, 0.5, 1, 2, 5]); ax.set_xlim(0, max(20, q["off_time_s"].max() / 60 * 1.1))
    ax.set_xlabel("duration of the preceding off period (min)")
    ax.set_ylabel("peak H$_2$-in-O$_2$ after restart (mol%)")
    ax.legend(loc="upper left"); panel(ax, "d", -0.17)
    fig.tight_layout(w_pad=PANEL_GAP*2.0, h_pad=1.6)
    SV.save(fig, "Fig02_measured_stop_start_behaviour", "main",
            "Measured stop and start behaviour of the plant. (a) Observed stop policy from the cathode pressure ratio "
            "after the stop (vent ≤ 0.3, hold ≥ 0.7). (b) Measured H2 start-up deficit in the first 300 s against the "
            "ideal-gas storage term β·Δ(p/T) with the train-only storage coefficient (no fitted parameter; every start "
            f"held out by year). (c) Measured deficit by the policy of the preceding stop. (d) Peak H2-in-O2 after "
            f"restarts versus the preceding off duration: all holds with analyser data are ≤ 15 min and stay far below "
            f"the 2 mol% alarm level; longer holds have no analyser evidence (safety NOT VERIFIABLE beyond 15 min).",
            ["S7 B0b_STOP_POLICY_ALL_STOPS", "S7 B2_START_PENALTIES_HELD_OUT (P4)", "S7 B3_STARTS_LINKED_TO_PRECEDING_STOPS"])
    return {"r2_storage_only": float(r2), "pearson": float(rr), "n": int(okm.sum())}


def fig03_gas_hybrid(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    A2 = D["A2"]
    models = [("REF_static", "Faraday × meter factor"), ("REF_dynamic", "Faraday + flow lag"),
              ("REF_storage", "Faraday + storage"), ("G4_residual_dynamic", "lag + DNN residual"),
              ("G5_residual_storage", "storage + DNN residual (G5)")]
    cols = [OK["light"], OK["grey"], OK["sky"], OK["purple"], OK["green"]]
    fig, axs = plt.subplots(1, 3, figsize=(W_DOUBLE, 66 * MM * HEIGHT_FACTOR))
    for ax, (tgt, sub, title, lab) in zip(axs, (("h2", "start_window", "H$_2$ outlet flow, start windows", "a"),
                                                 ("o2", "start_window", "O$_2$ outlet flow, start windows", "b"),
                                                 ("h2", "all", "H$_2$ outlet flow, all operation", "c"))):
        xs = np.arange(len(models))
        for j, (prot, hatch) in enumerate((("P2_session_holdout", None), ("P4_leave_year_out", "////"))):
            vals = []
            for m, _ in models:
                r = A2[(A2["target"] == tgt) & (A2["protocol"] == prot) & (A2["model"] == m) & (A2["subset"] == sub)]
                vals.append(float(r["rmse"].iloc[0]) if len(r) else np.nan)
            ax.bar(xs + (j - 0.5) * 0.38, vals, 0.38, color=cols, hatch=hatch, edgecolor="#333333", lw=0.4,
                   label="unseen days (P2)" if j == 0 else "unseen years (P4)")
            for xx, v in zip(xs + (j - 0.5) * 0.38, vals):
                ax.text(xx, v, f"{v:.2f}", ha="center", va="bottom", fontsize=pt(5), rotation=90)
        ax.set_xticks(xs); ax.set_xticklabels([l for _, l in models], rotation=35, ha="right", fontsize=pt(5.8))
        ax.set_ylabel("RMSE (m³ h$^{-1}$)"); ax.set_title(title)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.18)
        panel(ax, lab, -0.2)
    h, l_ = axs[0].get_legend_handles_labels()
    from matplotlib.patches import Patch
    axs[0].legend([Patch(fc="white", ec="k", lw=0.5), Patch(fc="white", ec="k", hatch="////", lw=0.5)],
                  ["unseen days (P2)", "unseen years (P4)"], loc="upper right")
    fig.tight_layout(w_pad=PANEL_GAP*1.5)
    g5 = A2[(A2["target"] == "h2") & (A2["protocol"] == "P2_session_holdout") & (A2["subset"] == "start_window")].set_index("model")["rmse"]
    SV.save(fig, "Fig03_gas_hybrid_ablation", "main",
            "Why the twin needs the gas-storage physics. Held-out RMSE of the outlet gas flow for physical references "
            "and hybrid models: (a) H2 and (b) O2 in start windows, (c) H2 over all operation; solid bars: unseen days "
            f"(P2), hatched: unseen years (P4). Adding the ideal-gas storage term reduces the H2 start-window RMSE from "
            f"{g5['REF_static']:.2f} to {g5['REF_storage']:.2f} m³/h; the residual DNN on top (G5) reaches "
            f"{g5['G5_residual_storage']:.2f} m³/h. The meter factor α is not a Faradaic efficiency.",
            ["S6 A2_SUMMARY_ENSEMBLES"])


def _example_events(W):
    import numpy as np
    W = W[W["has_setpoint"].astype(bool)]
    g = W.groupby("event_id").agg(p0=("p0_cat", "first"), tmax=("t", "max"), n=("t", "size"))
    g = g[(g["tmax"] >= 600) & (g["n"] >= 60)].sort_values("p0")
    if len(g) < 3:
        return list(g.index)
    return [g.index[int(round(q * (len(g) - 1)))] for q in (0.1, 0.5, 0.9)]


def fig04_pt(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    M = D["PT15"]
    M = M[(M["protocol"] == "P2_session_holdout") & (M["subset"] == "starts_with_setpoint")]
    W = D["WIN10"]
    fig = plt.figure(figsize=(W_DOUBLE, 125 * MM * HEIGHT_FACTOR))
    gs = fig.add_gridspec(2, 3, height_ratios=[1, 1.05], hspace=0.55, wspace=0.62)
    pm = [("P0", "persistence"), ("P1", "first-order rule (S8)"), ("P2", "causal first-order (S9)"),
          ("P4", "set point + build-up, k = 1"), ("P5", "set point + build-up, k fitted")]
    pc = [OK["light"], OK["grey"], OK["sky"], OK["purple"], OK["green"]]
    evals = [("at_60s", "60 s"), ("at_300s", "300 s"), ("at_900s", "900 s"), ("all_rows_0_900s", "0–900 s")]
    for k, (q, title) in enumerate((("p_cat_sys", "cathode (H$_2$) pressure"), ("p_an_sys", "anode (O$_2$) pressure"))):
        ax = fig.add_subplot(gs[0, k])
        xs = np.arange(len(evals))
        for j, ((m, lab), col) in enumerate(zip(pm, pc)):
            v = [float(M[(M["quantity"] == q) & (M["model"] == m) & (M["eval"] == e)]["rmse"].iloc[0]) for e, _ in evals]
            ax.bar(xs + (j - 2) * 0.16, v, 0.16, color=col, edgecolor="#333333", lw=0.3, label=lab)
        ax.set_xticks(xs); ax.set_xticklabels([l for _, l in evals]); ax.set_xlabel("time after start")
        ax.set_ylabel("RMSE (bar)"); ax.set_title(title); ax.set_ylim(0, ax.get_ylim()[1] * 1.5)
        panel(ax, "ab"[k], -0.25)
        if k == 0:
            ax.legend(loc="upper left", fontsize=pt(5.0), ncol=2, columnspacing=0.8, handlelength=1.2)
    ax = fig.add_subplot(gs[0, 2])
    tm = [("T0m", "persistence", OK["light"]), ("T1", "first-order rule", OK["grey"]), ("T2", "physics-residual DNN", OK["green"])]
    xs = np.arange(len(evals))
    for j, (m, lab, col) in enumerate(tm):
        v = [float(M[(M["quantity"] == "T") & (M["model"] == m) & (M["eval"] == e)]["rmse"].iloc[0]) for e, _ in evals]
        ax.bar(xs + (j - 1) * 0.26, v, 0.26, color=col, edgecolor="#333333", lw=0.3, label=lab)
    ax.set_xticks(xs); ax.set_xticklabels([l for _, l in evals]); ax.set_xlabel("time after start")
    ax.set_ylabel("RMSE (K)"); ax.set_title("stack temperature"); ax.set_ylim(0, ax.get_ylim()[1] * 1.3)
    ax.legend(loc="upper left", fontsize=pt(5.0), ncol=3, columnspacing=0.8, handlelength=1.2)
    panel(ax, "c", -0.25)
    ev = _example_events(W)
    for k, e in enumerate(ev):
        ax = fig.add_subplot(gs[1, k])
        x = W[W["event_id"] == e].sort_values("t")
        t = x["t"] / 60
        ax.plot(t, x["p_cat_sys"], color="k", lw=1.0, label="measured")
        ax.plot(t, x["PSEL_cat"], color=OK["green"], lw=1.0, label="twin (set point + build-up)")
        ax.plot(t, x["P2_cat"], color=OK["sky"], lw=0.8, ls="--", label="causal first-order (S9)")
        ax.plot(t, x["sp_cat"], color=OK["grey"], lw=0.6, ls=":", label="controller set point (input)")
        ax2 = ax.twinx()
        ax2.plot(t, x["T"], color=OK["verm"], lw=0.6, alpha=0.8)
        ax2.plot(t, x["TSEL"], color=OK["orange"], lw=0.6, ls="--", alpha=0.9)
        ax2.tick_params(axis="y", labelsize=pt(5.5), colors=OK["verm"])
        if k == 2:
            ax2.set_ylabel("stack temperature (°C)", color=OK["verm"], fontsize=pt(6))
        ax2.spines["right"].set_visible(True); ax2.spines["top"].set_visible(False)
        ax.set_xlabel("time after start (min)"); ax.set_ylabel("cathode pressure (bar g)")
        ax.set_title(f"{x['session'].iloc[0]}, $p_0$ = {x['p0_cat'].iloc[0]:.1f} bar g", fontsize=pt(6.5))
        panel(ax, "def"[k], -0.25)
        if k == 0:
            from matplotlib.lines import Line2D
            hh, ll = ax.get_legend_handles_labels()
            hh += [Line2D([], [], color=OK["verm"], lw=0.6), Line2D([], [], color=OK["orange"], lw=0.6, ls="--")]
            ll += ["temperature measured (right axis)", "temperature twin (right axis)"]
            fig.legend(hh, ll, loc="lower center", ncol=3, fontsize=pt(5.6), bbox_to_anchor=(0.5, -0.07))
    SV.save(fig, "Fig04_pressure_temperature_submodels", "main",
            "Pressure and temperature sub-models of the twin on unseen days (P2, starts with a logged set point). "
            "(a, b) RMSE of the cathode and anode pressure at 60, 300 and 900 s after the start and over 0–900 s; "
            "(c) stack temperature. (d–f) Held-out starts at the 10th, 50th and 90th percentile of the initial pressure "
            "(selected by rule, not by fit quality): measured pressure, twin (controller set point + physical build-up "
            "with train-only k), causal first-order model, set point (input), and measured/twin temperature.",
            ["S10 PT_SUBMODEL_METRICS", "S10 P2_TEST_START_WINDOWS_WITH_PREDICTIONS"])


def fig05_replay(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    E, RS = D["event15"], D["coupled15"]
    js = D["verdict15"]["LC_low_current_twin"].get("wind_start_median_j_Acm2")
    fig, axs = plt.subplots(1, 3, figsize=(W_DOUBLE, 68 * MM * HEIGHT_FACTOR), gridspec_kw={"width_ratios": [1, 1, 1.25]})
    stats = {}
    for ax, tgt, lab in ((axs[0], "h2", "a"), (axs[1], "o2", "b")):
        x = E[(E["protocol"] == "P2_session_holdout") & (E["target"] == tgt) & E["usable"].astype(bool) & E["has_setpoint"].astype(bool) & E["unified_eligible"].astype(bool)]
        m, p = 1000 * x["penalty_measured_Nm3"].to_numpy(float), 1000 * x["penalty_UNIFIED_Nm3"].to_numpy(float)
        low = (x["j_mean_window_Acm2"].to_numpy(float) <= js) if js else np.zeros(len(x), bool)
        mx = max(np.nanmax(m), np.nanmax(p)) * 1.08
        xx = np.linspace(0, mx, 10)
        ax.fill_between(xx, 0.8 * xx, 1.2 * xx, color=OK["light"], alpha=0.6, lw=0, label="±20 %")
        ax.plot([0, mx], [0, mx], "k--", lw=0.6)
        ax.scatter(m[~low], p[~low], s=12, color=OK["blue"] if tgt == "h2" else OK["green"], lw=0, label="held-out start")
        ax.scatter(m[low], p[low], s=16, marker="s", facecolors="none", edgecolors=OK["verm"], lw=0.8,
                   label="low current (≤ wind-start median)")
        u = D["US"]
        r = u[(u["protocol"] == "P2_session_holdout") & (u["target"] == tgt) & (u["variant"] == "UNIFIED") & (u["subset"] == "starts_with_setpoint")].iloc[0]
        assert len(x) == r["starts"] and np.isclose(p.sum()/m.sum(),r["total_ratio"]) and np.isclose(1-((p-m)**2).sum()/((m-m.mean())**2).sum(),r["r2"])
        stats[tgt] = r
        ax.text(0.04, 0.96, f"n = {int(r['starts'])} starts\nR² = {r['r2']:.2f}\ntotal ratio = {r['total_ratio']:.2f}\n"
                f"median |rel. error| = {100 * r['median_abs_rel_error']:.0f} %", transform=ax.transAxes, va="top", fontsize=pt(6))
        ax.set_xlim(0, mx); ax.set_ylim(0, mx)
        ax.set_xlabel(f"measured {tgt.upper()[0]}$_2$ start-up deficit (NL)"); ax.set_ylabel(f"unified twin {tgt.upper()[0]}$_2$ start-up deficit (NL)")
        ax.legend(loc="lower right", fontsize=pt(5.4)); panel(ax, lab, -0.2)
    ax = axs[2]
    var = [("MEASURED_PT", "measured p, T\n(reference)"), ("SETPOINT_PHYSICS", "twin: set point\n+ build-up"),
           ("CAUSAL_FO_S9", "causal first-\norder (S9)"), ("RULE_S8", "first-order\nrule (S8)"), ("PERSISTENCE", "persistence")]
    xs = np.arange(len(var))
    for j, (tgt, col) in enumerate((("h2", OK["blue"]), ("o2", OK["green"]))):
        v = [float(RS[(RS["protocol"] == "P2_session_holdout") & (RS["target"] == tgt) & (RS["variant"] == k) &
                      (RS["subset"] == "starts_with_setpoint")]["r2"].iloc[0]) for k, _ in var]
        ax.bar(xs + (j - 0.5) * 0.36, v, 0.36, color=col, edgecolor="#333333", lw=0.3, label=f"{tgt.upper()[0]}$_2$")
        for xx_, vv in zip(xs + (j - 0.5) * 0.36, v):
            ax.text(xx_, vv + (0.03 if vv >= 0 else -0.03), f"{vv:.2f}", ha="center", va="bottom" if vv >= 0 else "top", fontsize=pt(5))
    ax.axhline(0, color="k", lw=0.5)
    ax.axhline(0.6, color=OK["verm"], ls="--", lw=0.6); ax.text(4.45, 0.62, "gate T: R² ≥ 0.6", ha="right", fontsize=pt(5.5), color=OK["verm"])
    ax.set_xticks(xs); ax.set_xticklabels([l for _, l in var], fontsize=pt(5.4), rotation=35, ha="right", rotation_mode="anchor"); ax.set_ylabel("R² of the start-up deficit (unseen days)")
    ax.set_ylim(-1.7, 1.05); ax.legend(loc="lower left"); panel(ax, "c", -0.16)
    fig.tight_layout(w_pad=PANEL_GAP*1.6)
    SV.save(fig, "Fig05_coupled_twin_replay", "main",
            "Coupled digital-twin replay of held-out starts (unseen days, P2): the twin receives only the measured current, "
            "the controller set point and the state at the start and simulates pressure, temperature and the outlet gas "
            f"flow. (a) H2 and (b) O2 start-up deficit over the first 300 s; squares: starts at low current (mean current "
            f"density ≤ {js:.2f} A/cm², the median of simulated wind starts) – too few for a separate test (Gate LC: "
            "NOT_VERIFIABLE). (c) Ablation of the pressure/temperature inputs: measured p, T (upper reference), the "
            "proposed set-point + build-up twin, and the earlier failed variants.",
            ["S12 T_COUPLED_REPLAY_EVENTS", "S12 T_COUPLED_REPLAY_SUMMARY"])
    return stats


def fig06_wind(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    V = D["verdict15"]; QM = D["QM"]; W2 = V["W2_downscaling"]; WQ = V["WQ_quantile_map"]; S = D["SUM"]
    fig, axs = plt.subplots(2, 2, figsize=(W_DOUBLE, 118 * MM * HEIGHT_FACTOR))
    ax = axs[0, 0]
    ax.plot(QM["dwd_hub_ms"], QM["nasa_hub_ms"], color=SRC_COL["NASA"], lw=1.2, label="NASA POWER quantiles")
    ax.plot(QM["dwd_hub_ms"], QM["dwd_hub_ms"], color="k", lw=0.6, ls="--", label="1:1 (after mapping)")
    for qq in (0.1, 0.5, 0.9):
        i = int(np.argmin(np.abs(QM["q"] - qq)))
        ax.plot(QM["dwd_hub_ms"].iloc[i], QM["nasa_hub_ms"].iloc[i], "o", ms=3, color=SRC_COL["NASA"])
        ax.annotate(f"P{int(qq * 100)}", (QM["dwd_hub_ms"].iloc[i], QM["nasa_hub_ms"].iloc[i]), xytext=(4, -6), textcoords="offset points", fontsize=pt(5.5))
    ax.set_xlabel("DWD measured hub-height wind (m s$^{-1}$)"); ax.set_ylabel("NASA POWER hub-height wind (m s$^{-1}$)")
    mfit = WQ["map"]
    ax.set_title(f"quantile map fitted on {mfit['fit_years'][0]}–{mfit['fit_years'][1]} ({mfit['fit_hours']:,} h)")
    ax.legend(loc="upper left"); panel(ax, "a", -0.21)
    ax = axs[0, 1]
    labs = ["mean bias\n(m s$^{-1}$)", "turbine energy\nratio vs DWD (–)", "quantile RMSE\n(m s$^{-1}$)"]
    keys = ["mean_bias_ms", "turbine_energy_ratio_vs_dwd", "quantile_rmse_ms"]
    xs = np.arange(3)
    for j, (k, col, lb) in enumerate((("nasa_raw", SRC_COL["NASA"], "NASA POWER raw"), ("nasa_qm", SRC_COL["NASA_QM"], "NASA mapped to DWD"))):
        v = [WQ[k][kk] for kk in keys]
        ax.bar(xs + (j - 0.5) * 0.36, v, 0.36, color=col, edgecolor="#333333", lw=0.3, label=lb)
        for xx, vv in zip(xs + (j - 0.5) * 0.36, v):
            ax.text(xx, vv, f"{vv:.2f}", ha="center", va="bottom", fontsize=pt(5.5))
    ax.axhline(1.0, color="#555555", lw=0.5, ls=":")
    ax.set_xticks(xs); ax.set_xticklabels(labs, fontsize=pt(6))
    ax.set_title(f"check on {WQ['check_years'][0]}–{WQ['check_years'][1]} (not used to fit): {WQ['status']}")
    ax.legend(loc="upper right"); panel(ax, "b")
    ax = axs[1, 0]
    ks = [("residual_std", "10-min fluctuation\n(residual std)"), ("upcrossings_per_day", "3 m s$^{-1}$ up-crossings\nper day"),
          ("median_spell_10min_steps", "median calm-spell\nlength")]
    xs = np.arange(len(ks))
    for j, (src, col, lb) in enumerate((("method", OK["green"], "downscaling method (AR(1))"), ("linear_only", OK["grey"], "linear interpolation only"))):
        v = np.array([W2[src][k] / W2["measured"][k] for k, _ in ks], float)
        vp = np.where(v > 0, v, 0.012)
        xj = xs + (j - 0.5) * 0.3
        ax.vlines(xj, 1.0, vp, color=col, lw=1.6)
        ax.scatter(xj, vp, s=26, color=col, edgecolor="k", lw=0.4, zorder=3, label=lb, marker="o" if j == 0 else "D")
        for xx, vv in zip(xj, v):
            ax.text(xx + 0.07, max(vv, 0.012), f"{vv:.2f}" if vv > 0 else "0 (no fluctuation)", ha="left", va="center", fontsize=pt(5.4))
    ax.axhline(1.0, color="k", lw=0.7); ax.axhspan(0.8, 1.25, color=OK["light"], alpha=0.5, lw=0)
    ax.text(2.62, 1.0, "measured\n= 1", fontsize=pt(5.4), va="center")
    ax.set_yscale("log"); ax.set_ylim(0.01, 60)
    from matplotlib.ticker import FixedLocator, FixedFormatter, NullLocator
    ax.yaxis.set_major_locator(FixedLocator([0.01, 0.1, 1, 10])); ax.yaxis.set_major_formatter(FixedFormatter(["0.01", "0.1", "1", "10"]))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_ylabel("ratio to measured 10-min wind (–)")
    ax.set_xticks(xs); ax.set_xticklabels([l for _, l in ks], fontsize=pt(6)); ax.set_xlim(-0.6, 2.9)
    ax.set_title(f"downscaling check on {W2['check_years'][0]}–{W2['check_years'][-1]} (independent years)")
    ax.legend(loc="upper left", fontsize=pt(5.5)); panel(ax, "c", -0.14)
    ax = axs[1, 1]
    runs = CONFIG["sources"] + CONFIG["dwd_sensitivity"]
    r = S[S["strategy"] == "ALWAYS_VENT"].set_index("group").reindex(runs)
    xs = np.arange(len(runs))
    ax.bar(xs, r["starts_per_day"], 0.6, color=[RUN_COL[k] for k in runs], edgecolor="#333333", lw=0.3)
    for xx, v in zip(xs, r["starts_per_day"]):
        ax.text(xx, 0.8, f"{v:.1f}", ha="center", va="bottom", fontsize=pt(5.5), color="white", fontweight="bold")
    ax.set_ylabel("starts per day")
    ax2 = ax.twinx(); ax2.spines["right"].set_visible(True)
    ax2.plot(xs, 100 * r["fraction_off_le_900s"], "D", color="k", ms=3, label="stops ≤ 15 min")
    ax2.set_ylabel("stops shorter than 15 min (%)"); ax2.set_ylim(0, 100)
    ax.set_xticks(xs); ax.set_xticklabels([RUN_LAB[k] for k in runs], rotation=30, ha="right", fontsize=pt(5.6))
    ax2.legend(loc="upper right"); panel(ax, "d", -0.14)
    fig.tight_layout(w_pad=PANEL_GAP*2.2, h_pad=1.5)
    SV.save(fig, "Fig06_wind_inputs_and_operation", "main",
            "Wind inputs and resulting operation. (a) Quantile relation between NASA POWER reanalysis and DWD measured "
            "wind at hub height (30 m) on the fit years; (b) check of the quantile map on 2024–2025, which was not used to "
            f"fit it (raw NASA gives {WQ['nasa_raw']['turbine_energy_ratio_vs_dwd']:.2f}× the DWD turbine energy, mapped "
            f"NASA {WQ['nasa_qm']['turbine_energy_ratio_vs_dwd']:.2f}×); the DWD station lies 25 km from the site, so the "
            "true level at Jülich is not verifiable. (c) Downscaling method check against measured 10-min wind on "
            "independent years (log scale). (d) Starts per day and share of stops shorter than 15 min for the three "
            "co-primary wind sources and the DWD sensitivity runs.",
            ["S12 WQ_QUANTILE_MAP", "S12 receipt (W2, WQ)", "S12 H_HOLD_TIME_SUMMARY"])


def fig07_retention(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    tr, te, lo, dr = D["RT_tr"], D["RT_te"], D["RT_lo"], D["DRAWS"]
    Dg = D["verdict15"]["D_retention"]
    fc = lambda t, a, tau: (1 - a) * np.exp(-np.asarray(t, float) / tau)
    fig, axs = plt.subplots(1, 2, figsize=(W_DOUBLE, 80 * MM * HEIGHT_FACTOR), gridspec_kw={"width_ratios": [1.6, 1]})
    ax = axs[0]
    only = lo[~lo["stop_id"].isin(set(tr["stop_id"]))]
    ax.scatter(only["off_duration_s"] / 60, only["f_cat"], marker="x", s=10, color=OK["grey"], lw=0.6,
               label=f"excluded: low pressure or partial vent (n = {len(only)})")
    ax.scatter(tr["off_duration_s"] / 60, tr["f_cat"], s=11, color=OK["blue"], lw=0, label=f"training holds (n = {len(tr)})")
    ax.scatter(te["off_duration_s"] / 60, te["f_cat"], s=14, marker="^", facecolors="none", edgecolors=OK["verm"], lw=0.7,
               label=f"held-out holds (n = {len(te)})")
    tt = np.geomspace(0.5, 3e4, 300)
    band = np.array([fc(tt, a, t) for a, t in zip(dr["a_cat"].iloc[1:], dr["tau_cat"].iloc[1:])])
    ax.fill_between(tt / 60, np.quantile(band, 0.025, 0), np.quantile(band, 0.975, 0), color=OK["green"], alpha=0.25, lw=0,
                    label="95 % interval (200 session-bootstrap draws)")
    ax.plot(tt / 60, fc(tt, dr["a_cat"].iloc[0], dr["tau_cat"].iloc[0]), color="k", lw=1.1, label="fit $f(t)=(1-a)\\,e^{-t/\\tau}$")
    lf = Dg["loose_criterion_sensitivity"]["fit_cat"]
    ax.plot(tt / 60, fc(tt, lf["a"], lf["tau_s"]), color=OK["grey"], lw=0.8, ls="--", label="fit with loose criterion (sensitivity)")
    tmax = Dg["extrapolated_beyond_longest_observed_hold_s"] / 60
    ax.axvspan(tmax, tt[-1] / 60, color=OK["light"], alpha=0.45, lw=0)
    ax.text(tmax * 1.1, 0.53, "extrapolation\n(no longer high-\npressure hold)", fontsize=pt(5.4), color="#555555")
    ax.axvline(15, color=OK["verm"], lw=0.6, ls=":")
    ax.text(15 * 1.06, 0.515, "15 min", fontsize=pt(5.5), color=OK["verm"])
    ax.set_xscale("log"); ax.set_xlim(0.5, tt[-1] / 60); ax.set_ylim(0.5, 1.12); plain_log(ax, [1, 2, 5, 10, 20, 50, 100, 200, 500], "x")
    ax.set_xlabel("time held after the stop (min)"); ax.set_ylabel("retained H$_2$-side gas fraction $f$ (–)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3, fontsize=pt(5.3)); panel(ax, "a", -0.1)
    ax = axs[1]
    a0, t0 = dr["a_cat"].iloc[0], dr["tau_cat"].iloc[0]
    pr = fc(te["off_duration_s"], a0, t0)
    hv = Dg["held_out_validation"]["cat"]
    res = te["f_cat"].to_numpy(float) - pr
    ax.axhspan(-hv["rmse"], hv["rmse"], color=OK["light"], alpha=0.6, lw=0, label="± held-out RMSE")
    ax.axhline(0, color="k", lw=0.6)
    ax.scatter(te["off_duration_s"] / 60, res, s=16, marker="^", facecolors="none", edgecolors=OK["verm"], lw=0.8, label="held-out hold")
    ax.text(0.04, 0.96, f"held-out holds n = {hv['n']}\nRMSE = {hv['rmse']:.3f}\nbias = {hv['bias_pred_minus_meas']:+.3f} (pred. − meas.)",
            transform=ax.transAxes, va="top", fontsize=pt(6))
    ax.set_xscale("log"); ax.set_ylim(-0.25, 0.25); plain_log(ax, [1, 2, 5, 10, 20], "x")
    ax.set_xlabel("time held after the stop (min)"); ax.set_ylabel("measured − predicted retained fraction (–)")
    ax.legend(loc="lower right", fontsize=pt(5.4))
    panel(ax, "b", -0.2)
    fig.tight_layout(w_pad=PANEL_GAP*2.0)
    SV.save(fig, "Fig07_measured_gas_retention", "main",
            "Measured gas retention while the pressure is held. (a) Retained H2-side gas fraction f = [(p+p_atm)/T]_end / "
            "[(p+p_atm)/T]_stop of every training stop held through its off period (stop ≥ 2 bar g, minimum gauge pressure "
            f"≥ 0.7 × stop pressure), fit f(t) = (1−a)·exp(−t/τ) with a = {a0:.3f}, τ = {t0 / 3600:.0f} h (session-weighted, "
            f"robust loss): f(15 min) = {Dg['f_900s']:.3f} [{Dg['f_900s_ci95'][0]:.3f}, {Dg['f_900s_ci95'][1]:.3f}], "
            f"f(1 h) = {Dg['f_3600s']:.3f}. Crosses: stops excluded as low-pressure drains or partial vents; dashed: fit "
            "including them (sensitivity). Grey area: beyond the longest high-pressure hold (extrapolation). "
            "Values above 1 reflect sensor and gas-temperature uncertainty of single stops. (b) Error on held-out stops "
            "(never used to fit): scatter of single stops dominates, with no trend over the hold time.",
            ["S12 D_RETENTION_STOPS_TRAIN / HELD_OUT / LOOSE", "S12 U_PARAMETER_DRAWS"])


def fig08_hold_curve(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    S = D["SUM"]
    holds = S[S["group"] == "NASA"].sort_values("hold_s")["hold_s"].to_numpy(float)
    xs = np.arange(len(holds))
    fig, axs = plt.subplots(1, 3, figsize=(W_DOUBLE, 70 * MM * HEIGHT_FACTOR))
    ev = [i for i, h in enumerate(holds) if h > CONFIG["evidence_hold_s"]]
    for ax in axs:
        ax.axvspan(min(ev) - 0.5, len(holds) - 0.5, color=OK["light"], alpha=0.5, lw=0)
    ax = axs[0]
    for k, src in enumerate(CONFIG["sources"]):
        s = S[S["group"] == src].sort_values("hold_s")
        y = s["saved_vs_vent_g_per_start"].to_numpy(float)
        ci = np.array(s["saved_combined_ci95"].tolist(), float)
        ax.fill_between(xs, ci[:, 0], ci[:, 1], color=SRC_COL[src], alpha=0.15, lw=0)
        ax.plot(xs, y, "o-", color=SRC_COL[src], ms=3, label=SRC_LAB[src])
    ax.set_ylim(-0.2, 5.2)
    ax.text(min(ev) - 0.35, 0.15, "safety not verified\n(no H$_2$-in-O$_2$ data)", fontsize=pt(5.4), color="#555555")
    ax.set_ylabel("H$_2$ saved per start vs always vent (g)"); ax.legend(loc="upper left", fontsize=pt(5.6))
    panel(ax, "a", -0.18)
    ax = axs[1]
    for g in CONFIG["sources"] + CONFIG["dwd_sensitivity"]:
        s = S[S["group"] == g].sort_values("hold_s")
        ax.plot(xs, 100 * s["share_of_hold_forever_benefit"], "o-" if g in CONFIG["sources"] else "s--", ms=2.6,
                color=RUN_COL[g], lw=1.0 if g in CONFIG["sources"] else 0.8, label=RUN_LAB[g])
    ax.axhline(80, color="#555555", lw=0.5, ls=":")
    ax.set_ylabel("share of the hold-forever benefit (%)"); ax.set_ylim(0, 105); ax.legend(loc="lower right", fontsize=pt(4.9), facecolor="white", frameon=True, edgecolor="none", framealpha=0.9)
    panel(ax, "b", -0.18)
    ax = axs[2]
    for src in CONFIG["sources"]:
        s = S[S["group"] == src].sort_values("hold_s")
        y = 100 * s["vented_fraction_of_production"].to_numpy(float)
        ci = 100 * np.array(s["vented_fraction_combined_ci95"].tolist(), float)
        ax.fill_between(xs, ci[:, 0], ci[:, 1], color=SRC_COL[src], alpha=0.15, lw=0)
        ax.plot(xs, y, "o-", color=SRC_COL[src], ms=3, label=SRC_LAB[src])
    ax.set_yscale("log"); ax.set_ylabel("H$_2$ vented or lost at stops (% of production)"); plain_log(ax, [0.1, 0.2, 0.5, 1, 2, 5])
    panel(ax, "c", -0.18)
    for ax in axs:
        ax.set_xticks(xs); ax.set_xticklabels([hold_label(h) for h in holds]); ax.set_xlabel("hold time before venting (min)")
        ax.set_xlim(-0.4, len(holds) - 0.6)
    fig.tight_layout(w_pad=PANEL_GAP*1.8)
    t9 = S[S["strategy"] == "TIMER_900"].set_index("group")
    SV.save(fig, "Fig08_hold_time_curve", "main",
            "Hold-time rule. (a) H2 saved per start by holding the pressure for h minutes before venting, relative to "
            "always venting, for the three wind sources (points: estimate; bands: combined 95 % interval of 200 "
            "session-bootstrap parameter draws and day-block weather resampling, 2 × 3 seeds × 2 years). A 15-min hold "
            f"saves {t9.loc['NASA', 'saved_vs_vent_g_per_start']:.2f} g (NASA), {t9.loc['DWD', 'saved_vs_vent_g_per_start']:.2f} g "
            f"(DWD) and {t9.loc['NASA_QM', 'saved_vs_vent_g_per_start']:.2f} g (mapped NASA). (b) Share of the hold-forever "
            "benefit reached: it depends on the stop-length distribution (dashed: DWD sensitivity runs with other controller "
            "minimum on/off times or without sub-10-min turbulence). (c) H2 lost at stops as a share of production. "
            "Shaded: holds longer than 15 min, for which H2-in-O2 safety is NOT VERIFIABLE with these data.",
            ["S12 H_HOLD_TIME_SUMMARY"])


def fig09_law_robust(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    S = D["SUM"]
    t9 = S[S["strategy"] == "TIMER_900"].set_index("group")
    fig, axs = plt.subplots(1, 3, figsize=(W_DOUBLE, 72 * MM * HEIGHT_FACTOR), gridspec_kw={"width_ratios": [1, 1.15, 1]})
    ax = axs[0]
    runs = CONFIG["sources"] + CONFIG["dwd_sensitivity"] + ["DWD_RETENTION_LOOSE_CRITERION"]
    xm = max(t9.loc[runs, "starts_per_day"]) * 1.12
    xx = np.linspace(0, xm, 50)
    ax.fill_between(xx, xx * 365.25 * 2.0 / 1000 / H2_KG_PER_NM3, xx * 365.25 * 4.0 / 1000 / H2_KG_PER_NM3, color=OK["light"], alpha=0.6, lw=0,
                    label="2–4 g per start (pre-registered)")
    for g in runs:
        ax.scatter(t9.loc[g, "starts_per_day"], t9.loc[g, "saved_vs_vent_Nm3_per_year"], s=18, color=RUN_COL[g],
                   marker="o" if g in CONFIG["sources"] else "s", lw=0, label=RUN_LAB[g])
    ax.set_xlim(0, max(xm, 52)); ax.set_ylim(0, None)
    ax.set_xlabel("starts per day"); ax.set_ylabel("H$_2$ saved by the 15-min hold (Nm³ yr$^{-1}$)")
    ax.legend(loc="upper left", fontsize=pt(4.8), handletextpad=0.3); ax.set_ylim(0, 860); panel(ax, "a", -0.2)
    ax = axs[1]
    items = [(g, RUN_LAB[g], t9.loc[g, "saved_vs_vent_g_per_start"], t9.loc[g, "saved_combined_ci95"], RUN_COL[g]) for g in runs]
    items.append(("MET", "DWD, held-gas credited by meter", t9.loc["DWD", "saved_g_per_start_if_hold_gas_metered"], [np.nan, np.nan], OK["yellow"]))
    ys = np.arange(len(items))[::-1]
    ax.axvspan(2.0, 4.0, color=OK["light"], alpha=0.5, lw=0)
    for y, (g, lab, v, ci, col) in zip(ys, items):
        ci = parse_ci(ci)
        if all(map(np.isfinite, ci)):
            ax.plot(ci, [y, y], color=col, lw=1.4)
        ax.plot(v, y, "o", color=col, ms=4, mec="k", mew=0.3)
        ax.text(4.6, y, f"{v:.2f}", va="center", fontsize=pt(5.6))
    ax.set_yticks(ys); ax.set_yticklabels([i[1] for i in items], fontsize=pt(5.6))
    ax.set_xlim(0, 4.95); ax.set_xlabel("H$_2$ saved per start by the 15-min hold (g)")
    ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    panel(ax, "b", -0.62)
    ax = axs[2]
    strat = [("ALWAYS_VENT", "always vent", None), ("TIMER_900", "15-min hold", None), ("ALWAYS_HOLD", "always hold*", "////")]
    xs = np.arange(len(CONFIG["sources"]))
    for j, (st, lab, hatch) in enumerate(strat):
        v = [100 * S[(S["group"] == g) & (S["strategy"] == st)]["vented_fraction_of_production"].iloc[0] for g in CONFIG["sources"]]
        ci = [100 * np.array(S[(S["group"] == g) & (S["strategy"] == st)]["vented_fraction_combined_ci95"].iloc[0]) for g in CONFIG["sources"]]
        err = np.array([[vv - c[0], c[1] - vv] for vv, c in zip(v, ci)]).T
        ax.bar(xs + (j - 1) * 0.26, v, 0.26, color=[OK["verm"], OK["blue"], OK["light"]][j], hatch=hatch, edgecolor="#333333",
               lw=0.3, yerr=err, error_kw={"lw": 0.6, "capsize": 1.5}, label=lab)
    ax.set_xticks(xs); ax.set_xticklabels([RUN_LAB[g] for g in CONFIG["sources"]], rotation=20, ha="right", fontsize=pt(5.8))
    ax.set_ylabel("H$_2$ lost at stops (% of production)"); ax.set_ylim(0, 8); ax.legend(loc="upper left", fontsize=pt(5.6))
    ax.text(0.99, 0.97, "*holds > 15 min:\nsafety not verified", transform=ax.transAxes, ha="right", va="top", fontsize=pt(5.2), color="#555555")
    panel(ax, "c", -0.2)
    fig.tight_layout(w_pad=PANEL_GAP*1.4)
    SV.save(fig, "Fig09_per_start_law_and_robustness", "main",
            "A per-start law and its robustness. (a) Annual H2 saved by the 15-min hold against the number of starts per day "
            "for all runs: the saving scales with the number of starts at 2–4 g per start except where most stops are longer "
            "than the hold (long controller off times, smooth wind). (b) H2 saved per start (point, combined 95 % interval) "
            "across wind sources, controller settings, turbulence, the retention criterion and a credit for gas that leaves "
            "through the product meter during holds (sensitivity; point only). (c) H2 lost at stops as a share of production "
            "for always vent, the 15-min hold and always hold (not verified for safety).",
            ["S12 H_HOLD_TIME_SUMMARY"])


def fig10_forecast(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    V11 = D["V11"]; G = V11["S_F_gates"]["PRIMARY"]["pairs"]
    S11 = D["S11SUM"]; prodT = float(S11[(S11["run"] == "PRIMARY") & (S11["strategy"] == "TIMER_900")]["production_Nm3_per_year"].iloc[0])
    fig, axs = plt.subplots(1, 3, figsize=(W_DOUBLE, 70 * MM * HEIGHT_FACTOR), gridspec_kw={"width_ratios": [1.35, 0.9, 1]})
    ax = axs[0]
    keys = [("F1_ORACLE", "stop choice, perfect forecast"), ("F1_PERSIST", "stop choice, persistence"),
            ("F1_NWP", "stop choice, day-ahead NWP"), ("F2_ORACLE", "start gate, perfect forecast"),
            ("F2_PERSIST", "start gate, persistence"), ("F2_NWP", "start gate, day-ahead NWP")]
    ys = np.arange(len(keys))[::-1]
    for y, (k, lab) in zip(ys, keys):
        g = G[f"{k}_minus_TIMER_900"]
        v = 100 * g["diff_Nm3_per_year"] / prodT; lo, hi = (100 * c / prodT for c in g["ci95"])
        col = OK["grey"] if abs(v) < 1e-9 else OK["verm"]
        lo, hi = min(lo, v), max(hi, v)
        ax.plot([lo, hi], [y, y], color=col, lw=1.6)
        ax.plot(v, y, "o", color=col, ms=4, mec="k", mew=0.3)
        ax.text(v - 1.2 if v < -3 else 1.2, y + 0.28, f"{v:+.2f} %" if abs(v) >= 0.005 else "0 (identical to the timer)",
                va="center", ha="right" if v < -3 else "left", fontsize=pt(5.6))
    ax.axvline(0, color="k", lw=0.6)
    ax.set_xlim(-48, 6)
    ax.set_yticks(ys); ax.set_yticklabels([l for _, l in keys], fontsize=pt(5.8))
    ax.set_xlabel("net H$_2$ vs 15-min hold (% of production)"); ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    ax.set_title("forecast-informed operation (Step 11, NASA wind)", pad=8); ax.set_ylim(-0.6, len(keys) - 0.1)
    panel(ax, "a", -0.62)
    ax = axs[1]
    sk = [("forecast_skill_day_ahead", "day-ahead"), ("forecast_skill_intraday", "intraday")]
    xs = np.arange(len(sk))
    fv = [100 * V11[k]["decision_hit_rate_forecast"] for k, _ in sk]; pv = [100 * V11[k]["decision_hit_rate_persistence"] for k, _ in sk]
    ax.bar(xs - 0.18, fv, 0.36, color=OK["orange"], edgecolor="#333333", lw=0.3, label="NWP forecast")
    ax.bar(xs + 0.18, pv, 0.36, color=OK["sky"], edgecolor="#333333", lw=0.3, label="persistence")
    for xx, v in zip(list(xs - 0.18) + list(xs + 0.18), fv + pv):
        ax.text(xx, v, f"{v:.0f}", ha="center", va="bottom", fontsize=pt(5.5))
    ax.set_xticks(xs); ax.set_xticklabels([l for _, l in sk]); ax.set_ylim(0, 122); ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.set_ylabel("hourly on/off decision hit rate (%)"); ax.legend(loc="upper center", ncol=2, fontsize=pt(5.5))
    ax.set_title(f"MAE {V11['forecast_skill_day_ahead']['mae_ms']:.2f} m s$^{{-1}}$, bias {V11['forecast_skill_day_ahead']['bias_ms']:+.2f} m s$^{{-1}}$", fontsize=pt(6))
    panel(ax, "b", -0.3)
    ax = axs[2]
    S = D["SUM"]; FC = D["verdict15"]["H_L_gates"]["forecast_ceiling_pct_of_production"]
    xs = np.arange(len(CONFIG["sources"]))
    gain = [100 * (S[(S["group"] == g) & (S["strategy"] == "ALWAYS_VENT")]["vented_fraction_of_production"].iloc[0] -
                   S[(S["group"] == g) & (S["strategy"] == "TIMER_900")]["vented_fraction_of_production"].iloc[0]) for g in CONFIG["sources"]]
    ceil = [FC[g]["timer_900_vented_pct"] for g in CONFIG["sources"]]
    cci = np.array([FC[g]["combined_ci95_pct"] for g in CONFIG["sources"]])
    ax.bar(xs - 0.18, gain, 0.36, color=OK["blue"], edgecolor="#333333", lw=0.3, label="gained by the 15-min hold")
    ax.bar(xs + 0.18, ceil, 0.36, color=OK["light"], edgecolor="#333333", lw=0.3,
           yerr=np.array([[c - a, b - c] for c, (a, b) in zip(ceil, cci)]).T, error_kw={"lw": 0.6, "capsize": 1.5},
           label="ceiling for any forecast")
    tops = gain + [c[1] for c in cci]
    for xx, v, tp in zip(list(xs - 0.18) + list(xs + 0.18), gain + ceil, tops):
        ax.text(xx, tp + 0.08, f"{v:.2f}", ha="center", va="bottom", fontsize=pt(5.5))
    ax.set_xticks(xs); ax.set_xticklabels([RUN_LAB[g] for g in CONFIG["sources"]], rotation=20, ha="right", fontsize=pt(5.8))
    ax.set_ylabel("H$_2$ (% of production)"); ax.set_ylim(0, 6.0); ax.legend(loc="upper left", fontsize=pt(5.5))
    panel(ax, "c", -0.2)
    fig.tight_layout(w_pad=PANEL_GAP*1.2)
    SV.save(fig, "Fig10_limits_of_weather_forecasts", "main",
            "Limits of weather forecasts. (a) Net H2 of forecast-informed strategies relative to the 15-min hold "
            "(Step 11, NASA wind, 3 seeds; 95 % day-block intervals): a perfect forecast of the stop "
            "length gives exactly the timer result, gating starts loses H2 even with perfect foresight, and the archived "
            "day-ahead forecast is worse than persistence. (b) Hourly hit rate of the decision 'turbine power ≥ plant minimum'. "
            "(c) H2 recovered by the 15-min hold versus the ceiling of any forecast-informed stop policy (the H2 the timer "
            "still loses; final Step 12 run with interval).",
            ["S11 receipt (S_F_gates, forecast skill)", "S11 W6_STRATEGY_SUMMARY", "S12 receipt (forecast ceiling)"])


# =============================================================================
# 5. SUPPLEMENTARY FIGURES
# =============================================================================
def figS_all(D, SV):
    import numpy as np, matplotlib.pyplot as plt
    A1 = D["A1"]
    # S01 start events
    fig, axs = plt.subplots(1, 3, figsize=(W_DOUBLE, 60 * MM * HEIGHT_FACTOR))
    yrs = sorted(A1["year"].unique()); kinds = ["OBSERVED_IN_FILE", "PARTLY_OBSERVED", "START_AT_FILE_BEGIN"]
    kl = {"OBSERVED_IN_FILE": "off period fully logged", "PARTLY_OBSERVED": "off period partly logged", "START_AT_FILE_BEGIN": "start at file begin"}
    bottom = np.zeros(len(yrs))
    for k, col in zip(kinds, (OK["blue"], OK["sky"], OK["light"])):
        v = np.array([((A1["year"] == y) & (A1["off_kind"] == k)).sum() for y in yrs])
        axs[0].bar([str(y) for y in yrs], v, bottom=bottom, color=col, edgecolor="#333333", lw=0.3, label=kl[k]); bottom += v
    axs[0].set_ylabel("system starts"); axs[0].legend(fontsize=pt(5.4)); panel(axs[0], "a", -0.2)
    axs[1].hist(A1["T_start_C"].dropna(), bins=25, color=OK["orange"], edgecolor="white", lw=0.3)
    axs[1].set_xlabel("stack temperature at start (°C)"); axs[1].set_ylabel("starts"); panel(axs[1], "b", -0.2)
    axs[2].hist(A1["p_cat_sys_start_bar"].dropna(), bins=25, color=OK["blue"], edgecolor="white", lw=0.3)
    axs[2].set_xlabel("cathode pressure at start (bar g)"); axs[2].set_ylabel("starts"); panel(axs[2], "c", -0.2)
    fig.tight_layout()
    SV.save(fig, "FigS01_start_events", "supp", "System start events of the measured plant by year and logging status, "
            "and the distributions of stack temperature and cathode pressure at the start.", ["S12 A1_SYSTEM_START_EVENTS"])
    # S02 storage grid
    A3 = D["A3"]; x = A3[A3["protocol"] == "P2_session_holdout"]
    fig, axs = plt.subplots(1, 2, figsize=(W_ONEHALF, 60 * MM * HEIGHT_FACTOR))
    for ax, tgt, lab in ((axs[0], "h2", "a"), (axs[1], "o2", "b")):
        for mode, col in (("stack_outlet", OK["verm"]), ("constant_298K", OK["blue"])):
            z = x[(x["target"] == tgt) & (x["gas_T_mode"] == mode)].sort_values("deriv_window_s")
            ax.plot(z["deriv_window_s"], z["train_rmse"], "o-", color=col, ms=3, label=f"T$_{{gas}}$ = {mode.replace('_', ' ')}")
            for _, r in (z.iterrows() if mode == "stack_outlet" else []):
                ax.annotate(f"{1000 * r['V_m3']:.1f} L", (r["deriv_window_s"], r["train_rmse"]), xytext=(2, 3), textcoords="offset points", fontsize=pt(4.8), color=col)
        ax.set_xscale("log"); ax.set_xlabel("derivative window (s)"); ax.set_ylabel("training RMSE (m³ h$^{-1}$)")
        from matplotlib.ticker import FixedLocator, FixedFormatter, NullLocator
        wv = sorted(z["deriv_window_s"].unique())
        ax.xaxis.set_major_locator(FixedLocator(wv)); ax.xaxis.set_major_formatter(FixedFormatter([f"{w:g}" for w in wv]))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_title(f"{tgt.upper()[0]}$_2$ storage reference\n(labels: effective volume V)"); ax.legend(fontsize=pt(5.4)); panel(ax, lab, -0.2)
    fig.tight_layout()
    SV.save(fig, "FigS02_storage_reference_grid", "supp", "Training-only selection of the storage term (derivative "
            "window and gas-temperature assumption) of the physical reference y = αF − β·d(p/T)/dt; labels give the "
            "effective gas volume V = β/α (an effective, not a measured volume).", ["S6 A3_STORAGE_GRID_TRAIN_ONLY"])
    # S03 replay by year (P4)
    RS = D["US"]
    z = RS[(RS["protocol"] == "P4_leave_year_out") & (RS["variant"] == "UNIFIED") & (RS["subset"] == "starts_with_setpoint")]
    fig, axs = plt.subplots(1, 2, figsize=(W_ONEHALF, 58 * MM * HEIGHT_FACTOR))
    folds = sorted(z["fold"].unique()); xs = np.arange(len(folds))
    for j, (tgt, col) in enumerate((("h2", OK["blue"]), ("o2", OK["green"]))):
        zz = z[z["target"] == tgt].set_index("fold").reindex(folds)
        axs[0].bar(xs + (j - 0.5) * 0.36, zz["r2"], 0.36, color=col, edgecolor="#333333", lw=0.3, label=tgt.upper()[0] + "$_2$")
        axs[1].bar(xs + (j - 0.5) * 0.36, zz["total_ratio"], 0.36, color=col, edgecolor="#333333", lw=0.3)
        for xx, n in zip(xs + (j - 0.5) * 0.36, zz["starts"]):
            axs[0].text(xx, -0.62, f"{int(n)}", ha="center", fontsize=pt(4.8))
    axs[0].axhline(0.6, color=OK["verm"], ls="--", lw=0.6); axs[0].axhline(0, color="k", lw=0.5)
    axs[1].axhspan(0.8, 1.25, color=OK["light"], alpha=0.6, lw=0, zorder=0)
    for ax, lab, yl in ((axs[0], "a", "R² (unseen year)"), (axs[1], "b", "total ratio twin/measured")):
        ax.set_xticks(xs); ax.set_xticklabels([f.replace("test_", "") for f in folds]); ax.set_ylabel(yl); panel(ax, lab, -0.2)
    axs[0].legend(fontsize=pt(5.5)); axs[0].set_ylim(-0.7, 1.05)
    fig.tight_layout()
    SV.save(fig, "FigS03_twin_replay_unseen_years", "supp", "Coupled twin replay on unseen years (P4, leave-one-year-out; "
            "numbers: starts). Generalisation across years is SUPPORTED BUT NOT CONCLUSIVE; 2023 shows a baseline bias "
            "of the H2 meter (Step 7).", ["S12 T_COUPLED_REPLAY_SUMMARY"])
    # S04 low-current check
    E = D["event15"]; js = D["verdict15"]["LC_low_current_twin"]["wind_start_median_j_Acm2"]
    fig, axs = plt.subplots(1, 2, figsize=(W_ONEHALF, 58 * MM * HEIGHT_FACTOR))
    x = E[(E["target"] == "h2") & E["usable"].astype(bool) & E["has_setpoint"].astype(bool)]
    for prot, col, mk in (("P2_session_holdout", OK["blue"], "o"), ("P4_leave_year_out", OK["grey"], "s")):
        z = x[x["protocol"] == prot]
        rel = (z["penalty_SETPOINT_PHYSICS_Nm3"] - z["penalty_measured_Nm3"]) / z["penalty_measured_Nm3"].abs().clip(lower=1e-3)
        axs[0].scatter(z["j_mean_window_Acm2"], 100 * rel, s=7, color=col, marker=mk, lw=0, alpha=0.8,
                       label="unseen days (P2)" if prot.startswith("P2") else "unseen years (P4)")
    axs[0].axvline(js, color=OK["verm"], ls="--", lw=0.7)
    axs[0].text(js * 1.03, 150, "median current of\nsimulated wind starts", fontsize=pt(5.3), color=OK["verm"])
    axs[0].set_ylim(-150, 200); axs[0].axhline(0, color="k", lw=0.5)
    axs[0].set_xlabel("mean current density in the first 300 s (A cm$^{-2}$)"); axs[0].set_ylabel("twin error of the H$_2$ deficit (%)")
    axs[0].legend(fontsize=pt(5.4)); panel(axs[0], "a", -0.2)
    axs[1].hist(x.drop_duplicates("event_id")["j_mean_window_Acm2"], bins=25, color=OK["blue"], edgecolor="white", lw=0.3)
    axs[1].axvline(js, color=OK["verm"], ls="--", lw=0.7)
    axs[1].set_xlabel("mean current density in the first 300 s (A cm$^{-2}$)"); axs[1].set_ylabel("held-out measured starts")
    panel(axs[1], "b", -0.2)
    fig.tight_layout()
    SV.save(fig, "FigS04_low_current_check", "supp", "Gate LC: the measured starts were made mostly at higher current than "
            "the simulated wind starts; only 2 (P2) and 3 (P4) held-out starts lie below the wind-start median, so the twin "
            "start delay under wind is a HYPOTHESIS and all hold-time results rest on the physics layer (storage, build-up, "
            "retention, vent pressure).", ["S12 T_COUPLED_REPLAY_EVENTS", "S12 receipt (LC)"])
    # S05 OOD
    O = D["OOD"]; cols = [c for c in O.columns if c not in ("run", "seed", "rows")]
    piv = O.groupby("run")[cols].max()
    fig, ax = plt.subplots(figsize=(W_ONEHALF, 62 * MM * HEIGHT_FACTOR))
    im = ax.imshow(100 * piv.to_numpy(float), aspect="auto", cmap="Greys", vmin=0, vmax=30)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = 100 * piv.iloc[i, j]
            ax.text(j, i, f"{v:.0f}" if v >= 0.5 else "0", ha="center", va="center", fontsize=pt(5), color="white" if v > 18 else "k")
    ax.set_xticks(range(len(cols))); ax.set_xticklabels(cols, rotation=40, ha="right", fontsize=pt(5.6))
    ax.set_yticks(range(piv.shape[0])); ax.set_yticklabels([RUN_LAB.get(r, r) for r in piv.index], fontsize=pt(5.6))
    cb = fig.colorbar(im, ax=ax, fraction=0.04); cb.set_label("% of window rows outside the training start-window range", fontsize=pt(5.6))
    for s in ax.spines.values():
        s.set_visible(True)
    SV.save(fig, "FigS05_twin_inputs_out_of_range", "supp", "Gate W3: share of simulated start-window rows (TIMER_900 and "
            "always vent) outside the 0.5–99.5 % range of the training start windows, per twin input and run. The current "
            "ramp-rate features exceed 5 % because of the IEC sub-10-min turbulence (≈0 without it); they affect only the "
            "twin start deficit/delay, not the physics-layer gas balance.", ["S12 W3_OOD_FRACTIONS"])
    # S06 parameter draws
    dr = D["DRAWS"].iloc[1:]
    pars = [("beta_cat", "β H$_2$ side (m³)", 1), ("beta_an", "β O$_2$ side (m³)", 1), ("rate_cat", "k/V H$_2$ side (m$^{-3}$)", 1),
            ("rate_an", "k/V O$_2$ side (m$^{-3}$)", 1), ("a_cat", "initial drop a, H$_2$ side (–)", 1), ("tau_cat", "τ H$_2$ side (h)", 1 / 3600)]
    fig, axs = plt.subplots(2, 3, figsize=(W_DOUBLE, 92 * MM * HEIGHT_FACTOR))
    for ax, (k, lab, sc), pl in zip(axs.ravel(), pars, "abcdef"):
        v = dr[k].to_numpy(float) * sc
        if k == "tau_cat":
            v = np.log10(v); lab = "log$_{10}$ τ H$_2$ side (h)"
        ax.hist(v, bins=25, color=OK["sky"], edgecolor="white", lw=0.3)
        p0 = float(D["DRAWS"][k].iloc[0]) * sc
        ax.axvline(np.log10(p0) if k == "tau_cat" else p0, color="k", lw=0.8)
        ax.set_xlabel(lab); ax.set_ylabel("draws"); panel(ax, pl, -0.22)
    fig.tight_layout()
    SV.save(fig, "FigS06_parameter_draws", "supp", "Distributions of the 200 session-cluster bootstrap draws of the "
            "train-only physics layer (vertical line: point estimate, draw 0). Each draw re-samples the 107 training "
            "measurement days and refits all parameters jointly. Draws of τ at the upper bound mean that the slow loss is not "
            "resolvable from the resampled stops (retention then equals 1 − a).", ["S12 U_PARAMETER_DRAWS"])
    # S07 uncertainty decomposition
    S = D["SUM"]
    fig, axs = plt.subplots(1, 3, figsize=(W_DOUBLE, 60 * MM * HEIGHT_FACTOR), sharey=True)
    for ax, src, pl in zip(axs, CONFIG["sources"], "abc"):
        s = S[(S["group"] == src) & (S["hold_s"] > 0)].sort_values("hold_s")
        xs = np.arange(len(s))
        for j, (k, col, lab) in enumerate((("saved_param_ci95", OK["purple"], "parameters"), ("saved_weather_ci95", OK["sky"], "weather days"),
                                          ("saved_combined_ci95", OK["grey"], "combined"))):
            w = [b - a for a, b in s[k]]
            ax.bar(xs + (j - 1) * 0.26, w, 0.26, color=col, edgecolor="#333333", lw=0.3, label=lab)
        ax.set_xticks(xs); ax.set_xticklabels([hold_label(h) for h in s["hold_s"]]); ax.set_xlabel("hold time (min)")
        ax.set_title(RUN_LAB[src]); panel(ax, pl, -0.15)
    axs[0].set_ylabel("width of the 95 % interval (g per start)"); axs[0].legend(fontsize=pt(5.5))
    fig.tight_layout()
    SV.save(fig, "FigS07_uncertainty_decomposition", "supp", "Width of the 95 % intervals of the H2 saved per start: "
            "parameter uncertainty (session bootstrap of the physics layer) dominates over weather variability.",
            ["S12 H_HOLD_TIME_SUMMARY"])
    # S08 all runs hold curves
    fig, ax = plt.subplots(figsize=(W_ONEHALF, 70 * MM * HEIGHT_FACTOR))
    holds = S[S["group"] == "NASA"].sort_values("hold_s")["hold_s"].to_numpy(float); xs = np.arange(len(holds))
    for g in CONFIG["sources"] + CONFIG["dwd_sensitivity"] + ["DWD_RETENTION_LOOSE_CRITERION"]:
        s = S[S["group"] == g].sort_values("hold_s")
        ax.plot(xs, s["saved_vs_vent_g_per_start"], "o-" if g in CONFIG["sources"] else "s--", ms=2.5, color=RUN_COL[g], label=RUN_LAB[g])
    ax.axvspan(4.5, len(holds) - 0.5, color=OK["light"], alpha=0.5, lw=0)
    ax.set_xticks(xs); ax.set_xticklabels([hold_label(h) for h in holds]); ax.set_xlabel("hold time before venting (min)")
    ax.set_ylabel("H$_2$ saved per start vs always vent (g)"); ax.legend(fontsize=pt(5.0), loc="lower right", frameon=True, facecolor="white", edgecolor="none")
    SV.save(fig, "FigS08_hold_curves_all_runs", "supp", "Hold-time curves of all runs, including the DWD sensitivity "
            "runs and the loose retention criterion (v1.0.0 definition).", ["S12 H_HOLD_TIME_SUMMARY"])
    # S09 held exposure
    fig, ax = plt.subplots(figsize=(W_ONEHALF, 62 * MM * HEIGHT_FACTOR))
    for src in CONFIG["sources"]:
        s = S[S["group"] == src].sort_values("hold_s")
        ax.plot(xs, s["held_h_per_year_le_900s"], "o-", ms=2.5, color=SRC_COL[src], label=f"{RUN_LAB[src]}: ≤ 15 min of each hold")
        ax.plot(xs, s["held_h_per_year_beyond_900s_NOT_VERIFIED"], "s--", ms=2.5, color=SRC_COL[src], lw=0.8,
                label=f"{RUN_LAB[src]}: beyond 15 min (not verified)")
    ax.set_xticks(xs); ax.set_xticklabels([hold_label(h) for h in holds]); ax.set_xlabel("hold time before venting (min)")
    ax.set_ylabel("hours per year under held pressure"); ax.legend(fontsize=pt(5), loc="upper left")
    SV.save(fig, "FigS09_held_pressure_exposure", "supp", "Annual time spent with held gas pressure, split into the part "
            "covered by H2-in-O2 evidence (first 15 min of each hold) and the part beyond it.", ["S12 H_HOLD_TIME_SUMMARY"])
    # S10 twin start deficit & delay under wind (HYPOTHESIS)
    fig, axs = plt.subplots(1, 2, figsize=(W_ONEHALF, 58 * MM * HEIGHT_FACTOR))
    st = [("ALWAYS_VENT", "always vent"), ("TIMER_900", "15-min hold"), ("ALWAYS_HOLD", "always hold")]
    xs3 = np.arange(len(st))
    for j, src in enumerate(CONFIG["sources"]):
        s = S[S["group"] == src].set_index("strategy").reindex([k for k, _ in st])
        axs[0].bar(xs3 + (j - 1) * 0.26, s["twin_h2_penalty_per_start_g"], 0.26, color=SRC_COL[src], edgecolor="#333333", lw=0.3, label=RUN_LAB[src])
        axs[1].bar(xs3 + (j - 1) * 0.26, s["twin_h2_delay_s"], 0.26, color=SRC_COL[src], edgecolor="#333333", lw=0.3)
    for ax, lab, yl in ((axs[0], "a", "twin H$_2$ start-up deficit (g per start)"), (axs[1], "b", "twin H$_2$ delivery delay (s)")):
        ax.set_xticks(xs3); ax.set_xticklabels([l for _, l in st]); ax.set_ylabel(yl); panel(ax, lab, -0.2)
    axs[0].legend(fontsize=pt(5.3))
    fig.tight_layout()
    SV.save(fig, "FigS10_twin_start_deficit_under_wind", "supp", "Start-up deficit and delivery delay predicted by the full "
            "twin on 600 sampled wind starts per year (HYPOTHESIS: low-current starts could not be validated, Gate LC; "
            "inputs partly outside the training range, Gate W3).", ["S12 H_HOLD_TIME_SUMMARY"])
    # S11 S11 strategy overview
    S11 = D["S11SUM"]; p = S11[S11["run"] == "PRIMARY"].set_index("strategy")
    order = ["ALWAYS_VENT", "TIMER_900", "ALWAYS_HOLD", "F1_ORACLE", "F1_PERSIST", "F1_NWP", "F2_ORACLE", "F2_PERSIST", "F2_NWP"]
    p = p.reindex(order)
    fig, axs = plt.subplots(1, 3, figsize=(W_DOUBLE, 62 * MM * HEIGHT_FACTOR))
    xs = np.arange(len(order))
    cols = [OK["verm"], OK["blue"], OK["light"]] + [OK["green"]] * 3 + [OK["purple"]] * 3
    for ax, k, yl, sc, pl in ((axs[0], "starts_per_day", "starts per day", 1, "a"), (axs[1], "vented_fraction_of_production", "H$_2$ lost at stops (% of production)", 100, "b"),
                              (axs[2], "net_delivered_Nm3_per_year", "net H$_2$ delivered (Nm³ yr$^{-1}$)", 1, "c")):
        ax.bar(xs, p[k] * sc, 0.65, color=cols, edgecolor="#333333", lw=0.3)
        ax.set_xticks(xs); ax.set_xticklabels([o.replace("_", " ").lower() for o in order], rotation=45, ha="right", fontsize=pt(5.4))
        ax.set_ylabel(yl); panel(ax, pl, -0.22)
    fig.tight_layout()
    SV.save(fig, "FigS11_step11_strategy_overview", "supp", "Step 11 strategies (NASA wind, 3 seeds): F1 = forecast decides "
            "vent or hold at the stop; F2 = forecast also gates starts. Step-11 retention model; superseded for hold times by "
            "Step 12, retained here for the forecast comparison.", ["S11 W6_STRATEGY_SUMMARY"])
    # S12 S11 sensitivity heatmap
    runs = [r for r in D["V11"]["S_F_gates"].keys()]
    pk = ["F1_ORACLE", "F1_PERSIST", "F1_NWP", "F2_ORACLE", "F2_PERSIST", "F2_NWP"]
    M = np.full((len(runs), len(pk)), np.nan)
    for i, r in enumerate(runs):
        prod = float(S11[(S11["run"] == r) & (S11["strategy"] == "TIMER_900")]["production_Nm3_per_year"].iloc[0])
        for j, k in enumerate(pk):
            g = D["V11"]["S_F_gates"][r]["pairs"].get(f"{k}_minus_TIMER_900")
            if g:
                M[i, j] = 100 * g["diff_Nm3_per_year"] / prod
    fig, ax = plt.subplots(figsize=(W_ONEHALF, 70 * MM * HEIGHT_FACTOR))
    from matplotlib.colors import SymLogNorm
    im = ax.imshow(M, cmap="Reds_r", norm=SymLogNorm(linthresh=0.5, vmin=-60, vmax=0), aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            ax.text(j, i, f"{M[i, j]:.1f}", ha="center", va="center", fontsize=pt(5), color="white" if M[i, j] < -10 else "k")
    ax.set_xticks(range(len(pk))); ax.set_xticklabels([k.replace("_", " ").lower() for k in pk], rotation=30, ha="right", fontsize=pt(5.6))
    ax.set_yticks(range(len(runs))); ax.set_yticklabels([r.replace("_", " ").lower() for r in runs], fontsize=pt(5.6))
    cb = fig.colorbar(im, ax=ax, fraction=0.04, ticks=[0, -0.5, -2, -5, -10, -20, -40])
    cb.ax.set_yticklabels(["0", "−0.5", "−2", "−5", "−10", "−20", "−40"]); cb.ax.tick_params(labelsize=pt(5.5))
    cb.set_label("net H$_2$ vs 15-min hold (% of production)", fontsize=pt(5.6))
    for s in ax.spines.values():
        s.set_visible(True)
    SV.save(fig, "FigS12_forecast_value_all_step11_runs", "supp", "Net H2 of every forecast strategy relative to the 15-min "
            "hold in all Step-11 runs (no forecast strategy is better in any run; F1 oracle = 0 exactly).", ["S11 receipt (S_F_gates)"])
    # S13 year-to-year
    YR = D["YR"]
    fig, ax = plt.subplots(figsize=(W_ONEHALF, 60 * MM * HEIGHT_FACTOR))
    xs = np.arange(len(CONFIG["sources"]))
    for j, y in enumerate(sorted(YR["year"].unique())):
        v = []
        for g in CONFIG["sources"]:
            z = YR[(YR["group"] == g) & (YR["year"] == y)]
            st = z[z["strategy"] == "ALWAYS_VENT"]["starts"].sum()
            v.append((z[z["strategy"] == "ALWAYS_VENT"]["vented_h2_Nm3"].sum() - z[z["strategy"] == "TIMER_900"]["vented_h2_Nm3"].sum()) / st * 1000 * H2_KG_PER_NM3)
        ax.bar(xs + (j - 0.5) * 0.36, v, 0.36, color=[OK["sky"], OK["blue"]][j], edgecolor="#333333", lw=0.3, label=str(y))
    ax.set_xticks(xs); ax.set_xticklabels([RUN_LAB[g] for g in CONFIG["sources"]]); ax.set_ylabel("H$_2$ saved per start by the 15-min hold (g)")
    ax.set_ylim(0, 4.8); ax.legend(fontsize=pt(5.6), ncol=2, loc="upper center")
    SV.save(fig, "FigS13_year_to_year", "supp", "Year-to-year stability of the per-start saving of the 15-min hold "
            "(point estimates, seeds pooled).", ["S12 H_SCENARIO_YEARS"])


# =============================================================================
# 6. TABLES
# =============================================================================

FROZEN = {'Manuscript_framework.png': '4ba6bfb8e074b613a831bea93ba7ed771db7edb10252fe1c04be7ddc91eb41ce', 'Process.tiff': '563b3f267eeb69ba5bcecf8c6bc292cdfecaf6b79e78302f685cbbd97af7f98f', 'S10_TWIN_SETPOINT_PRESSURE_REVIEW.zip': '4296a745fc1d117547d2c56633a86f35e3b75c887be74c8140e3475ead3c4c27', 'S11_WIND_TWIN_FORECAST_STUDY_REVIEW.zip': '9a41858b4438200946f1dd83df3b5fe90e88702d5beafbf06ddcb18730730076', 'S12_HOLD_TIME_ROBUSTNESS_REVIEW.zip': 'ced252814bae9a837640e525655459ac8f5e5d794be62d05bb6003d9eb44496a', 'S15_UNIFIED_DIGITAL_TWIN_REVIEW.zip': '84c76b480f02421a57ac7fa04a3424fbd91522a816b74283d37a42db59f7bf91', 'S6_START_MODEL_READINESS_REVIEW.zip': '1b1f187b852869bcfbd70ad7732e7b14e2b4731b91db57c4a53a622cababd839', 'S7_START_PENALTY_APPLICATION_REVIEW.zip': '4c6537c51e7a62a6d28e462b8980f3ca380678862b7fec8a46385ec3d83a132f'}

# Manuscript numbering, panel provenance and workbook sheet mapping.
ORIG="Original results retained"
NEW="S15 updated"
MIX="Partially updated"
FIGURES = {
"01":(ORIG,"Approved research framework","Exact framework embedded as word/media/image1.png in Julich_PEME_DNN_V2.docx; no numerical panel.",""),
"02":(ORIG,"New physical process schematic","Approved larger-font process artwork; no numerical panel.",""),
"03":(ORIG,"S13 Fig02 / S7 stop and start analysis","All panels retain measured observations, event linkage and stratification from S7.","B0b B2 B3"),
"04":(ORIG,"S13 Fig03 / S6 model ablation","All five original gas models, folds and RMSE definitions retained from S6. S15 did not rerun this ablation matrix.","A2"),
"05":(MIX,"S13 Fig04 / S10 pressure and temperature","a–c: S15 submodel RMSE. d–f: original S10 time traces at the same initial-pressure percentiles. S15 has summary metrics only for these examples.","PT15 WIN10"),
"06":(NEW,"S13 Fig05 / S12 coupled replay","a,b: S15 conditional power-input unified replay; c: S15 measured-current pressure/temperature ablation. Different boundary inputs are intentional.","event15 US coupled15 LC"),
"07":(NEW,"S13 Fig06 / S12 wind checks and operation","a–c: frozen S15 wind validation and quantiles. d: starts and stop durations from S15 scenarios.","QM W2 WQ SUM"),
"08":(NEW,"S13 Fig07 / S12 retention","S15 observed training, held-out and loose-criterion stops; S15 fits, draws and held-out errors.","RT_tr RT_te RT_lo DRAWS RET"),
"09":(NEW,"S13 Fig08 / S12 hold curve","S15 fixed-duration policy comparisons and uncertainty intervals, original scenario groups.","SUM"),
"10":(NEW,"S13 Fig09 / S12 per-start robustness","S15 scenario savings, loss fractions, metered-credit sensitivity and combined intervals.","SUM"),
"11":(MIX,"S13 Fig10 / S11 forecasts and S12 ceiling","a,b: original S11 strategy experiments and skill. c: S15 scenario-based gain and physical ceiling.","S11SUM FC11 SKILL SUM CEILING"),
"S01":(ORIG,"S13 FigS01 / S12 start-event catalogue","Measured evidence from the event catalogue supplied with S15; original logging-status and histogram definitions.","A1"),
"S02":(ORIG,"S13 FigS02 / S6 storage grid","S6 training-only derivative-window and temperature-mode grid retained.","A3"),
"S03":(NEW,"S13 FigS03 / S12 replay by year","S15 unified eligible P4 starts, frozen per-year R² and total ratios.","US"),
"S04":(NEW,"S13 FigS04 / S12 low-current check","S15 measured-current replay and wind-start median used by its frozen low-current diagnostic.","event15 LC"),
"S05":(NEW,"S13 FigS05 / S12 out-of-range fractions","S15 simulated rows outside the training range, retaining the original S13 run selection.","OOD"),
"S06":(NEW,"S13 FigS06 / S12 physics bootstrap","S15 point estimates and 200 joint parameter draws.","DRAWS"),
"S07":(NEW,"S13 FigS07 / S12 uncertainty decomposition","S15 parameter, weather-day and combined interval widths.","SUM"),
"S08":(NEW,"S13 FigS08 / S12 sensitivity curves","S15 hold curves across the original wind and controller sensitivities.","SUM"),
"S09":(NEW,"S13 FigS09 / S12 held exposure","S15 annual exposure within and beyond the 900 s evidence window.","SUM"),
"S10":(NEW,"S13 FigS10 / S12 simulated restart","S15 sampled wind-start predictions in the three original policies; low-current delay remains hypothesis-level.","SUM"),
"S11":(ORIG,"S13 FigS11 / S11 strategy overview","Original frozen forecast-policy results.","S11SUM"),
"S12":(ORIG,"S13 FigS12 / S11 forecast sensitivity","Original frozen paired forecast comparisons and production normalisation.","FC11 S11SUM"),
"S13":(NEW,"S13 FigS13 / S12 annual savings","S15 yearly loss difference and matched start counts, pooled by year.","YR")}

def prepare(root):
    import pandas as pd
    import numpy as np
    for file, digest in FROZEN.items():
        if not (root/file).is_file() or sha256_file(root/file)!=digest:
            raise ValueError(f"Missing or mismatched frozen input: {file}")
    old=Zips(root,CONFIG['inputs'])
    D=assemble(old)
    for z in old.z.values(): z.close()
    new=Zips(root,{'S15':'S15_UNIFIED_DIGITAL_TWIN_REVIEW.zip'})
    files={'event15':'T_COUPLED_REPLAY_EVENTS','coupled15':'T_COUPLED_REPLAY_SUMMARY','US':'U_UNIFIED_REPLAY_SUMMARY','PT15':'T_PT_SUBMODEL_METRICS','SUM':'H_HOLD_TIME_SUMMARY','YR':'H_SCENARIO_YEARS','A1':'A1_SYSTEM_START_EVENTS','QM':'WQ_QUANTILE_MAP','RT_tr':'D_RETENTION_STOPS_TRAIN','RT_te':'D_RETENTION_STOPS_HELD_OUT','RT_lo':'D_RETENTION_STOPS_TRAIN_LOOSE_CRITERION','DRAWS':'PD_PARAMETER_DRAWS','OOD':'W3_OOD_FRACTIONS'}
    for key,base in files.items():
        D[key]=new.csv('S15',base+'.csv')
    v=D['verdict15']=new.json('S15','S15_RECEIPT.json')['verdict']
    new.z['S15'].close()
    groups=CONFIG['sources']+CONFIG['dwd_sensitivity']+['DWD_RETENTION_LOOSE_CRITERION']
    for key,col in [('SUM','group'),('YR','group'),('OOD','run')]:
        D[key]=D[key][D[key][col].isin(groups)].copy()
    for c in D['SUM'].filter(regex='ci95$'):
        D['SUM'][c]=D['SUM'][c].map(parse_ci)
        assert D['SUM'][c].apply(lambda x:np.isfinite(x).all() and x[0]<=x[1]).all(),c
    for group,year in D['YR'].groupby('group'):
        vent=year.query("strategy=='ALWAYS_VENT'")
        held=year.query("strategy=='TIMER_900'")
        saved=(vent.vented_h2_Nm3.sum()-held.vented_h2_Nm3.sum())*H2_KG_PER_NM3*1000/vent.starts.sum()
        reported=D['SUM'].query("group==@group and strategy=='TIMER_900'").iloc[0].saved_vs_vent_g_per_start
        if not np.isclose(saved,reported): raise ValueError(f"Per-start balance failed for {group}")
    assert not D['SUM'].duplicated(['strategy','group']).any()
    assert D['YR'].groupby(['group','seed','year']).prod_h2_Nm3.nunique().eq(1).all()
    assert len(D['DRAWS'])==201 and D['DRAWS'].iloc[0]['draw']==0
    assert v['acceptance']['status']=='FULLY_VALIDATED'
    return D,files

def adjust(fig,key):
    """Small figure-specific placement changes. No plot or data series is replaced."""
    import matplotlib.pyplot as plt
    ax=fig.axes
    if key=='06':
        ax[2].set_title("Measured-current ablation")
    if key=='11':
        ax[0].set_title("Forecast operation (S11, NASA wind)")
        for t in ax[0].texts:
            if t.get_text().startswith("0 (identical"):
                t.set_position((-1.2,t.get_position()[1])); t.set_ha('right'); t.set_text('0 (same as timer)')
    if key=='08':
        ax[0].legend(loc='upper center',bbox_to_anchor=(0.52,-0.27),ncol=2,fontsize=pt(5.3),columnspacing=1,handlelength=1.4)
    if key=='05':
        fig.set_size_inches(W_DOUBLE*1.02,125*MM*1.15)
        fig.subplots_adjust(wspace=.62,hspace=.65)
        for a in [ax[0],ax[2]]:
            a.legend(loc='upper left',fontsize=pt(5),ncol=1,handlelength=1.25,labelspacing=.18)
            a.set_ylim(0,a.get_ylim()[1]*1.18)
    if key=='10':
        for t in ax[0].get_legend().get_texts(): t.set_fontsize(pt(4.8))
        ax[2].texts[-2].set_position((0.99,0.94))
    if key=='S02':
        for a in ax:
            a.margins(x=.12,y=.19)
    if key=='S03':
        ax[0].legend(loc='upper left',ncol=2,fontsize=pt(5.5))
    if key=='S04':
        ax[0].legend(loc='upper right',fontsize=pt(5.4))
    if key=='S12':
        ax[-1].set_ylim(-60,0)
    # Local typographic corrections after comparing the full figures with the S13 originals.
    if key=='03':
        ax[1].legend(loc='lower left',bbox_to_anchor=(0.02,0.06),fontsize=pt(5.5),labelspacing=.25)
    if key=='04':
        ax[0].set_ylim(0,2.14)
    if key=='06':
        for a in ax[:2]:a.legend(loc='upper center',bbox_to_anchor=(.5,-.28),fontsize=pt(5.4),labelspacing=.25)
        for t in ax[2].texts:
            if t.get_text() in ('0.48','0.52'):
                x,y=t.get_position();t.set_position((x,y+.085 if t.get_text()=='0.52' else y))
            if 'gate T:' in t.get_text(): t.set_text('T threshold: R² ≥ 0.6')
    if key=='07':
        ax[1].set_ylim(0,3.28)
        ax[2].set_xticks([0,1,2],['10-min fluctuation\n(residual SD)','3 m s$^{-1}$ crossings\nper day','Median calm-\nspell length'],fontsize=pt(6))
        for t in ax[2].texts:
            if t.get_text() in ('0.99','1.03','1.00','measured\n= 1'):
                x,y=t.get_position();t.set_position((x,1.36))
    if key=='08':
        ax[1].set_ylabel('Measured − predicted\nretained fraction (–)')
        ax[1].legend(loc='upper left',bbox_to_anchor=(0,-.25),fontsize=pt(5.4))
    if key=='09':
        ax[1].legend(loc='upper left',bbox_to_anchor=(-.17,-.26),ncol=2,fontsize=pt(4.9),columnspacing=.75,handlelength=1.3)
    if key=='10':
        # Explicit panel bounds avoid tight_layout assigning the forest labels the width of each data axis.
        fig.set_size_inches(208*MM,84*MM)
        for a,box in zip(ax,[(.065,.23,.205,.69),(.474,.23,.205,.69),(.785,.23,.20,.69)]):
            a.set_position(box)
        ax[0].set_ylabel('H$_2$ saved by 15-min hold\n(Nm³ yr$^{-1}$)')
        ax[0].legend(loc='upper left',bbox_to_anchor=(-.12,-.32),ncol=2,fontsize=pt(4.8),columnspacing=1,handlelength=1.2,labelspacing=.28)
        ax[1].set_xlabel('H$_2$ saved per start\nby 15-min hold (g)')
        for t in ax[1].texts:
            if t.get_text()=='(b)':t.set_position((-.22,1.04))
        lab=['NASA POWER','DWD measured','NASA mapped to DWD','DWD, min on/off 300/150 s','DWD, min on/off 1800/900 s','DWD, no sub-10-min turbulence','DWD, loose retention criterion','DWD, held gas credited by meter']
        lab=[s.replace('DWD, no sub-10-min turbulence','DWD, no sub-10-min\nturbulence').replace('DWD, held gas credited by meter','DWD, held gas credited\nby meter') for s in lab]
        ax[1].set_yticks(range(7,-1,-1),lab,fontsize=pt(5.5))
        ax[2].set_xticks(range(3),['NASA\nPOWER','DWD\nmeasured','NASA\nmapped'],fontsize=pt(5.6),rotation=0,ha='center')
        ax[2].legend(loc='upper left',fontsize=pt(5.2),labelspacing=.24)
        for t in ax[2].texts:
            if 'safety not verified' in t.get_text():
                t.set_position((.02,-.25));t.set_ha('left')
    if key=='11':
        fig.set_size_inches(202*MM,77*MM)
        for a,box in zip(ax,[(.184,.25,.226,.65),(.50,.25,.166,.65),(.777,.25,.203,.65)]):a.set_position(box)
        ax[1].set_title(ax[1].get_title().replace(', bias', '\nbias'),fontsize=pt(6))
        for t in ax[1].texts:
            if t.get_text()=='(b)':t.set_position((-.28,1.09))
        ax[2].set_xticks(range(3),['NASA\nPOWER','DWD\nmeasured','NASA\nmapped'],fontsize=pt(5.6),rotation=0,ha='center')
        ax[1].legend(loc='upper right',fontsize=pt(5.2),labelspacing=.22)
        ax[1].set_ylim(0,138)
    if key=='S01':
        ax[0].set_ylim(0,117)
    if key=='S02':
        for a in ax:
            for t in a.texts:
                if t.get_text().endswith(' L'):t.set_position((1,6))
    if key=='S05':
        ax[-1].set_ylabel('Rows outside the training\nstart-window range (%)',fontsize=pt(5.6))
    if key=='S07':
        ax[0].set_ylim(0,.82)
    if key=='03':
        ax[1].legend(loc='lower right',bbox_to_anchor=(1,.075),fontsize=pt(5.5),labelspacing=.25)
    if key=='06':
        for a in ax[:2]:
            a.set_ylabel(a.get_ylabel().replace(' start-up','\nstart-up'))
        for t in ax[2].texts:
            if t.get_text()=='0.89':
                t.set_y(t.get_position()[1]+.065)
            if t.get_text().startswith('T threshold'):
                t.set_y(.72);t.set_text('T: R² ≥ 0.6')
    if key=='07':
        ax[2].set_xticks([0,1,2],['10-min fluctuation\n(residual SD)','Up-crossings of\n3 m s$^{-1}$ per day','Median calm-\nspell length'],fontsize=pt(6))
    if key=='09':
        fig.set_size_inches(194*MM,82*MM)
        for a,box in zip(ax,[(.078,.30,.235,.60),(.405,.30,.235,.60),(.737,.30,.235,.60)]):a.set_position(box)
        ax[0].set_ylabel('H$_2$ saved per start\nvs always vent (g)')
        ax[1].set_ylabel('Share of the hold-forever\nbenefit (%)')
        ax[2].set_ylabel('H$_2$ vented or lost at stops\n(% of production)')
        ax[0].legend(loc='upper left',bbox_to_anchor=(-.12,-.31),fontsize=pt(5.5),labelspacing=.26,handlelength=1.5)
        ax[1].legend(loc='upper left',bbox_to_anchor=(0,-.31),ncol=2,fontsize=pt(5.1),columnspacing=1.15,handlelength=1.5,labelspacing=.26)
    if key not in ('05','09','10','11','S05','S08','S09','S12','S13'):
        fig.tight_layout(w_pad={'10':1.9,'06':1.75,'11':1.4}.get(key,1.65)*PANEL_GAP,h_pad=1.6)

class PublicationSaver:
    def __init__(self,out):
        self.out=out;self.captions={};self.plotrows={};self.geometry=[]
    def save(self,fig,name,kind,caption,sources):
        import re,matplotlib.pyplot as plt,numpy as np
        from PIL import Image
        from matplotlib.text import Text
        from matplotlib.collections import PathCollection,PolyCollection,LineCollection
        from matplotlib.patches import Rectangle
        tag,suffix=name[3:].split('_',1)
        key=tag if tag.startswith('S') else f'{int(tag)+1:02d}'
        stem='Fig'+key+'_'+suffix
        dst=self.out/('supplementary' if kind=='supp' else 'main')/stem
        adjust(fig,key)
        fig.canvas.draw(); renderer=fig.canvas.get_renderer()
        rows=[]
        for n,a in enumerate(fig.axes,1):
            def emit(series,kind,x,y,extra=''):
                for j,(v,w) in enumerate(zip(np.atleast_1d(x),np.atleast_1d(y))):
                    rows.append([n,a.get_xlabel(),a.get_ylabel(),series,kind,j,v,w,extra])
            for j,l in enumerate(a.lines):
                if l.get_transform()==a.transData:
                    emit(l.get_label(),f'line {j}',*l.get_data(orig=False))
            for j,c in enumerate(a.collections):
                if isinstance(c,PathCollection):
                    xy=c.get_offsets();emit(c.get_label(),f'scatter {j}',xy[:,0],xy[:,1])
                elif isinstance(c,(LineCollection,PolyCollection)):
                    for path in c.get_paths():
                        xy=path.vertices;emit(c.get_label(),f'interval/path {j}',xy[:,0],xy[:,1])
            for bc in a.containers:
                for j,r in enumerate(getattr(bc,'patches',[])):
                    emit(bc.get_label(),'bar (centre, height)',r.get_x()+r.get_width()/2,r.get_height(),f'base={r.get_y():g}, width={r.get_width():g}')
            for im in a.images:
                for row,vs in enumerate(im.get_array()):
                    for col,val in enumerate(vs):emit('heatmap','column, row',col,row,float(val))
        self.plotrows[key]=rows
        # Test all visible text against the final tight export envelope. Detect cross-label collisions for review.
        alltext=[t for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip()]
        boxes=[(t,t.get_window_extent(renderer)) for t in alltext]
        boxes=[(t,b) for t,b in boxes if b.width>0 and b.height>0]
        seen=set()
        for i,(t,b) in enumerate(boxes):
            for u,c in boxes[i+1:]:
                if (t.axes is not None and t.axes is u.axes and t.get_text()==u.get_text()):continue
                if b.overlaps(c):
                    w=min(b.x1,c.x1)-max(b.x0,c.x0);h=min(b.y1,c.y1)-max(b.y0,c.y0)
                    if w>1 and h>1 and w*h>.09*min(b.width*b.height,c.width*c.height):
                        pair=(key,t.get_text(),u.get_text())
                        if pair not in seen:self.geometry.append(pair);seen.add(pair)
        fig.savefig(dst.with_suffix('.pdf'))
        fig.savefig(dst.with_suffix('.png'),dpi=PNG_DPI)
        buf=io.BytesIO();fig.savefig(buf,format='png',dpi=TIFF_DPI);buf.seek(0)
        with Image.open(buf) as im:im.convert('RGB').save(dst.with_suffix('.tif'),compression='tiff_lzw',dpi=(TIFF_DPI,TIFF_DPI))
        plt.close(fig)
        if key=='06':
            caption=("Conditional unified replay of P2 held-out starts. Panels (a,b) use measured stack power, set point and initial state to predict the first 300 s H₂ and O₂ deficit. Squares identify starts at or below the wind-start median current. Panel (c) retains the five S15 measured-current pressure/temperature variants and their original threshold.")
        if key=='S03':caption=caption.replace("Coupled twin replay","Conditional unified twin replay")
        if key=='09':caption=caption.replace('2 × 3 seeds × 2 years','across scenario seeds and years')
        if key=='11':caption=caption.replace('final Step 12 run with interval','frozen S15 scenario with interval')
        if key=='05':caption+=" Panels (d–f) retain the measured and predicted S10 examples."
        self.captions[key]=caption
        log(stem)

def reports(out,D,files,sv):
    import pandas as pd
    import matplotlib,platform
    from PIL import Image,ImageDraw,ImageFont
    sources={k:'S15 / '+v+'.csv' for k,v in files.items()}
    sources.update({'B0b':'S7 / B0b_STOP_POLICY_ALL_STOPS.csv','B2':'S7 / B2_START_PENALTIES_HELD_OUT.csv','B3':'S7 / B3_STARTS_LINKED_TO_PRECEDING_STOPS.csv','A2':'S6 / A2_SUMMARY_ENSEMBLES.csv','A3':'S6 / A3_STORAGE_GRID_TRAIN_ONLY.csv','WIN10':'S10 / P2_TEST_START_WINDOWS_WITH_PREDICTIONS.csv (three original examples)','S11SUM':'S11 / W6_STRATEGY_SUMMARY.csv'})
    def leaves(v,path=''):
        if isinstance(v,dict):
            for k,w in v.items():yield from leaves(w,path+'.'+str(k) if path else str(k))
        elif isinstance(v,list):
            for i,w in enumerate(v):yield from leaves(w,f'{path}[{i}]')
        else:yield path,v
    for key,sub in [('LC','LC_low_current_twin'),('RET','D_retention'),('W2','W2_downscaling'),('WQ','WQ_quantile_map'),('CEILING','H_L_gates')]:
        val=D['verdict15'][sub]
        if key=='CEILING': val=val['forecast_ceiling_pct_of_production']
        D[key]=pd.DataFrame(leaves(val),columns=['receipt field','value'])
        sources[key]='S15 / S15_RECEIPT.json / verdict / '+sub
    D['FC11']=pd.DataFrame(leaves(D['V11']['S_F_gates']),columns=['receipt field','value'])
    D['SKILL']=pd.DataFrame(leaves({k:v for k,v in D['V11'].items() if k.startswith('forecast_skill')}),columns=['receipt field','value'])
    sources.update(FC11='S11 / S11_RECEIPT.json / verdict / S_F_gates',SKILL='S11 / S11_RECEIPT.json / verdict / forecast_skill_*')
    mapping=[]
    for key,(status,prior,change,keys) in FIGURES.items():
        path=next((out/('supplementary' if key.startswith('S') else 'main')).glob('Fig'+key+'_*.png'))
        mapping.append({'Figure':'Fig'+key,'Output':path.stem,'Original S13 source':prior,'S15 update':change,'Source worksheets':keys or 'Approved artwork','Visual QA':'Original artwork' if key in ('01','02') else 'See delivery audit','Status':status})
    for row in mapping:
        key=row['Figure'][3:]
        stem=row['Output']
        row['S13 filename stem']=('Fig01_framework' if key=='01' else 'Inserted; no S13 counterpart' if key=='02' else stem if key.startswith('S') else f'Fig{int(key)-1:02d}_'+stem.split('_',1)[1])
        row['Visual QA']=QA_NOTES[key]
    idx=pd.DataFrame(mapping)
    with pd.ExcelWriter(out/'Figure_source_data.xlsx',engine='openpyxl') as writer:
        idx.to_excel(writer,sheet_name='Figure_index',index=False)
        pd.DataFrame(sources.items(),columns=['Worksheet','Frozen file or receipt field']).to_excel(writer,sheet_name='Sources',index=False)
        pd.DataFrame([('Plot_*','The rendered series, bar heights, histogram counts, CI paths and heatmaps. Histograms are given by bin centres, bin widths and counts. Scenario names and units are in the associated source sheets and axis fields.'),('Gas flow RMSE','m³/h; target identifies hydrogen or oxygen'),('Start-up penalty','Nm³ in source tables; NL in replay scatter (×1000)'),('Temperature','°C for trajectories, K for temperature error'),('Pressure','bar(g) for gauge pressures, bar for differences'),('Hold / off duration','seconds in raw tables; minutes on chart axes'),('V_m3, beta','m³, effective model parameters'),('CI95','Lower and upper endpoints; unbounded hold time is inf'),('H2 mass conversion',f'{H2_KG_PER_NM3:.12g} kg/Nm³; savings per start in grams'),('Normalised gas concentration','mol% for analyser peak'),('Strategy / run','Use group or run, strategy, year, seed, protocol, fold and target where available.'),('Uncertainty','Use reported frozen intervals. Interval polygons in plot sheets include repeated closing vertices.')],columns=['Quantity','Definition or units']).to_excel(writer,sheet_name='Units',index=False)
        for k in sources:
            frame=D[k]
            if k=='WIN10':
                frame=frame[frame.event_id.isin(_example_events(frame))][['session','event_id','t','p0_cat','p_cat_sys','PSEL_cat','P2_cat','sp_cat','T','TSEL']]
            frame.to_excel(writer,sheet_name=k,index=False)
        for k,arr in sv.plotrows.items():
            pd.DataFrame(arr,columns=['Axis','x axis / units','y axis / units','Series','Geometry','Point index','x','y','value or bar bounds']).to_excel(writer,sheet_name='Plot_'+k,index=False)
        for sh in writer.book.worksheets:
            from openpyxl.styles import Font,PatternFill
            from openpyxl.utils import get_column_letter
            sh.freeze_panes='B2';sh.auto_filter.ref=sh.dimensions
            for col in sh[1]:
                col.font=Font(bold=True,color='FFFFFF');col.fill=PatternFill('solid',fgColor='245265')
                sh.column_dimensions[get_column_letter(col.column)].width=min(65,max(14,len(str(col.value))+3))
        writer.book['Figure_index'].column_dimensions['D'].width=90
        writer.book['Sources'].column_dimensions['B'].width=86
    idx.to_csv(out/'Figure_audit.csv',index=False,encoding='utf-8-sig')
    # Conservative bounding rectangles also intersect for correctly separated rotated labels.
    # Keep the raw candidates separate from the signed-off visual dispositions.
    pd.DataFrame(sv.geometry,columns=['Figure','Text A','Text B']).to_csv(out/'geometry_candidates.csv',index=False)
    (out/'Captions.md').write_text('\n\n'.join('**Fig. '+k+'.** '+sv.captions.get(k,FIGURES[k][1])+ ' '+FIGURES[k][2] for k in FIGURES),encoding='utf-8')
    for kind,cols in [('main',2),('supplementary',2)]:
        paths=sorted((out/kind).glob('*.png'))
        thumb_w,thumb_h=1000,490
        can=Image.new('RGB',(2*thumb_w,((len(paths)+1)//2)*(thumb_h+46)),'white')
        dr=ImageDraw.Draw(can)
        try: font=ImageFont.truetype(matplotlib.font_manager.findfont('DejaVu Sans'),21)
        except OSError:font=ImageFont.load_default()
        for i,p in enumerate(paths):
            with Image.open(p) as im:
                im.thumbnail((thumb_w-28,thumb_h-14))
                x=(i%2)*thumb_w;y=(i//2)*(thumb_h+46)
                dr.text((x+12,y+4),p.stem.replace('_',' '),font=font,fill='#182d39')
                can.paste(im,(x+(thumb_w-im.width)//2,y+36+(thumb_h-im.height)//2))
        can.save(out/(kind+'_preview.png'))
    for kind,count in [('main',11),('supplementary',13)]:
        for ext in ['tif','png','pdf']:
            paths=list((out/kind).glob('*.'+ext));assert len(paths)==count
            if ext=='tif':
                for f in paths:
                    with Image.open(f) as im:
                        assert im.info['dpi']==(600,600);im.load()
    (out/'runtime.json').write_text(json.dumps({'Python':platform.python_version(),'matplotlib':matplotlib.__version__,'pandas':pd.__version__,'inputs':FROZEN},indent=2))

def main():
    import shutil
    import matplotlib.pyplot as plt
    from PIL import Image
    ap=argparse.ArgumentParser(description='Regenerate the S13-style manuscript package from frozen files.')
    ap.add_argument('--inputs',type=Path,default=Path(__file__).resolve().parent/'inputs')
    ap.add_argument('--output',type=Path,default=Path(__file__).resolve().parent/'publication')
    a=ap.parse_args()
    D,files=prepare(a.inputs)
    setup_style()
    for d in ('main','supplementary'):(a.output/d).mkdir(parents=True,exist_ok=True)
    for source,stem in [('Manuscript_framework.png','Fig01_framework'),('Process.tiff','Fig02_process_schematic')]:
        p=a.output/'main'/stem
        with Image.open(a.inputs/source) as im:
            im=im.convert('RGB')
            if source.endswith('.tiff'):
                shutil.copyfile(a.inputs/source,p.with_suffix('.tif'))
                raster=im
            else:
                width=round(180/25.4*600)
                raster=im.resize((width,round(width*im.height/im.width)),Image.Resampling.LANCZOS)
                raster.save(p.with_suffix('.tif'),compression='tiff_lzw',dpi=(600,600))
            raster.save(p.with_suffix('.png'),dpi=(600,600))
            f=plt.figure(figsize=(raster.width/600,raster.height/600))
            ax=f.add_axes((0,0,1,1));ax.imshow(im,interpolation='none');ax.set_axis_off()
            with plt.rc_context({'savefig.bbox':None}):f.savefig(p.with_suffix('.pdf'),dpi=600,pad_inches=0)
            plt.close(f)
    sv=PublicationSaver(a.output)
    for fn in [fig02_measured,fig03_gas_hybrid,fig04_pt,fig05_replay,fig06_wind,fig07_retention,fig08_hold_curve,fig09_law_robust,fig10_forecast,figS_all]:fn(D,sv)
    reports(a.output,D,files,sv)
    print('Verified 11 main and 13 supplementary figures in',a.output)
QA_NOTES={
'01':'Manuscript artwork preserved. Native image archived for comparison.',
'02':'Source TIFF preserved byte-for-byte, including embedded Fig. X placeholder.',
'03':'Four panels compared. Event legend and boxplot annotations checked.',
'04':'Three grouped-bar panels compared. Headroom added above rotated values.',
'05':'Six panels and both trajectory axes compared. Submodel keys reflowed.',
'06':'Three panels compared. Replay keys moved below scatter; ablation identified.',
'07':'Four panels compared. Wrapped wind labels and checked both operation axes.',
'08':'Two log-time panels compared. Both keys separated from residual observations.',
'09':'Three panels compared. Keys moved below curves to expose trajectories and bands.',
'10':'Three panels compared. Forest-label margins, uncertainty bars and legend inspected.',
'11':'Three panels compared. Paired effects, hit-rate title and ceiling intervals checked.',
'S01':'Three panels compared. Added clearance above the stacked event bars.',
'S02':'Both log-window panels checked. Effective-volume annotations offset from curves.',
'S03':'Both panels compared, including the negative R² and paired start counts.',
'S04':'Scatter, histogram and current threshold checked against original layout.',
'S05':'Seven original scenario rows and compact colour-bar label checked.',
'S06':'Six bootstrap panels compared, including log-time transform and point estimates.',
'S07':'Three grouped-bar panels compared. Legend clearance increased.',
'S08':'Seven sensitivity curves, markers, shading and legend compared.',
'S09':'Six exposure curves and evidence-window keys compared.',
'S10':'Both grouped-bar panels, policy order and units checked.',
'S11':'Three original policy panels and nine strategy labels compared.',
'S12':'Eight-by-six matrix, diverging magnitudes, labels and colour-bar ticks checked.',
'S13':'Three sources, year pairing, per-start units and legend compared.'}
if __name__=='__main__': main()
