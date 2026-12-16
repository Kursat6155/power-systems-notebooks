# power-systems-notebooks

Classic power-system calculations — load flow, short circuit, economic dispatch
and generation reliability — implemented from first principles in Python and
cross-checked against pandapower.

[![CI](https://github.com/Kursat6155/power-systems-notebooks/actions/workflows/ci.yml/badge.svg)](https://github.com/Kursat6155/power-systems-notebooks/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)

![IEEE 14-bus voltage profile: our NR vs pandapower](docs/img/voltage_profile_ieee14.png)

## Why

Power-system engineering is easiest to understand when the equations are
visible. This repository is an educational, from-scratch reference
implementation of the core calculations behind steady-state power-system
analysis: bus admittance matrices, Newton–Raphson AC load flow, symmetrical
faults, economic dispatch and generating-capacity reliability. Every module is
small enough to read in one sitting, and the load-flow results are validated
against `pandapower` on the IEEE 9-bus and IEEE 14-bus test systems.

The project is maintained by an electrical engineer (ITU) with Siemens
electrical engineering experience and an M.Sc. in STRATEGOS (critical
infrastructure resilience), and is intended for students, educators and
practitioners who want transparent reference code rather than a black-box
solver.

## Install

```bash
pip install git+https://github.com/Kursat6155/power-systems-notebooks
```

For development (tests, notebook execution, validation against pandapower):

```bash
git clone https://github.com/Kursat6155/power-systems-notebooks
cd power-systems-notebooks
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

Runtime dependencies are only `numpy`; `matplotlib`, `pytest`, `nbformat`,
`nbclient`, `ipykernel` and `pandapower` are in the `dev` extra.

## Quickstart

The snippet below is the same code as `examples/quickstart.py` and runs after
installation:

```python
from psnb import (
    Bus,
    Generator,
    GeneratorCost,
    GeneratingUnit,
    Line,
    Network,
    case14,
    economic_dispatch,
    reliability_indices,
    run_loadflow,
    symmetrical_fault,
)

# 1. AC load flow on the IEEE 14-bus test system
result = run_loadflow(case14())
print(f"IEEE 14-bus: {result.iterations} iterations, {result.total_loss_mw:.2f} MW losses")
print(f"Bus 1 voltage: {result.vm[0]:.4f} p.u. at {result.va_deg[0]:.2f} deg")

# 2. Lossless economic dispatch for two illustrative units (100 MW demand)
units = [
    GeneratorCost("G1", a=0.01, b=5.0, c=100.0),
    GeneratorCost("G2", a=0.02, b=2.0, c=50.0),
]
dispatch = economic_dispatch(units, 100.0)
print(f"Dispatch lambda = {dispatch.lam:.3f} $/MWh, cost = {dispatch.total_cost_per_h:.2f} $/h")
print({k: round(v, 2) for k, v in dispatch.outputs_mw.items()})

# 3. Three-phase fault on a simple two-bus network
fault_net = Network(
    name="two-bus",
    buses=[Bus("1", bus_type="slack"), Bus("2")],
    lines=[Line("1", "2", r=0.0, x=0.1)],
    generators=[Generator("1", x_subtransient=0.2)],
)
fault = symmetrical_fault(fault_net, "2")
print(f"Fault at bus 2: {fault.fault_current_pu:.3f} p.u., {fault.fault_mva:.1f} MVA")

# 4. Generation reliability: two illustrative 100 MW units, FOR = 0.02
fleet = [
    GeneratingUnit("G1", capacity_mw=100.0, forced_outage_rate=0.02),
    GeneratingUnit("G2", capacity_mw=100.0, forced_outage_rate=0.02),
]
rel = reliability_indices(fleet, [150.0] * 8760)
print(f"LOLP = {rel.lolp:.5f}, LOLE = {rel.lole_hours:.3f} h/year")
```

## Features

- `psnb.ybus` — builds the complex bus admittance matrix from dataclass buses,
  lines (`r`, `x`, `b` in p.u.) and tap-changing transformers.
- `psnb.loadflow` — polar Newton–Raphson AC load flow for PQ, PV and slack
  buses with configurable tolerance/max iterations, branch flows, losses and
  a `LoadFlowError` on divergence.
- `psnb.cases` — IEEE 9-bus (WSCC) and IEEE 14-bus test systems in p.u., with
  data transcribed from MATPOWER's `case9.m` and `case14.m` (sources cited in
  the module comments).
- `psnb.fault` — symmetrical three-phase fault current and fault MVA at a bus
  using the Zbus Thevenin method with generator subtransient reactances.
- `psnb.dispatch` — lossless economic dispatch with quadratic cost curves,
  generator limits and lambda iteration.
- `psnb.reliability` — recursive capacity outage probability table (COPT),
  LOLP and LOLE (hours/year for an 8760-entry hourly load array).
- `notebooks/` — four executed teaching notebooks (load flow, short circuit,
  economic dispatch, reliability) built with `tools/build_notebooks.py`.
- `examples/` — runnable validation/quickstart scripts and figure generators.
- `matlab/newton_raphson_case9.m` — optional plain MATLAB/Octave companion
  script for case9 (not tested in CI).

## Validation

`examples/validate.py` loads the same per-unit case data into pandapower via
MATPOWER `ppc` conversion and runs `pandapower.runpp`. The table below is the
actual output of that script; the pytest tolerance is `1e-4` p.u. for voltage
magnitudes and `0.01` degrees for angles.

| Case | max \|ΔV\| (p.u.) | max \|Δθ\| (deg) |
| --- | ---: | ---: |
| IEEE 9-bus (case9) | 6.661e-16 | 1.243e-14 |
| IEEE 14-bus (case14) | 6.661e-16 | 3.553e-14 |

The tests also hand-check the two-bus symmetrical fault current (Zth = j0.3
p.u., If = 3.333 p.u., 333.3 MVA), the analytic equal-incremental-cost
dispatch solution, and the COPT/LOLP/LOLE of two identical units.

![Illustrative LOLE versus peak load](docs/img/lole_vs_peak_load.png)

*The LOLE curve above uses synthetic, illustrative units and a synthetic
hourly load shape generated by `examples/lole_curve.py`; it is not measured or
benchmark fleet data.*

## Assumptions and limitations

- **Load flow:** generator reactive-power limits are not enforced; phase
  shifting transformers are supported by the branch model but not exercised by
  the included cases; no DC power flow or optimal power flow is implemented.
- **Fault calculation:** symmetrical three-phase faults only, via a flat
  prefault voltage (default 1.0 p.u.) and standard Zbus machine reactances;
  prefault load currents and fault resistance are not modelled. The IEEE cases
  do not include subtransient reactances, so case9 sweep values are labelled
  illustrative in the notebook.
- **Economic dispatch:** lossless copper-plate dispatch only; transmission
  losses, B-coefficients, ramp rates, minimum up/down times and network
  constraints are not modelled.
- **Reliability:** independent two-state generating units, no transmission
  constraints, maintenance schedules or correlated outages. LOLE is reported
  in hours per supplied hourly period (hours/year when the array has 8760
  entries).
- **MATLAB script:** provided as a readable companion for comparison and is not
  executed by CI.
- **Validation dependency:** pandapower is only in the `dev`/`validate` extras;
  the pandapower comparison tests skip automatically when it is not installed.

## Project structure

```text
power-systems-notebooks/
├── src/psnb/
│   ├── __init__.py
│   ├── ybus.py
│   ├── loadflow.py
│   ├── cases.py
│   ├── fault.py
│   ├── dispatch.py
│   └── reliability.py
├── tests/
│   ├── test_ybus.py
│   ├── test_loadflow.py
│   ├── test_fault.py
│   ├── test_dispatch.py
│   └── test_reliability.py
├── notebooks/
│   ├── 01_load_flow.ipynb
│   ├── 02_short_circuit.ipynb
│   ├── 03_economic_dispatch.ipynb
│   └── 04_reliability_lole.ipynb
├── tools/build_notebooks.py
├── examples/
│   ├── validate.py
│   ├── lole_curve.py
│   └── quickstart.py
├── docs/img/
│   ├── voltage_profile_ieee14.png
│   └── lole_vs_peak_load.png
├── matlab/newton_raphson_case9.m
├── .github/workflows/ci.yml
├── pyproject.toml
├── CITATION.cff
├── LICENSE
├── CONTRIBUTING.md
└── CHANGELOG.md
```

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and
use the issue templates for bug reports or feature requests. Before opening a
pull request, run:

```bash
ruff check .
pytest -q
python tools/build_notebooks.py --check
```

## Citation

If you use this software in teaching or research, please cite it using
[CITATION.cff](CITATION.cff):

```bibtex
@software{deniz_power_systems_notebooks_2026,
  author  = {Deniz, K{\"u}r{\c{s}}at},
  title   = {power-systems-notebooks},
  year    = {2026},
  version = {0.1.0},
  url     = {https://github.com/Kursat6155/power-systems-notebooks},
  license = {MIT}
}
```

The IEEE cases are sourced from MATPOWER (`case9.m` based on Chow 1982 /
Schulz, Turner and Ewart 1974; `case14.m` converted from the IEEE CDF file);
please cite MATPOWER and the original case sources when reusing that data.

## Author

**Kürşat Deniz** — Electrical Engineer (ITU), Siemens electrical engineering
experience, M.Sc. STRATEGOS (critical infrastructure resilience).

- GitHub: [github.com/Kursat6155](https://github.com/Kursat6155)
- Website: [kursatdeniz.me](https://kursatdeniz.me)
