# FEKKSS_CLEAN_V2 — Step 1 report

Script 2.2.0, created 2026-11-10T03:23:38.991428+00:00, config 31ca56cffbf4.

## Source
- Release fingerprint match: **True** (264 files).
- Measurement workbooks processed: 186; exact duplicates not processed: 11; non-measurement files: 67.
- Parts (measurement sheets): 186; source rows: 1,798,497.

## Exposure clocks (observed lower bounds)

| Stack | logged h | on h (j>=0.05) | load h (j>=0.15) | charge A h/cm2 | h at >= 2 A/cm2 | starts |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 1012.4 | 686.7 | 566.7 | 557.2 | 2.1 | 263 |
| 2 | 1012.4 | 665.2 | 558.7 | 533.2 | 6.2 | 271 |

V1 reference operating hours: 570.6 / 562.6 h. Paper: 1134 h. Sum of both stacks: logged 2024.9 h, load (j>=0.15) 1125.4 h.

## Unit decisions
```
{
 "j_status_stack1": {
  "VERIFIED_BY_CURRENT_OVER_AREA": 172,
  "UNDETERMINED_TOO_FEW_LOADED_ROWS": 14
 },
 "j_status_stack2": {
  "VERIFIED_BY_CURRENT_OVER_AREA": 170,
  "UNDETERMINED_TOO_FEW_LOADED_ROWS": 16
 },
 "h2_status": {
  "RECORDED_UNIT_FARADAY_CONSISTENT": 123,
  "LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT": 49,
  "UNDETERMINED_INSUFFICIENT_LOAD": 13,
  "UNDETERMINED_NEITHER_UNIT_CONSISTENT": 1
 },
 "o2_status": {
  "RECORDED_UNIT_FARADAY_CONSISTENT": 115,
  "LABEL_CONFLICT_ALTERNATIVE_UNIT_FARADAY_CONSISTENT": 50,
  "UNDETERMINED_INSUFFICIENT_LOAD": 13,
  "UNDETERMINED_NEITHER_UNIT_CONSISTENT": 8
 }
}
```

- Parts with on/off events: 158; parts with H2-in-O2 analyser: 66.
- Date conflicts (file name vs metadata): 4; parts with unknown time of day: 0.
- Unexpected units: 0 (see ROLE_MAPPING.csv).

## Integrity
- Rows deleted: 0. Values imputed: 0. Raw files modified: no.
- HEALTH_INDEX = NOT_ESTABLISHED; SOH = NOT_ESTABLISHED; RUL_STATUS = NOT_IDENTIFIABLE_FROM_AVAILABLE_DATA.

## Figures
- FIG_EXPOSURE_CLOCKS.png
- FIG_GAS_UNIT_CHECK.png
