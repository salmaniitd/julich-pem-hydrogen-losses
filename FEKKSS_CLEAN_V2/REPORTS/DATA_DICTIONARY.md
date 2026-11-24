# FEKKSS_CLEAN_V2 data dictionary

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
