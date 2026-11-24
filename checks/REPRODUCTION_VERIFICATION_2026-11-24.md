# Independent clone reproduction record

**Date:** 24 November 2026

**Source:** Author-provided Anaconda Prompt transcript from a separate GitHub clone at `D:\JULICH_REPRO_TEST`. This document records reported execution results; it is not an independent cryptographic comparison of every generated artifact.

## Final unified digital twin

```bat
python JULICH3_S15_UNIFIED_DIGITAL_TWIN.py --root . --offline
```

| Reported check | Result |
|---|---|
| Frozen input release | `RELEASE_31ca56cffbf4` verified |
| Voltage gate | PASS |
| H2/O2 twin gate | PASS |
| Unified coupled-replay gate | PASS |
| Mandatory acceptance | `FULLY_VALIDATED` |
| Coupled hydrogen R² | 0.706261510544288 |
| Hydrogen predicted/measured ratio | 1.0237335192187416 |
| Current MARE | 0.002178368565968425 |
| Retention f(900 s) | 0.963 |
| Retention f(3600 s) | 0.954 |
| Wind-quantile-mapping validation | `QM_VALIDATED` |
| Runtime | 1,320 s |
| Run | `S15_UNIFIED_DIGITAL_TWIN/RUN_28205fc36190` |
| Console status | `PASS` |

The final scenario calculations completed across NASA, DWD, mapped wind and sensitivity cases.

## Separate forecast-evaluation workflow

```bat
python tools\forecast_evaluation\JULICH3_S11_WIND_TWIN_FORECAST_STUDY.py --root . --offline
```

| Reported check | Result |
|---|---|
| Frozen input release | `RELEASE_31ca56cffbf4` verified |
| Frozen wind input manifest | 30 files verified |
| Gas twin gate | PASS |
| Forecast strategy scenarios | Completed |
| Runtime | 282 s |
| Run | `S11_WIND_TWIN_FORECAST_STUDY/RUN_d88e9f9b33cd` |
| Console status | `PASS` |

The transcript contained pandas `FutureWarning` messages; these were nonfatal and the programs finished successfully.

## Validation boundary

Passing acceptance gates establishes successful independent **execution** from a new clone and close agreement of the headline model metrics. It does not prove file-by-file numerical equality of all reports, full dataset-licence approval, or prospective physical safety. The full Conda environment from the original workstation has not yet been exported and reproduced as a separate installation.
