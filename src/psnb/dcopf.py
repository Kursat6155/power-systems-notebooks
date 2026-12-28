"""DC optimal power flow with nodal prices (lossless linear programme).

The DC power-flow model is lossless and linear.  Each branch ``k`` between
buses ``i`` and ``j`` carries

$$
F_k = S_{\\text{base}}\\, b_k (\\theta_i - \\theta_j) \\quad [\\text{MW}],
$$

where ``b_k`` is the branch susceptance in per unit and ``\\theta`` is the
vector of bus angles in radians.  Two susceptance conventions are supported:

* ``"series"``: ``b = x / (r^2 + x^2)`` (series susceptance magnitude), the
  convention used by the published PGLib/PowerModels DC-OPF baseline;
* ``"reactance"``: ``b = 1 / x`` (pure-reactance approximation).

Transformer taps are ignored in both conventions.

The optimal power flow chooses generator outputs and bus angles that minimise
total generation cost subject to nodal power balance, generator limits and
branch thermal limits.  The dual variables of the nodal balance constraints are
the locational marginal prices at the buses; the dual variables of the branch
limits are the congestion prices.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog

from .ybus import Network


class DcOpfError(RuntimeError):
    """Raised when the DC optimal power flow cannot be solved."""


@dataclass
class MarketGenerator:
    """A generator offered into a DC-OPF market.

    ``cost`` is the linear marginal cost in $/MWh.  ``pmax_mw`` and
    ``pmin_mw`` are the output limits in MW.
    """

    name: str
    bus: str
    cost: float
    pmax_mw: float
    pmin_mw: float = 0.0


@dataclass
class DcOpfResult:
    """Solution of a DC optimal power flow.

    Dictionaries are keyed by generator name, bus name or branch index
    (the index in ``network.branches()``).
    """

    cost_per_h: float
    dispatch_mw: dict[str, float]
    prices: dict[str, float]
    flows_mw: dict[int, float]
    congestion_price: dict[int, float]
    theta_rad: dict[str, float]
    load_payment: float
    generator_revenue: float
    congestion_rent: float


def _branch_susceptance(r: float, x: float, convention: str) -> float:
    if convention == "series":
        denom = r * r + x * x
        if denom == 0.0:
            raise ValueError("Branch with zero series impedance cannot be modelled")
        return x / denom
    if convention == "reactance":
        if x == 0.0:
            raise ValueError("Branch with zero reactance cannot use the reactance convention")
        return 1.0 / x
    raise ValueError(f"Unknown susceptance convention: {convention!r}")


def _network_arrays(network: Network, susceptance: str) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """Return incidence matrix, branch susceptances and branch indices in use."""

    n_bus = len(network.buses)
    index = network.bus_index()
    if len(index) != n_bus:
        raise ValueError("Duplicate bus names in network")
    branches = network.branches()
    n_branch = len(branches)
    incidence = np.zeros((n_branch, n_bus), dtype=float)
    b_values = np.zeros(n_branch, dtype=float)
    for k, branch in enumerate(branches):
        try:
            i = index[branch.from_bus]
            j = index[branch.to_bus]
        except KeyError as exc:
            raise ValueError(f"Unknown bus in branch: {exc.args[0]}") from exc
        incidence[k, i] = 1.0
        incidence[k, j] = -1.0
        b_values[k] = _branch_susceptance(branch.r, branch.x, susceptance)
    return incidence, b_values, list(range(n_branch))


def _is_connected(network: Network, removed_branch: int | None) -> bool:
    n_bus = len(network.buses)
    if n_bus == 0:
        return False
    adjacency: list[list[int]] = [[] for _ in range(n_bus)]
    index = network.bus_index()
    for k, branch in enumerate(network.branches()):
        if removed_branch is not None and k == removed_branch:
            continue
        i = index[branch.from_bus]
        j = index[branch.to_bus]
        adjacency[i].append(j)
        adjacency[j].append(i)
    seen = [False] * n_bus
    seen[0] = True
    queue = deque([0])
    count = 1
    while queue:
        node = queue.popleft()
        for neighbour in adjacency[node]:
            if not seen[neighbour]:
                seen[neighbour] = True
                count += 1
                queue.append(neighbour)
    return count == n_bus


def _slack_bus(network: Network) -> str:
    for bus in network.buses:
        if bus.bus_type == "slack":
            return bus.name
    return network.buses[0].name


def _reduce_ptdf(
    incidence: np.ndarray,
    b_values: np.ndarray,
    slack_index: int,
) -> np.ndarray:
    """Return the branch-by-bus PTDF matrix with zero sensitivity at the slack bus."""

    n_bus = incidence.shape[1]
    keep = [i for i in range(n_bus) if i != slack_index]
    b_bus = incidence.T @ (b_values[:, None] * incidence)
    b_red = b_bus[np.ix_(keep, keep)]
    try:
        inv_b_red = np.linalg.inv(b_red)
    except np.linalg.LinAlgError as exc:
        raise DcOpfError("Network is disconnected; reduced susceptance matrix is singular") from exc
    ptdf = np.zeros((incidence.shape[0], n_bus), dtype=float)
    ptdf[:, keep] = (b_values[:, None] * incidence[:, keep]) @ inv_b_red
    return ptdf


def ptdf(network: Network, slack: str, susceptance: str = "series") -> np.ndarray:
    """Return the DC power-transfer distribution factor matrix.

    The returned array has shape ``(n_branches, n_buses)`` and gives the change
    in branch flow in MW for a 1 MW injection increase at each bus (withdrawn at
    the slack bus).  Branch order follows ``network.branches()`` and bus order
    follows ``network.buses``.  The slack bus column is zero.
    """

    if susceptance not in {"series", "reactance"}:
        raise ValueError(f"Unknown susceptance convention: {susceptance!r}")
    index = network.bus_index()
    if slack not in index:
        raise ValueError(f"Unknown slack bus: {slack!r}")
    if not _is_connected(network, None):
        raise DcOpfError("Network is disconnected; PTDF is not defined")
    incidence, b_values, _ = _network_arrays(network, susceptance)
    return _reduce_ptdf(incidence, b_values, index[slack])


def _demand_vector(
    network: Network,
    demand_mw: Mapping[str, float] | None,
) -> np.ndarray:
    index = network.bus_index()
    if demand_mw is None:
        return np.array([bus.pd * network.base_mva for bus in network.buses], dtype=float)
    if not isinstance(demand_mw, Mapping):
        raise ValueError("demand_mw must be a mapping from bus name to MW")
    demand = np.zeros(len(network.buses), dtype=float)
    for bus_name, value in demand_mw.items():
        if bus_name not in index:
            raise ValueError(f"Unknown bus in demand: {bus_name!r}")
        demand[index[bus_name]] = float(value)
    return demand


def dc_opf(
    network: Network,
    generators: list[MarketGenerator],
    *,
    limits: bool = True,
    demand_mw: Mapping[str, float] | None = None,
    outage: int | None = None,
    susceptance: str = "series",
) -> DcOpfResult:
    """Solve a lossless DC optimal power flow.

    Parameters
    ----------
    network:
        Network providing buses, branches and default loads (``bus.pd``).
    generators:
        Offered generators with linear costs in $/MWh.
    limits:
        Enforce branch thermal limits ``rate_a`` when ``True``.
    demand_mw:
        Optional mapping from bus name to demand in MW.  When omitted the
        network loads ``bus.pd * network.base_mva`` are used.
    outage:
        Optional branch index to take out of service.
    susceptance:
        ``"series"`` (``x/(r^2+x^2)``) or ``"reactance"`` (``1/x``).

    Raises
    ------
    ValueError
        For invalid input (unknown bus, ``pmin > pmax``, unknown convention).
    DcOpfError
        When the outage splits the network or the problem is infeasible.
    """

    if susceptance not in {"series", "reactance"}:
        raise ValueError(f"Unknown susceptance convention: {susceptance!r}")
    if not generators:
        raise ValueError("At least one generator is required")
    index = network.bus_index()
    if len(index) != len(network.buses):
        raise ValueError("Duplicate bus names in network")

    names: set[str] = set()
    for gen in generators:
        if gen.name in names:
            raise ValueError(f"Duplicate generator name: {gen.name!r}")
        names.add(gen.name)
        if gen.bus not in index:
            raise ValueError(f"Generator {gen.name!r} connects to unknown bus {gen.bus!r}")
        if gen.pmin_mw > gen.pmax_mw:
            raise ValueError(f"Generator {gen.name!r} has pmin_mw > pmax_mw")

    branches = network.branches()
    n_branch = len(branches)
    if outage is not None:
        if not isinstance(outage, (int, np.integer)) or not 0 <= int(outage) < n_branch:
            raise ValueError(f"Outage branch index out of range: {outage!r}")
        outage = int(outage)
        if not _is_connected(network, outage):
            raise DcOpfError(
                f"Outage of branch {outage} ({branches[outage].from_bus}-"
                f"{branches[outage].to_bus}) splits the network into islands"
            )
    elif not _is_connected(network, None):
        raise DcOpfError("Network is disconnected")

    demand = _demand_vector(network, demand_mw)
    n_bus = len(network.buses)
    n_gen = len(generators)

    incidence, b_values, _ = _network_arrays(network, susceptance)
    active_branches = [k for k in range(n_branch) if k != outage]
    if outage is not None:
        b_values = b_values.copy()
        b_values[outage] = 0.0

    # Variables: [P_g (MW), theta (rad)] for all buses.
    # Node balance: sum_g P_g - S_base * B_bus * theta = demand.
    b_bus = incidence.T @ (b_values[:, None] * incidence)
    a_eq = np.zeros((n_bus, n_gen + n_bus), dtype=float)
    for g_index, gen in enumerate(generators):
        a_eq[index[gen.bus], g_index] = 1.0
    a_eq[:, n_gen:] = -network.base_mva * b_bus
    b_eq = demand

    slack_index = index[_slack_bus(network)]
    bounds: list[tuple[float | None, float | None]] = [
        (float(gen.pmin_mw), float(gen.pmax_mw)) for gen in generators
    ]
    for bus_index in range(n_bus):
        if bus_index == slack_index:
            bounds.append((0.0, 0.0))
        else:
            bounds.append((None, None))

    limited = [
        k
        for k in active_branches
        if limits and branches[k].rate_a is not None and branches[k].rate_a > 0.0
    ]
    a_ub = np.zeros((2 * len(limited), n_gen + n_bus), dtype=float)
    b_ub = np.zeros(2 * len(limited), dtype=float)
    for row_index, k in enumerate(limited):
        branch = branches[k]
        i = index[branch.from_bus]
        j = index[branch.to_bus]
        scale = network.base_mva * b_values[k]
        # +F_k <= rate_a
        a_ub[2 * row_index, n_gen + i] = scale
        a_ub[2 * row_index, n_gen + j] = -scale
        b_ub[2 * row_index] = float(branch.rate_a)
        # -F_k <= rate_a
        a_ub[2 * row_index + 1, n_gen + i] = -scale
        a_ub[2 * row_index + 1, n_gen + j] = scale
        b_ub[2 * row_index + 1] = float(branch.rate_a)

    objective = np.zeros(n_gen + n_bus, dtype=float)
    for g_index, gen in enumerate(generators):
        objective[g_index] = gen.cost

    result = linprog(
        objective,
        A_ub=a_ub if len(limited) else None,
        b_ub=b_ub if len(limited) else None,
        A_eq=a_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
    )
    if not result.success:
        raise DcOpfError(f"DC OPF is infeasible or failed: {result.message}")
    if result.x is None or result.eqlin is None or result.eqlin.marginals is None:
        raise DcOpfError("DC OPF returned an incomplete solution")

    x = np.asarray(result.x, dtype=float)
    dispatch = {gen.name: float(x[g_index]) for g_index, gen in enumerate(generators)}
    theta_vec = x[n_gen:]
    theta = {
        bus.name: float(theta_vec[i]) for i, bus in enumerate(network.buses)
    }

    flows: dict[int, float] = {k: 0.0 for k in range(n_branch)}
    for k in active_branches:
        branch = branches[k]
        i = index[branch.from_bus]
        j = index[branch.to_bus]
        flows[k] = float(network.base_mva * b_values[k] * (theta_vec[i] - theta_vec[j]))

    congestion: dict[int, float] = {k: 0.0 for k in range(n_branch)}
    if len(limited):
        marginals = np.asarray(result.ineqlin.marginals, dtype=float)
        for row_index, k in enumerate(limited):
            mu_plus = max(-float(marginals[2 * row_index]), 0.0)
            mu_minus = max(-float(marginals[2 * row_index + 1]), 0.0)
            congestion[k] = max(mu_plus, mu_minus)

    balance_marginals = np.asarray(result.eqlin.marginals, dtype=float)
    prices = {
        bus.name: float(balance_marginals[i]) for i, bus in enumerate(network.buses)
    }

    load_payment = float(
        sum(
            demand[i] * float(balance_marginals[i])
            for i in range(n_bus)
            if demand[i] != 0.0
        )
    )
    generator_revenue = float(
        sum(
            dispatch[gen.name] * prices[gen.bus]
            for gen in generators
        )
    )
    congestion_rent = float(
        sum(
            congestion[k] * float(branches[k].rate_a)
            for k in limited
        )
    )

    return DcOpfResult(
        cost_per_h=float(result.fun),
        dispatch_mw=dispatch,
        prices=prices,
        flows_mw=flows,
        congestion_price=congestion,
        theta_rad=theta,
        load_payment=load_payment,
        generator_revenue=generator_revenue,
        congestion_rent=congestion_rent,
    )
