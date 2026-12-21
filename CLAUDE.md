# CLAUDE.md

## Python environment

- Always use the Python from the conda environment **`qc_pde_watcher`**, e.g.
  `conda run -n qc_pde_watcher python -m pytest` or
  `conda run -n qc_pde_watcher python -m qpdewatch build`.
- Install new packages **only** into this environment
  (`conda run -n qc_pde_watcher python -m pip install ...` or
  `conda install -n qc_pde_watcher ...`). Never install into the global/base
  environment or the system Python.
- The package is installed editable with dev extras
  (`conda run -n qc_pde_watcher python -m pip install -e ".[dev]"`).
