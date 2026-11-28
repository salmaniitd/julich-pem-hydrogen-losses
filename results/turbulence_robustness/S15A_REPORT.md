# S15A — turbulence seed robustness

**Scope:** wind and ON/OFF controller only; frozen S15 model and results unchanged. No DNN training or hydrogen/energy conversion analysis.

Original annual baseline parity: PASS. Primary seeds: 30 per source. DWD paired nonzero-intensity seeds: 30 per level.

## Starts/day: original versus extended ensemble

| Source | Ensemble | n | Mean | SD | Min | Max | CV (%) | 95% CI of mean |
|---|---|---:|---:|---:|---:|---:|---:|---|
| NASA | original_3 | 3 | 36.4619 | 0.0971 | 36.3940 | 36.5732 | 0.2664 | [36.2206, 36.7032] |
| NASA | extended | 30 | 36.5213 | 0.1048 | 36.3119 | 36.7948 | 0.2870 | [36.4822, 36.5604] |
| DWD | original_3 | 3 | 28.1035 | 0.0531 | 28.0547 | 28.1601 | 0.1889 | [27.9716, 28.2354] |
| DWD | extended | 30 | 28.0978 | 0.0840 | 27.9042 | 28.2955 | 0.2989 | [28.0664, 28.1292] |
| NASA_QM | original_3 | 3 | 28.8550 | 0.0335 | 28.8208 | 28.8878 | 0.1162 | [28.7717, 28.9383] |
| NASA_QM | extended | 30 | 28.8862 | 0.0941 | 28.6101 | 29.0930 | 0.3256 | [28.8511, 28.9214] |

## Monte Carlo numerical precision

| Source | Seeds | Prior prefix | Mean shift | 95% half-width | Proposed target met |
|---|---:|---:|---:|---:|---|
| NASA | 30 | 20 | 0.0226 | 0.0391 | True |
| DWD | 30 | 20 | 0.0081 | 0.0314 | True |
| NASA_QM | 30 | 20 | 0.0186 | 0.0351 | True |

Targets (proposed for this supplementary analysis): 95% Monte Carlo half-width ≤ 0.10 starts/day and absolute cumulative-mean shift ≤ 0.10 starts/day relative to the preceding ten-seed prefix (or the first three if fewer). These are numerical precision targets, not proof of physical validity.

## Matched DWD turbulence intensity experiment

| I_ref | Independent realisations | Mean starts/day | SD | Mean short-off share (%) |
|---:|---:|---:|---:|---:|
| 0.00 | 1 | 4.2449 | NA | 33.41 |
| 0.08 | 30 | 17.6790 | 0.0617 | 75.75 |
| 0.12 | 30 | 24.6524 | 0.0806 | 79.27 |
| 0.14 | 30 | 28.0978 | 0.0840 | 80.33 |
| 0.16 | 30 | 31.5193 | 0.1174 | 81.07 |
| 0.18 | 30 | 34.9132 | 0.1042 | 81.56 |

## Interpretation boundaries

- Each independent replicate is a seed across the full 731-day period. The two years are not treated as independent seed samples.
- Sample SD and min–max quantify observed seed-to-seed spread. The Student-t interval estimates the conditional Monte Carlo mean; it is not a prediction interval or weather/climate uncertainty interval.
- NASA and NASA_QM change both the AR(1) downscaling and OU turbulence when the seed changes. DWD changes the OU component only.
- Intensity levels are paired within DWD using the identical reference RNG state at each year start. Alternative states do not feed back into the next reference year. The zero-intensity result is deterministic and reported once, without artificial zero-variance replication.
- The off-duration share is computed over completed, non-censored intervals; a stop exactly 900 s is included. Annual boundary reset/censoring matches S15.
- Alternative intensities are illustrative assumptions, not local measurements. Seed convergence cannot validate turbulence against high-frequency observations.
- No new hydrogen savings, losses, SEC or stack-energy claims are made. Those require the full frozen unified twin and cannot be inferred from start counts alone.

Runtime: 265.3 s (including any resumed jobs).
Frozen wind manifest SHA-256: `1d46d0d756b3e6e1a608bcefaf56f72d540d313ca1bc4b40226d896ac010f061`.
