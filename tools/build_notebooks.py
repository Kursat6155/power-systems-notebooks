#!/usr/bin/env python3
"""Build and execute the four teaching notebooks.

Without ``--check`` the notebooks are written to ``notebooks/`` with stored
outputs.  With ``--check`` every notebook is executed in memory and nothing
is written (used by CI).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

STYLE = r'''ORANGE = "#E8803F"
BLUE = "#3FA7E8"
BG = "#0f172a"
FG = "#e5e7eb"
GRID = "#334155"
plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": BG,
    "savefig.facecolor": BG,
    "text.color": FG,
    "axes.labelcolor": FG,
    "xtick.color": FG,
    "ytick.color": FG,
    "axes.edgecolor": GRID,
    "grid.color": GRID,
    "font.size": 11,
})
'''


NOTEBOOK_01 = [
    (
        "markdown",
        r"""# 01 — AC Load Flow with Newton–Raphson

This notebook solves the IEEE 14-bus test system from first principles in polar
coordinates.  Bus voltages are written as $V_i = |V_i| e^{j\theta_i}$ and the
network is described by its complex bus admittance matrix $Y = G + jB$.
The active and reactive power injections are

$$
P_i = \sum_{j=1}^{n} |V_i||V_j|\bigl(G_{ij}\cos\theta_{ij} + B_{ij}\sin\theta_{ij}\bigr),
\qquad
Q_i = \sum_{j=1}^{n} |V_i||V_j|\bigl(G_{ij}\sin\theta_{ij} - B_{ij}\cos\theta_{ij}\bigr),
$$

where $\theta_{ij} = \theta_i - \theta_j$.  At each iteration the nonlinear
mismatch equations are linearised:

$$
\begin{bmatrix} \Delta P \\ \Delta Q \end{bmatrix}
=
\begin{bmatrix} H & N \\ M & L \end{bmatrix}
\begin{bmatrix} \Delta \theta \\ \Delta |V|/|V| \end{bmatrix}
\quad\text{or}\quad
J\,\Delta x = \Delta S_{\text{mismatch}}.
$$

The package solves $J\,\Delta x = S_{\text{spec}} - S_{\text{calc}}$ in the
non-normalised polar form until $\max|\Delta P|, \max|\Delta Q| < 10^{-8}$ p.u.
""",
    ),
    (
        "code",
        "import matplotlib.pyplot as plt\n"
        "import numpy as np\n"
        "\n"
        "from psnb import case14, run_loadflow",
    ),
    ("code", STYLE),
    (
        "markdown",
        r"""## Code — solve the IEEE 14-bus system

The MATPOWER case14 data are transcribed in `psnb.cases.case14()`.  Bus 1 is
the slack bus, buses 2, 3, 6 and 8 are PV buses, and the remaining buses are
PQ buses.  The transformer taps on branches 4–7, 4–9 and 5–6 are included in
the admittance matrix.
""",
    ),
    (
        "code",
        r'''net = case14()
result = run_loadflow(net)
print(f"Converged in {result.iterations} Newton iterations")
print(f"Total load:      {result.total_load_mw:9.3f} MW")
print(f"Total generation:{result.total_gen_mw:9.3f} MW")
print(f"Total losses:    {result.total_loss_mw:9.3f} MW")

print("\nBus voltages and angles")
print(f"{'Bus':>3} {'|V| (pu)':>12} {'angle (deg)':>14} {'P_gen (MW)':>12} {'Q_gen (Mvar)':>14}")
for name, vm, va, pg, qg in zip(
    result.bus_names, result.vm, result.va_deg, result.p_gen_mw, result.q_gen_mvar
):
    print(f"{name:>3} {vm:12.5f} {va:14.4f} {pg:12.3f} {qg:14.3f}")''',
    ),
    (
        "markdown",
        r"""## Result — voltage profile

Grouping the bars by bus makes it easy to see that the PV buses hold their
setpoints (1.06, 1.045, 1.01, 1.07 and 1.09 p.u.) while PQ buses settle to the
values required by the power balance.
""",
    ),
    (
        "code",
        r'''x = np.arange(len(result.bus_names))
fig, ax = plt.subplots(figsize=(10, 4.8), dpi=140)
ax.bar(x, result.vm, color=BLUE, edgecolor="none", label="NR solution")
for i, bus in enumerate(net.buses):
    if bus.bus_type == "PV":
        ax.plot(i, result.vm[i], "o", color=ORANGE, ms=8, label="PV bus" if i == 1 else None)
ax.set_xticks(x, result.bus_names)
ax.set_xlabel("Bus")
ax.set_ylabel("Voltage magnitude (p.u.)")
ax.set_title("IEEE 14-bus voltage magnitudes (polar Newton–Raphson)")
ax.set_ylim(0.95, 1.10)
ax.grid(True, axis="y", alpha=0.35, linestyle="--")
ax.set_axisbelow(True)
for spine in ax.spines.values():
    spine.set_color(GRID)
ax.legend(frameon=False)
fig.tight_layout()
plt.show()''',
    ),
    (
        "code",
        r'''balance_error = result.total_gen_mw - result.total_load_mw - result.total_loss_mw
print(f"Active-power balance error: {balance_error:.3e} MW")
print("\nLargest branch losses")
for flow in sorted(result.branch_flows, key=lambda f: f.p_loss_mw, reverse=True)[:5]:
    print(
        f"{flow.from_bus:>2}-{flow.to_bus:<2}  "
        f"P_from={flow.p_from_mw:8.3f} MW  loss={flow.p_loss_mw:7.3f} MW"
    )
assert abs(balance_error) < 1e-6''',
    ),
    (
        "markdown",
        r"""## Interpretation

The Newton–Raphson iteration converged quickly (four updates from a flat
start) because the Jacobian captures the full AC network sensitivity.  The
reported branch flows are computed from $I_{ij} = y_{ff}V_i + y_{ft}V_j$ and
their sum satisfies the system active-power balance
$P_{\text{gen}} = P_{\text{load}} + P_{\text{loss}}$.

The remaining reactive power mismatch on the slack machine is determined by
the solution; PV reactive outputs are whatever is needed to hold the specified
voltage magnitudes.  The converter script `examples/validate.py` loads the same
inputs into pandapower and verifies that the maximum differences are below the
tolerance used in the test suite.  Limits on generator reactive power are not
enforced in this educational model, and network shunt elements follow the
MATPOWER data (bus 9 has a 19 Mvar shunt capacitor).
""",
    ),
]


NOTEBOOK_02 = [
    (
        "markdown",
        r"""# 02 — Symmetrical Three-Phase Short Circuit (Zbus Method)

For a balanced three-phase fault at bus $k$, the network is reduced to its
bus admittance matrix with generator subtransient reactances included as
shunt admittances:

$$
Y_{\text{fault}} = Y_{\text{network}} +
\operatorname{diag}\!\left(\frac{1}{j x''_g}\right)_{\text{gen buses}},
\qquad
Z_{\text{bus}} = Y_{\text{fault}}^{-1}.
$$

The Thevenin impedance seen at the faulted bus is $Z_{\text{th},kk} = Z_{\text{bus},kk}$.
With prefault voltage $V_k^{(0)}$,

$$
I_f = \frac{V_k^{(0)}}{Z_{\text{th},kk}},
\qquad
S_f = |V_k^{(0)}|\,|I_f|\,S_{\text{base}},
\qquad
V_i = V^{(0)}\left(1 - \frac{Z_{\text{bus},ik}}{Z_{\text{bus},kk}}\right).
$$

This is the classic textbook fault calculation, assuming a flat prefault
voltage profile and neglecting prefault load currents.
""",
    ),
    (
        "code",
        "import matplotlib.pyplot as plt\n"
        "\n"
        "from psnb import Bus, Generator, Line, Network, symmetrical_fault",
    ),
    ("code", STYLE),
    (
        "markdown",
        r"""## Code — two-bus hand check

A generator with $x'' = 0.2$ p.u. is connected to bus 1 and a line with
$x = 0.1$ p.u. connects bus 1 to the faulted bus 2.  Looking into bus 2 gives
$Z_{\text{th}} = j(0.1 + 0.2) = j0.3$ p.u., hence
$I_f = 1/0.3 = 3.333$ p.u. and $S_f = 333.3$ MVA on 100 MVA.
""",
    ),
    (
        "code",
        r'''hand_net = Network(
    name="two-bus fault example",
    base_mva=100.0,
    buses=[Bus("1", bus_type="slack", base_kv=110.0), Bus("2", base_kv=110.0)],
    lines=[Line("1", "2", r=0.0, x=0.1)],
    generators=[Generator("1", x_subtransient=0.2)],
)
hand = symmetrical_fault(hand_net, "2")
print(f"Z_th        = {hand.z_th_pu:.4f} pu")
print(f"Fault current = {hand.fault_current_pu:.4f} pu = {hand.fault_current_ka:.3f} kA")
print(f"Fault MVA   = {hand.fault_mva:.1f} MVA")
assert abs(hand.fault_current_pu - 1.0 / 0.3) < 1e-9''',
    ),
    (
        "markdown",
        r"""## Code — fault sweep over the 9-bus system

The subtransient reactances below are **illustrative** values chosen only for
this demonstration; the MATPOWER case9 data do not include machine
subtransient parameters.  For each bus we compute the fault current and fault
MVA from a 1.0 p.u. flat prefault voltage.
""",
    ),
    (
        "code",
        r'''from psnb import case9

net9 = case9()
# Illustrative machine reactances (p.u. on 100 MVA), not benchmark data.
x_pp_illustrative = {"1": 0.15, "2": 0.20, "3": 0.25}
rows = []
for bus in net9.buses:
    res = symmetrical_fault(net9, bus.name, x_subtransient=x_pp_illustrative)
    rows.append((bus.name, res.z_th_pu.imag, res.fault_current_pu, res.fault_mva))

print(f"{'Bus':>3} {'X_th (pu)':>11} {'I_f (pu)':>10} {'Fault MVA':>11}")
for name, xth, ipu, mva in rows:
    print(f"{name:>3} {xth:11.4f} {ipu:10.3f} {mva:11.1f}")

names = [r[0] for r in rows]
mvas = [r[3] for r in rows]
fig, ax = plt.subplots(figsize=(8.5, 4.6), dpi=140)
ax.bar(names, mvas, color=[BLUE if n not in {"1", "2", "3"} else ORANGE for n in names])
ax.set_xlabel("Faulted bus")
ax.set_ylabel("Symmetrical fault MVA (100 MVA base)")
ax.set_title("Illustrative 3-phase fault MVA sweep — IEEE 9-bus")
ax.grid(True, axis="y", alpha=0.35, linestyle="--")
ax.set_axisbelow(True)
for spine in ax.spines.values():
    spine.set_color(GRID)
fig.tight_layout()
plt.show()''',
    ),
    (
        "markdown",
        r"""## Interpretation

The two-bus result reproduces the hand calculation $Z_{\text{th}}=j0.3$ p.u.
and $I_f = 3.333$ p.u. exactly.  In the 9-bus sweep the strongest fault
currents occur at the generator buses because the subtransient reactances sit
directly at those buses, while remote load buses are separated by additional
line reactance.

The fault MVA is a useful equipment-sizing indicator: it scales linearly with
the prefault voltage and base MVA.  The result depends strongly on the assumed
machine reactances, which is why the 9-bus numbers are explicitly labelled as
illustrative.  Loads and prefault load flow are neglected in the standard Zbus
first-cycle calculation; bus shunts and line charging from the network data
remain in $Y$.
""",
    ),
]


NOTEBOOK_03 = [
    (
        "markdown",
        r"""# 03 — Economic Dispatch with Quadratic Costs

For generator $i$ with cost

$$
C_i(P_i) = a_i P_i^2 + b_i P_i + c_i,
$$

the incremental cost is $\lambda_i(P_i) = 2a_i P_i + b_i$.  In the lossless
case the dispatch problem is

$$
\min_{P_i} \sum_i C_i(P_i)
\quad\text{subject to}\quad
\sum_i P_i = P_D,\qquad P_i^{\min} \le P_i \le P_i^{\max}.
$$

The KKT conditions require every non-limited unit to have the same incremental
cost $\lambda$:

$$
P_i(\lambda) = \operatorname{clip}\!\left(\frac{\lambda - b_i}{2a_i},\;
P_i^{\min}, P_i^{\max}\right),
\qquad
\sum_i P_i(\lambda) = P_D.
$$

The package solves the scalar $\lambda$ equation by bisection-based lambda
iteration (transmission losses and B-coefficients are not modelled).
""",
    ),
    (
        "code",
        "import matplotlib.pyplot as plt\n"
        "import numpy as np\n"
        "\n"
        "from psnb import GeneratorCost, economic_dispatch",
    ),
    ("code", STYLE),
    (
        "markdown",
        r"""## Code — two units and the equal-incremental-cost rule

Take $a_1=0.01$, $b_1=5$, $a_2=0.02$, $b_2=2$ and $P_D=100$ MW with no active
limits.  The analytic solution gives $\lambda = (100 + 5/0.02 + 2/0.04)
/ (1/0.02 + 1/0.04) = 400/75 = 5.3333$ $/MWh.
""",
    ),
    (
        "code",
        r'''units = [
    GeneratorCost("G1", a=0.01, b=5.0, c=100.0, pmin_mw=0.0, pmax_mw=200.0),
    GeneratorCost("G2", a=0.02, b=2.0, c=50.0, pmin_mw=0.0, pmax_mw=200.0),
]
res = economic_dispatch(units, 100.0)
lam_expected = (100.0 + 5.0 / 0.02 + 2.0 / 0.04) / (1.0 / 0.02 + 1.0 / 0.04)
print(f"lambda = {res.lam:.6f} $/MWh (analytic {lam_expected:.6f})")
for name, p in res.outputs_mw.items():
    print(f"  {name}: P = {p:.4f} MW")
print(f"Total cost = {res.total_cost_per_h:.4f} $/h")
for unit in units:
    ic = 2 * unit.a * res.outputs_mw[unit.name] + unit.b
    print(f"  incremental cost {unit.name} = {ic:.6f} $/MWh")
assert abs(res.lam - lam_expected) < 1e-7''',
    ),
    (
        "markdown",
        r"""## Result — incremental cost curves and the dispatch point

The horizontal line at $\lambda$ intersects each incremental-cost curve at the
dispatch output.  Where a generator reaches $P^{\max}$ its curve lies below the
system $\lambda$, which means it would like to produce more but is blocked by
its limit.
""",
    ),
    (
        "code",
        r'''fig, ax = plt.subplots(figsize=(8.8, 4.8), dpi=140)
for unit, color in zip(units, [BLUE, ORANGE]):
    p = np.linspace(0, 200, 300)
    ic = 2 * unit.a * p + unit.b
    ax.plot(p, ic, color=color, linewidth=2.2, label=f"{unit.name}: 2aP + b")
    pstar = res.outputs_mw[unit.name]
    ax.plot(pstar, 2 * unit.a * pstar + unit.b, "o", color=color, ms=8)
    ax.vlines(pstar, 0, 2 * unit.a * pstar + unit.b, color=color, alpha=0.35, linestyle="--")
ax.axhline(res.lam, color=FG, linewidth=1.2, linestyle=":", label="system lambda")
ax.set_xlabel("Output P (MW)")
ax.set_ylabel("Incremental cost ($/MWh)")
ax.set_title("Equal incremental cost dispatch (lossless, illustrative costs)")
ax.set_xlim(0, 130)
ax.set_ylim(0, 12)
ax.grid(True, alpha=0.3, linestyle="--")
ax.set_axisbelow(True)
for spine in ax.spines.values():
    spine.set_color(GRID)
ax.legend(frameon=False)
fig.tight_layout()
plt.show()''',
    ),
    (
        "markdown",
        r"""## Code — generator limits on a three-unit system

When a cheap unit hits $P^{\max}$, it is clamped and the remaining units share
the residual demand at a common $\lambda$.  Using limits also demonstrates the
feasibility check in the package.
""",
    ),
    (
        "code",
        r'''limited_units = [
    GeneratorCost("G1", 0.01, 5.0, pmin_mw=0.0, pmax_mw=40.0),
    GeneratorCost("G2", 0.02, 2.0, pmin_mw=0.0, pmax_mw=200.0),
]
limited = economic_dispatch(limited_units, 150.0)
print("Demand 150 MW, G1 limited to 40 MW:")
for name, p in limited.outputs_mw.items():
    print(f"  {name}: {p:.3f} MW")
print(f"  lambda = {limited.lam:.4f} $/MWh, cost = {limited.total_cost_per_h:.2f} $/h")
assert abs(limited.outputs_mw["G1"] - 40.0) < 1e-7
assert abs(limited.outputs_mw["G2"] - 110.0) < 1e-7''',
    ),
    (
        "markdown",
        r"""## Interpretation

Without limits the solution is exactly the equal-incremental-cost condition
and agrees with the closed-form analytic answer to machine precision.  The
incremental-cost plot shows the geometric meaning of $\lambda$: each
unconstrained unit's marginal cost equals the system multiplier.

The limited case illustrates the merit-order effect: G1 is cheaper at the
margin up to 40 MW, then becomes clamped at its upper limit while G2 supplies
the residual 110 MW.  Costs and limits here are illustrative teaching inputs.
The model intentionally omits transmission losses, ramp constraints, minimum
up/down times and network congestion, so it is not a market-clearing engine.
""",
    ),
]


NOTEBOOK_04 = [
    (
        "markdown",
        r"""# 04 — Generator Reliability: COPT, LOLP and LOLE

The capacity outage probability table (COPT) is built recursively.  Starting
from the state with zero available capacity,

$$
p_{\text{new}}(c + C_i) \mathrel{+}= p(c)(1 - q_i),
\qquad
p_{\text{new}}(c) \mathrel{+}= p(c)q_i,
$$

where $C_i$ is unit capacity and $q_i$ its forced outage rate (FOR).  For a
given load $L$, the hourly loss-of-load probability is

$$
P_{\text{loss}}(L) = \sum_{c < L} p(c),
\qquad
\text{LOLE} = \sum_{h=1}^{H} P_{\text{loss}}(L_h) \ \text{hours/year},
\qquad
\text{LOLP} = \frac{\text{LOLE}}{H}.
$$

For an 8760-hour yearly load array, LOLE is directly in hours/year and LOLP is
the expected fraction of time with insufficient capacity.  The load order does
not affect the sum, so a sorted load duration curve gives the same indices.
""",
    ),
    (
        "code",
        "import matplotlib.pyplot as plt\n"
        "import numpy as np\n"
        "\n"
        "from psnb import GeneratingUnit, build_copt, reliability_indices",
    ),
    ("code", STYLE),
    (
        "markdown",
        r"""## Code — two identical units, hand calculation

Two 100 MW units with FOR $q=0.02$ have three capacity states:

* 200 MW: $(1-q)^2 = 0.9604$
* 100 MW: $2q(1-q) = 0.0392$
* 0 MW: $q^2 = 0.0004$

For a constant 150 MW load, both the 0 MW and 100 MW states are below the load,
so $\text{LOLP} = 0.0396$ and $\text{LOLE} = 0.0396 \times 8760 = 346.896$ h/yr.
""",
    ),
    (
        "code",
        r'''units = [
    GeneratingUnit("G1", capacity_mw=100.0, forced_outage_rate=0.02),
    GeneratingUnit("G2", capacity_mw=100.0, forced_outage_rate=0.02),
]
copt = build_copt(units)
print(f"{'Capacity (MW)':>14} {'Probability':>12}")
for state in copt:
    print(f"{state.capacity_mw:14.1f} {state.probability:12.6f}")
print(f"Sum of probabilities = {sum(s.probability for s in copt):.12f}")

res = reliability_indices(units, [150.0] * 8760)
print(f"\nAt 150 MW constant load: LOLP = {res.lolp:.6f}, LOLE = {res.lole_hours:.3f} h/year")
assert abs(res.lole_hours - 346.896) < 1e-8''',
    ),
    (
        "markdown",
        r"""## Code — illustrative LOLE versus peak load

The four-unit fleet and the synthetic hourly load shape below are
**illustrative** (not measured fleet data).  The load shape is normalised to
peak 1.0 and scaled across candidate annual peaks to trace a LOLE curve.
""",
    ),
    (
        "code",
        r'''# Illustrative fleet: 500 MW total capacity.
fleet = [
    GeneratingUnit("A", 200.0, 0.05),
    GeneratingUnit("B", 150.0, 0.06),
    GeneratingUnit("C", 100.0, 0.08),
    GeneratingUnit("D", 50.0, 0.10),
]

def illustrative_shape(hours: int = 8760) -> np.ndarray:
    t = np.arange(hours, dtype=float)
    raw = (
        0.72
        + 0.14 * np.sin(2.0 * np.pi * (t - 8.0) / 24.0)
        + 0.05 * np.sin(2.0 * np.pi * t / 168.0)
        + 0.04 * np.cos(2.0 * np.pi * t / 8760.0)
    )
    raw = np.clip(raw, 0.45, None)
    return raw / np.max(raw)

shape = illustrative_shape()
peaks = np.linspace(300.0, 560.0, 27)
lole = [reliability_indices(fleet, shape * peak).lole_hours for peak in peaks]

fig, ax = plt.subplots(figsize=(9.0, 4.8), dpi=140)
ax.plot(peaks, lole, color=ORANGE, linewidth=2.4)
ax.fill_between(peaks, lole, color=BLUE, alpha=0.18)
ax.set_yscale("log")
ax.set_xlabel("Annual peak load (MW)")
ax.set_ylabel("LOLE (hours/year, log scale)")
ax.set_title("Illustrative LOLE vs peak load (synthetic fleet and load shape)")
ax.grid(True, which="both", alpha=0.3, linestyle="--")
ax.set_axisbelow(True)
for spine in ax.spines.values():
    spine.set_color(GRID)
fig.tight_layout()
plt.show()

for peak, value in zip(peaks[::4], lole[::4]):
    print(f"peak {peak:6.1f} MW -> LOLE {value:9.3f} h/year")''',
    ),
    (
        "markdown",
        r"""## Interpretation

The recursive COPT exactly reproduces the hand-computed binomial probabilities
for two identical units, and the constant-load example gives
LOLE = 346.896 h/year.  Because a single outage already leaves only 100 MW
available, a 150 MW load is unserved whenever at least one unit is out.

The illustrative LOLE curve rises steeply (on a log scale) as peak load
approaches total installed capacity; vulnerability increases when the peak
needs almost all units in service.  Real planning studies would use
chronological or multi-state unit data, maintenance schedules, correlated
outages, transmission limits and import contracts.  This module models only
independent two-state generating units and a lossless copper-plate system.
""",
    ),
]


NOTEBOOKS = {
    "01_load_flow.ipynb": NOTEBOOK_01,
    "02_short_circuit.ipynb": NOTEBOOK_02,
    "03_economic_dispatch.ipynb": NOTEBOOK_03,
    "04_reliability_lole.ipynb": NOTEBOOK_04,
}


def build_notebook(cells: list[tuple[str, str]]) -> nbformat.NotebookNode:
    notebook = nbformat.v4.new_notebook()
    notebook.metadata["kernelspec"] = {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    }
    notebook.metadata["language_info"] = {"name": "python"}
    for cell_type, source in cells:
        if cell_type == "markdown":
            notebook.cells.append(nbformat.v4.new_markdown_cell(source))
        elif cell_type == "code":
            notebook.cells.append(nbformat.v4.new_code_cell(source))
        else:
            raise ValueError(f"Unknown cell type: {cell_type}")
    return notebook


def ensure_kernel() -> None:
    from jupyter_client.kernelspec import KernelSpecManager

    manager = KernelSpecManager()
    if "python3" not in manager.find_kernel_specs():
        from ipykernel.kernelspec import install

        install(prefix=sys.prefix, replace=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="execute notebooks in memory without writing files",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    out_dir = repo_root / "notebooks"
    if not args.check:
        out_dir.mkdir(parents=True, exist_ok=True)

    ensure_kernel()
    for filename, cells in NOTEBOOKS.items():
        notebook = build_notebook(cells)
        client = NotebookClient(
            notebook,
            timeout=180,
            kernel_name="python3",
            resources={"metadata": {"path": str(repo_root)}},
        )
        try:
            client.execute()
        except CellExecutionError as exc:
            print(f"ERROR executing {filename}:\n{exc}", file=sys.stderr)
            return 1
        if args.check:
            print(f"OK (executed, not written): {filename}")
        else:
            path = out_dir / filename
            nbformat.write(notebook, path)
            print(f"Wrote executed notebook: {path.relative_to(repo_root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
