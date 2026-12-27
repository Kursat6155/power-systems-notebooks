# power-systems-notebooks

Classic power-system calculations — load flow, short circuit, economic dispatch,
generation reliability and N-1 contingency/resilience screening — implemented
from first principles in Python and cross-checked against pandapower.

[![CI](https://github.com/Kursat6155/power-systems-notebooks/actions/workflows/ci.yml/badge.svg)](https://github.com/Kursat6155/power-systems-notebooks/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)

![IEEE 14-bus voltage profile: our NR vs pandapower](docs/img/voltage_profile_ieee14.png)


📄 **Project poster:** [PDF](docs/poster/poster.pdf) · [PNG](docs/poster/poster.png) — one-page summary of motivation, method, results and limitations.

## Run it in your browser

No installation needed; Google Colab asks for a Google account.

| Notebook | Read | Run |
| --- | --- | --- |
| AC load flow with Newton-Raphson | [view](notebooks/01_load_flow.ipynb) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Kursat6155/power-systems-notebooks/blob/main/notebooks/01_load_flow.ipynb) |
| Three-phase short circuit | [view](notebooks/02_short_circuit.ipynb) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Kursat6155/power-systems-notebooks/blob/main/notebooks/02_short_circuit.ipynb) |
| Economic dispatch | [view](notebooks/03_economic_dispatch.ipynb) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Kursat6155/power-systems-notebooks/blob/main/notebooks/03_economic_dispatch.ipynb) |
| Generation reliability (LOLP, LOLE) | [view](notebooks/04_reliability_lole.ipynb) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Kursat6155/power-systems-notebooks/blob/main/notebooks/04_reliability_lole.ipynb) |
| N-1 contingency screening | [view](notebooks/05_n_minus_1_resilience.ipynb) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Kursat6155/power-systems-notebooks/blob/main/notebooks/05_n_minus_1_resilience.ipynb) |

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
    assess_base_case,
    case14,
    economic_dispatch,
    n_minus_1,
    ratings_pglib_case14,
    reliability_indices,
    resilience_summary,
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

# 5. N-1 branch contingency screening on IEEE 14-bus (PGLib-OPF thermal ratings)
net14 = case14()
ratings = ratings_pglib_case14()
base14 = assess_base_case(net14, ratings_mva=ratings)
print(
    f"N-1 IEEE 14-bus base-case conditions: "
    f"{len(base14.voltage_violations)} voltage, {len(base14.overloads)} overload"
)
n1 = n_minus_1(net14, ratings_mva=ratings, base_case=base14)
n1_summary = resilience_summary(n1)
new_total = sum(len(result.new_violations) for result in n1)
worsened_total = sum(len(result.worsened_violations) for result in n1)
print(
    f"N-1 IEEE 14-bus: {n1_summary.total} outages, {n1_summary.secure} secure, "
    f"{n1_summary.violations} violations (new={new_total}, worsened={worsened_total}; "
    f"PQ high={n1_summary.pq_voltage_high}, PQ low={n1_summary.pq_voltage_low}, "
    f"overload={n1_summary.overload}), {n1_summary.islanding} islanding"
)
```

Expected output of `examples/quickstart.py`:

```text
IEEE 14-bus: 4 iterations, 13.39 MW losses
Bus 1 voltage: 1.0600 p.u. at 0.00 deg
Dispatch lambda = 5.333 $/MWh, cost = 541.67 $/h
{'G1': 16.67, 'G2': 83.33}
Fault at bus 2: 3.333 p.u., 333.3 MVA
LOLP = 0.03960, LOLE = 346.896 h/year
N-1 IEEE 14-bus base-case conditions: 1 voltage, 0 overload
N-1 IEEE 14-bus: 20 outages, 12 secure, 7 violations (new=8, worsened=2; PQ high=9, PQ low=0, overload=1), 1 islanding
```

## Features

- `psnb.ybus` — builds the complex bus admittance matrix from dataclass buses,
  lines (`r`, `x`, `b` in p.u.) and tap-changing transformers.
- `psnb.loadflow` — polar Newton–Raphson AC load flow for PQ, PV and slack
  buses with configurable tolerance/max iterations, branch flows, losses and
  a `LoadFlowError` on divergence.
- `psnb.cases` — IEEE 9-bus (WSCC) and IEEE 14-bus test systems in p.u., with
  network data transcribed from MATPOWER's `case9.m` and `case14.m` (sources
  cited in the module comments) and published IEEE 14-bus branch thermal
  ratings from PGLib-OPF case `pglib_opf_case14_ieee` via
  `ratings_pglib_case14()`.
- `psnb.fault` — symmetrical three-phase fault current and fault MVA at a bus
  using the Zbus Thevenin method with generator subtransient reactances.
- `psnb.dispatch` — lossless economic dispatch with quadratic cost curves,
  generator limits and lambda iteration.
- `psnb.reliability` — recursive capacity outage probability table (COPT),
  LOLP and LOLE (hours/year for an 8760-entry hourly load array).
- `psnb.contingency` — N-1 branch outage screening on top of our own load flow:
  separate base-case conditions, PQ-only voltage limits, new/worsened violation
  classification broken down by type (PQ voltage high/low, overload), BFS
  islanding detection, convergence handling, published PGLib-OPF IEEE 14-bus
  ratings (with `ratings_from_base_case` as an optional stress-test heuristic)
  and severity-index ranking.
- `notebooks/` — five executed teaching notebooks (load flow, short circuit,
  economic dispatch, reliability, N-1 contingency screening) built with
  `tools/build_notebooks.py`.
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

## N-1 contingency & resilience screening

`psnb.contingency` screens every single-branch outage on top of our own
Newton–Raphson load flow (no pandapower at runtime).  It follows standard
contingency-screening practice:

- **Base case first:** `assess_base_case` solves the intact network and reports
  its pre-existing PQ-bus voltage violations and branch overloads separately as
  `base-case conditions`.  Voltage limits are checked on PQ (load) buses only;
  PV and slack buses are held at generator voltage setpoints and are not
  flagged.
- **Outage comparison:** for each branch in `network.branches()`, the network is
  rebuilt without that branch and graph connectivity is checked with a
  breadth-first search (disconnected remaining graph is recorded as `islanding`
  and the load flow is skipped).  Otherwise the load flow runs (catching
  `LoadFlowError` as `diverged`), and the post-contingency state is compared
  with the base case.  A contingency is classified as `violations` only if it
  creates a **new** violation or **worsens** a pre-existing one beyond tolerance
  (voltage worse by more than 0.005 p.u. at a bus already outside limits, or
  increased loading on an already-overloaded branch); these are stored as
  `new_violations` and `worsened_violations`.  `resilience_summary` counts
  outcomes by status, breaks new + worsened violation entries down by type
  (`pq_voltage_high`, `pq_voltage_low`, `overload`) and returns the worst five
  numeric contingencies.

IEEE 14-bus branches carry the published thermal limits (`rate_a` in MVA) from
PGLib-OPF case `pglib_opf_case14_ieee` (IEEE PES PGLib-OPF, CC BY 4.0,
https://github.com/power-grid-lib/pglib-opf), exposed as
`ratings_pglib_case14()` and stored on `case14()` branches; see `data/NOTICE`.
`ratings_from_base_case(network, margin=1.3)` remains available as an optional
**stress-test heuristic** equal to 130 % of each branch's intact base-case
apparent flow (with a 10 MVA floor).  Those base-flow multiples are synthetic
and intentionally tight, not real thermal ratings.  The severity index is
computed from new and worsened violations only:

```text
PI = sum_{S > S_rating} (S / S_rating)^(2n)
     + sum_{V outside band} ((V - V_limit) / V_limit)^2      (n = 2)
```

so overloads enter at the fourth power of the loading ratio, voltage deviation
terms use the violated limit, and `PI = 0` when there is no contingency
violation.  Islanding and divergence are separate non-numeric categories: their
severity is `None` (not `inf`), and they are excluded from the numeric severity
ranking (the screening figure shows islanding as a separate grey hatched bar).

On IEEE 14-bus with the default 0.94–1.06 p.u. band and published PGLib-OPF
thermal ratings, the base case has one pre-existing condition: PQ bus 7 at
1.0615 p.u. above the 1.06 upper limit (PV bus 6 at 1.07 p.u. and bus 8, the
synchronous condenser, at 1.09 p.u. hold their setpoints and are not flagged);
there are no base-case overloads.  `examples/n1_resilience.py` then reports 20
outages: `secure=12`, `violations=7`, `islanding=1`, `diverged=0`, with 8 new
and 2 worsened violation entries across the 7 flagged outages.  Broken down by
type (new + worsened entries): **9 PQ voltage high, 0 PQ voltage low, 1
thermal overload**.  Outage 0 (line 1–2) is the only thermal violation: it
pushes line 1–5 to 206.0 % of its 128 MVA rating (263.7 MVA).  The other six
flagged outages (11, 12, 13, 14, 17 and 19) are voltage-only high
PQ-bus violations at buses 7, 9, 10 and 11, all just above the 1.06 p.u.
upper limit.  Outage 15 (line 12–13) is `secure`: it inherits the bus 7
base-case condition without creating or worsening any violation.  Outage 10
(line 7–8) is recorded as `islanding — loss of bus 8 (synchronous condenser)`
and excluded from the numeric severity ranking; the screening figure shows it
as a grey hatched islanding bar.  The actual top five
numeric contingencies from that run (type columns count new + worsened entries):

| Rank | Outage id | Branch | Type | Status | min \|V\| (p.u.) | max \|V\| (p.u.) | New | Worsened | PQ V-high | PQ V-low | Overload | Severity |
| ---: | ---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0 | 1–2 | Line | violations | 0.9935 | 1.0900 | 1 | 0 | 0 | 0 | 1 | 18.02 |
| 2 | 19 | 5–6 | Transformer | violations | 1.0100 | 1.0900 | 3 | 0 | 3 | 0 | 0 | 6.715e-05 |
| 3 | 17 | 4–7 | Transformer | violations | 1.0100 | 1.0900 | 0 | 1 | 1 | 0 | 0 | 5.696e-05 |
| 4 | 11 | 7–9 | Line | violations | 1.0100 | 1.0900 | 0 | 1 | 1 | 0 | 0 | 4.429e-05 |
| 5 | 14 | 10–11 | Line | violations | 1.0100 | 1.0900 | 1 | 0 | 1 | 0 | 0 | 1.088e-05 |

![IEEE 14-bus N-1 screening: worst branch loading and max PQ voltage](docs/img/n1_severity_ieee14.png)

*IEEE 14-bus N-1 screening with PGLib-OPF ratings — what fails and why.  Top
panel: worst post-contingency branch loading in % of the PGLib-OPF rating for
each of the 20 branch outages; the dashed line marks 100 %, bars above it are
orange, bars within rating are muted blue, and islanding (outage 10, line 7–8:
islanding — loss of bus 8 (synchronous condenser)) is a grey hatched bar.
Bottom panel: maximum PQ-bus voltage per outage as dots, with the 1.06 p.u.
limit dashed; new or worsened high-voltage violations above the limit are
orange, and the thin reference line marks the base-case maximum PQ voltage.
The plot is produced by `examples/n1_resilience.py` and
`notebooks/05_n_minus_1_resilience.ipynb` using the published PGLib-OPF case14
thermal ratings (IEEE PES PGLib-OPF, CC BY 4.0; see `data/NOTICE`).*

In plain terms, line 1–2 is the thermal bottleneck in this test case: its
outage transfers flow onto the 1–5 corridor, which exceeds its 128 MVA PGLib
rating at 206 % loading.  The remaining flagged contingencies are mild
upper-voltage-limit exceedances at PQ buses 7, 9, 10 and 11, while line 7–8 is
a graph bridge that islands bus 8 regardless of its rating.  That is a generic
graph-and-flow observation from this test case, not a claim about any real grid.
The optional pandapower test cross-checks post-contingency voltages for two
outages to within `1e-4` p.u. and skips automatically when pandapower is
missing.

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
- **N-1 contingency screening:** static single-branch outages only; no
  generation redispatch, reactive limits, protection/switching or outage
  probabilities.  IEEE 14-bus default ratings are published PGLib-OPF thermal
  limits; `ratings_from_base_case` is an optional synthetic stress-test
  heuristic (130 % of base flow).  Base-case PQ voltage conditions and
  overloads are reported separately and only new or worsened violations count
  against a contingency; PV/slack buses are held at setpoints and excluded from
  voltage-limit checks.  Summary counts are broken down into PQ voltage high,
  PQ voltage low and overload.  Islanding and divergence are separate
  non-numeric categories excluded from severity ranking.  A real
  planning study needs validated equipment ratings and operating limits.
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
│   ├── reliability.py
│   └── contingency.py
├── tests/
│   ├── test_ybus.py
│   ├── test_loadflow.py
│   ├── test_fault.py
│   ├── test_dispatch.py
│   ├── test_reliability.py
│   └── test_contingency.py
├── notebooks/
│   ├── 01_load_flow.ipynb
│   ├── 02_short_circuit.ipynb
│   ├── 03_economic_dispatch.ipynb
│   ├── 04_reliability_lole.ipynb
│   └── 05_n_minus_1_resilience.ipynb
├── tools/build_notebooks.py
├── examples/
│   ├── validate.py
│   ├── lole_curve.py
│   ├── n1_resilience.py
│   └── quickstart.py
├── data/
│   └── NOTICE
├── docs/img/
│   ├── voltage_profile_ieee14.png
│   ├── lole_vs_peak_load.png
│   └── n1_severity_ieee14.png
├── matlab/newton_raphson_case9.m
├── .github/workflows/ci.yml
├── pyproject.toml
├── CITATION.cff
├── LICENSE
├── CONTRIBUTING.md
└── CHANGELOG.md
```

## Related projects

- [grid-operator-sim](https://github.com/Kursat6155/grid-operator-sim): frequency, cascades and a year of grid operation, with a [browser game](https://kursat6155.github.io/grid-operator-sim/).
- [microgrid-energy-manager](https://github.com/Kursat6155/microgrid-energy-manager): rules, optimisation and reinforcement learning compared on one microgrid and one unseen year.
- [problem-of-the-week](https://github.com/Kursat6155/problem-of-the-week): one short engineering problem every week with a machine-checked answer.
- [guard-the-grid](https://github.com/Kursat6155/guard-the-grid): stop false meter readings that no alarm can see, at the lowest possible price
- [fewer-lines-more-power](https://github.com/Kursat6155/fewer-lines-more-power): switch off power lines and deliver more, with a proven maximum

All projects by topic: [topic explorer](https://kursat6155.github.io/strategos-portfolio/).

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
  version = {0.2.0},
  url     = {https://github.com/Kursat6155/power-systems-notebooks},
  license = {MIT}
}
```

The IEEE cases are sourced from MATPOWER (`case9.m` based on Chow 1982 /
Schulz, Turner and Ewart 1974; `case14.m` converted from the IEEE CDF file);
please cite MATPOWER and the original case sources when reusing that data.
IEEE 14-bus branch thermal ratings (`rate_a`) are from PGLib-OPF case
`pglib_opf_case14_ieee` (IEEE PES PGLib-OPF, CC BY 4.0,
https://github.com/power-grid-lib/pglib-opf); see `data/NOTICE`.

## Author

**Kürşat Deniz** — Electrical Engineer (ITU), Siemens electrical engineering
experience, M.Sc. STRATEGOS (critical infrastructure resilience).

- GitHub: [github.com/Kursat6155](https://github.com/Kursat6155)
- Website: [kursatdeniz.me](https://kursatdeniz.me)
