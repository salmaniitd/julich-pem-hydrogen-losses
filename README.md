# 100 kW PEM electrolyser: reproducibility data and code

Companion research repository for *Hold, vent or forecast? A physics-informed hybrid digital twin quantifies start-stop hydrogen losses of a 100 kW proton exchange membrane electrolyser under simulated wind-driven operation*.

**Repository status:** public research release. The final digital twin and the separate forecast evaluation were successfully rerun from a fresh GitHub clone on 24 November 2026. The corresponding console records report `PASS` for both workflows. See [the reproduction record](checks/REPRODUCTION_VERIFICATION_2026-11-24.md) for precise scope and numerical results. Independent comparison of every figure and numerical artifact, and approval of Figure 2 artwork, are separate editorial checks.

## Repository organisation

| Path | Purpose |
|---|---|
| `JULICH3_S15_UNIFIED_DIGITAL_TWIN.py` | **Final digital-twin modelling and hold-policy simulation** |
| `FEKKSS_RAW/` | Original FEKKSS archive, 264 source files |
| `FEKKSS_CLEAN_V2/` | Frozen cleaned release `RELEASE_31ca56cffbf4` and data-quality reports |
| `WIND_INPUT_JULICH_S12/` | Frozen wind inputs used by the final twin |
| `WIND_INPUT_JULICH_S11/` | Frozen inputs for the separate forecast evaluation |
| `tools/data_preparation/` | Raw-to-clean processing and verification script |
| `tools/forecast_evaluation/` | Distinct forecast evaluation, not an alternative final twin |
| `tools/publication_figures/` | Figure-reconstruction workflow |
| `figures/main/` | 11 main figures in PDF, PNG and TIFF |
| `figures/supplementary/` | 13 supplementary figures in PDF, PNG and TIFF |
| `data/figure_source/` | Source workbook and captions |
| `data/figure_evidence/` | Historical experiment evidence needed for individual panels |
| `results/unified_twin/` | Curated numerical output |
| `checks/` | SHA-256 manifest, provenance, reproducibility and release checks |

Development-stage model scripts are not part of the reviewer workflow. The manuscript and Supplementary Material Word files are deliberately excluded.

## Reproduction on Windows / Anaconda Prompt

Install Git, Git LFS and Conda. Use `git lfs pull` after cloning to fetch actual dataset bytes (not pointer text). Clone into a short path to avoid Windows legacy path-length problems.

```bat
git clone https://github.com/salmaniitd/julich-pem-hydrogen-losses.git D:\JULICH_PEM_REPRO
cd /d D:\JULICH_PEM_REPRO
git lfs pull
conda env create -f environment.yml
conda activate julich_pem_repro
```

The `environment.yml` pins the six primary runtime components to versions recorded by the frozen S15/S11 receipts; auxiliary plotting and Excel-reader packages have compatible version ranges because their exact installed versions were not recorded. **This environment recipe is not an independently tested full Conda lockfile.** See [environment provenance](checks/ENVIRONMENT_PROVENANCE.md). The authors' successful run used the existing Windows `helsinki_hres` environment.

Verify the original frozen data without rewriting it:

```bat
python tools\data_preparation\JULICH3_S1_RAW_TO_CLEAN.py --root . --verify-only
```

Run the **final** digital-twin model from the cloned repository:

```bat
python JULICH3_S15_UNIFIED_DIGITAL_TWIN.py --root . --offline
```

Run the **separate** forecast experiment:

```bat
python tools\forecast_evaluation\JULICH3_S11_WIND_TWIN_FORECAST_STUDY.py --root . --offline
```

The two full runs completed successfully from `D:\JULICH_REPRO_TEST` on 24 November 2026 (final twin: 1,320 s; forecast experiment: 282 s). These commands retrain and rerun the respective workflows. The scripts write new results to their own output directories; do not commit the newly generated work products automatically.

## Supplementary S15A turbulence robustness (27 November 2026)

The final S15 model, original three-seed hydrogen/energy results and separate S11 forecast workflow remain unchanged. S15A extends the wind and dispatch analysis to 30 two-year seeds per wind source and paired DWD reference turbulence intensities from 0 to 0.18. The zero-intensity case is deterministic. Original baseline parity: 144/144 PASS; 211 two-year cases; numerical precision targets met. See [verification record](checks/S15A_TURBULENCE_ROBUSTNESS_2026-11-27.md) and [full supplementary results](results/turbulence_robustness/S15A_REPORT.md).

- Source: `tools/turbulence_robustness/JULICH3_S15A_TURBULENCE_ROBUSTNESS.py`
- Results: `results/turbulence_robustness/` (nine CSV tables, off-duration histograms, original report and receipt, and a separate artifact manifest).
- Figures: `figures/supplementary/s15a/` (three PNG/TIFF figure pairs, corresponding to Figs. S14–S16; the original 13 figures are unchanged).

Run from the repository root after `git lfs pull`, using the previously verified environment:

```bat
python tools\turbulence_robustness\JULICH3_S15A_TURBULENCE_ROBUSTNESS.py --root . --workers 4 --seeds 30 --intensity-seeds 30
```

This is a wind/controller sensitivity analysis, not independent high-frequency wind validation or a new hydrogen, SEC, stack-energy or safety assessment. The added evidence is covered by its own manifest; frozen S15 provenance and checks remain intact.

## Scientific scope and interpretation

- Historical twin validation uses **conditional replay** with reconstructed power and pressure set points; it is not prospective validation under independent plant commands.
- Forecast experiments use a distinct operating/retention formulation. Their absolute hydrogen-loss estimates must not be merged with the final hold-time study.
- Low-current validation is limited, and the safety of pressure retention during a hold was not directly established.
- The 15-minute hold is an investigated **simulation policy**, not an approved operating procedure.
- Figure 2 remains an author-artwork checkpoint: the deposited image retains an internal `Fig. X` placeholder; see [Figure 2 artwork note](checks/FIGURE_02_ARTWORK_REVIEW.md).

## Sources, licences and publication

- Raw data origin: Keller, Rauls, Hehemann and Müller, Jülich DATA, https://doi.org/10.26165/JUELICH-DATA/FEKKSS.
- Dataset and weather-source acknowledgements: [DATA_SOURCES.md](DATA_SOURCES.md).
- Original project software: [MIT licence](LICENSE), subject to confirmation that the contributors have the necessary rights to grant it. Third-party data and assets are **not** covered by the MIT software licence; see [LICENSING.md](LICENSING.md).
- Release provenance and integrity: [checks/RELEASE_AUDIT.md](checks/RELEASE_AUDIT.md).

**Public research release.** Authors should confirm source-data redistribution rights, Figure 2 artwork, citation requirements and final release approvals before journal submission. A versioned Zenodo archive is planned upon manuscript acceptance.

## Supplementary S15B external benchmark

Independent reproduction of Guerrero-Rodriguez et al., DOI: https://doi.org/10.3390/hydrogen7040154.

G1 V1.1 reproduces the published results within defined tolerances.
G2 compares Guerrero against the frozen G5 using identical held-out sessions and common evaluation observations.

The primary P4 comparison achieved 28.5%% lower start-up flow RMSE and 31.2%% lower integrated hydrogen-deficit RMSE.

The comparison represents conditional offline reconstruction, not real-time forecasting.
Original S15 and S15A results remain unchanged.

### Reproduction commands

Run from the repository root using the helsinki_hres environment after git lfs pull.

```bat
python JULICH3_S15B_GUERRERO_REPRODUCTION_V1_1.py --root . --workers 12
python JULICH3_S15B_G2_GUERRERO_VS_G5.py --root . --lenient-history
```

To reproduce G2, retain the archived G1 V1.1 receipts and specification files unchanged. Rerun G1 in a separate workspace to preserve those pinned inputs.
A fresh-clone S15B rerun has not yet been independently verified.
