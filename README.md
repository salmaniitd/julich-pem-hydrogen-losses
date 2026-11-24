# 100 kW PEM electrolyser: reproducibility data and code

This repository supports the publication *Hold, vent or forecast? A physics-informed
hybrid digital twin quantifies start-stop hydrogen losses of a 100 kW proton
exchange membrane electrolyser under simulated wind-driven operation*.

**One final digital-twin model:** `JULICH3_S15_UNIFIED_DIGITAL_TWIN.py`.
Earlier model development scripts are deliberately excluded from this repository.
The manuscript and journal Supplementary Material Word documents are not uploaded.

## Reproduce the numerical results

The following paths are deliberately preserved because the standalone scripts use
`--root` relative to the repository root:

- `FEKKSS_RAW/`: all 264 original Juelich source measurement files.
- `FEKKSS_CLEAN_V2/`: verified frozen cleaned release (three Parquet tables and metadata).
- `WIND_INPUT_JULICH_S12/`: complete offline input cache for the final model.
- `WIND_INPUT_JULICH_S11/`: separate frozen weather/forecast cache for published forecast comparisons.
- `JULICH3_S15_UNIFIED_DIGITAL_TWIN.py`: the **single final** research model.
- `tools/data_preparation/`: script to rebuild the cleaned data from raw measurements.
- `tools/forecast_evaluation/`: forecast comparison, a distinct experiment and not an older version of the final twin.
- `tools/publication_figures/`: figure regeneration code.
- `figures/main/` and `figures/supplementary/`: 11+13 published figures.
- `data/figure_source/`: editable figure data source workbook.
- `data/figure_evidence/`: compact frozen evaluation evidence needed to reproduce the historical component and forecast panels. The ZIPs are *datasets*, not alternative model versions.
- `results/unified_twin/`: structured final coupled-twin and wind-simulation results.
- `checks/`: checksum manifest, input integrity notes, and release audit.

### Windows / Anaconda Prompt

```bat
conda activate helsinki_hres
cd /d "D:\JULICH_PEM_GITHUB_OFFLINE"
python JULICH3_S15_UNIFIED_DIGITAL_TWIN.py --root . --offline
```

This is the declared final-model entry point. **A complete clean-clone reproduction
has not yet been executed or certified**. Model runs may be compute-intensive;
use `python JULICH3_S15_UNIFIED_DIGITAL_TWIN.py --help` for available options.

To verify (without rebuilding) the frozen cleaned release using the original
preparation script:

```bat
python tools\data_preparation\JULICH3_S1_RAW_TO_CLEAN.py --root . --verify-only
```

To reproduce the separate forecasting analysis:

```bat
python tools\forecast_evaluation\JULICH3_S11_WIND_TWIN_FORECAST_STUDY.py --root . --offline
```

The source data are independently validated via checksums; running from a clean
clone and comparing generated numeric outputs against frozen tables remains a
mandatory reviewer-readiness gate.

## Important scientific boundaries

- Historical digital-twin validation is **conditional replay** using reconstructed
  power and pressure set points, not prospective independent commanded-power testing.
- Forecast experiments use a separately parameterised operating/retention model;
  their absolute losses must not be combined with the final hold-time evaluation.
- Low-current model validation is limited; pressure holding safety **during the
  hold** has not been experimentally established.
- The 15-minute hold is a simulated candidate policy, not a certified plant control setting.

## Provenance and data sharing

Original 100 kW PEM electrolyser measurements: Keller, Rauls, Hehemann and
Müller (2025), Juelich DATA, https://doi.org/10.26165/JUELICH-DATA/FEKKSS.

Please verify upstream source-data redistribution permissions, author consent,
software licence, and Git LFS storage/bandwidth before uploading to GitHub.
The verified raw data remain unchanged. Scientific processing scripts are not
modified by the curation operation, only moved or reorganised.

Original manuscript and Supplementary Material DOCX files are intentionally
absent. This package is staged locally; GitHub publication is a separate action.
