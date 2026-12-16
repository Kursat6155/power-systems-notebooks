# Contributing

Thanks for your interest in improving `power-systems-notebooks`!

## Development setup

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

The package itself depends only on `numpy`. Development extras add `pytest`,
`ruff`, `matplotlib`, notebook tooling and `pandapower` for validation tests.

## Before opening a pull request

Run the same checks as CI:

```bash
ruff check .
pytest -q
python tools/build_notebooks.py --check
```

If you change notebook content, rebuild the stored outputs:

```bash
python tools/build_notebooks.py
```

If you change the validated load-flow cases, regenerate the README figures and
validation table:

```bash
python examples/validate.py
python examples/lole_curve.py
python examples/n1_resilience.py
```

## Guidelines

- Keep runtime dependencies minimal (NumPy only; `pandapower` belongs in the
  `dev`/`validate` extras).
- All new calculations should be implemented from first principles and
  cross-checked against a hand calculation or a trusted reference with explicit
  tolerances in `tests/`.
- Do not invent benchmark results, statistics, or citations. Clearly label any
  illustrative data.
- Keep line length at 100 characters and follow the existing module style.

## Reporting issues

Use the issue templates in `.github/ISSUE_TEMPLATE/`. Include a minimal
reproduction and the Python/package versions.
