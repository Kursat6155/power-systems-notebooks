#!/usr/bin/env python3
"""Build and execute the six teaching notebooks.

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


NOTEBOOK_05 = [
    (
        "markdown",
        r"""# 05 — N-1 Contingency and Resilience Screening

A secure power system must survive the unexpected loss of any single branch.
Following standard contingency-screening practice, we assess the intact
**base case first** and report its pre-existing conditions separately.  For
each branch $k$ we rebuild the network without that branch and check:

0. **Base case** — solve the intact network, record PQ-bus voltages outside
   $[v_{\min}, v_{\max}]$ and branch overloads as `base-case conditions`.
1. **Connectivity** — a breadth-first search on the remaining branches detects
   whether the outage islands part of the network.  Islanded cases stop here.
2. **AC load flow** — the polar Newton–Raphson solver from `psnb.loadflow` is
   run on the surviving network; non-convergence is recorded as `diverged`.
3. **Voltage limits (PQ buses only)** — every load bus must satisfy
   $v_{\min} \le |V_i| \le v_{\max}$.  PV and slack buses are held at their
   generator voltage setpoints, so they are not flagged for voltage limits.
4. **Branch loadings** — apparent flow $S_{ij} = \max(|S_{ij}^{\text{from}}|,
   |S_{ij}^{\text{to}}|)$ is compared with a branch rating $S^{\text{rating}}$.

A contingency counts as a `violations` outcome only when it creates a **new**
violation or **worsens** a pre-existing one beyond a small tolerance (0.005 p.u.
voltage deterioration at a bus already outside the band, or increased loading
on an already-overloaded branch).  Both lists are stored as `new_violations`
and `worsened_violations`; merely inheriting a pre-existing base-case condition
leaves the contingency `secure`.

The severity performance index combines thermal and voltage stress from the new
and worsened violations only:

$$
\text{PI} = \sum_{S_{ij} > S_{ij}^{\text{rating}}}
\left(\frac{S_{ij}}{S_{ij}^{\text{rating}}}\right)^{2n}
+ \sum_{|V_i| \text{ outside band}}
\left(\frac{|V_i| - V_i^{\text{limit}}}{V_i^{\text{limit}}}\right)^2,
\qquad n = 2,
$$

so overloaded branches enter with their loading ratio to the fourth power, and
the index is zero when there are no contingency violations.  Islanding and
divergence are separate non-numeric categories (their severity is `None`), so
they are excluded from the numeric severity ranking (the screening figure shows
islanding as a separate grey hatched bar).

**Ratings:** IEEE 14-bus branches use the published thermal limits (`rate_a`,
MVA) from PGLib-OPF case `pglib_opf_case14_ieee` (IEEE PES PGLib-OPF,
CC BY 4.0, https://github.com/power-grid-lib/pglib-opf), exposed by
`ratings_pglib_case14()` and stored on `case14()` branches.  The optional
`ratings_from_base_case` remains available as a stress-test heuristic
(130 % of base-case apparent flow, 10 MVA floor) but is not the default.
""",
    ),
    (
        "code",
        "from pathlib import Path\n"
        "\n"
        "import matplotlib.pyplot as plt\n"
        "\n"
        "from psnb import (\n"
        "    BranchLoading,\n"
        "    VoltageViolation,\n"
        "    assess_base_case,\n"
        "    case14,\n"
        "    n_minus_1,\n"
        "    ratings_pglib_case14,\n"
        "    resilience_summary,\n"
        "    severity_index,\n"
        ")",
    ),
    ("code", STYLE),
    (
        "markdown",
        r"""## Code — base case first, then screen every branch

All 20 branches (17 lines and 3 transformers) are tripped one at a time.
Voltage limits use the screening defaults $v_{\min}=0.94$, $v_{\max}=1.06$ p.u.
The IEEE 14-bus case fixes PV bus 6 at 1.07 p.u. and bus 8 (a synchronous
condenser) at 1.09 p.u.; because generator buses hold their setpoints they are
excluded from the voltage-limit check.  The remaining pre-existing base-case
condition is the PQ bus 7 voltage just above 1.06 p.u., reported separately
below and not counted against every outage.
""",
    ),
    (
        "code",
        r'''net = case14()
ratings = ratings_pglib_case14()
base = assess_base_case(net, v_min=0.94, v_max=1.06, ratings_mva=ratings)
results = n_minus_1(
    net, v_min=0.94, v_max=1.06, ratings_mva=ratings, base_case=base
)
summary = resilience_summary(results)
ISLANDING_ANNOTATION = "islanding — loss of bus 8 (synchronous condenser)"


def status_text(res):
    return ISLANDING_ANNOTATION if res.status == "islanding" else res.status


def violation_type_counts(res):
    violations = [*res.new_violations, *res.worsened_violations]
    high = sum(
        1
        for violation in violations
        if isinstance(violation, VoltageViolation) and violation.kind == "high"
    )
    low = sum(
        1
        for violation in violations
        if isinstance(violation, VoltageViolation) and violation.kind == "low"
    )
    overload = sum(
        1 for violation in violations if isinstance(violation, BranchLoading)
    )
    return high, low, overload


def severity_text(res):
    pi = severity_index(res)
    return "n/a" if pi is None else f"{pi:.4g}"


print("Base-case conditions (assessed first; PQ buses only)")
print(
    f"status={base.status}  minVm={base.min_vm:.4f}  maxVm={base.max_vm:.4f}  "
    f"conditions={base.condition_count}"
)
if base.voltage_violations:
    for violation in base.voltage_violations:
        print(
            f"  pre-existing voltage violation: bus {violation.bus} = "
            f"{violation.vm:.4f} p.u. ({violation.kind}, limit {violation.limit:.3f})"
        )
else:
    print("  pre-existing voltage violations: none")
if base.overloads:
    for loading in base.overloads:
        print(
            f"  pre-existing overload: {loading.from_bus}-{loading.to_bus} "
            f"at {loading.loading_pct:.1f}%"
        )
else:
    print("  pre-existing overloads: none")
print("  (PV/slack buses held at setpoint are excluded from voltage-limit checks)")

new_total = sum(len(res.new_violations) for res in results)
worsened_total = sum(len(res.worsened_violations) for res in results)
print(
    f"\nContingency summary: total={summary.total}  secure={summary.secure}  "
    f"violations={summary.violations}  islanding={summary.islanding}  "
    f"diverged={summary.diverged}"
)
print(f"Contingency violations: new={new_total}  worsened={worsened_total}")
print(
    f"Violation types (new+worsened): PQ voltage high={summary.pq_voltage_high}  "
    f"PQ voltage low={summary.pq_voltage_low}  overload={summary.overload}"
)

status_width = max(len(status_text(res)) for res in results)
print(
    f"\n{'id':>2} {'branch':<7} {'type':<11} {'status':<{status_width}} "
    f"{'min |V|':>8} {'max |V|':>8} {'new':>3} {'worse':>5} "
    f"{'PQhi':>4} {'PQlo':>4} {'ovl':>3} {'PI':>10}"
)
for res in results:
    min_v = "-" if res.min_vm is None else f"{res.min_vm:.4f}"
    max_v = "-" if res.max_vm is None else f"{res.max_vm:.4f}"
    high, low, overload = violation_type_counts(res)
    print(
        f"{res.outage_id:>2} {res.branch_label:<7} {res.branch_type:<11} "
        f"{status_text(res):<{status_width}} {min_v:>8} {max_v:>8} "
        f"{len(res.new_violations):>3} {len(res.worsened_violations):>5} "
        f"{high:>4} {low:>4} {overload:>3} {severity_text(res):>10}"
    )

print("\nWorst 5 numeric contingencies (islanding excluded from severity ranking)")
for res in summary.worst:
    print(
        f"  {res.outage_id:>2} {res.branch_label:<7} "
        f"{res.status:<10} PI={severity_text(res)}"
    )''',
    ),
    (
        "markdown",
        r"""## Result — what fails and why

The two-panel figure keeps all 20 branch outages on the x axis.  The top panel
shows the worst post-contingency branch loading in % of its PGLib-OPF rating:
orange bars exceed the 100 % thermal limit, muted blue bars stay within rating,
and the islanding outage (10, line 7–8: *islanding — loss of bus 8 (synchronous
condenser)*) is a grey hatched bar because no post-contingency load flow exists.
The bottom panel shows the maximum PQ-bus voltage after each outage: orange
dots are new or worsened high-voltage violations above the 1.06 p.u. limit,
while the thin reference line marks the base-case maximum PQ voltage.
""",
    ),
    (
        "code",
        r'''bus_types = {bus.name: bus.bus_type for bus in net.buses}
base_max_pq = max(
    float(vm)
    for name, vm in zip(base.bus_names, base.vm)
    if bus_types[name] == "PQ"
)
x_positions = list(range(len(results)))
branch_labels = [res.branch_label for res in results]
island_x = [
    index for index, res in enumerate(results) if res.status == "islanding"
]
converged = [
    (index, res)
    for index, res in enumerate(results)
    if res.status != "islanding"
]

fig, (ax_load, ax_volt) = plt.subplots(
    2,
    1,
    figsize=(13.0, 7.6),
    dpi=160,
    sharex=True,
    gridspec_kw={"height_ratios": [1.25, 1.0]},
)
grey = "#64748b"

loadings = []
for index, res in converged:
    worst = max(
        (
            loading.loading_pct
            for loading in res.branch_loadings
            if loading.loading_pct is not None
        ),
        default=0.0,
    )
    loadings.append(worst)
    ax_load.bar(
        index,
        worst,
        width=0.72,
        color=ORANGE if worst > 100.0 else BLUE,
        alpha=1.0 if worst > 100.0 else 0.55,
        edgecolor="none",
        zorder=3,
    )
load_ceiling = max(max(loadings, default=100.0) * 1.12, 120.0)
ax_load.set_ylim(0.0, load_ceiling)
for index in island_x:
    ax_load.bar(
        index,
        load_ceiling,
        width=0.72,
        color=grey,
        edgecolor=grey,
        hatch="///",
        alpha=0.35,
        linewidth=0.0,
        zorder=2,
    )
    ax_load.text(
        index,
        load_ceiling * 0.96,
        "islanding",
        ha="center",
        va="top",
        rotation=90,
        fontsize=8,
        color=FG,
        zorder=5,
    )
ax_load.axhline(100.0, color=FG, linestyle="--", linewidth=1.2, zorder=4)
ax_load.text(
    len(results) - 0.5,
    102.0,
    "100 % rating",
    ha="right",
    va="bottom",
    fontsize=8,
    color=FG,
)
ax_load.set_ylabel("Worst branch loading\n(% of PGLib rating)")
ax_load.set_title(
    "IEEE 14-bus N-1 screening with PGLib-OPF ratings — what fails and why",
    fontsize=13,
    pad=10,
)

volt_y = []
violation_x = []
violation_y = []
other_x = []
other_y = []
for index, res in converged:
    pq_values = [
        float(vm)
        for name, vm in zip(base.bus_names, res.vm)
        if bus_types[name] == "PQ"
    ]
    value = max(pq_values)
    violated = bool(res.new_voltage_violations or res.worsened_voltage_violations)
    volt_y.append(value)
    if value > 1.06 and violated:
        violation_x.append(index)
        violation_y.append(value)
    else:
        other_x.append(index)
        other_y.append(value)

ax_volt.scatter(
    other_x,
    other_y,
    s=52,
    color=BLUE,
    alpha=0.65,
    edgecolors="none",
    zorder=4,
    label="other outages",
)
ax_volt.scatter(
    violation_x,
    violation_y,
    s=62,
    color=ORANGE,
    edgecolors="none",
    zorder=5,
    label="new/worsened violation",
)
ax_volt.axhline(
    1.06,
    color=FG,
    linestyle="--",
    linewidth=1.2,
    label="1.06 p.u. limit",
    zorder=2,
)
ax_volt.axhline(
    base_max_pq,
    color=BLUE,
    linestyle="-",
    linewidth=0.9,
    alpha=0.8,
    label="base case",
    zorder=2,
)
y_values = [*volt_y, base_max_pq, 1.06]
ax_volt.set_ylim(min(y_values) - 0.004, max(y_values) + 0.003)
ax_volt.set_ylabel("Max PQ-bus |V| (p.u.)")
ax_volt.set_xlabel("Outage branch")
ax_volt.set_xticks(x_positions, branch_labels, rotation=45, ha="right", fontsize=8.5)
ax_volt.set_xlim(-0.6, len(results) - 0.4)
ax_volt.legend(
    loc="upper left",
    frameon=True,
    facecolor=BG,
    edgecolor=GRID,
    fontsize=8,
    labelcolor=FG,
)

for axes in (ax_load, ax_volt):
    axes.grid(True, axis="y", alpha=0.25, linestyle="--")
    axes.set_axisbelow(True)
    for spine in axes.spines.values():
        spine.set_color(GRID)

fig.tight_layout()
out_path = Path("docs/img/n1_severity_ieee14.png")
out_path.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(out_path)
plt.show()''',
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


NOTEBOOK_06 = [
    (
        "markdown",
        r"""# 06 — DC Optimal Power Flow and Nodal Prices

Economic dispatch in notebook 03 ignored the transmission network.  Here the
network enters through the lossless DC power-flow approximation: the flow on
branch $k$, from bus $i$ to bus $j$, is linear in the bus angles

$$
F_k = S_{\mathrm{base}}\thinspace b_k (\theta_i - \theta_j),
\qquad
b_k = \frac{x_k}{r_k^2 + x_k^2},
$$

with angles in radians, susceptance $b_k$ in per unit, base power
$S_{\mathrm{base}}$ in MVA and flow in MW.  The convention above is the
**series** susceptance used by the published PGLib/PowerModels DC-OPF
baseline; the alternative pure-reactance convention uses $b_k = 1/x_k$.
Transformer taps are ignored in both.

For a network with branch-bus incidence matrix $A$ and bus susceptance matrix
$B = A^{T} \mathrm{diag}(b) A$, the optimal power flow is the linear programme

$$
\min_{P,\theta} \sum_g c_g P_g
$$

subject to nodal power balance, generator limits and branch limits:

$$
C P - S_{\mathrm{base}} B \theta = D,
\qquad
P_g^{\min} \le P_g \le P_g^{\max},
\qquad
|F_k| \le F_k^{\max},
$$

where $C$ maps generators to buses, $D$ is the bus demand vector in MW and
$F_k^{\max}$ is the branch rating.  The dual variable of the balance equation
at bus $b$ is the **nodal price** $\lambda_b$ (the marginal cost of one more
MWh at that bus), and the dual variable of a binding branch limit is the
**congestion price** $\mu_k \ge 0$ in \$/MWh.  Total load payment minus
generator revenue equals the congestion rent $\sum_k \mu_k F_k^{\max}$.
""",
    ),
    (
        "code",
        "import matplotlib.pyplot as plt\n"
        "import numpy as np\n"
        "\n"
        "from psnb import (\n"
        "    Bus,\n"
        "    Line,\n"
        "    MarketGenerator,\n"
        "    Network,\n"
        "    case5_pjm,\n"
        "    case14_market,\n"
        "    dc_opf,\n"
        "    ptdf,\n"
        ")",
    ),
    ("code", STYLE),
    (
        "markdown",
        r"""## Beginner — one line and two prices solved by hand

Two buses are joined by one line with reactance $x = 0.1$ p.u., base 100 MVA,
so $b = 10$ p.u.  Bus 1 has a cheap generator G1 (cost 10 \$/MWh, up to
200 MW) and bus 2 has an expensive generator G2 (cost 50 \$/MWh, up to
200 MW).  The load is 100 MW at bus 2, and the line is limited to 60 MW.

Without the line limit G1 would serve all 100 MW.  With the limit, bus 1 can
send at most 60 MW, so G1 produces 60 MW and G2 produces the remaining 40 MW:

$$
\text{cost} = 60 \times 10 + 40 \times 50 = 2600
$$

in dollars per hour.

What are the two nodal prices?  One more MWh at bus 1 is supplied by G1 at
its marginal cost, so $\lambda_1 = 10$ \$/MWh.  One more MWh at bus 2 cannot
arrive on the saturated line and must be produced locally by G2, so
$\lambda_2 = 50$ \$/MWh.  The line congestion price is $\mu = 40$ \$/MWh and
the rent is $40 \times 60 = 2400$ \$/h, equal to load payment
$100 \times 50 = 5000$ \$/h minus generator revenue $60 \times 10 + 40 \times 50
= 2600$ \$/h.
""",
    ),
    (
        "code",
        r'''two_bus = Network(
    name="two-bus hand example",
    base_mva=100.0,
    buses=[Bus("1", bus_type="slack"), Bus("2", pd=1.0)],
    lines=[Line("1", "2", 0.0, 0.1, rate_a=60.0)],
)
two_gens = [
    MarketGenerator("G1", "1", 10.0, 200.0),
    MarketGenerator("G2", "2", 50.0, 200.0),
]
hand = dc_opf(two_bus, two_gens, susceptance="reactance")
print("Dispatch (MW):", hand.dispatch_mw)
print("Prices ($/MWh):", hand.prices)
print(f"Cost: {hand.cost_per_h:.2f} $/h")
print(f"Line flow: {hand.flows_mw[0]:.2f} MW")
print(f"Congestion price: {hand.congestion_price[0]:.2f} $/MWh")
print(f"Congestion rent: {hand.congestion_rent:.2f} $/h")
assert abs(hand.dispatch_mw["G1"] - 60.0) < 1e-6
assert abs(hand.dispatch_mw["G2"] - 40.0) < 1e-6
assert abs(hand.cost_per_h - 2600.0) < 1e-6
assert abs(hand.prices["1"] - 10.0) < 1e-6
assert abs(hand.prices["2"] - 50.0) < 1e-6
assert abs(hand.congestion_rent - 2400.0) < 1e-6''',
    ),
    (
        "markdown",
        r"""## Intermediate — the equations and the five-bus market

For a connected network the branch flows can be written directly as linear
functions of the net bus injections $P_{\mathrm{net}} = C P - D$:

$$
F = \mathrm{PTDF}\thinspace P_{\mathrm{net}},
\qquad
\mathrm{PTDF} = \mathrm{diag}(b)\thinspace A_{r}\thinspace B_{rr}^{-1},
$$

where the subscript $r$ removes the reference (slack) bus row and column from
$A$ and $B$.  The function `psnb.dcopf.ptdf` builds this matrix from the
reduced susceptance matrix without calling an optimiser.  The OPF itself is
solved as a linear programme with `scipy.optimize.linprog(method="highs")`;
the nodal prices are the dual variables of the nodal balance equations.

The PJM five-bus market (`case5_pjm`) has 1000 MW of load (300 MW at bus 2,
300 MW at bus 3, 400 MW at bus 4), five generators and six branches.  Line
4-5 is rated 240 MW, and that limit turns out to bind.  The published
PGLib-OPF baseline DC cost is $1.7480 \times 10^4$ \$/h (five significant
digits).
""",
    ),
    (
        "code",
        r'''net5, gens5 = case5_pjm()
res5 = dc_opf(net5, gens5)
print(f"PJM 5-bus cost: {res5.cost_per_h:.4f} $/h")
print(f"{'Generator':<12} {'Bus':>3} {'P (MW)':>10} {'Cost':>8} {'Price':>8}")
for gen in gens5:
    print(
        f"{gen.name:<12} {gen.bus:>3} {res5.dispatch_mw[gen.name]:10.3f} "
        f"{gen.cost:8.2f} {res5.prices[gen.bus]:8.3f}"
    )
print("\nBus prices ($/MWh):")
for bus in net5.buses:
    print(f"  bus {bus.name}: {res5.prices[bus.name]:.4f}")
print("\nBranch flows (MW) and congestion prices ($/MWh):")
for k, branch in enumerate(net5.branches()):
    print(
        f"  {branch.from_bus}-{branch.to_bus}: flow {res5.flows_mw[k]:8.2f} MW, "
        f"rating {branch.rate_a:5.0f} MW, mu {res5.congestion_price[k]:7.3f}"
    )
assert abs(res5.load_payment - res5.generator_revenue - res5.congestion_rent) < 1e-6

# The flows must equal PTDF times net bus injections.
net_injection = np.zeros(len(net5.buses))
index = net5.bus_index()
for gen in gens5:
    net_injection[index[gen.bus]] += res5.dispatch_mw[gen.name]
for bus in net5.buses:
    net_injection[index[bus.name]] -= bus.pd * net5.base_mva
flows_from_ptdf = ptdf(net5, "4") @ net_injection
flows_opf = np.array([res5.flows_mw[k] for k in range(len(net5.branches()))])
print("\nMax |OPF flow - PTDF flow| (MW):", float(np.max(np.abs(flows_opf - flows_from_ptdf))))
assert np.max(np.abs(flows_opf - flows_from_ptdf)) < 1e-6''',
    ),
    (
        "markdown",
        r"""## Advanced — congestion, surprising prices and the line model

### Why a price can exceed the cost of every generator

The congested IEEE 14-bus "api" variant (`case14_market(congested=True)`) has
only two generators, costing 7.92 and 23.27 \$/MWh, yet many bus prices rise
above 40 \$/MWh.  A nodal price is the cost of delivering one more
MWh to that bus, and with a full line that takes both generators.

Take bus 5.  G2 alone cannot serve one more MW there, because part of its
extra output would flow over line 1-5, which is already at its limit.  To keep
that line at 128 MW, G1 must go **down** by 1.403 MW while G2 goes **up** by
2.403 MW:

$$
2.403 \times 23.27 - 1.403 \times 7.92 \approx 44.8
$$

in dollars per MWh.  The extra MW costs almost twice the most expensive
generator because cheap output is given up to make room on the line.  Only
line 1-5 binds, and its congestion price is 92.19 \$/MWh.
""",
    ),
    (
        "code",
        r'''net14, gens14 = case14_market(congested=True)
res14 = dc_opf(net14, gens14)
print(f"IEEE 14-bus api cost: {res14.cost_per_h:.4f} $/h")
for gen in gens14:
    print(
        f"  {gen.name}: {res14.dispatch_mw[gen.name]:8.3f} MW "
        f"(cost {gen.cost:.4f} $/MWh, pmax {gen.pmax_mw:.0f} MW)"
    )
print("\nNodal prices ($/MWh):")
for bus in net14.buses:
    print(f"  bus {bus.name:>2}: {res14.prices[bus.name]:8.4f}")
max_price = max(res14.prices.values())
max_gen_cost = max(gen.cost for gen in gens14)
print(
    f"\nHighest nodal price {max_price:.4f} $/MWh "
    f"vs highest generator cost {max_gen_cost:.4f} $/MWh"
)
assert max_price > max_gen_cost
binding = [k for k, mu in res14.congestion_price.items() if mu > 1e-6]
print("Binding branches:", binding, "-> congestion prices:",
      [round(res14.congestion_price[k], 4) for k in binding])
assert abs(res14.load_payment - res14.generator_revenue - res14.congestion_rent) < 1e-6

fig, ax = plt.subplots(figsize=(9.0, 4.4), dpi=140)
x = np.arange(len(net14.buses))
ax.bar(x, [res14.prices[bus.name] for bus in net14.buses], color=BLUE, label="nodal price")
ax.axhline(gens14[0].cost, color=ORANGE, linestyle="--", linewidth=1.4, label="G1 cost")
ax.axhline(gens14[1].cost, color="#CC79A7", linestyle="--", linewidth=1.4, label="G2 cost")
ax.set_xticks(x, [bus.name for bus in net14.buses])
ax.set_xlabel("Bus")
ax.set_ylabel("Price ($/MWh)")
ax.set_title("Congested IEEE 14-bus: nodal prices exceed both generator costs")
ax.grid(True, axis="y", alpha=0.3, linestyle="--")
ax.set_axisbelow(True)
for spine in ax.spines.values():
    spine.set_color(GRID)
ax.legend(frameon=False, ncol=3)
fig.tight_layout()
plt.show()

# A nodal price equals the finite-difference cost of +0.01 MW demand at that bus.
demand = {bus.name: bus.pd * net14.base_mva for bus in net14.buses}
demand["14"] += 0.01
bumped = dc_opf(net14, gens14, demand_mw=demand)
fd = (bumped.cost_per_h - res14.cost_per_h) / 0.01
print(f"Finite-difference price at bus 14: {fd:.4f} $/MWh "
      f"(reported {res14.prices['14']:.4f})")
assert abs(fd - res14.prices["14"]) < 1e-2''',
    ),
    (
        "markdown",
        r"""### Why removing a line can lower the cost

Each line adds a path, but it also adds a constraint: power divides between
paths by their impedance, not by choice.  A line can therefore push flow onto
a bottleneck.

In the five-bus case line 4-5 is full before and after the outage.  What
changes is how much of it each delivery uses.  With line 3-4 in service, 32 %
of the power sent from Brighton (bus 5) to the load at bus 3 passes over line
4-5.  With line 3-4 open, only 10 % does.  The same 240 MW limit then lets
Brighton, the cheapest generator, produce 594 MW instead of 467 MW, and the
cost falls by 14 %.

This is Braess's paradox in a power grid.  It is a property of this case and
not a recommendation: opening a line removes a reserve path, and this model
does not check whether the grid survives the next outage.
""",
    ),
    (
        "code",
        r'''outage4 = dc_opf(net5, gens5, outage=4)
print(f"Intact cost: {res5.cost_per_h:.4f} $/h")
print(f"Outage of branch 4 (3-4): {outage4.cost_per_h:.4f} $/h")
print(f"Cost reduction: {res5.cost_per_h - outage4.cost_per_h:.4f} $/h")
print("Outage dispatch (MW):", {k: round(v, 2) for k, v in outage4.dispatch_mw.items()})
print("Outage prices ($/MWh):", {k: round(v, 3) for k, v in outage4.prices.items()})
print("Outage binding congestion prices:",
      {k: round(v, 3) for k, v in outage4.congestion_price.items() if v > 1e-6})
assert outage4.cost_per_h < res5.cost_per_h''',
    ),
    (
        "markdown",
        r"""### How the line model changes the answer

The branch susceptance can be defined as $b = x/(r^2 + x^2)$ (**series**
convention, the published PGLib baseline) or $b = 1/x$ (**reactance**
convention).  The IEEE 14-bus lines have resistance that is not negligible
compared with reactance, so the two conventions weight the branches
differently, change the PTDF values and change which limit binds.  On the
congested 14-bus case the series convention binds line 1-5 and costs
4797.60 \$/h.  With the reactance convention the same line carries 126.67 MW,
just under its 128 MW limit, so no branch binds, all nodal prices equal
G2's cost of 23.2695 \$/MWh, and the cost is 4664.36 \$/h.
A difference of about 1 % in one flow decides whether the market is
congested, so the line model must be stated when reporting DC-OPF results.
""",
    ),
    (
        "code",
        r'''res14_react = dc_opf(net14, gens14, susceptance="reactance")
print(f"Series convention:    cost {res14.cost_per_h:.4f} $/h, "
      f"max congestion price {max(res14.congestion_price.values()):.4f} $/MWh")
print(f"Reactance convention: cost {res14_react.cost_per_h:.4f} $/h, "
      f"max congestion price {max(res14_react.congestion_price.values()):.4f} $/MWh")
react_prices = list(res14_react.prices.values())
print(f"Reactance price spread: {max(react_prices) - min(react_prices):.3e} $/MWh")
assert res14_react.cost_per_h < res14.cost_per_h
assert max(res14_react.congestion_price.values()) < 1e-6
assert max(react_prices) - min(react_prices) < 1e-6''',
    ),
    (
        "markdown",
        r"""## Interpretation and limitations

The two-bus example reproduces the hand calculation exactly, and the
finite-difference check confirms the dual interpretation of nodal prices.
The five-bus, 14-bus and congested-variant costs round to the published
PGLib-OPF baseline DC costs (1.7480e4, 2.0515e3 and 4.7976e3 \$/h at five
significant digits).

Limits to keep in mind: the model is **lossless**, has **no reactive power or
voltage magnitudes**, covers **one hour**, has **no unit commitment** (all
generators are available and start-up costs are ignored), enforces **no N-1
security**, and uses standard **test systems** rather than measured utility
data.  Generator costs are linear, not quadratic, and transformer taps are
ignored.  This is a teaching model of market clearing and locational marginal
pricing, not a production market solver.
""",
    ),
    (
        "markdown",
        r"""## Exercises

1. **Beginner.** In the two-bus example above, the line limit is changed from
   60 MW to 30 MW.  Find the dispatch, total cost, both nodal prices and the
   congestion rent.
2. **Intermediate.** In the five-bus PJM case, hold all loads fixed and add
   0.01 MW of demand at bus 5.  Use `dc_opf` to estimate the nodal price at
   bus 5 from the cost increase per MW.  Which value do you get, and why?
3. **Advanced.** In the congested IEEE 14-bus api case, why are all nodal
   prices equal under the $1/x$ susceptance convention, and what value do
   they take?

### Answers

1. Bus 1 can send only 30 MW, so G1 produces 30 MW and G2 produces 70 MW:
   cost $30 \times 10 + 70 \times 50 = 3800$ \$/h.  The prices are still
   $\lambda_1 = 10$ \$/MWh and $\lambda_2 = 50$ \$/MWh because both generators
   remain between their limits.  The line congestion price is
   $\mu = 50 - 10 = 40$ \$/MWh, and the rent is $40 \times 30 = 1200$ \$/h,
   matching load payment $100 \times 50 = 5000$ \$/h minus generator revenue
   $30 \times 10 + 70 \times 50 = 3800$ \$/h.
2. The cost increases by about $0.01 \times 10 = 0.10$ dollars per hour, giving a
   marginal price of 10 \$/MWh, equal to `res5.prices["5"]`.  Brighton at bus 5
   is the marginal unit (cost 10 \$/MWh) and has 133.5 MW of headroom, so it
   serves the extra load locally; no line flow
   changes.  More generally, the finite difference of
   the optimal cost is the nodal price in the LP dual sense.
3. Under $b = 1/x$ the relative branch weights change enough that line 1-5 no
   longer binds: the solution becomes uncongested, so all buses share one
   price.  Generator G1 (cost 7.920951 \$/MWh) reaches its 398 MW limit and G2
   (cost 23.269494 \$/MWh) supplies the remaining 64.97 MW of the 462.97 MW
   load, so every bus price equals 23.269494 \$/MWh and total cost is
   4664.36 \$/h.
""",
    ),
]


NOTEBOOKS = {
    "01_load_flow.ipynb": NOTEBOOK_01,
    "02_short_circuit.ipynb": NOTEBOOK_02,
    "03_economic_dispatch.ipynb": NOTEBOOK_03,
    "04_reliability_lole.ipynb": NOTEBOOK_04,
    "05_n_minus_1_resilience.ipynb": NOTEBOOK_05,
    "06_dc_opf_nodal_prices.ipynb": NOTEBOOK_06,
}


COLAB = "https://colab.research.google.com/github/Kursat6155/power-systems-notebooks/blob/main/notebooks/"

SETUP = """# Installs the package when it is missing, for example in Google Colab.
import importlib.util

if importlib.util.find_spec("psnb") is None:
    %pip install -q git+https://github.com/Kursat6155/power-systems-notebooks@v0.3.0"""


def with_setup(filename: str, cells: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Add an "Open in Colab" badge and an install cell to a notebook."""
    kind, first = cells[0]
    if kind != "markdown":
        raise ValueError(f"{filename} must start with a markdown cell")
    title, _, rest = first.partition("\n")
    badge = f"[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)]({COLAB}{filename})"
    return [(kind, f"{title}\n\n{badge}\n{rest}"), ("code", SETUP), *cells[1:]]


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
        notebook = build_notebook(with_setup(filename, cells))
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
