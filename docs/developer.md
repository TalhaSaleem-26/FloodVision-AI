# Developer setup

The editable package is rooted at `ml/`. [The package metadata](../ml/pyproject.toml) declares Python `>=3.11,<3.13` and the optional `dev` dependencies for pytest and notebooks. The verified local Phase 43 setup used Python 3.12.10 on Windows. The [artifact metadata](../ml/artifacts/production/metadata.json) records Python 3.13.16, PyTorch 2.11.0+cu130 and torchvision 0.26.0+cu130 for the original artifact environment. Use the declared package range for project setup and verify the bundle on your chosen runtime.

## Windows PowerShell

Run from the repository root. Use the existing interpreter directly if the environment is already available.

```powershell
py -3.12 -m venv ml/.venv
Set-Location ml
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe scripts/predict.py --help
```

## Linux shell

This setup follows the package metadata. Phase 44 validation uses Windows. Ensure your Python installation includes venv and that native dependency wheels are available for your platform.

```bash
python3.12 -m venv ml/.venv
cd ml
./.venv/bin/python -m pip install -e '.[dev]'
./.venv/bin/python scripts/predict.py --help
```

CPU is the simplest starting device. For CUDA, use mutually compatible PyTorch and torchvision builds for your system. Record interpreter and package versions when comparing with archived results. Editable installation does not provide the production weights or raw training data. [Bundle requirements](model-card.md) · [Dataset preparation](dataset.md)

## Working with the repository

- Use `ml/src/floodvision/` for reusable code and `ml/scripts/` for command-line entry points.
- Keep experiment parameters in YAML and keep generated checkpoints and analysis outputs separate from the source tree and production bundle files.
- Run [training](training.md), [inference](inference.md), and [tests](testing.md) from `ml/` with the intended environment.
- If initialization fails, verify the bundle filenames and checksums. If raster validation fails, verify channel order and CRS. When memory selection rejects an otherwise valid raster, review the input size, resource limits and disk storage option.
