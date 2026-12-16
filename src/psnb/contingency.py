"""N-1 contingency screening and resilience indexing on top of our load flow.

The intact base case is assessed first so that pre-existing conditions are
reported separately and do not mask outage-induced problems.  For every branch
outage the network is then rebuilt without that branch.  Graph connectivity is
checked with a breadth-first search (an outage that splits the network is
recorded as ``"islanding"`` and the load flow is skipped); otherwise the polar
Newton-Raphson load flow in :mod:`psnb.loadflow` is run and the
post-contingency voltages, branch loadings against ratings, and violations are
recorded.  A contingency whose load flow fails to converge is recorded as
``"diverged"``.

Voltage limits are checked on PQ (load) buses only: PV and slack buses are
held at their generator voltage setpoints, so flagging them is not a
contingency security issue.  A contingency is classified as ``"violations"``
only when it creates a **new** violation or **worsens** a pre-existing one
beyond a small tolerance (default 0.005 p.u. for voltage; any loading increase
on an already-overloaded branch).  Both lists are stored on each result as
``new_violations`` and ``worsened_violations``.

Ratings note
------------
IEEE 14-bus branches in :func:`psnb.cases.case14` carry the published thermal
limits (``rate_a``, MVA) from PGLib-OPF case ``pglib_opf_case14_ieee``; the
same mapping is available as :func:`psnb.cases.ratings_pglib_case14`.
:func:`ratings_from_base_case` remains available as an optional **stress-test
heuristic** that sets each rating to ``margin`` times the intact base-case
apparent-power flow (with a small minimum floor).  Those base-flow multiples
are synthetic and intentionally tight, not equipment ratings or planning limits.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field, replace
from typing import Mapping, Sequence, Union

import numpy as np

from .loadflow import BranchFlow, LoadFlowError, LoadFlowResult, run_loadflow
from .ybus import Branch, Network

VOLTAGE_TOLERANCE = 0.005
LOADING_TOLERANCE_MVA = 1e-6
BASE_CASE_STATUS = "base-case conditions"
INFEASIBLE_STATUSES = frozenset({"islanding", "diverged"})
STATUSES = ("secure", "violations", "islanding", "diverged")


@dataclass
class VoltageViolation:
    """A PQ-bus voltage magnitude outside the allowed ``[v_min, v_max]`` band."""

    bus: str
    vm: float
    kind: str  # "low" or "high"
    limit: float
    base_vm: float | None = None


@dataclass
class BranchLoading:
    """Post-contingency apparent-power loading of one surviving branch."""

    branch_index: int
    from_bus: str
    to_bus: str
    s_mva: float
    rating_mva: float | None
    loading_pct: float | None
    overloaded: bool
    base_s_mva: float | None = None
    base_loading_pct: float | None = None
    base_overloaded: bool | None = None


Violation = Union[VoltageViolation, BranchLoading]


@dataclass
class BaseCaseResult:
    """Assessment of the intact base case, reported separately from outages."""

    status: str
    bus_names: list[str]
    converged: bool
    iterations: int
    min_vm: float
    max_vm: float
    vm: np.ndarray
    va_deg: np.ndarray
    voltage_violations: list[VoltageViolation]
    branch_loadings: list[BranchLoading]
    overloads: list[BranchLoading]
    v_min: float
    v_max: float
    message: str = ""

    @property
    def condition_count(self) -> int:
        """Number of pre-existing voltage violations and overloads."""

        return len(self.voltage_violations) + len(self.overloads)


@dataclass
class ContingencyResult:
    """Outcome of a single N-1 branch outage."""

    outage_id: int
    branch_label: str
    from_bus: str
    to_bus: str
    branch_type: str
    status: str
    converged: bool
    iterations: int | None
    min_vm: float | None
    max_vm: float | None
    vm: np.ndarray | None
    va_deg: np.ndarray | None
    voltage_violations: list[VoltageViolation]
    branch_loadings: list[BranchLoading]
    overloads: list[BranchLoading]
    v_min: float
    v_max: float
    message: str = ""
    new_violations: list[Violation] = field(default_factory=list)
    worsened_violations: list[Violation] = field(default_factory=list)
    base_case: BaseCaseResult | None = field(default=None, repr=False, compare=False)

    @property
    def new_voltage_violations(self) -> list[VoltageViolation]:
        return [v for v in self.new_violations if isinstance(v, VoltageViolation)]

    @property
    def worsened_voltage_violations(self) -> list[VoltageViolation]:
        return [v for v in self.worsened_violations if isinstance(v, VoltageViolation)]

    @property
    def new_overloads(self) -> list[BranchLoading]:
        return [v for v in self.new_violations if isinstance(v, BranchLoading)]

    @property
    def worsened_overloads(self) -> list[BranchLoading]:
        return [v for v in self.worsened_violations if isinstance(v, BranchLoading)]

    @property
    def severity(self) -> float | None:
        """Return :func:`severity_index` for this result."""

        return severity_index(self)


@dataclass
class ResilienceSummary:
    """Counts by status, violation type breakdown and worst numeric outages.

    ``pq_voltage_high``, ``pq_voltage_low`` and ``overload`` count the new and
    worsened contingency violation entries (across all converged outages) by
    type, so their sum equals the total number of new plus worsened entries.
    """

    total: int
    secure: int
    violations: int
    islanding: int
    diverged: int
    worst: list[ContingencyResult]
    base_case: BaseCaseResult | None = None
    pq_voltage_high: int = 0
    pq_voltage_low: int = 0
    overload: int = 0

    @property
    def voltage_high(self) -> int:
        """Alias for :attr:`pq_voltage_high`."""

        return self.pq_voltage_high

    @property
    def voltage_low(self) -> int:
        """Alias for :attr:`pq_voltage_low`."""

        return self.pq_voltage_low


def _network_without_branch(network: Network, outage_index: int) -> Network:
    """Return a copy of ``network`` with branch ``outage_index`` removed."""

    branches = network.branches()
    if not 0 <= outage_index < len(branches):
        raise IndexError(f"Branch index {outage_index} out of range")
    n_lines = len(network.lines)
    if outage_index < n_lines:
        new_lines = [line for i, line in enumerate(network.lines) if i != outage_index]
        return replace(network, lines=new_lines, transformers=list(network.transformers))
    t_index = outage_index - n_lines
    new_transformers = [
        tr for i, tr in enumerate(network.transformers) if i != t_index
    ]
    return replace(network, lines=list(network.lines), transformers=new_transformers)


def _is_connected(network: Network) -> bool:
    """Check undirected connectivity of all buses using the branch list."""

    if len(network.buses) <= 1:
        return True
    adjacency: dict[str, list[str]] = {bus.name: [] for bus in network.buses}
    for branch in network.branches():
        adjacency[branch.from_bus].append(branch.to_bus)
        adjacency[branch.to_bus].append(branch.from_bus)

    start = network.buses[0].name
    seen = {start}
    queue: deque[str] = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in adjacency[node]:
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return len(seen) == len(network.buses)


def _branch_label(branch: Branch) -> str:
    return f"{branch.from_bus}-{branch.to_bus}"


def _apparent_flow_mva(flow: BranchFlow) -> float:
    s_from = math.hypot(flow.p_from_mw, flow.q_from_mvar)
    s_to = math.hypot(flow.p_to_mw, flow.q_to_mvar)
    return max(s_from, s_to)


def ratings_from_base_case(
    network: Network,
    margin: float = 1.3,
    min_rating_mva: float = 10.0,
) -> dict[int, float]:
    """Build optional **stress-test heuristic** branch ratings from base flow.

    Each branch rating is ``max(margin * S_base, min_rating_mva)`` where
    ``S_base`` is the larger apparent-power flow at the two ends of the branch
    in the intact base case, in MVA.  With the default ``margin=1.3`` a branch
    is rated at 130 % of its base-case flow (minimum 10 MVA).

    This is an optional sensitivity/stress-test heuristic, not the default for
    IEEE 14-bus (which uses published PGLib-OPF ratings via
    :func:`psnb.cases.ratings_pglib_case14`).  Deliberately tight base-flow
    multiples expose which branches would saturate under stricter limits; they
    are **not** real thermal ratings and must not be treated as operational
    limits.
    """

    if margin <= 0:
        raise ValueError("margin must be positive")
    if min_rating_mva < 0:
        raise ValueError("min_rating_mva must be non-negative")
    base = run_loadflow(network)
    return {
        index: max(margin * _apparent_flow_mva(flow), min_rating_mva)
        for index, flow in enumerate(base.branch_flows)
    }


def _rating_for_branch(
    branch_index: int,
    branch: Branch,
    ratings_mva: Mapping[int, float] | Sequence[float] | None,
) -> float | None:
    fallback = branch.rate_a if branch.rate_a > 0 else None
    if ratings_mva is None:
        return fallback
    if isinstance(ratings_mva, Mapping):
        value = ratings_mva.get(branch_index, fallback)
    else:
        if branch_index < len(ratings_mva):
            value = ratings_mva[branch_index]
        else:
            value = fallback
    if value is None:
        return fallback
    value = float(value)
    if value <= 0:
        return fallback
    return value


def _collect_branch_loadings(
    branches: list[Branch],
    surviving_indices: list[int],
    flows: Sequence[BranchFlow],
    ratings_mva: Mapping[int, float] | Sequence[float] | None,
    base_loadings: Sequence[BranchLoading] | None = None,
) -> list[BranchLoading]:
    base_by_index = {
        loading.branch_index: loading for loading in (base_loadings or [])
    }
    loadings: list[BranchLoading] = []
    for original_index, flow in zip(surviving_indices, flows):
        original_branch = branches[original_index]
        s_mva = _apparent_flow_mva(flow)
        rating = _rating_for_branch(original_index, original_branch, ratings_mva)
        loading_pct = 100.0 * s_mva / rating if rating is not None else None
        overloaded = rating is not None and s_mva > rating
        base_loading = base_by_index.get(original_index)
        loadings.append(
            BranchLoading(
                branch_index=original_index,
                from_bus=original_branch.from_bus,
                to_bus=original_branch.to_bus,
                s_mva=float(s_mva),
                rating_mva=rating,
                loading_pct=loading_pct,
                overloaded=overloaded,
                base_s_mva=None if base_loading is None else base_loading.s_mva,
                base_loading_pct=(
                    None if base_loading is None else base_loading.loading_pct
                ),
                base_overloaded=(
                    None if base_loading is None else base_loading.overloaded
                ),
            )
        )
    return loadings


def assess_base_case(
    network: Network,
    v_min: float = 0.94,
    v_max: float = 1.06,
    ratings_mva: Mapping[int, float] | Sequence[float] | None = None,
) -> BaseCaseResult:
    """Run and assess the intact base case before any contingency.

    PQ-bus voltages outside ``[v_min, v_max]`` and branch overloads are
    reported as pre-existing "base-case conditions".  PV and slack buses are
    held at their generator voltage setpoints, so they are not voltage-limited
    here.  The result can be passed to :func:`n_minus_1` to avoid recomputing
    the intact load flow.
    """

    if v_min > v_max:
        raise ValueError("v_min must not exceed v_max")
    loadflow = run_loadflow(network)
    branches = network.branches()
    loadings = _collect_branch_loadings(
        branches,
        list(range(len(branches))),
        loadflow.branch_flows,
        ratings_mva,
    )
    overloads = [loading for loading in loadings if loading.overloaded]
    voltage_violations: list[VoltageViolation] = []
    for bus, value in zip(network.buses, loadflow.vm):
        if bus.bus_type != "PQ":
            continue
        if value < v_min:
            voltage_violations.append(
                VoltageViolation(
                    bus=bus.name,
                    vm=float(value),
                    kind="low",
                    limit=v_min,
                    base_vm=float(value),
                )
            )
        elif value > v_max:
            voltage_violations.append(
                VoltageViolation(
                    bus=bus.name,
                    vm=float(value),
                    kind="high",
                    limit=v_max,
                    base_vm=float(value),
                )
            )
    message = (
        f"{len(voltage_violations)} pre-existing PQ voltage violation(s), "
        f"{len(overloads)} pre-existing overload(s)"
    )
    return BaseCaseResult(
        status=BASE_CASE_STATUS,
        bus_names=loadflow.bus_names,
        converged=True,
        iterations=loadflow.iterations,
        min_vm=float(np.min(loadflow.vm)),
        max_vm=float(np.max(loadflow.vm)),
        vm=loadflow.vm.copy(),
        va_deg=loadflow.va_deg.copy(),
        voltage_violations=voltage_violations,
        branch_loadings=loadings,
        overloads=overloads,
        v_min=v_min,
        v_max=v_max,
        message=message,
    )


def _assess_loadflow(
    outage_id: int,
    branch: Branch,
    surviving_indices: list[int],
    branches: list[Branch],
    loadflow: LoadFlowResult,
    ratings_mva: Mapping[int, float] | Sequence[float] | None,
    v_min: float,
    v_max: float,
    base_case: BaseCaseResult,
    bus_types: Mapping[str, str],
    voltage_tolerance: float,
) -> ContingencyResult:
    vm = loadflow.vm
    min_vm = float(np.min(vm))
    max_vm = float(np.max(vm))

    base_voltage_by_bus = {
        violation.bus: violation for violation in base_case.voltage_violations
    }
    voltage_violations: list[VoltageViolation] = []
    new_violations: list[Violation] = []
    worsened_violations: list[Violation] = []
    for name, value in zip(loadflow.bus_names, vm):
        if bus_types.get(name) != "PQ":
            continue
        if value < v_min:
            kind, limit = "low", v_min
        elif value > v_max:
            kind, limit = "high", v_max
        else:
            continue
        base_violation = base_voltage_by_bus.get(name)
        violation = VoltageViolation(
            bus=name,
            vm=float(value),
            kind=kind,
            limit=limit,
            base_vm=None if base_violation is None else base_violation.vm,
        )
        voltage_violations.append(violation)
        if base_violation is None:
            new_violations.append(violation)
        else:
            base_dev = abs(base_violation.vm - base_violation.limit)
            post_dev = abs(violation.vm - violation.limit)
            if post_dev - base_dev > voltage_tolerance:
                worsened_violations.append(violation)

    branch_loadings = _collect_branch_loadings(
        branches,
        surviving_indices,
        loadflow.branch_flows,
        ratings_mva,
        base_loadings=base_case.branch_loadings,
    )
    overloads = [loading for loading in branch_loadings if loading.overloaded]
    base_loading_by_index = {
        loading.branch_index: loading for loading in base_case.branch_loadings
    }
    for loading in overloads:
        base_loading = base_loading_by_index.get(loading.branch_index)
        if base_loading is None or not base_loading.overloaded:
            new_violations.append(loading)
        elif loading.s_mva > base_loading.s_mva + LOADING_TOLERANCE_MVA:
            worsened_violations.append(loading)

    status = "violations" if (new_violations or worsened_violations) else "secure"
    return ContingencyResult(
        outage_id=outage_id,
        branch_label=_branch_label(branch),
        from_bus=branch.from_bus,
        to_bus=branch.to_bus,
        branch_type=type(branch).__name__,
        status=status,
        converged=True,
        iterations=loadflow.iterations,
        min_vm=min_vm,
        max_vm=max_vm,
        vm=vm.copy(),
        va_deg=loadflow.va_deg.copy(),
        voltage_violations=voltage_violations,
        branch_loadings=branch_loadings,
        overloads=overloads,
        v_min=v_min,
        v_max=v_max,
        new_violations=new_violations,
        worsened_violations=worsened_violations,
        base_case=base_case,
    )


def n_minus_1(
    network: Network,
    v_min: float = 0.94,
    v_max: float = 1.06,
    ratings_mva: Mapping[int, float] | Sequence[float] | None = None,
    voltage_tolerance: float = VOLTAGE_TOLERANCE,
    base_case: BaseCaseResult | None = None,
) -> list[ContingencyResult]:
    """Screen every single-branch outage of ``network`` against the base case.

    The intact base case is assessed first (or supplied via ``base_case``);
    pre-existing PQ voltage violations and overloads are reported separately as
    base-case conditions.  A contingency is classified as ``"violations"`` only
    if it creates a new violation or worsens a pre-existing one beyond
    ``voltage_tolerance`` (voltage) or increases loading on an already
    overloaded branch.

    Parameters
    ----------
    network:
        Base network.  For each branch in ``network.branches()`` (lines first,
        then transformers) a copy is built without that branch.
    v_min, v_max:
        Allowed PQ-bus voltage magnitude band in per unit.  PV/slack buses are
        held at their generator setpoints and are not voltage-limited.
    ratings_mva:
        Optional branch ratings in MVA, keyed by branch index in
        ``network.branches()`` (or a sequence in that order).  When omitted or
        missing for a branch, ``branch.rate_a`` is used if positive; branches
        without any rating are reported with ``rating_mva=None`` and are never
        flagged as overloaded.  ``case14`` carries published PGLib-OPF ratings;
        :func:`ratings_from_base_case` is an optional stress-test heuristic.
    voltage_tolerance:
        Extra voltage deviation (p.u.) allowed at a bus already outside limits
        before the contingency is counted as worsening that violation.
    base_case:
        Optional pre-computed :class:`BaseCaseResult` from
        :func:`assess_base_case` using the same limits and ratings.

    Returns
    -------
    list[ContingencyResult]
        One result per branch outage, in branch order.  Status is one of
        ``"secure"`` (converged, no new or worsened violations),
        ``"violations"`` (converged with new or worsened voltage violations
        and/or overloads), ``"islanding"`` (remaining branches do not connect
        all buses; load flow skipped) or ``"diverged"`` (Newton-Raphson raised
        :class:`~psnb.loadflow.LoadFlowError`).
    """

    if v_min > v_max:
        raise ValueError("v_min must not exceed v_max")
    if voltage_tolerance < 0:
        raise ValueError("voltage_tolerance must be non-negative")
    if base_case is None:
        base_case = assess_base_case(
            network, v_min=v_min, v_max=v_max, ratings_mva=ratings_mva
        )
    bus_types = {bus.name: bus.bus_type for bus in network.buses}
    branches = network.branches()
    results: list[ContingencyResult] = []

    for outage_id, branch in enumerate(branches):
        outage_network = _network_without_branch(network, outage_id)
        label = _branch_label(branch)
        branch_type = type(branch).__name__

        if not _is_connected(outage_network):
            results.append(
                ContingencyResult(
                    outage_id=outage_id,
                    branch_label=label,
                    from_bus=branch.from_bus,
                    to_bus=branch.to_bus,
                    branch_type=branch_type,
                    status="islanding",
                    converged=False,
                    iterations=None,
                    min_vm=None,
                    max_vm=None,
                    vm=None,
                    va_deg=None,
                    voltage_violations=[],
                    branch_loadings=[],
                    overloads=[],
                    v_min=v_min,
                    v_max=v_max,
                    message="Outage islands the network; load flow skipped.",
                    base_case=base_case,
                )
            )
            continue

        try:
            loadflow = run_loadflow(outage_network)
        except LoadFlowError as exc:
            results.append(
                ContingencyResult(
                    outage_id=outage_id,
                    branch_label=label,
                    from_bus=branch.from_bus,
                    to_bus=branch.to_bus,
                    branch_type=branch_type,
                    status="diverged",
                    converged=False,
                    iterations=None,
                    min_vm=None,
                    max_vm=None,
                    vm=None,
                    va_deg=None,
                    voltage_violations=[],
                    branch_loadings=[],
                    overloads=[],
                    v_min=v_min,
                    v_max=v_max,
                    message=str(exc),
                    base_case=base_case,
                )
            )
            continue

        surviving_indices = [i for i in range(len(branches)) if i != outage_id]
        results.append(
            _assess_loadflow(
                outage_id=outage_id,
                branch=branch,
                surviving_indices=surviving_indices,
                branches=branches,
                loadflow=loadflow,
                ratings_mva=ratings_mva,
                v_min=v_min,
                v_max=v_max,
                base_case=base_case,
                bus_types=bus_types,
                voltage_tolerance=voltage_tolerance,
            )
        )

    return results


def severity_index(result: ContingencyResult, n: int = 2) -> float | None:
    """Compute the performance-index severity score of one contingency.

    The index combines thermal and voltage stress from the contingency's new
    and worsened violations only (pre-existing base-case conditions do not
    inflate it) and is zero when there are no contingency violations::

        PI = sum_{S > S_rating} (S / S_rating)^(2n)
             + sum_{V outside band} ((V - V_limit) / V_limit)^2

    with ``n=2`` by default, so overloaded branches contribute the fourth power
    of their loading ratio.  Voltage terms are evaluated only for PQ buses
    outside ``[v_min, v_max]`` and are normalized by the violated limit.
    Islanding and divergence are non-numeric separate categories and return
    ``None`` instead of ``inf``.
    """

    if result.status in INFEASIBLE_STATUSES:
        return None
    exponent = 2 * n
    thermal = 0.0
    voltage = 0.0
    for violation in (*result.new_violations, *result.worsened_violations):
        if isinstance(violation, BranchLoading):
            if (
                violation.rating_mva is not None
                and violation.rating_mva > 0
                and violation.s_mva > violation.rating_mva
            ):
                thermal += (violation.s_mva / violation.rating_mva) ** exponent
        else:
            voltage += ((violation.vm - violation.limit) / violation.limit) ** 2
    return float(thermal + voltage)


def resilience_summary(
    results: Sequence[ContingencyResult],
    top_n: int = 5,
) -> ResilienceSummary:
    """Count outcomes by status and violation type, and rank worst outages.

    Besides status totals, the summary breaks the new and worsened contingency
    violation entries down into PQ-bus voltage high, PQ-bus voltage low and
    thermal overload (``pq_voltage_high``, ``pq_voltage_low``, ``overload``).
    Islanding and divergence remain separate status categories and are
    excluded from the numeric severity ranking (their severity is ``None``).
    """

    counts = {status: 0 for status in STATUSES}
    for result in results:
        if result.status not in counts:
            raise ValueError(f"Unknown contingency status: {result.status!r}")
        counts[result.status] += 1
    pq_voltage_high = 0
    pq_voltage_low = 0
    overload = 0
    for result in results:
        for violation in (*result.new_violations, *result.worsened_violations):
            if isinstance(violation, BranchLoading):
                overload += 1
            elif violation.kind == "high":
                pq_voltage_high += 1
            elif violation.kind == "low":
                pq_voltage_low += 1
    ranked: list[tuple[float, ContingencyResult]] = []
    for result in results:
        severity = severity_index(result)
        if severity is not None:
            ranked.append((severity, result))
    ranked.sort(key=lambda item: (-item[0], item[1].outage_id))
    base_case = next(
        (result.base_case for result in results if result.base_case is not None),
        None,
    )
    return ResilienceSummary(
        total=len(results),
        secure=counts["secure"],
        violations=counts["violations"],
        islanding=counts["islanding"],
        diverged=counts["diverged"],
        worst=[result for _, result in ranked[:top_n]],
        base_case=base_case,
        pq_voltage_high=pq_voltage_high,
        pq_voltage_low=pq_voltage_low,
        overload=overload,
    )
