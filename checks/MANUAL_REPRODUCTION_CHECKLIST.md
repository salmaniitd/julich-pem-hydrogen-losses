# Release checklist: verified items and remaining approvals

- [x] No manuscript or Supplementary Material Word documents in the GitHub repository tree.
- [x] All 264 original FEKKSS files are present on GitHub; the offline-release fingerprint passed.
- [x] Frozen cleaned Parquet outputs matched Step-1 receipt SHA-256 values in the author's build.
- [x] Frozen wind caches are present; the reproduced scripts verified the required wind manifests.
- [x] Git LFS configuration and dataset pointer OIDs are recorded.
- [x] Fresh GitHub clone completed full S15 digital-twin simulation with `PASS` (24 Nov 2026).
- [x] Fresh GitHub clone completed separate S11 forecast simulation with `PASS` (24 Nov 2026).
- [x] Reproduction commands and core observed software versions are documented.
- [x] MIT licence text added for original project software, subject to author rights confirmation.
- [ ] Confirm matching all generated numerical outputs beyond reported headline metrics.
- [ ] Confirm an author-approved, placeholder-free Figure 2; compare all exported figure artwork with the final submitted manuscript.
- [ ] Confirm author/institutional software copyright permissions and upstream data redistribution licences.
- [ ] Produce and test a fully exported, transitive locked Windows Conda environment if strict bitwise environment reproduction is required.
- [ ] Perform a final data-privacy, credentials and third-party-rights release check before public visibility.
