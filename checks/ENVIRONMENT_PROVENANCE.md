# Runtime environment provenance

## Frozen research run

The scientific receipt files inside the frozen S15 and S11 review archives record these **observed** installed runtime versions:

| Component | Observed version |
|---|---|
| OS | Windows 10 (reported platform string: Windows-10-10.0.26300-SP0) |
| Python | 3.11.18 |
| PyTorch | 2.4.1+cu124 |
| NumPy | 1.26.4 |
| pandas | 2.2.3 |
| PyArrow | 23.0.1 |
| SciPy | 1.17.1 |
| Execution device | CUDA, NVIDIA GeForce RTX 4060 (observed in independent-run console) |
| Existing research environment | `helsinki_hres` |

The S15 and S11 scripts directly import the six primary libraries above. The data-preparation and plotting scripts additionally import `openpyxl`, `matplotlib` and `PIL` (Pillow), among others.

**Accuracy boundary:** The S15 receipt does not record the exact installed `openpyxl`, `matplotlib` or `Pillow` versions, nor the full Conda transitive dependency graph. Thus, `environment.yml` is an evidence-based installation recipe, not an exact export or tested lockfile. The historical publication-figure runtime recorded Matplotlib 3.10.8 under Python 3.12.14, a **different** environment, so it has not been misrepresented as the validated S15 training environment.

## Full environment export, if needed

From the original Windows machine, while the `helsinki_hres` environment is active, the complete environment can be exported by the authors using:

```bat
conda env export --no-builds > environment.full.windows.yml
```

That file should be reviewed for absolute paths, private channels or credentials before publication, then tested in a fresh environment before being called a verified lock. No such full export has been supplied in this repository.
