#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
JULICH3_S1_RAW_TO_CLEAN.py — Julich_3, Step 1: raw public FEKKSS workbooks -> FEKKSS_CLEAN_V2
Version 2.2.0

WHAT THIS SCRIPT DOES (beginner summary)
  1. Verifies that the copied public raw release is complete and unchanged (SHA-256 of every file).
  2. Removes only byte-identical duplicate workbooks (recorded in DUPLICATE_GROUPS.csv).
  3. Reads every measurement workbook read-only (header rows found automatically) and records every column.
  4. Maps measured signals by their German labels, checks units, and converts to physical units.
  5. Verifies current-density scale against the independent current channel (I / 300 cm2).
  6. Decides gas-flow units per workbook with a Faraday order-of-magnitude check (recorded, never silent).
  7. Builds exposure clocks per stack over ALL campaigns, including start-up/shut-down tests:
     logged time, current-on time, charge throughput, number of starts, time above 2 A/cm2.
  8. Adds row-level quality flags. NO ROW IS DELETED, NO VALUE IS IMPUTED.
  9. Writes three parquet tables (stack rows, system rows, cell voltages), reports, figures and a review ZIP.

WHAT THIS SCRIPT DOES NOT DO
  - No model training, no train/validation/test split (that is Step 2).
  - No degradation, Health Index, SOH or RUL values.
  - It never modifies, moves or deletes the raw files.

Scientific status of derived quantities
  - Exposure clocks are OBSERVED lower bounds: plant operation that was not logged cannot be counted.
  - Pressure gauge/absolute basis is NOT verified; H2 sensor '%' semantics (vol-% or %LEL) NOT verified.
  - The Faraday gas-unit check identifies an order-of-magnitude unit (x1 vs x0.06), it is NOT a Faradaic efficiency.
  - Active area 300 cm2 and 27 cells per stack are configuration assumptions (published system description).
"""
from __future__ import annotations

import argparse, datetime as dt, hashlib, json, os, platform, re, shutil, sys, time, traceback, zipfile
from pathlib import Path

VERSION = "2.2.0"
RELEASE_NAME = "FEKKSS_CLEAN_V2"

# =============================================================================
# 1. CENTRAL CONFIGURATION (any change -> new configuration hash -> new release folder)
# =============================================================================
CONFIG = {
    "raw_dir_name": "FEKKSS_RAW",
    "out_dir_name": "FEKKSS_CLEAN_V2",
    "zip_name": "FEKKSS_CLEAN_V2_REVIEW.zip",
    # SHA-256 of the sorted list of the 264 per-file SHA-256 values of the public release
    # (computed from FEKKSS_DATA_INVENTORY_AUDIT v1.0.0, 2026-11-10). Path-independent.
    "expected_release_fingerprint": "945d0a0aefb29071129002cfecdcd3aafed6807c9c147cc564301351ad2bc13f",
    "expected_file_count": 264,
    "measurement_ext": [".xlsx", ".xlsm"],
    "legacy_ext": [".xls"],
    "header_search_rows": 80,
    "n_cells_per_stack": 27,
    "active_area_cm2": 300.0,
    "faraday_C_per_mol": 96485.33212,
    "molar_volume_stp_m3_per_mol": 0.022414,          # 0 degC, 1 atm (reference conditions of meters NOT verified)
    "j_scale_candidates": [0.001, 1.0, 1000.0],
    "j_scale_min_current_A": 15.0,
    "j_scale_tolerance": 0.05,
    "gas_unit_factor_to_m3h": {"m³/h": 1.0, "m3/h": 1.0, "l/min": 0.06},
    "gas_unit_check_min_total_current_A": 180.0,       # both stacks together; ~0.3 A/cm2 each
    "gas_unit_check_min_rows": 60,
    "gas_unit_ratio_band": [0.7, 1.3],
    "gap_limit_s": 60.0,                               # larger time steps are not counted as exposure
    "on_threshold_A_cm2": 0.05,
    "load_threshold_A_cm2": 0.15,                      # 5 % of rated 3 A/cm2 (paper's lower model limit)
    "debounce_min_state_s": 30.0,
    "high_current_A_cm2": 2.0,
    "cell_valid_range_V": [0.5, 3.5],
    "cell_mean_mismatch_mV": 20.0,
    "j_I_mismatch_rel": 0.05,
    "u_on_range_V": [1.2, 2.6],
    "T_range_C": [0.0, 100.0],
    "u_stack_mismatch_V": 0.5,                         # |U_stack - 27 x mean cell voltage|
    "clock_deviation_s": 5.0,                          # row clock vs start+elapsed, after removing the median offset
    "elapsed_h_mismatch_s": 2.0,
    "gas_qc": {"dropout_fraction": 0.1, "dropout_min_j_each_A_cm2": 0.15, "excess_factor": 1.5,
               "ratio_band": [1.5, 3.0], "h2o2_alarm_info_molpct": 2.0},
}
EXTRACT_VERSION = "X2.1.0"     # change only when the workbook extraction logic changes

# ----------------------------- signal dictionary -----------------------------
STACK_ROLES = {   # role -> regex on normalised label ({s} = stack number)
    "j_raw": r"^stromdichte stack {s}$",
    "j_set_raw": r"^sollwert stromdichte stack {s}$",
    "I_A": r"^strom stack {s}$",
    "u_mean_V": r"^mittlere zellspannung stack {s}$",
    "T_anode_out_C": r"^temperatur anodenaustritt stack {s}$",
    "T_stack_C": r"^stacktemperatur {s}$",
    "p_anode_bar": r"^druck anode stack {s}$",
    "p_cathode_bar": r"^druck kathode stack {s}$",
    "flow_anode_lpm": r"^volumenstrom anode stack {s}$",
    "flow_cathode_lpm": r"^volumenstrom kathode stack {s}$",
    "flow_anode_share_lpm": r"^volumenstrom anode stack {s}$",
    "flow_cathode_share_lpm": r"^volumenstrom kathode stack {s}$",
    "u_stack_V": r"^stackspannung stack {s}$",
}
SYSTEM_ROLES = {
    "elapsed_s": r"^zeit fortlaufend$",
    "elapsed_h": r"^zeit fortlaufend$",
    "row_date": r"^datum$",
    "row_clock": r"^uhrzeit$",
    "p_anode_sys_bar": r"^druck anode$",
    "p_cathode_sys_bar": r"^druck kathode$",
    "dp_anode_cathode_bar": r"^differenzdruck anode-kathode$",
    "cond_anode_uScm": r"^leitf(ae|ä|a)higkeit anode$",
    "cond_cathode_uScm": r"^leitf(ae|ä|a)higkeit kathode$",
    "h2_out_raw": r"^volumenstrom h2-auslass$",
    "o2_out_raw": r"^volumenstrom o2-auslass$",
    "h2_in_o2_molpct": r"^h2 in o2 zusatz$",
    "h2_sensor_anode_pct": r"^h2-sensor anode$",
    "h2_sensor_hood_pct": r"^h2-sensor ablufthaube$",
}
CELL_RE = r"^stack {s}\s*-\s*zellspannung\s*(\d+)$"
# Explicit rules when one label occurs in several columns (verified on the real workbooks, 2026-11-10):
#  - "Zeit fortlaufend" appears as column D [s] and column E [h]  -> select by unit.
#  - "Volumenstrom Anode/Kathode Stack n" appears twice: alias FIAS-xx = the stack's own flow meter (measured),
#    alias "V_..._(FIC11/Anzahl-Stacks)" = controller total divided by the number of stacks (computed share).
RESOLVERS = {
    "elapsed_s": ("unit", "s"), "elapsed_h": ("unit", "h"),
    "flow_anode_lpm": ("alias_prefix", "fias"), "flow_cathode_lpm": ("alias_prefix", "fias"),
    "flow_anode_share_lpm": ("alias_not_prefix", "fias"), "flow_cathode_share_lpm": ("alias_not_prefix", "fias"),
}
MAX_CELL_CHANNELS = 30
UNIT_RULES = {   # role-prefix -> accepted normalised units (first = canonical); variants accepted with note
    "elapsed_s": ["s"],
    "elapsed_h": ["h"],
    "row_date": ["jjjjmmdd", "yyyymmdd"],
    "row_clock": ["hh:mm:ss"],
    "p_anode_sys_bar": ["bar", "bar(g)", "barg", "bara"],
    "p_cathode_sys_bar": ["bar", "bar(g)", "barg", "bara"],
    "dp_anode_cathode_bar": ["bar"],
    "flow_anode_share_lpm": ["l/min"],
    "flow_cathode_share_lpm": ["l/min"],
    "u_stack_V": ["v"],
    "j_raw": ["ma/cm²", "ma/cm2", "a/cm²", "a/cm2"],
    "j_set_raw": ["ma/cm²", "ma/cm2", "a/cm²", "a/cm2"],
    "I_A": ["a"],
    "u_mean_V": ["v"],
    "T_anode_out_C": ["°c", "?c", "degc", "c"],
    "T_stack_C": ["°c", "?c", "degc", "c"],
    "p_anode_bar": ["bar", "bar(g)", "barg", "bara"],
    "p_cathode_bar": ["bar", "bar(g)", "barg", "bara"],
    "flow_anode_lpm": ["l/min"],
    "flow_cathode_lpm": ["l/min"],
    "cond_anode_uScm": ["us/cm", "?s/cm"],
    "cond_cathode_uScm": ["us/cm", "?s/cm"],
    "h2_out_raw": ["m³/h", "m3/h", "l/min"],
    "o2_out_raw": ["m³/h", "m3/h", "l/min"],
    "h2_in_o2_molpct": ["mol-%", "mol%", "vol-%", "vol%", "%"],
    "h2_sensor_anode_pct": ["%", "%ueg", "%lel"],
    "h2_sensor_hood_pct": ["%", "%ueg", "%lel"],
    "cell": ["v"],
}
CAMPAIGN_KEYWORDS = ["startup", "start-up", "heating", "heat-up", "temperature", "pressure", "wind", "pv",
                     "phoebus", "step", "ramp", "dynamic", "emergency", "no_current", "no current", "manual",
                     "cold", "polar", "kennlinie", "profile", "turn-off", "abort", "pid"]

# =============================================================================
# 2. GENERAL UTILITIES
# =============================================================================
def now_utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def log(msg):
    print(f"[{dt.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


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


def write_json(path: Path, obj):
    tmp = Path(str(path) + ".tmp")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, default=str, ensure_ascii=False)
    os.replace(tmp, path)


def write_csv(df, path: Path):
    tmp = Path(str(path) + ".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def config_hash() -> str:
    return sha256_text(json.dumps({"config": CONFIG, "extract": EXTRACT_VERSION, "version": VERSION},
                                  sort_keys=True))


def norm_label(x) -> str:
    if x is None:
        return ""
    s = str(x).replace("\xa0", " ").replace("–", "-").replace("—", "-").strip().lower()
    return re.sub(r"\s+", " ", s)


def norm_unit(x) -> str:
    if x is None:
        return ""
    s = str(x).strip().lower().replace("[", "").replace("]", "").replace(" ", "")
    return s.replace("µ", "u").replace("μ", "u")


DATE_RE = re.compile(r"(20\d{2})[-_.](0[1-9]|1[0-2])[-_.]([0-2]\d|3[01])")


def date_from_name(name: str):
    m = DATE_RE.search(name)
    return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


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
        self.path, self.force, self.fd = path, force, None

    def __enter__(self):
        if self.path.exists() and self.force:
            self.path.unlink()
        try:
            self.fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(self.fd, f"pid={os.getpid()} started={now_utc()}".encode())
        except FileExistsError:
            raise SystemExit(f"Another run seems active (lock file {self.path}). If no run is active, "
                             f"rerun with --force-unlock.")
        return self

    def __exit__(self, *a):
        try:
            if self.fd is not None:
                os.close(self.fd)
            if self.path.exists():
                self.path.unlink()
        except Exception:
            pass


# =============================================================================
# 3. SOURCE VERIFICATION AND DEDUPLICATION
# =============================================================================
def inventory_sources(raw: Path, expected_fp: str | None, expected_n: int | None):
    import pandas as pd
    files = walk_files(raw)
    rows = []
    for i, p in enumerate(files, 1):
        rp = rel(p, raw)
        rows.append({"rel_path": rp, "name": p.name, "ext": p.suffix.lower(),
                     "bytes": os.stat(long_path(p)).st_size, "sha256": sha256_file(p),
                     "date_in_name": str(date_from_name(p.name) or ""),
                     "is_longpath_copy": "/_LONGPATH/" in "/" + rp})
        if i % 50 == 0:
            log(f"  hashed {i}/{len(files)} files")
    inv = pd.DataFrame(rows)
    fp = sha256_text("\n".join(sorted(inv["sha256"]))) if len(inv) else ""
    check = {"files_found": int(len(inv)), "release_fingerprint": fp,
             "expected_fingerprint": expected_fp, "expected_files": expected_n,
             "fingerprint_match": (expected_fp is None) or (fp == expected_fp),
             "count_match": (expected_n is None) or (len(inv) == expected_n)}
    return inv, check


def deduplicate(inv):
    """Exact (byte-identical) duplicates only. Keeper = non-_LONGPATH copy, then shortest path."""
    meas = inv[inv["ext"].isin(CONFIG["measurement_ext"])].copy()
    meas["_k"] = meas["is_longpath_copy"].astype(int) * 10_000 + meas["rel_path"].str.len()
    meas = meas.sort_values(["sha256", "_k", "rel_path"])
    groups, keepers = [], []
    for sha, g in meas.groupby("sha256", sort=True):
        keepers.append(g.iloc[0]["rel_path"])
        if len(g) > 1:
            for _, r in g.iloc[1:].iterrows():
                groups.append({"sha256": sha, "kept": g.iloc[0]["rel_path"], "duplicate_not_processed": r["rel_path"]})
    # same basename, different bytes -> both processed, but reported
    collisions = []
    for name, g in meas.drop_duplicates("sha256").groupby("name"):
        if len(g) > 1:
            collisions += [{"name": name, "rel_path": r, "note": "same basename, different bytes; both processed"}
                           for r in g["rel_path"]]
    return sorted(keepers), groups, collisions


# =============================================================================
# 4. WORKBOOK READING (read-only)
# =============================================================================
def _next_value(row, idx):
    for v in row[idx + 1: idx + 6]:
        if v is not None and str(v).strip() != "":
            return v
    return None


def _parse_time(v):
    if v is None:
        return None
    if isinstance(v, dt.datetime):
        return v.time()
    if isinstance(v, dt.time):
        return v
    if isinstance(v, (int, float)) and 0 <= float(v) < 1:
        sec = int(round(float(v) * 86400))
        return dt.time(sec // 3600 % 24, sec // 60 % 60, sec % 60)
    m = re.match(r"^\s*(\d{1,2}):(\d{2})(?::(\d{2}))?", str(v))
    if m:
        return dt.time(int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
    return None


def _parse_date(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if v is None:
        return None
    m = DATE_RE.search(str(v))
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.match(r"^\s*(\d{1,2})\.(\d{1,2})\.(\d{4})", str(v))
    if m:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return None


def _resolve(base_role, hits, aliases, units):
    """Apply an explicit, documented rule when a label occurs in several columns.
    Returns (col_index or None, status)."""
    rule = RESOLVERS.get(base_role)
    if rule is None:
        if len(hits) == 1:
            return hits[0], "FOUND"
        return None, ("MISSING" if not hits else f"AMBIGUOUS_{len(hits)}_NOT_USED")
    kind, val = rule
    if kind == "unit":
        cand = [j for j in hits if units.get(j, "") == val]
    elif kind == "alias_prefix":
        cand = [j for j in hits if aliases.get(j, "").startswith(val)]
    else:
        cand = [j for j in hits if not aliases.get(j, "").startswith(val)]
    if not hits:
        return None, "MISSING"
    if len(cand) == 1:
        return cand[0], ("FOUND" if len(hits) == 1 else f"FOUND_RESOLVED_{kind.upper()}_{val}")
    if len(cand) > 1:   # same label AND same rule match: leftmost column (layout of all other workbooks)
        return min(cand), f"FOUND_RESOLVED_{kind.upper()}_{val}_LEFTMOST_OF_{len(cand)}"
    return None, f"NO_CANDIDATE_MATCHES_RULE_{kind.upper()}_{val}"


def _date_to_int(v):
    """Row date -> yyyymmdd as float (NaN if not parseable)."""
    d = _parse_date(v)
    if d is not None:
        return float(d.year * 10000 + d.month * 100 + d.day)
    try:
        x = int(float(v))
        if 19000101 <= x <= 21001231:
            return float(x)
    except Exception:
        pass
    return float("nan")


def _clock_to_s(v):
    """Row clock time -> seconds since midnight (NaN if not parseable)."""
    if isinstance(v, dt.timedelta):
        return v.total_seconds() % 86400
    if isinstance(v, (dt.datetime, dt.time)):
        t = v.time() if isinstance(v, dt.datetime) else v
        return t.hour * 3600 + t.minute * 60 + t.second + t.microsecond / 1e6
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= float(v) < 1:
        return float(v) * 86400
    m = re.match(r"^\s*(\d{1,2}):(\d{2}):(\d{2}(?:\.\d+)?)", str(v)) if v is not None else None
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return float("nan")


def map_roles(labels: dict, aliases: dict | None = None, units: dict | None = None):
    """labels/aliases/units: col_index -> normalised text. Returns role -> col_index and role -> status."""
    aliases, units = aliases or {}, units or {}
    mapping, status = {}, {}

    def find(pattern):
        rx = re.compile(pattern)
        return [j for j, t in labels.items() if t and rx.match(t)]

    for role, pat in SYSTEM_ROLES.items():
        mapping[role], status[role] = _resolve(role, find(pat), aliases, units)
    for s in (1, 2):
        for role, pat in STACK_ROLES.items():
            key = f"{role}_{s}"
            mapping[key], status[key] = _resolve(role, find(pat.format(s=s)), aliases, units)
        rx = re.compile(CELL_RE.format(s=s))
        seen = {}
        for j, t in labels.items():
            m = rx.match(t or "")
            if m:
                seen.setdefault(int(m.group(1)), []).append(j)
        for k in range(1, MAX_CELL_CHANNELS + 1):
            key = f"cell_{s}_{k:02d}"
            h = seen.get(k, [])
            mapping[key] = h[0] if len(h) == 1 else None
            status[key] = "FOUND" if len(h) == 1 else ("MISSING" if not h else f"AMBIGUOUS_{len(h)}_NOT_USED")
    return mapping, status


def unit_status(role: str, unit_norm: str):
    base = "cell" if role.startswith("cell_") else re.sub(r"_[12]$", "", role)
    accepted = UNIT_RULES.get(base, [])
    if not unit_norm:
        return "MISSING_UNIT"
    if unit_norm in accepted:
        return "EXPECTED" if unit_norm == accepted[0] else "ACCEPTED_VARIANT"
    return "UNEXPECTED"


def read_workbook(path: Path):
    """Read every measurement sheet of one workbook. Returns list of parts (dict with meta + raw frame)."""
    import numpy as np, pandas as pd, openpyxl
    from openpyxl.utils import get_column_letter
    from operator import itemgetter
    parts, notes = [], []
    wb = openpyxl.load_workbook(long_path(path), read_only=True, data_only=True)
    try:
        for si, ws in enumerate(wb.worksheets):
            head = [list(r) for r in ws.iter_rows(min_row=1, max_row=CONFIG["header_search_rows"], values_only=True)]
            label_row = None
            for ri, r in enumerate(head):
                if any(norm_label(v) == "zeit fortlaufend" for v in r):
                    label_row = ri
                    break
            if label_row is None:
                notes.append({"sheet_index": si, "sheet": ws.title, "status": "NO_MEASUREMENT_HEADER"})
                continue
            labels_raw = head[label_row]
            aliases = head[label_row + 1] if label_row + 1 < len(head) else []
            units = head[label_row + 2] if label_row + 2 < len(head) else []
            labels = {j: norm_label(v) for j, v in enumerate(labels_raw) if v is not None}
            alias_n = {j: norm_label(v) for j, v in enumerate(aliases) if v is not None}
            unit_n = {j: norm_unit(v) for j, v in enumerate(units) if v is not None}
            # metadata above the header
            meta = {"start_date_meta": None, "start_time_meta": None, "program": None, "stack_id": None}
            meta_text = []
            for r in head[:label_row]:
                meta_text.append(" | ".join(str(v) for v in r if v is not None)[:400])
                for j, v in enumerate(r):
                    t = norm_label(v)
                    if t.startswith("datum messungsbeginn") and meta["start_date_meta"] is None:
                        meta["start_date_meta"] = _parse_date(_next_value(r, j))
                    elif t.startswith("zeit messungsbeginn") and meta["start_time_meta"] is None:
                        meta["start_time_meta"] = _parse_time(_next_value(r, j))
                    elif t.startswith("messprogramm") and meta["program"] is None:
                        nv = _next_value(r, j)
                        meta["program"] = None if nv is None else str(nv)[:200]
                    elif t.startswith("kennung des stack") and meta["stack_id"] is None:
                        nv = _next_value(r, j)
                        meta["stack_id"] = None if nv is None else str(nv)[:200]
            coldict = []
            for j, v in enumerate(labels_raw):
                if v is None and (j >= len(aliases) or aliases[j] is None):
                    continue
                coldict.append({"col_index": j, "col_letter": get_column_letter(j + 1),
                                "label": None if v is None else str(v),
                                "alias": None if j >= len(aliases) or aliases[j] is None else str(aliases[j]),
                                "unit": None if j >= len(units) or units[j] is None else str(units[j])})
            mapping, mstatus = map_roles(labels, alias_n, unit_n)
            role_rows = []
            for role, j in mapping.items():
                u = None if j is None or j >= len(units) else units[j]
                role_rows.append({"role": role, "status": mstatus[role],
                                  "col_letter": None if j is None else get_column_letter(j + 1),
                                  "label": None if j is None else labels_raw[j],
                                  "alias": None if j is None or j >= len(aliases) else aliases[j],
                                  "unit_raw": u, "unit_norm": norm_unit(u),
                                  "unit_status": None if j is None else unit_status(role, norm_unit(u))})
            used = {r: j for r, j in mapping.items() if j is not None}
            data_start = label_row + 4      # 1-based Excel row of first data row
            keys = list(used.keys())
            idxs = [used[k] for k in keys]
            maxidx = max(idxs) if idxs else 0
            getter = itemgetter(*idxs) if len(idxs) > 1 else (lambda r, _i=idxs[0]: (r[_i],))
            vals, excel_rows, blank = [], [], 0
            for n, r in enumerate(ws.iter_rows(min_row=data_start, values_only=True)):
                if len(r) <= maxidx:
                    r = tuple(r) + (None,) * (maxidx + 1 - len(r))
                t = getter(r)
                if all(v is None or (isinstance(v, str) and v.strip() == "") for v in t):
                    blank += 1
                    continue
                vals.append(t)
                excel_rows.append(data_start + n)
            raw = pd.DataFrame(vals, columns=keys) if vals else pd.DataFrame(columns=keys)
            nonnum = {}
            frame = {"excel_row": np.asarray(excel_rows, dtype=np.int64)}
            for k in keys:
                col = raw[k]
                present = col.notna() & ~col.astype(str).str.strip().isin(["", "None"])
                if k == "row_date":
                    num = pd.Series([_date_to_int(v) for v in col], dtype="float64")
                elif k == "row_clock":
                    num = pd.Series([_clock_to_s(v) for v in col], dtype="float64")
                else:
                    num = pd.to_numeric(col, errors="coerce")
                bad = int((present & num.isna()).sum())
                if bad:
                    nonnum[k] = bad
                frame[k] = num.to_numpy(dtype=np.float32 if k.startswith("cell_") else np.float64)
            for k in mapping:
                if k not in frame:
                    frame[k] = np.full(len(excel_rows), np.nan,
                                       dtype=np.float32 if k.startswith("cell_") else np.float64)
            parts.append({"sheet_index": si, "sheet": ws.title, "label_row_excel": label_row + 1,
                          "data_start_row_excel": data_start, "rows": len(excel_rows),
                          "blank_rows_skipped": blank, "meta": meta, "meta_text": meta_text,
                          "column_dictionary": coldict, "role_mapping": role_rows,
                          "nonnumeric_cells": nonnum, "frame": pd.DataFrame(frame)})
    finally:
        wb.close()
    return parts, notes


def extract_all(raw: Path, keepers, inv, work: Path):
    """Phase A: one checkpoint per (file sha, sheet). Compatible checkpoints are reused."""
    import pandas as pd
    work.mkdir(parents=True, exist_ok=True)
    key = sha256_text(EXTRACT_VERSION + json.dumps({k: CONFIG[k] for k in ("header_search_rows",)}))[:10]
    sha_of = dict(zip(inv["rel_path"], inv["sha256"]))
    registry, notes_all = [], []
    for i, rp in enumerate(keepers, 1):
        sha = sha_of[rp]
        done = work / f"{sha[:16]}_{key}.json"
        if done.is_file():
            meta = json.loads(done.read_text(encoding="utf-8"))
            if meta.get("source_sha256") == sha and meta.get("extract_key") == key and \
               all((work / p["frame_file"]).is_file() for p in meta["parts"]):
                registry.append(meta)
                notes_all += meta.get("notes", [])
                continue
        t0 = time.time()
        try:
            parts, notes = read_workbook(raw / rp)
            status = "OK" if parts else "NO_MEASUREMENT_SHEET"
        except Exception as e:
            parts, notes, status = [], [{"status": "READ_ERROR", "error": repr(e)[:500]}], "READ_ERROR"
        meta = {"source_rel_path": rp, "source_sha256": sha, "extract_key": key, "extract_version": EXTRACT_VERSION,
                "status": status, "notes": [dict(n, rel_path=rp) for n in notes], "parts": []}
        for p in parts:
            ff = f"{sha[:16]}_{key}_S{p['sheet_index']}.parquet"
            p["frame"].to_parquet(work / ff, index=False)
            pm = {k: v for k, v in p.items() if k != "frame"}
            pm["frame_file"] = ff
            pm["part_id"] = f"{sha[:12]}_S{p['sheet_index']}"
            pm["meta"] = {k: (None if v is None else str(v)) for k, v in p["meta"].items()}
            meta["parts"].append(pm)
        write_json(done, meta)
        registry.append(meta)
        notes_all += meta["notes"]
        log(f"  [{i}/{len(keepers)}] {Path(rp).name}: {status}, rows="
            f"{sum(p['rows'] for p in meta['parts'])}, {time.time() - t0:.1f}s")
    return registry, notes_all


# =============================================================================
# 5. UNIT DECISIONS (per part)
# =============================================================================
def decide_j_scale(j_raw, I):
    import numpy as np
    A = CONFIG["active_area_cm2"]
    m = np.isfinite(j_raw) & np.isfinite(I) & (I > CONFIG["j_scale_min_current_A"])
    if m.sum() < 10:
        return None, "UNDETERMINED_TOO_FEW_LOADED_ROWS", {}
    errs = {}
    for s in CONFIG["j_scale_candidates"]:
        errs[str(s)] = float(np.median(np.abs(j_raw[m] * s / (I[m] / A) - 1.0)))
    best = min(errs, key=errs.get)
    if errs[best] <= CONFIG["j_scale_tolerance"]:
        return float(best), "VERIFIED_BY_CURRENT_OVER_AREA", errs
    return None, "UNDETERMINED_NO_SCALE_MATCHES", errs


def ideal_flows_m3h(I1, I2):
    import numpy as np
    c = CONFIG
    Itot = np.where(np.isfinite(I1), np.clip(I1, 0, None), np.nan) + np.where(np.isfinite(I2), np.clip(I2, 0, None), np.nan)
    n_h2 = c["n_cells_per_stack"] * Itot / (2.0 * c["faraday_C_per_mol"])            # mol/s, both stacks
    h2 = n_h2 * c["molar_volume_stp_m3_per_mol"] * 3600.0
    return h2, h2 / 2.0, Itot


def decide_gas_unit(raw, ideal, Itot, unit_norm):
    import numpy as np
    c = CONFIG
    factors = c["gas_unit_factor_to_m3h"]
    rec = factors.get(unit_norm)
    m = np.isfinite(raw) & np.isfinite(ideal) & (Itot >= c["gas_unit_check_min_total_current_A"]) & (ideal > 0)
    out = {"unit_recorded": unit_norm, "eligible_rows": int(m.sum())}
    if rec is None:
        out.update(status="UNIT_NOT_RECOGNISED", factor=None)
        return out
    if m.sum() < c["gas_unit_check_min_rows"]:
        out.update(status="UNDETERMINED_INSUFFICIENT_LOAD", factor=None)
        return out
    lo, hi = c["gas_unit_ratio_band"]
    med_rec = float(np.median(raw[m] * rec / ideal[m]))
    alt = 0.06 if rec == 1.0 else 1.0
    med_alt = float(np.median(raw[m] * alt / ideal[m]))
    out.update(median_ratio_recorded_unit=med_rec, median_ratio_alternative_unit=med_alt)
    if lo <= med_rec <= hi:
        out.update(status="RECORDED_UNIT_FARADAY_CONSISTENT", factor=rec)
    elif lo <= med_alt <= hi:
        out.update(status="LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT", factor=alt)
    else:
        out.update(status="UNDETERMINED_NEITHER_UNIT_CONSISTENT", factor=None)
    return out


# =============================================================================
# 6. EXPOSURE CLOCKS (per stack, chronological over ALL campaigns)
# =============================================================================
def debounce(on, t_s, min_state):
    """Merge state runs shorter than min_state seconds into the previous state (first run kept)."""
    import numpy as np
    on = on.copy()
    if len(on) == 0:
        return on
    change = np.flatnonzero(np.diff(on.astype(np.int8)) != 0) + 1
    starts = np.r_[0, change]
    ends = np.r_[change, len(on)]
    prev_state = None
    for a, b in zip(starts, ends):
        dur = float(t_s[b - 1] - t_s[a]) if b - 1 > a else 0.0
        if prev_state is not None and dur < min_state:
            on[a:b] = prev_state
        prev_state = bool(on[b - 1])
    return on


def exposure_for_stack(t_abs_s, j, order_keys):
    """t_abs_s: absolute seconds; j in A/cm2. Returns dict of arrays in ORIGINAL order."""
    import numpy as np
    c = CONFIG
    order = np.lexsort(tuple(order_keys[::-1]) + (t_abs_s,))   # primary key: absolute time
    t = t_abs_s[order]
    jj = j[order]
    dt_s = np.r_[0.0, np.diff(t)]
    nonincreasing = np.r_[False, dt_s[1:] <= 0]
    gap = dt_s > c["gap_limit_s"]
    dt_ok = np.where(nonincreasing | gap | ~np.isfinite(dt_s), 0.0, dt_s)
    on_raw = np.isfinite(jj) & (jj >= c["on_threshold_A_cm2"])
    on = debounce(on_raw, t, c["debounce_min_state_s"])
    on_prev = np.r_[False, on[:-1]]
    j_prev = np.r_[0.0, np.where(np.isfinite(jj[:-1]), np.clip(jj[:-1], 0, None), 0.0)]
    hi_prev = np.r_[False, (np.isfinite(jj[:-1]) & (jj[:-1] >= c["high_current_A_cm2"]))]
    load = debounce(np.isfinite(jj) & (jj >= c["load_threshold_A_cm2"]), t, c["debounce_min_state_s"])
    load_prev = np.r_[False, load[:-1]]
    start_evt = on & ~on_prev
    stop_evt = ~on & on_prev
    logged_h = np.cumsum(dt_ok) / 3600.0
    on_h = np.cumsum(dt_ok * on_prev) / 3600.0
    load_h = np.cumsum(dt_ok * load_prev) / 3600.0
    charge = np.cumsum(dt_ok * j_prev) / 3600.0
    high_h = np.cumsum(dt_ok * hi_prev) / 3600.0
    starts = np.cumsum(start_evt)
    # seconds since last state change (debounced), gaps reset nothing (conservative: elapsed absolute time)
    last_change = np.maximum.accumulate(np.where(start_evt | stop_evt | (np.arange(len(t)) == 0), t, -np.inf))
    since_change = t - last_change
    res = {"logged_h": logged_h, "on_h": on_h, "load_h_015": load_h, "charge_Ah_cm2": charge, "high_current_h": high_h,
           "starts_cum": starts.astype(np.int64), "is_on": on, "start_event": start_evt, "stop_event": stop_evt,
           "s_since_state_change": since_change, "f_time_nonincreasing": nonincreasing, "f_gap_before": gap}
    inv = np.empty_like(order)
    inv[order] = np.arange(len(order))
    return {k: v[inv] for k, v in res.items()}


# =============================================================================
# 7. BUILD
# =============================================================================
STACK_COLS = ["part_id", "source_sha256", "rel_path", "sheet", "excel_row", "stack", "date", "abs_time",
              "elapsed_s", "campaign", "campaign_tags", "j_Acm2", "j_set_Acm2", "I_A", "u_cell_mV",
              "cell_n_valid", "cell_mean_mV", "cell_min_mV", "cell_max_mV", "cell_spread_mV", "cell_std_mV",
              "T_anode_out_C", "T_stack_C", "p_anode_bar", "p_cathode_bar", "flow_anode_lpm", "flow_cathode_lpm",
              "flow_anode_share_lpm", "flow_cathode_share_lpm", "u_stack_V", "logged_h", "on_h", "load_h_015", "charge_Ah_cm2", "high_current_h", "starts_cum",
              "s_since_state_change",
              "is_on", "start_event", "stop_event", "part_has_onoff_event",
              "f_time_nonincreasing", "f_gap_before", "f_j_unverified", "f_j_I_mismatch",
              "f_u_missing", "f_u_out_of_range_on", "f_cell_count_not_expected", "f_cell_mean_mismatch",
              "f_T_out_of_range", "f_p_negative", "f_u_stack_mismatch", "f_time_of_day_unknown", "f_date_conflict"]
SYSTEM_COLS = ["part_id", "source_sha256", "rel_path", "sheet", "excel_row", "date", "abs_time", "elapsed_s",
               "campaign", "j1_Acm2", "j2_Acm2", "I1_A", "I2_A", "ideal_h2_m3h", "ideal_o2_m3h",
               "h2_out_raw", "o2_out_raw", "h2_out_m3h", "o2_out_m3h", "h2_unit_status", "o2_unit_status",
               "h2_in_o2_molpct", "h2_sensor_anode_pct", "h2_sensor_hood_pct", "cond_anode_uScm",
               "cond_cathode_uScm", "p_anode1_bar", "p_cathode1_bar", "p_anode2_bar", "p_cathode2_bar",
               "p_anode_sys_bar", "p_cathode_sys_bar", "dp_anode_cathode_bar", "clock_abs_time", "clock_offset_s",
               "f_clock_offset_deviates", "f_elapsed_h_mismatch",
               "f_h2_dropout", "f_h2_zero_while_current", "f_h2_excess", "f_o2_dropout", "f_o2_zero_while_current",
               "f_o2_excess", "f_h2_o2_ratio_out_of_band", "f_h2o2_missing", "f_h2o2_negative",
               "f_h2o2_at_or_above_info_level", "f_time_of_day_unknown", "f_date_conflict"]


def campaign_of(rp: str):
    p = Path(rp)
    parent = p.parent.name
    name = parent if not re.fullmatch(r"[0-9a-f]{12}", parent) else p.stem
    low = name.lower()
    tags = sorted({k.replace(" ", "_") for k in CAMPAIGN_KEYWORDS if k in low})
    return name, ";".join(tags)


def build(root: Path, raw: Path, out: Path, expected_fp, expected_n, args):
    import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
    t_start = time.time()
    chash = config_hash()
    release = out / f"RELEASE_{chash[:12]}"
    reports = out / "REPORTS"
    work = out / "WORK" / "EXTRACT"
    if (release / "RELEASE_COMPLETE.json").is_file() and not args.verify_only:
        log("Release already complete for this configuration -> verifying output hashes only.")
        return verify_release(release)
    if args.verify_only:
        return verify_release(release)
    for d in (release, reports, work):
        d.mkdir(parents=True, exist_ok=True)

    # ---- A. sources ----
    log("[1/7] Verifying raw release (SHA-256 of every file) ...")
    inv, check = inventory_sources(raw, expected_fp, expected_n)
    write_csv(inv, reports / "SOURCE_INVENTORY.csv")
    write_json(reports / "SOURCE_RELEASE_CHECK.json", check)
    if not (check["fingerprint_match"] and check["count_match"]):
        raise SystemExit(f"STOP: raw release does not match the expected public release: {check}")
    keepers, dup_groups, collisions = deduplicate(inv)
    write_csv(pd.DataFrame(dup_groups, columns=["sha256", "kept", "duplicate_not_processed"]),
              reports / "DUPLICATE_GROUPS.csv")
    write_csv(pd.DataFrame(collisions, columns=["name", "rel_path", "note"]), reports / "BASENAME_COLLISIONS.csv")
    nonmeas = inv[~inv["ext"].isin(CONFIG["measurement_ext"])][["rel_path", "ext", "bytes", "sha256", "date_in_name"]]
    nonmeas = nonmeas.assign(role=np.where(nonmeas["rel_path"].str.lower().str.contains("setpoint"),
                                           "SETPOINT_PROFILE_NOT_A_MEASUREMENT", "OTHER_NOT_PROCESSED"))
    write_csv(nonmeas, reports / "NONMEASUREMENT_FILES.csv")
    log(f"  files={len(inv)}, measurement workbooks={len(keepers)} after removing {len(dup_groups)} exact duplicates")

    # ---- B. extraction ----
    log("[2/7] Reading workbooks read-only (checkpointed; resumable) ...")
    registry, notes = extract_all(raw, keepers, inv, work)
    write_csv(pd.DataFrame(notes) if notes else pd.DataFrame(columns=["rel_path", "status"]),
              reports / "WORKBOOK_NOTES.csv")

    # ---- C. part register, dictionaries, unit decisions ----
    log("[3/7] Column dictionary, role mapping and unit decisions ...")
    parts, coldict, rolemap, unitdec = [], [], [], []
    for meta in registry:
        for p in meta["parts"]:
            rp = meta["source_rel_path"]
            d_name = date_from_name(Path(rp).name)
            d_meta = _parse_date(p["meta"]["start_date_meta"]) if p["meta"]["start_date_meta"] else None
            t_meta = _parse_time(p["meta"]["start_time_meta"]) if p["meta"]["start_time_meta"] else None
            date_used = d_name or d_meta
            conflict = bool(d_name and d_meta and d_name != d_meta)
            camp, tags = campaign_of(rp)
            parts.append({"part_id": p["part_id"], "rel_path": rp, "source_sha256": meta["source_sha256"],
                          "sheet": p["sheet"], "sheet_index": p["sheet_index"], "frame_file": p["frame_file"],
                          "rows": p["rows"], "blank_rows_skipped": p["blank_rows_skipped"],
                          "label_row_excel": p["label_row_excel"], "date_name": str(d_name or ""),
                          "date_meta": str(d_meta or ""), "date_used": str(date_used or ""),
                          "date_conflict": conflict, "start_time_meta": str(t_meta or ""),
                          "time_of_day_known": t_meta is not None, "program": p["meta"]["program"],
                          "stack_id_meta": p["meta"]["stack_id"], "campaign": camp, "campaign_tags": tags,
                          "nonnumeric_cells": json.dumps(p["nonnumeric_cells"])})
            for c in p["column_dictionary"]:
                coldict.append({"part_id": p["part_id"], "rel_path": rp, **c})
            for r in p["role_mapping"]:
                rolemap.append({"part_id": p["part_id"], "rel_path": rp, **r})
    parts_df = pd.DataFrame(parts)
    if parts_df.empty:
        raise SystemExit("STOP: no measurement sheets were extracted.")
    parts_df = parts_df.sort_values(["date_used", "start_time_meta", "rel_path", "sheet_index"]).reset_index(drop=True)
    rolemap_df = pd.DataFrame(rolemap)
    write_csv(pd.DataFrame(coldict), reports / "COLUMN_DICTIONARY.csv")
    write_csv(rolemap_df, reports / "ROLE_MAPPING.csv")
    unit_ok = {(r["part_id"], r["role"]): r["unit_status"] in ("EXPECTED", "ACCEPTED_VARIANT")
               for r in rolemap if str(r["status"]).startswith("FOUND")}
    unit_norm = {(r["part_id"], r["role"]): r["unit_norm"] for r in rolemap if str(r["status"]).startswith("FOUND")}

    frames, nonfinite = {}, []
    cell_cols = [f"cell_{s}_{k:02d}" for s in (1, 2) for k in range(1, MAX_CELL_CHANNELS + 1)]
    for _, pr in parts_df.iterrows():
        import pyarrow.parquet as _pq
        names = _pq.ParquetFile(str(work / pr["frame_file"])).schema_arrow.names
        f = pd.read_parquet(work / pr["frame_file"], columns=[c_ for c_ in names if c_ not in cell_cols])
        for col_ in f.columns:   # +/-inf in a raw cell is not a measurement: set to NaN and report (never silent)
            if col_ != "excel_row" and f[col_].dtype.kind == "f":
                bad_ = np.isinf(f[col_].to_numpy())
                if bad_.any():
                    nonfinite.append({"part_id": pr["part_id"], "rel_path": pr["rel_path"], "role": col_,
                                      "rows_infinite_set_to_nan": int(bad_.sum()),
                                      "excel_rows_first10": ";".join(map(str, f.loc[bad_, "excel_row"].head(10)))})
                    f.loc[bad_, col_] = np.nan
        start = None
        if pr["date_used"]:
            d0 = dt.date.fromisoformat(pr["date_used"])
            t0 = _parse_time(pr["start_time_meta"]) if pr["start_time_meta"] else dt.time(0, 0, 0)
            start = dt.datetime.combine(d0, t0)
        el = f["elapsed_s"].to_numpy(dtype=float) if unit_ok.get((pr["part_id"], "elapsed_s")) else np.full(len(f), np.nan)
        f["_elapsed"] = el
        if start is not None:
            base = np.datetime64(start, "ms")
            f["_abs"] = base + (np.nan_to_num(el, nan=0.0) * 1000).astype("int64").astype("timedelta64[ms]")
            f.loc[~np.isfinite(el), "_abs"] = pd.NaT
        else:
            f["_abs"] = pd.NaT
        # independent row clock (Datum + Uhrzeit) vs metadata start + elapsed: timing evidence, not a correction
        f["_clock_abs"] = pd.NaT
        f["_clock_offset_s"] = np.nan
        if unit_ok.get((pr["part_id"], "row_date")) and unit_ok.get((pr["part_id"], "row_clock")):
            di, cs = f["row_date"].to_numpy(float), f["row_clock"].to_numpy(float)
            okc = np.isfinite(di) & np.isfinite(cs)
            if okc.any():
                ds = pd.to_datetime(pd.Series(np.where(okc, di, 19700101).astype(np.int64).astype(str)),
                                    format="%Y%m%d", errors="coerce").to_numpy("datetime64[ms]")
                ca = ds + (np.nan_to_num(cs) * 1000).astype("int64").astype("timedelta64[ms]")
                ca = np.where(okc, ca, np.datetime64("NaT"))
                f["_clock_abs"] = ca
                both = okc & f["_abs"].notna().to_numpy()
                off = np.full(len(f), np.nan)
                off[both] = (ca[both].astype("int64") - f["_abs"].to_numpy("datetime64[ms]")[both].astype("int64")) / 1000.0
                f["_clock_offset_s"] = off
        el_h = f["elapsed_h"].to_numpy(float) if unit_ok.get((pr["part_id"], "elapsed_h")) else np.full(len(f), np.nan)
        f["_elapsed_h_dev_s"] = np.abs(f["_elapsed"].to_numpy(float) - el_h * 3600.0)
        dec = {"part_id": pr["part_id"], "rel_path": pr["rel_path"]}
        for s in (1, 2):
            jr = f[f"j_raw_{s}"].to_numpy(float)
            I = f[f"I_A_{s}"].to_numpy(float) if unit_ok.get((pr["part_id"], f"I_A_{s}")) else np.full(len(f), np.nan)
            scale, st, errs = decide_j_scale(jr, I)
            if not unit_ok.get((pr["part_id"], f"j_raw_{s}"), False):
                scale, st = None, "UNIT_NOT_ACCEPTED"
            dec.update({f"j_scale_stack{s}": scale, f"j_status_stack{s}": st, f"j_scale_errors_stack{s}": json.dumps(errs)})
            f[f"_j{s}"] = jr * scale if scale is not None else np.nan
            f[f"_jset{s}"] = f[f"j_set_raw_{s}"].to_numpy(float) * scale if scale is not None else np.nan
            f[f"_I{s}"] = I
        h2i, o2i, Itot = ideal_flows_m3h(f["_I1"].to_numpy(float), f["_I2"].to_numpy(float))
        f["_ideal_h2"], f["_ideal_o2"], f["_Itot"] = h2i, o2i, Itot
        for gas, ideal in (("h2", h2i), ("o2", o2i)):
            role = f"{gas}_out_raw"
            if (pr["part_id"], role) in unit_norm:
                g = decide_gas_unit(f[role].to_numpy(float), ideal, Itot, unit_norm[(pr["part_id"], role)])
            else:
                g = {"status": "CHANNEL_MISSING", "factor": None, "eligible_rows": 0}
            dec.update({f"{gas}_{k}": v for k, v in g.items()})
            f[f"_{gas}_m3h"] = f[role].to_numpy(float) * g["factor"] if g.get("factor") else np.nan
        unitdec.append(dec)
        frames[pr["part_id"]] = f
    del f
    write_csv(pd.DataFrame(nonfinite, columns=["part_id", "rel_path", "role", "rows_infinite_set_to_nan",
                                               "excel_rows_first10"]), reports / "NONFINITE_VALUES.csv")
    unit_df = pd.DataFrame(unitdec)
    write_csv(unit_df, reports / "UNIT_DECISIONS.csv")

    # ---- D. exposure ----
    log("[4/7] Exposure clocks per stack over all campaigns ...")
    expo = {}
    part_order = {pid: i for i, pid in enumerate(parts_df["part_id"])}
    for s in (1, 2):
        T, J, PO, ER, PID = [], [], [], [], []
        for pid, f in frames.items():
            ok = f["_abs"].notna().to_numpy()
            T.append(f["_abs"].to_numpy("datetime64[ms]")[ok].astype("int64") / 1000.0)
            J.append(f[f"_j{s}"].to_numpy(float)[ok])
            PO.append(np.full(ok.sum(), part_order[pid]))
            ER.append(f["excel_row"].to_numpy()[ok])
            PID += [pid] * int(ok.sum())
        T, J, PO, ER = map(np.concatenate, (T, J, PO, ER))
        if len(T) == 0:
            st_el = rolemap_df[rolemap_df["role"] == "elapsed_s"]["status"].value_counts().to_dict()
            raise SystemExit(f"STOP: no row has a valid absolute time (stack {s}); elapsed_s mapping: {st_el}. "
                             f"See REPORTS/ROLE_MAPPING.csv.")
        e = exposure_for_stack(T, J, [PO, ER])
        e_df = pd.DataFrame({"part_id": PID, "excel_row": ER, **e})
        expo[s] = e_df
    exp_summary = {}
    for s in (1, 2):
        e = expo[s]
        exp_summary[f"stack_{s}"] = {
            "logged_h_total": float(e["logged_h"].max()), "on_h_total": float(e["on_h"].max()),
            "load_h_015_total": float(e["load_h_015"].max()),
            "charge_Ah_cm2_total": float(e["charge_Ah_cm2"].max()), "high_current_h_total": float(e["high_current_h"].max()),
            "starts_total": int(e["starts_cum"].max()), "rows_with_gap_before": int(e["f_gap_before"].sum()),
            "rows_nonincreasing_time": int(e["f_time_nonincreasing"].sum())}
    expo_by_part = {s: {pid: g.set_index("excel_row") for pid, g in expo[s].groupby("part_id", sort=False)}
                    for s in (1, 2)}
    exp_summary["V1_reference_logged_h"] = {"stack_1": 570.6134772222224, "stack_2": 562.5640075000002,
                                            "note": "FEKKSS_FROZEN_V1 build log; V1 per-file hours are zero for no-current files, i.e. a load-based clock; comparison only"}
    exp_summary["paper_reported_h"] = 1134.0
    exp_summary["sum_of_stacks_logged_h"] = exp_summary["stack_1"]["logged_h_total"] + exp_summary["stack_2"]["logged_h_total"]
    exp_summary["sum_of_stacks_load_h_015"] = exp_summary["stack_1"]["load_h_015_total"] + exp_summary["stack_2"]["load_h_015_total"]
    exp_summary["interpretation"] = ("Exposure clocks are observed lower bounds (unlogged operation cannot be counted). "
                                     "logged_h counts recorder time incl. idle; on_h counts debounced j >= "
                                     f"{CONFIG['on_threshold_A_cm2']} A/cm2; charge integrates max(j,0).")
    write_json(reports / "EXPOSURE_SUMMARY.json", exp_summary)

    # ---- E. rows, flags, parquet ----
    log("[5/7] Building flagged tables (no deletion, no imputation) ...")
    writers = {}
    content_hash = {"stack": hashlib.sha256(), "system": hashlib.sha256(), "cells": hashlib.sha256()}

    def write_table(name, df):
        tbl = pa.Table.from_pandas(df, preserve_index=False)
        if name not in writers:
            writers[name] = pq.ParquetWriter(str(release / f"{name.upper()}_ROWS.parquet"), tbl.schema, compression="zstd")
        else:
            tbl = tbl.cast(writers[name].schema)
        writers[name].write_table(tbl)
        content_hash[name].update(pd.util.hash_pandas_object(df, index=False).to_numpy().tobytes())

    c = CONFIG
    part_rows, flag_rows, cell_audit = [], [], []
    for _, pr in parts_df.iterrows():
        pid = pr["part_id"]
        f = frames[pid]
        n = len(f)
        tod_unknown = np.full(n, not pr["time_of_day_known"])
        dconf = np.full(n, bool(pr["date_conflict"]))
        common = {"part_id": pid, "source_sha256": pr["source_sha256"], "rel_path": pr["rel_path"],
                  "sheet": pr["sheet"], "excel_row": f["excel_row"].to_numpy(np.int64), "date": pr["date_used"],
                  "abs_time": f["_abs"].to_numpy("datetime64[ms]"), "elapsed_s": f["_elapsed"].to_numpy(float),
                  "campaign": pr["campaign"]}
        cellf = pd.read_parquet(work / pr["frame_file"], columns=cell_cols)
        empty_e = pd.DataFrame(columns=expo[1].columns.drop(["part_id", "excel_row"]))
        onoff_any = False
        for s in (1, 2):
            e = expo_by_part[s].get(pid, empty_e).reindex(f["excel_row"].to_numpy())
            onoff_any = onoff_any or bool(e["start_event"].fillna(False).any() or e["stop_event"].fillna(False).any())
        stack_frames = []
        for s in (1, 2):
            e = expo_by_part[s].get(pid, empty_e).reindex(f["excel_row"].to_numpy())
            cells = np.column_stack([cellf[f"cell_{s}_{k:02d}"].to_numpy(np.float32) for k in range(1, MAX_CELL_CHANNELS + 1)]) \
                if unit_ok.get((pid, f"cell_{s}_01"), True) else np.full((n, MAX_CELL_CHANNELS), np.nan, np.float32)
            lo, hi = c["cell_valid_range_V"]
            valid = np.isfinite(cells) & (cells >= lo) & (cells <= hi)
            cv = np.where(valid, cells, np.nan).astype(float)
            nval = valid.sum(axis=1)
            with np.errstate(all="ignore"):
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    cmean = np.nanmean(cv, axis=1) * 1000
                    cmin = np.nanmin(cv, axis=1) * 1000
                    cmax = np.nanmax(cv, axis=1) * 1000
                    cstd = np.nanstd(cv, axis=1, ddof=1) * 1000
            u = f[f"u_mean_V_{s}"].to_numpy(float) * 1000 if unit_ok.get((pid, f"u_mean_V_{s}")) else np.full(n, np.nan)
            j = f[f"_j{s}"].to_numpy(float)
            I = f[f"_I{s}"].to_numpy(float)
            on = e["is_on"].fillna(False).to_numpy(bool)

            def ok(role):
                return f[f"{role}_{s}"].to_numpy(float) if unit_ok.get((pid, f"{role}_{s}")) else np.full(n, np.nan)
            Ta, Ts, pa_, pc_ = ok("T_anode_out_C"), ok("T_stack_C"), ok("p_anode_bar"), ok("p_cathode_bar")
            with np.errstate(all="ignore"):
                jI = np.abs(j - I / c["active_area_cm2"]) / (I / c["active_area_cm2"])
            sf = pd.DataFrame({**common, "stack": s, "campaign_tags": pr["campaign_tags"],
                               "j_Acm2": j, "j_set_Acm2": f[f"_jset{s}"].to_numpy(float), "I_A": I, "u_cell_mV": u,
                               "cell_n_valid": nval.astype(np.int16), "cell_mean_mV": cmean, "cell_min_mV": cmin,
                               "cell_max_mV": cmax, "cell_spread_mV": cmax - cmin, "cell_std_mV": cstd,
                               "T_anode_out_C": Ta, "T_stack_C": Ts, "p_anode_bar": pa_, "p_cathode_bar": pc_,
                               "flow_anode_lpm": ok("flow_anode_lpm"), "flow_cathode_lpm": ok("flow_cathode_lpm"),
                               "flow_anode_share_lpm": ok("flow_anode_share_lpm"),
                               "flow_cathode_share_lpm": ok("flow_cathode_share_lpm"), "u_stack_V": ok("u_stack_V"),
                               "logged_h": e["logged_h"].to_numpy(float), "on_h": e["on_h"].to_numpy(float),
                               "load_h_015": e["load_h_015"].to_numpy(float),
                               "charge_Ah_cm2": e["charge_Ah_cm2"].to_numpy(float),
                               "high_current_h": e["high_current_h"].to_numpy(float),
                               "starts_cum": e["starts_cum"].fillna(-1).to_numpy(np.int64),
                               "s_since_state_change": e["s_since_state_change"].to_numpy(float),
                               "is_on": on, "start_event": e["start_event"].fillna(False).to_numpy(bool),
                               "stop_event": e["stop_event"].fillna(False).to_numpy(bool),
                               "part_has_onoff_event": onoff_any,
                               "f_time_nonincreasing": e["f_time_nonincreasing"].fillna(False).to_numpy(bool),
                               "f_gap_before": e["f_gap_before"].fillna(False).to_numpy(bool),
                               "f_j_unverified": ~np.isfinite(j) & np.isfinite(f[f"j_raw_{s}"].to_numpy(float)),
                               "f_j_I_mismatch": (I > c["j_scale_min_current_A"]) & np.isfinite(jI) & (jI > c["j_I_mismatch_rel"]),
                               "f_u_missing": ~np.isfinite(u),
                               "f_u_out_of_range_on": on & np.isfinite(u) & ((u < c["u_on_range_V"][0] * 1000) | (u > c["u_on_range_V"][1] * 1000)),
                               "f_cell_count_not_expected": nval != c["n_cells_per_stack"],
                               "f_cell_mean_mismatch": (nval >= 20) & np.isfinite(u) & (np.abs(cmean - u) > c["cell_mean_mismatch_mV"]),
                               "f_T_out_of_range": np.isfinite(Ta) & ((Ta < c["T_range_C"][0]) | (Ta > c["T_range_C"][1])),
                               "f_p_negative": (np.isfinite(pa_) & (pa_ < 0)) | (np.isfinite(pc_) & (pc_ < 0)),
                               "f_u_stack_mismatch": np.isfinite(ok("u_stack_V")) & np.isfinite(u) &
                                   (np.abs(ok("u_stack_V") - c["n_cells_per_stack"] * u / 1000.0) > c["u_stack_mismatch_V"]),
                               "f_time_of_day_unknown": tod_unknown, "f_date_conflict": dconf})
            sf = sf[STACK_COLS]
            write_table("stack", sf)
            stack_frames.append(sf)
            for k in range(MAX_CELL_CHANNELS):
                v_on = cells[on, k].astype(float)
                fin = np.isfinite(v_on)
                cell_audit.append({"part_id": pid, "date": pr["date_used"], "stack": s, "channel": k + 1,
                                   "on_rows": int(on.sum()), "frac_present_on": float(fin.mean()) if on.any() else np.nan,
                                   "frac_valid_on": float(valid[on, k].mean()) if on.any() else np.nan,
                                   "median_V_on": float(np.median(v_on[fin])) if fin.any() else np.nan})
            cf = pd.DataFrame({"part_id": pid, "excel_row": common["excel_row"], "stack": s,
                               **{f"cell_{k:02d}_V": cells[:, k - 1] for k in range(1, MAX_CELL_CHANNELS + 1)}})
            write_table("cells", cf)
        # system table
        g = c["gas_qc"]
        j1, j2 = f["_j1"].to_numpy(float), f["_j2"].to_numpy(float)
        loaded = np.isfinite(j1) & np.isfinite(j2) & (j1 >= g["dropout_min_j_each_A_cm2"]) & (j2 >= g["dropout_min_j_each_A_cm2"])
        cur = np.isfinite(f["_Itot"].to_numpy(float)) & (f["_Itot"].to_numpy(float) > c["j_scale_min_current_A"])
        sysd = {**common, "j1_Acm2": j1, "j2_Acm2": j2, "I1_A": f["_I1"].to_numpy(float), "I2_A": f["_I2"].to_numpy(float),
                "ideal_h2_m3h": f["_ideal_h2"].to_numpy(float), "ideal_o2_m3h": f["_ideal_o2"].to_numpy(float),
                "h2_out_raw": f["h2_out_raw"].to_numpy(float), "o2_out_raw": f["o2_out_raw"].to_numpy(float),
                "h2_out_m3h": f["_h2_m3h"].to_numpy(float), "o2_out_m3h": f["_o2_m3h"].to_numpy(float)}
        ud = unit_df[unit_df["part_id"] == pid].iloc[0]
        sysd["h2_unit_status"] = ud.get("h2_status")
        sysd["o2_unit_status"] = ud.get("o2_status")
        for role in ("h2_in_o2_molpct", "h2_sensor_anode_pct", "h2_sensor_hood_pct", "cond_anode_uScm", "cond_cathode_uScm"):
            sysd[role] = f[role].to_numpy(float) if unit_ok.get((pid, role)) else np.full(n, np.nan)
        for s in (1, 2):
            for role, nm in (("p_anode_bar", f"p_anode{s}_bar"), ("p_cathode_bar", f"p_cathode{s}_bar")):
                sysd[nm] = f[f"{role}_{s}"].to_numpy(float) if unit_ok.get((pid, f"{role}_{s}")) else np.full(n, np.nan)
        for gas in ("h2", "o2"):
            meas = sysd[f"{gas}_out_m3h"]
            ideal = sysd[f"ideal_{gas}_m3h"]
            sysd[f"f_{gas}_dropout"] = loaded & np.isfinite(meas) & (meas < g["dropout_fraction"] * ideal)
            sysd[f"f_{gas}_zero_while_current"] = cur & np.isfinite(meas) & (meas == 0)
            sysd[f"f_{gas}_excess"] = cur & np.isfinite(meas) & (meas > g["excess_factor"] * ideal)
        with np.errstate(all="ignore"):
            ratio = sysd["h2_out_m3h"] / sysd["o2_out_m3h"]
        sysd["f_h2_o2_ratio_out_of_band"] = loaded & np.isfinite(ratio) & ((ratio < g["ratio_band"][0]) | (ratio > g["ratio_band"][1]))
        hx = sysd["h2_in_o2_molpct"]
        sysd["f_h2o2_missing"] = ~np.isfinite(hx)
        sysd["f_h2o2_negative"] = np.isfinite(hx) & (hx < 0)
        sysd["f_h2o2_at_or_above_info_level"] = np.isfinite(hx) & (hx >= g["h2o2_alarm_info_molpct"])
        for role in ("p_anode_sys_bar", "p_cathode_sys_bar", "dp_anode_cathode_bar"):
            sysd[role] = f[role].to_numpy(float) if unit_ok.get((pid, role)) else np.full(n, np.nan)
        offs = f["_clock_offset_s"].to_numpy(float)
        med_off = float(np.nanmedian(offs)) if np.isfinite(offs).any() else np.nan
        sysd["clock_abs_time"] = pd.Series(f["_clock_abs"]).to_numpy("datetime64[ms]")
        sysd["clock_offset_s"] = offs
        sysd["f_clock_offset_deviates"] = np.isfinite(offs) & (np.abs(offs - med_off) > c["clock_deviation_s"])
        sysd["f_elapsed_h_mismatch"] = np.isfinite(f["_elapsed_h_dev_s"].to_numpy(float)) & \
            (f["_elapsed_h_dev_s"].to_numpy(float) > c["elapsed_h_mismatch_s"])
        sysd["f_time_of_day_unknown"] = tod_unknown
        sysd["f_date_conflict"] = dconf
        sy = pd.DataFrame(sysd)[SYSTEM_COLS]
        write_table("system", sy)
        # part register and flag counts
        reg = {"part_id": pid, "rel_path": pr["rel_path"], "date": pr["date_used"], "start_time": pr["start_time_meta"],
               "campaign": pr["campaign"], "campaign_tags": pr["campaign_tags"], "rows": n,
               "duration_h": float(np.nanmax(f["_elapsed"]) / 3600) if np.isfinite(f["_elapsed"]).any() else None,
               "part_has_onoff_event": onoff_any, "h2_in_o2_available_rows": int(np.isfinite(hx).sum()),
               "h2_unit_status": sysd["h2_unit_status"], "o2_unit_status": sysd["o2_unit_status"],
               "date_conflict": bool(pr["date_conflict"]), "time_of_day_known": bool(pr["time_of_day_known"]),
               "clock_offset_median_s": med_off,
               "clock_offset_p95_abs_dev_s": float(np.nanpercentile(np.abs(offs - med_off), 95)) if np.isfinite(offs).any() else None,
               "rows_clock_deviates": int(sysd["f_clock_offset_deviates"].sum()),
               "rows_elapsed_h_mismatch": int(sysd["f_elapsed_h_mismatch"].sum())}
        for s, sf in zip((1, 2), stack_frames):
            reg.update({f"s{s}_on_rows": int(sf["is_on"].sum()), f"s{s}_max_j": float(np.nanmax(sf["j_Acm2"])) if np.isfinite(sf["j_Acm2"]).any() else None,
                        f"s{s}_logged_h_start": float(np.nanmin(sf["logged_h"])) if len(sf) else None,
                        f"s{s}_logged_h_end": float(np.nanmax(sf["logged_h"])) if len(sf) else None,
                        f"s{s}_on_h_end": float(np.nanmax(sf["on_h"])) if len(sf) else None,
                        f"s{s}_charge_end": float(np.nanmax(sf["charge_Ah_cm2"])) if len(sf) else None,
                        f"s{s}_median_T_on": float(np.nanmedian(sf.loc[sf["is_on"], "T_anode_out_C"])) if sf["is_on"].any() and np.isfinite(sf.loc[sf["is_on"], "T_anode_out_C"]).any() else None})
            fl = {k: int(sf[k].sum()) for k in STACK_COLS if k.startswith("f_")}
            flag_rows.append({"part_id": pid, "table": f"stack{s}", "rows": n, **fl})
        flag_rows.append({"part_id": pid, "table": "system", "rows": n,
                          **{k: int(sy[k].sum()) for k in SYSTEM_COLS if k.startswith("f_")}})
        part_rows.append(reg)
    for w in writers.values():
        w.close()
    part_reg = pd.DataFrame(part_rows)
    write_csv(part_reg, reports / "CAMPAIGN_PART_REGISTER.csv")
    write_csv(pd.DataFrame(flag_rows), reports / "FLAG_COUNTS_BY_PART.csv")
    write_csv(pd.DataFrame(cell_audit), reports / "CELL_CHANNEL_AUDIT.csv")

    # ---- F. figures ----
    log("[6/7] Figures ...")
    figs = make_figures(expo, unit_df, reports)

    # ---- G. receipts, report, ZIP ----
    log("[7/7] Receipts, report and review ZIP ...")
    outputs = {}
    for p in sorted(release.glob("*.parquet")):
        outputs[p.name] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    import pyarrow
    totals = {"parts": int(len(parts_df)), "source_rows": int(parts_df["rows"].sum()),
              "stack_rows": int(2 * parts_df["rows"].sum()),
              "workbooks_processed": int(len(keepers)), "exact_duplicates_not_processed": len(dup_groups),
              "nonmeasurement_files": int(len(nonmeas)),
              "parts_with_onoff_event": int(part_reg["part_has_onoff_event"].sum()),
              "parts_with_h2_in_o2": int((part_reg["h2_in_o2_available_rows"] > 0).sum()),
              "date_conflicts": int(part_reg["date_conflict"].sum()),
              "parts_time_of_day_unknown": int((~part_reg["time_of_day_known"]).sum()),
              "unit_status_counts": {col: unit_df[col].value_counts(dropna=False).to_dict()
                                     for col in ("j_status_stack1", "j_status_stack2", "h2_status", "o2_status")},
              "role_status_counts": rolemap_df[~rolemap_df["role"].str.startswith("cell_")]
                                    .groupby(["role", "status"]).size().unstack(fill_value=0).to_dict(orient="index"),
              "unexpected_units": rolemap_df[rolemap_df["unit_status"] == "UNEXPECTED"][["part_id", "role", "unit_raw"]].to_dict(orient="records")}
    receipt = {"release": RELEASE_NAME, "script_version": VERSION, "extract_version": EXTRACT_VERSION,
               "config_sha256": chash, "config": CONFIG, "created_utc": now_utc(),
               "runtime_s": round(time.time() - t_start, 1), "python": sys.version.split()[0],
               "platform": platform.platform(), "pandas": pd.__version__, "numpy": np.__version__,
               "pyarrow": pyarrow.__version__, "source_release_check": check,
               "script_sha256": sha256_file(Path(__file__)), "totals": totals, "outputs": outputs,
               "content_sha256": {k: v.hexdigest() for k, v in content_hash.items()},
               "rows_deleted": 0, "values_imputed": 0, "raw_files_modified": False,
               "not_established": {"HEALTH_INDEX": "NOT_ESTABLISHED", "SOH": "NOT_ESTABLISHED",
                                   "RUL_STATUS": "NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA"},
               "unverified_assumptions": ["active area 300 cm2 and 27 cells per stack (published description)",
                                          "pressure gauge/absolute basis", "H2 sensor % semantics (vol-% or %LEL)",
                                          "gas meter reference conditions (STP assumed only for unit order-of-magnitude check)",
                                          "plant local time zone of timestamps"]}
    write_json(release / "RELEASE_RECEIPT.json", receipt)
    shutil.copy2(reports / "EXPOSURE_SUMMARY.json", release / "EXPOSURE_SUMMARY.json")
    write_text(reports / "DATA_DICTIONARY.md", data_dictionary())
    write_text(reports / "STEP1_REPORT.md", report_md(receipt, exp_summary, part_reg, unit_df, figs))
    write_json(reports / "RELEASE_RECEIPT.json", receipt)
    write_json(release / "RELEASE_COMPLETE.json", {"completed_utc": now_utc(), "config_sha256": chash,
                                                   "outputs": outputs})
    z = make_zip(reports, root / CONFIG["zip_name"])
    log(f"DONE in {time.time() - t_start:.0f}s. Release: {release}")
    log(f"Review ZIP: {z}")
    return {"status": "PASS", "release": str(release), "zip": str(z), "totals": totals,
            "exposure": {k: v for k, v in exp_summary.items() if k.startswith("stack_")}}


def write_text(path: Path, s: str):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(s, encoding="utf-8")
    os.replace(tmp, path)


def verify_release(release: Path):
    rc = release / "RELEASE_COMPLETE.json"
    if not rc.is_file():
        return {"status": "NOT_BUILT", "release": str(release)}
    exp = json.loads(rc.read_text(encoding="utf-8"))["outputs"]
    bad = [n for n, m in exp.items() if not (release / n).is_file() or sha256_file(release / n) != m["sha256"]]
    st = {"status": "VERIFIED_UNCHANGED" if not bad else "OUTPUT_CHANGED_OR_MISSING", "changed": bad,
          "release": str(release)}
    log(json.dumps(st))
    return st


def make_figures(expo, unit_df, reports: Path):
    import numpy as np
    out = []
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(11, 4))
        for s in (1, 2):
            e = expo[s].sort_values("logged_h")
            ax[0].plot(e["logged_h"].to_numpy(), e["on_h"].to_numpy(), label=f"stack {s}")
            ax[1].plot(e["logged_h"].to_numpy(), e["charge_Ah_cm2"].to_numpy(), label=f"stack {s}")
        ax[0].set_xlabel("logged time [h]"); ax[0].set_ylabel("current-on time [h]"); ax[0].legend()
        ax[1].set_xlabel("logged time [h]"); ax[1].set_ylabel("charge throughput [A h/cm2]"); ax[1].legend()
        fig.suptitle("Observed exposure clocks (lower bounds)")
        fig.tight_layout(); p = reports / "FIG_EXPOSURE_CLOCKS.png"; fig.savefig(p, dpi=130); plt.close(fig); out.append(p.name)
        fig, ax = plt.subplots(figsize=(8, 4))
        for gas in ("h2", "o2"):
            col = f"{gas}_median_ratio_recorded_unit"
            if col in unit_df:
                v = unit_df[col].to_numpy(float)
                ax.scatter(np.arange(len(v)), v, s=10, label=f"{gas.upper()} measured/ideal (recorded unit)")
        ax.axhspan(*CONFIG["gas_unit_ratio_band"], alpha=0.15)
        ax.set_yscale("log"); ax.set_xlabel("part (chronological)"); ax.set_ylabel("median ratio"); ax.legend()
        fig.tight_layout(); p = reports / "FIG_GAS_UNIT_CHECK.png"; fig.savefig(p, dpi=130); plt.close(fig); out.append(p.name)
    except Exception as e:
        out.append(f"FIGURES_FAILED: {e!r}")
    return out


def data_dictionary():
    return """# FEKKSS_CLEAN_V2 data dictionary

## STACK_ROWS.parquet (one row per source row and stack)
- Provenance: part_id (= first 12 SHA-256 chars of workbook + sheet index), source_sha256, rel_path, sheet, excel_row.
- Time: date (from file name; metadata date conflicts flagged), abs_time (local plant time, time zone unverified), elapsed_s.
- Electrical: j_Acm2 (scale verified against I/300 cm2), j_set_Acm2, I_A, u_cell_mV (recorded mean cell voltage).
- Cells: cell_n_valid (channels within 0.5-3.5 V), cell_mean/min/max/spread/std in mV (CELL_ROWS holds every channel).
- Thermal/hydraulic: T_anode_out_C, T_stack_C, p_anode_bar, p_cathode_bar (gauge/absolute unverified),
  flow_anode_lpm / flow_cathode_lpm = the stack's own flow meter (alias FIAS-xx),
  flow_anode_share_lpm / flow_cathode_share_lpm = controller total / number of stacks (computed by the rig, NOT a stack measurement).
- u_stack_V (recorded stack voltage; flag f_u_stack_mismatch if |U_stack - 27 x mean cell voltage| > 0.5 V).
- Duplicate labels resolved by explicit rules: 'Zeit fortlaufend' [s] (column D) used, [h] column kept as a cross-check.
- Exposure (observed lower bounds, chronological over ALL campaigns incl. start-up tests):
  logged_h (recorder time, gaps > 60 s not counted), on_h (debounced j >= 0.05 A/cm2), charge_Ah_cm2 (integral of max(j,0)),
  high_current_h (j >= 2 A/cm2), starts_cum (debounced off->on events), s_since_state_change.
- State: is_on, start_event, stop_event, part_has_onoff_event.
- Flags (True = attention; rows are never deleted): f_time_nonincreasing, f_gap_before, f_j_unverified, f_j_I_mismatch,
  f_u_missing, f_u_out_of_range_on, f_cell_count_not_expected, f_cell_mean_mismatch, f_T_out_of_range, f_p_negative,
  f_time_of_day_unknown, f_date_conflict.

## SYSTEM_ROWS.parquet (one row per source row; plant-level signals shared by both stacks)
- j1/j2, I1/I2; ideal_h2_m3h/ideal_o2_m3h = Faraday, 27 cells x 2 stacks, STP molar volume (reference only).
- h2_out_raw/o2_out_raw (as recorded) and h2_out_m3h/o2_out_m3h (converted only when the unit decision is resolved).
- h2_unit_status/o2_unit_status: RECORDED_UNIT_FARADAY_CONSISTENT, LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT,
  UNDETERMINED_* (converted value left empty), CHANNEL_MISSING.
- h2_in_o2_molpct (analyser 'H2 in O2 Zusatz'; missing in many campaigns), h2_sensor_anode_pct, h2_sensor_hood_pct (% semantics unverified).
- cond_anode_uScm, cond_cathode_uScm; p_anode1/2, p_cathode1/2; p_anode_sys_bar, p_cathode_sys_bar, dp_anode_cathode_bar.
- clock_abs_time (row Datum + Uhrzeit) and clock_offset_s (= clock time - (metadata start + elapsed)); f_clock_offset_deviates
  marks rows deviating > 5 s from the part's median offset (timing evidence only; no timing correction is applied).
- f_elapsed_h_mismatch: elapsed [s] and elapsed [h] columns disagree by > 2 s.
- Gas QC flags (pre-registered, from V4.9): f_*_dropout (< 0.1 x ideal while both stacks >= 0.15 A/cm2),
  f_*_zero_while_current, f_*_excess (> 1.5 x ideal), f_h2_o2_ratio_out_of_band (outside 1.5-3.0),
  f_h2o2_missing, f_h2o2_negative, f_h2o2_at_or_above_info_level (>= 2 mol-%; information, not a safety verdict).

## CELLS_ROWS.parquet
- part_id, excel_row, stack, cell_01_V ... cell_30_V exactly as recorded (V). 27 cells per stack are expected.

## Not provided by design
- No train/validation/test split, no degradation labels, no Health Index, SOH or RUL.
"""


def report_md(receipt, expo, part_reg, unit_df, figs):
    t = receipt["totals"]
    L = [f"# {RELEASE_NAME} — Step 1 report", "",
         f"Script {VERSION}, created {receipt['created_utc']}, config {receipt['config_sha256'][:12]}.", "",
         "## Source", f"- Release fingerprint match: **{receipt['source_release_check']['fingerprint_match']}** "
         f"({receipt['source_release_check']['files_found']} files).",
         f"- Measurement workbooks processed: {t['workbooks_processed']}; exact duplicates not processed: "
         f"{t['exact_duplicates_not_processed']}; non-measurement files: {t['nonmeasurement_files']}.",
         f"- Parts (measurement sheets): {t['parts']}; source rows: {t['source_rows']:,}.", "",
         "## Exposure clocks (observed lower bounds)", "",
         "| Stack | logged h | on h (j>=0.05) | load h (j>=0.15) | charge A h/cm2 | h at >= 2 A/cm2 | starts |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    for s in (1, 2):
        e = expo[f"stack_{s}"]
        L.append(f"| {s} | {e['logged_h_total']:.1f} | {e['on_h_total']:.1f} | {e['load_h_015_total']:.1f} | {e['charge_Ah_cm2_total']:.1f} | "
                 f"{e['high_current_h_total']:.1f} | {e['starts_total']} |")
    L += ["", f"V1 reference operating hours: 570.6 / 562.6 h. Paper: 1134 h. Sum of both stacks: logged "
               f"{expo['sum_of_stacks_logged_h']:.1f} h, load (j>=0.15) {expo['sum_of_stacks_load_h_015']:.1f} h.", "",
          "## Unit decisions", "```", json.dumps(t["unit_status_counts"], indent=1, default=str), "```", "",
          f"- Parts with on/off events: {t['parts_with_onoff_event']}; parts with H2-in-O2 analyser: {t['parts_with_h2_in_o2']}.",
          f"- Date conflicts (file name vs metadata): {t['date_conflicts']}; parts with unknown time of day: {t['parts_time_of_day_unknown']}.",
          f"- Unexpected units: {len(t['unexpected_units'])} (see ROLE_MAPPING.csv).", "",
          "## Integrity", "- Rows deleted: 0. Values imputed: 0. Raw files modified: no.",
          "- HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.", "",
          "## Figures", *[f"- {f}" for f in figs], ""]
    return "\n".join(L)


def make_zip(reports: Path, zpath: Path):
    tmp = Path(str(zpath) + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(reports.rglob("*")):
            if p.is_file() and not p.name.endswith(".tmp"):
                z.write(p, "FEKKSS_CLEAN_V2_REVIEW/" + str(p.relative_to(reports)).replace("\\", "/"))
        z.write(Path(__file__), "FEKKSS_CLEAN_V2_REVIEW/SCRIPT_COPY_" + Path(__file__).name)
    os.replace(tmp, zpath)
    return zpath


# =============================================================================
# 8. SELF-TEST (synthetic workbooks only; software check, no research data)
# =============================================================================
def _make_wb(path: Path, date, start_time, n, *, j_A_cm2, mA_values_for_stack2=False, gas_unit="[m³/h]",
             gas_factor=1.0, o2_zero_rows=(), gap_at=None, h2o2=True):
    """Synthetic workbook in the real FEKKSS layout: metadata rows 1-49, labels row 50, aliases 51, units 52,
    data from row 53, duplicate 'Zeit fortlaufend' (s and h) and duplicate per-stack flow labels."""
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Ut-Kennlinie_{date}"
    ws.cell(1, 1, "Kennung des Teststandes:"); ws.cell(1, 2, "Teststand 5 / Messraum 5")
    ws.cell(1, 3, "Datum Messungsbeginn:"); ws.cell(1, 4, dt.datetime.fromisoformat(date))
    ws.cell(1, 6, "Zeit Messungsbeginn:"); ws.cell(1, 7, start_time)
    ws.cell(8, 1, "Messprogramm:"); ws.cell(8, 2, "synthetic")
    cols = [("Datum", "Datum", "jjjjmmdd", "date"), ("Uhrzeit", "Zeit", "hh:mm:ss", "clock"),
            ("Zeit fortlaufend", "t", "s", "t_s"), ("Zeit fortlaufend", "t", "h", "t_h")]
    for s in (1, 2):
        cols += [(f"Sollwert Stromdichte Stack {s}", f"Soll_j_Stack-{s}", "[mA/cm²]", f"jset{s}"),
                 (f"Stromdichte Stack {s}", f"j_Stack-{s}", "[mA/cm²]", f"j{s}"),
                 (f"Strom Stack {s}", f"I_Stack-{s}", "[A]", f"I{s}"),
                 (f"mittlere Zellspannung Stack {s}", f"U-Zelle_Stack-{s}", "[V]", f"u{s}"),
                 (f"Stackspannung Stack {s}", f"U-Stack-{s}", "[V]", f"us{s}"),
                 (f"Temperatur Anodenaustritt Stack {s}", f"TICAS+1{s+1}", "[°C]", f"T{s}"),
                 (f"Druck Anode Stack {s}", "PIACS", "[bar]", f"pa{s}"), (f"Druck Kathode Stack {s}", "PIACS", "[bar]", f"pc{s}"),
                 (f"Volumenstrom Anode Stack {s}", f"V_Anode-{s}_(FIC11/Anzahl-Stacks)", "[l/min]", f"fas{s}"),
                 (f"Volumenstrom Anode Stack {s}", f"FIAS-1{s+1}", "[l/min]", f"fa{s}"),
                 (f"Volumenstrom Kathode Stack {s}", f"V_Kathode-{s}_(FIC21/Anzahl-Stacks)", "[l/min]", f"fcs{s}"),
                 (f"Volumenstrom Kathode Stack {s}", f"FIAS-2{s+1}", "[l/min]", f"fc{s}")]
    cols += [("Druck Anode", "PIACS+11", "[bar]", "pas"), ("Druck Kathode", "PIACS+21", "[bar]", "pcs"),
             ("Differenzdruck Anode-Kathode", "DPAS-21", "[bar]", "dp"),
             ("Leitfähigkeit Anode", "QIS-11", "[?S/cm]", "cond"), ("Volumenstrom H2-Auslass", "FIAS-24", gas_unit, "h2"),
             ("Volumenstrom O2-Auslass", "FIAS-14", gas_unit, "o2"), ("H2-Sensor Anode", "QIAS-12", "[%]", "qh")]
    if h2o2:
        cols += [("H2 in O2 Zusatz", "QX", "mol-%", "hx")]
    for s in (1, 2):
        cols += [(f"Stack {s} - Zellspannung {k}", f"U_Zelle_{k}", "V", f"c{s}_{k}") for k in range(1, 31)]
    for j, (a_, b_, c_, _k) in enumerate(cols, 1):
        ws.cell(50, j, a_); ws.cell(51, j, b_); ws.cell(52, j, c_)
    st = start_time if isinstance(start_time, dt.time) else dt.time.fromisoformat(start_time)
    t0 = dt.datetime.combine(dt.date.fromisoformat(date), st)
    t = 0.0
    F, MV = 96485.33212, 0.022414
    for i in range(n):
        if gap_at is not None and i == gap_at:
            t += 100.0
        elif i:
            t += 2.0
        jv = j_A_cm2(i)
        I = jv * 300.0
        h2 = 27 * 2 * I / (2 * F) * MV * 3600
        u = 1.8 if jv >= 0.05 else 1.3
        now = t0 + dt.timedelta(seconds=t)
        row = {"date": int(now.strftime("%Y%m%d")), "clock": now.time(), "t_s": t, "t_h": t / 3600.0}
        for s in (1, 2):
            jr = jv * (1000.0 if (mA_values_for_stack2 and s == 2) else 1.0)
            row.update({f"jset{s}": jr, f"j{s}": jr, f"I{s}": I, f"u{s}": u, f"us{s}": 27 * u, f"T{s}": 60.0,
                        f"pa{s}": 1.0, f"pc{s}": 5.0, f"fas{s}": 9.0, f"fa{s}": 10.0, f"fcs{s}": 4.0, f"fc{s}": 5.0})
            for k in range(1, 28):
                row[f"c{s}_{k}"] = u
        row.update({"pas": 1.0, "pcs": 5.0, "dp": 4.0, "cond": 0.1, "h2": h2 / gas_factor,
                    "o2": 0.0 if i in o2_zero_rows else h2 / 2 / gas_factor, "qh": 0.0})
        if h2o2:
            row["hx"] = -0.01 if i == 0 else 0.3
        if i == n - 1:
            row["t_s"] = "#NAME?"                                   # one non-numeric elapsed cell (error text)
        for j, (_a, _b, _c, key) in enumerate(cols, 1):
            if key in row:
                ws.cell(53 + i, j, row[key])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def self_test():
    import tempfile, numpy as np, pandas as pd
    results = {}
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        raw = root / CONFIG["raw_dir_name"] / "OFFICIAL_FEKKSS"
        # file A: off 40 rows then on (1 A/cm2); gas labelled l/min but values in m3/h (label conflict); gap at row 150
        _make_wb(raw / "2018-02-06_Startup-phase" / "2018-02-06_Data_startup.xlsx", "2018-02-06", "14:00:00", 200,
                 j_A_cm2=lambda i: 0.0 if i < 40 else 1.0, gas_unit="[l/min]", gas_factor=1.0, gap_at=150, h2o2=False)
        shutil.copy2(raw / "2018-02-06_Startup-phase" / "2018-02-06_Data_startup.xlsx",
                     (raw / "_LONGPATH" / "abcdef012345").mkdir(parents=True) or raw / "_LONGPATH" / "abcdef012345" / "2018-02-06_Data_startup.xlsx")
        # file B: always on 2 A/cm2; stack 2 recorded in true mA/cm2; gas m3/h true; O2 zero rows 10-19
        _make_wb(raw / "2020-05-06_Heating" / "2020-05-06_Data_heating.xlsx", "2020-05-06", dt.time(8, 0, 0), 120,
                 j_A_cm2=lambda i: 2.0, mA_values_for_stack2=True, o2_zero_rows=range(10, 20))
        (raw / "2020-05-06_Heating" / "2020-05-06_Setpoint-profile.xls").write_bytes(b"legacy")
        files = walk_files(root / CONFIG["raw_dir_name"])
        before = {str(p): sha256_file(p) for p in files}
        fp = sha256_text("\n".join(sorted(before.values())))

        class A:  # minimal args
            verify_only = False
        r1 = build(root, root / CONFIG["raw_dir_name"], root / CONFIG["out_dir_name"], fp, len(files), A)
        rel_dir = Path(r1["release"])
        st = pd.read_parquet(rel_dir / "STACK_ROWS.parquet")
        sy = pd.read_parquet(rel_dir / "SYSTEM_ROWS.parquet")
        cl = pd.read_parquet(rel_dir / "CELLS_ROWS.parquet")
        ud = pd.read_csv(root / CONFIG["out_dir_name"] / "REPORTS" / "UNIT_DECISIONS.csv")
        dup = pd.read_csv(root / CONFIG["out_dir_name"] / "REPORTS" / "DUPLICATE_GROUPS.csv")
        rm = pd.read_csv(root / CONFIG["out_dir_name"] / "REPORTS" / "ROLE_MAPPING.csv")
        exp = json.loads((root / CONFIG["out_dir_name"] / "REPORTS" / "EXPOSURE_SUMMARY.json").read_text())
        a = st[(st["date"] == "2018-02-06") & (st["stack"] == 1)].sort_values("excel_row")
        b = st[(st["date"] == "2020-05-06") & (st["stack"] == 2)].sort_values("excel_row")
        # expected exposure for file A stack 1 (199 valid rows with elapsed; last row elapsed is '#NAME?')
        # rows 0..198 have elapsed; dt=2 s except 100 s gap at row 150 (not counted)
        n_valid_dt_A = 198 - 1                      # 198 intervals among 199 rows, minus the gap
        logged_A = n_valid_dt_A * 2 / 3600
        on_intervals_A = (198 - 40) - 1             # intervals whose previous row is on (rows 40..197 -> next), minus gap
        charge_A = on_intervals_A * 2 * 1.0 / 3600
        results["dedup_one_exact_duplicate"] = len(dup) == 1 and "_LONGPATH" in dup.iloc[0]["duplicate_not_processed"]
        results["two_parts_extracted"] = st["part_id"].nunique() == 2
        results["rows_never_deleted"] = len(st) == 2 * (200 + 120) and len(sy) == 320 and len(cl) == 640
        results["nonnumeric_elapsed_kept_as_nan_row"] = int(st["elapsed_s"].isna().sum()) == 4
        results["j_scale_A_stack1_is_1"] = float(ud.iloc[0]["j_scale_stack1"]) == 1.0
        results["j_scale_B_stack2_is_0.001"] = abs(float(ud.iloc[1]["j_scale_stack2"]) - 0.001) < 1e-12
        results["gas_A_label_conflict_detected"] = ud.iloc[0]["h2_status"] == "LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT"
        results["gas_B_recorded_unit_ok"] = ud.iloc[1]["h2_status"] == "RECORDED_UNIT_FARADAY_CONSISTENT"
        results["o2_zero_flags"] = int(sy["f_o2_zero_while_current"].sum()) == 10 and int(sy["f_o2_dropout"].sum()) == 10
        results["exposure_logged_A_exact"] = abs(float(a["logged_h"].max()) - logged_A) < 1e-9
        results["exposure_charge_A_exact"] = abs(float(a["charge_Ah_cm2"].max()) - charge_A) < 1e-9
        results["gap_flag_once_per_stack"] = int(a["f_gap_before"].sum()) == 1
        results["one_start_in_A"] = int(a["start_event"].sum()) == 1 and bool(a["part_has_onoff_event"].iloc[0])
        results["exposure_continues_into_B"] = float(b["logged_h"].min()) >= exp["stack_2"]["logged_h_total"] - 120 * 2 / 3600 - 1e-9
        results["cells_27_valid"] = int(a.loc[a["is_on"], "cell_n_valid"].min()) == 27
        results["conductivity_unit_variant_accepted"] = (rm[(rm["role"] == "cond_anode_uScm")]["unit_status"] == "ACCEPTED_VARIANT").all()
        results["h2o2_missing_flag_file_A"] = bool(sy[sy["date"] == "2018-02-06"]["f_h2o2_missing"].all())
        results["h2o2_negative_flag_file_B"] = int(sy["f_h2o2_negative"].sum()) == 1
        results["source_files_unchanged"] = before == {str(p): sha256_file(p) for p in walk_files(root / CONFIG["raw_dir_name"])}
        results["zip_written"] = (root / CONFIG["zip_name"]).is_file()
        r2 = build(root, root / CONFIG["raw_dir_name"], root / CONFIG["out_dir_name"], fp, len(files), A)
        results["rerun_reuses_and_verifies"] = r2.get("status") == "VERIFIED_UNCHANGED"
        # determinism: rebuild into a second output folder from the same raw data
        recv1 = json.loads((rel_dir / "RELEASE_RECEIPT.json").read_text())
        r3 = build(root, root / CONFIG["raw_dir_name"], root / "OUT2", fp, len(files), A)
        recv2 = json.loads((Path(r3["release"]) / "RELEASE_RECEIPT.json").read_text())
        results["deterministic_content"] = recv1["content_sha256"] == recv2["content_sha256"]
        try:
            build(root, root / CONFIG["raw_dir_name"], root / "OUT3", "0" * 64, len(files), A)
            results["wrong_fingerprint_rejected"] = False
        except SystemExit:
            results["wrong_fingerprint_rejected"] = True
        # incompatible checkpoint (different extract key) is not reused
        wk = root / CONFIG["out_dir_name"] / "WORK" / "EXTRACT"
        results["checkpoints_keyed"] = all("_" in p.stem for p in wk.glob("*.json"))
        results["elapsed_resolved_by_unit_s"] = (rm[rm["role"] == "elapsed_s"]["status"] == "FOUND_RESOLVED_UNIT_s").all()
        results["flow_measured_is_FIAS"] = (rm[rm["role"] == "flow_anode_lpm_1"]["alias"].str.startswith("FIAS")).all() \
            and abs(float(st["flow_anode_lpm"].median()) - 10.0) < 1e-9 and abs(float(st["flow_anode_share_lpm"].median()) - 9.0) < 1e-9
        results["clock_matches_start_plus_elapsed"] = float(np.nanmax(np.abs(sy["clock_offset_s"]))) < 1.0 \
            and int(sy["f_clock_offset_deviates"].sum()) == 0
        results["elapsed_h_consistent"] = int(sy["f_elapsed_h_mismatch"].sum()) == 0
        results["stack_voltage_consistent"] = int(st["f_u_stack_mismatch"].sum()) == 0
        results["load_clock_le_on_clock"] = bool((st["load_h_015"] <= st["on_h"] + 1e-12)[st["on_h"].notna()].all()) \
            and int(st["on_h"].isna().sum()) == 4
        results["cell_audit_written"] = (root / CONFIG["out_dir_name"] / "REPORTS" / "CELL_CHANNEL_AUDIT.csv").is_file()
    results = {k: bool(v) for k, v in results.items()}
    ok = all(results.values())
    print(json.dumps(results, indent=2))
    print(f"SELF-TEST: {'PASS' if ok else 'FAIL'} ({sum(results.values())}/{len(results)})")
    return 0 if ok else 1


# =============================================================================
# 9. MAIN
# =============================================================================
def main():
    ap = argparse.ArgumentParser(description="Julich_3 Step 1: raw public FEKKSS -> FEKKSS_CLEAN_V2 (read-only on raw)")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--verify-only", action="store_true", help="check that an existing release is unchanged")
    ap.add_argument("--force-unlock", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    root = Path(args.root).resolve()
    raw = root / CONFIG["raw_dir_name"]
    out = root / CONFIG["out_dir_name"]
    if not raw.is_dir():
        print(f"STOP: raw folder not found: {raw}")
        return 2
    if out.resolve() == raw.resolve() or raw.resolve() in out.resolve().parents or out.resolve() in raw.resolve().parents:
        print("STOP: output and raw folders must be separate")
        return 2
    out.mkdir(parents=True, exist_ok=True)
    with RunLock(out / "ACTIVE_RUN.lock", args.force_unlock):
        res = build(root, raw, out, CONFIG["expected_release_fingerprint"], CONFIG["expected_file_count"], args)
    print(json.dumps(res, indent=2, default=str))
    return 0 if res.get("status") in ("PASS", "VERIFIED_UNCHANGED") else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
