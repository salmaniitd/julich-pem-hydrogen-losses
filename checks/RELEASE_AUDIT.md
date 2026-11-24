# Reviewer-focused repository audit

**Status: CLEAN-CLONE EXECUTION PASS; FINAL ARTWORK AND PUBLIC-RELEASE APPROVAL PENDING**

## Inventory and structural integrity

- Main model at repository root: `JULICH3_S15_UNIFIED_DIGITAL_TWIN.py`.
- Jülich original source files: 264; source fingerprint verified in the offline curation.
- Verified cleaned data release: `FEKKSS_CLEAN_V2/RELEASE_31ca56cffbf4`, three Parquet SHA-256 checks passed.
- Final wind and forecast input caches: S12 and S11.
- Main figures: 11; supplementary figures: 13; PDF, PNG and TIFF versions.
- Manuscript and Supplementary Material Word files intentionally excluded.
- Large scientific data tracked using Git LFS pointers and retrieved in the author's fresh-clone run.

## Independent execution

On 24 November 2026, the author reported successful full S15 and S11 execution from a freshly cloned GitHub repository. Both returned `status: PASS` and reproduced the key S15 coupled-replay metrics. Full details are in [REPRODUCTION_VERIFICATION_2026-11-24.md](REPRODUCTION_VERIFICATION_2026-11-24.md).

## Remaining approval boundaries (nonblocking for a private research repository)

- Figure 2 contains an internal `Fig. X` placeholder and requires an author-approved final source; see [FIGURE_02_ARTWORK_REVIEW.md](FIGURE_02_ARTWORK_REVIEW.md).
- Software MIT licence is selected; co-author/institutional ownership approval remains necessary for a public grant.
- Dataset redistribution, attribution and public-release permissions remain to be confirmed.
- The provided `environment.yml` is pinned for the six observed primary scientific dependencies, but not yet a validated full platform lockfile.
- A file-by-file numerical comparison and figure-artwork sign-off have not been certified.
