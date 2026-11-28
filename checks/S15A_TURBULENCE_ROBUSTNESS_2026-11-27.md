# S15A: supplementary wind and dispatch robustness
**Execution date:** 27 November 2026. **Status:** author-run PASS; uploaded review archive audited. This is an addendum to the frozen S15 unified digital twin, not a replacement for it.

## Numerical verification
The uploaded `S15A_TURBULENCE_ROBUSTNESS_REVIEW.zip` passed ZIP CRC validation, all 17 receipt-listed artifact SHA-256 checks, and the source-script SHA-256 check. Its baseline table reports 144/144 comparisons passed. There are 211 unique two-year cases (422 annual rows). Runtime reported by the author: 265.35 s.

| Wind source | Original 3 mean ± SD (starts/day) | 30-seed mean ± SD | Observed 30-seed min–max | 95% CI of mean (30 seeds) | CV (%) |
|---|---:|---:|---:|---:|---:|
| NASA POWER | 36.4619 ± 0.0971 | 36.5213 ± 0.1048 | 36.3119–36.7948 | 36.4822–36.5604 | 0.2870 |
| DWD | 28.1035 ± 0.0531 | 28.0978 ± 0.0840 | 27.9042–28.2955 | 28.0664–28.1292 | 0.2989 |
| NASA mapped | 28.8550 ± 0.0335 | 28.8862 ± 0.0941 | 28.6101–29.0930 | 28.8511–28.9214 | 0.3256 |

The 20-to-30 seed mean shifts were 0.0226, 0.0081 and 0.0186 starts/day, respectively. The 95% Student-t interval half-widths were 0.0391, 0.0314 and 0.0351 starts/day. All meet the supplementary numerical targets of 0.10 starts/day for each metric.

| DWD reference turbulence intensity | n | Starts/day mean ± SD | Mean completed off intervals ≤15 min (%) |
|---:|---:|---:|---:|
| 0.00 | 1 | 4.2449 (deterministic) | 33.41 |
| 0.08 | 30 | 17.6790 ± 0.0617 | 75.75 |
| 0.12 | 30 | 24.6524 ± 0.0806 | 79.27 |
| 0.14 | 30 | 28.0978 ± 0.0840 | 80.33 |
| 0.16 | 30 | 31.5193 ± 0.1174 | 81.07 |
| 0.18 | 30 | 34.9132 ± 0.1042 | 81.56 |

Each replicate spans the fixed 731-day weather period; NASA and mapped NASA seeds vary AR(1) and OU realisations, while DWD varies OU only. DWD intensities use common random numbers at the start of each year, matching the reference trajectory's RNG state. The zero-intensity case is deterministic. Results are conditional on the chosen wind inputs, wind model and controller. They do not validate sub-10-min wind physics, quantify independent weather uncertainty, establish safe holding, or provide new hydrogen, SEC or energy results. S15 hydrogen results remain based on the original three seeds and 200 parameter draws; S11 forecast evaluation is unchanged.

## Provenance
- Frozen S15 script SHA-256: `05aa7255b122a2b6fdc8ae05b9bda77db8c96e44ed55f688d46ebcdb886c1911`
- S15 scenario CSV SHA-256: `6e8acd6cff9c451a6be990d06efe9b3efa5f28d518bb6eff826719e18b737f6c`
- Frozen wind manifest SHA-256: `1d46d0d756b3e6e1a608bcefaf56f72d540d313ca1bc4b40226d896ac010f061`
- S15A script SHA-256: `0e7ba6e137c18a146c90102e4c61561e1fc412c013e3e0930c99cc03f201f645`
- Uploaded review ZIP SHA-256: `159ed691599b0f0a8d605302c74e5adacd277d93424b0da280d9673e559fe8d8`

This record summarises the author's uploaded execution outputs (T01, T04, T06, T07 and S15A_RECEIPT). The [original S15A numerical report](../results/turbulence_robustness/S15A_REPORT.md) has been deposited and its Git blob verified against the original archive. The full source script, receipt, nine numerical tables, histograms and three PNG/TIFF figure pairs accompany this record. The separate artifact manifest in `results/turbulence_robustness/S15A_ARTIFACT_MANIFEST.sha256` records the original archive-file hashes. The publication workflow checks the staged Git LFS pointers against those hashes before pushing. No frozen S15 file is modified. Repository visibility was confirmed public on 28 November 2026.
