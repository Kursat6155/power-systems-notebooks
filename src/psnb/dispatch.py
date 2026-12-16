"""Lossless economic dispatch with quadratic cost curves."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class GeneratorCost:
    """Quadratic generator cost ``C(P) = a P^2 + b P + c`` in $/h, P in MW."""

    name: str
    a: float
    b: float
    c: float = 0.0
    pmin_mw: float = 0.0
    pmax_mw: float = 1e9


@dataclass
class DispatchResult:
    """Economic dispatch solution for a lossless system."""

    lam: float
    outputs_mw: dict[str, float]
    total_cost_per_h: float
    total_demand_mw: float
    iterations: int


def economic_dispatch(
    units: list[GeneratorCost],
    demand_mw: float,
    *,
    tol: float = 1e-9,
    max_iter: int = 200,
) -> DispatchResult:
    """Solve lossless economic dispatch by lambda iteration.

    The incremental cost of unit ``i`` is ``dC_i/dP_i = 2 a_i P_i + b_i``.
    At the optimum all non-limited units have the same incremental cost
    ``lambda`` and each unit obeys its ``pmin_mw``/``pmax_mw`` limits.
    Transmission losses and B-coefficients are deliberately not modelled
    (lossless case).  A :class:`ValueError` is raised when the demand cannot
    be met within the limits.
    """

    if not units:
        raise ValueError("At least one generator is required")
    if demand_mw <= 0:
        raise ValueError("Demand must be positive")
    for unit in units:
        if unit.a <= 0:
            raise ValueError("Quadratic coefficient a must be positive")
        if unit.pmax_mw < unit.pmin_mw:
            raise ValueError("pmax_mw must be >= pmin_mw")

    total_pmin = sum(unit.pmin_mw for unit in units)
    total_pmax = sum(unit.pmax_mw for unit in units)
    if demand_mw < total_pmin - tol or demand_mw > total_pmax + tol:
        raise ValueError(
            f"Demand {demand_mw} MW is outside the feasible range "
            f"[{total_pmin}, {total_pmax}] MW"
        )

    # Find the lambda that makes the sum of clamped outputs equal demand.
    # For a given lambda each unit's unconstrained output is (lambda - b_i)/(2 a_i).
    def outputs_for(lam: float) -> dict[str, float]:
        out: dict[str, float] = {}
        for unit in units:
            p = (lam - unit.b) / (2.0 * unit.a)
            p = min(max(p, unit.pmin_mw), unit.pmax_mw)
            out[unit.name] = p
        return out

    # Bracket lambda using the marginal costs at the limits.
    lo = min(2.0 * u.a * u.pmin_mw + u.b for u in units)
    hi = max(2.0 * u.a * u.pmax_mw + u.b for u in units)
    lo -= 1.0
    hi += 1.0

    iterations = 0
    lam = 0.5 * (lo + hi)
    outputs = outputs_for(lam)
    for iterations in range(1, max_iter + 1):
        lam = 0.5 * (lo + hi)
        outputs = outputs_for(lam)
        total = sum(outputs.values())
        if abs(total - demand_mw) <= tol * max(1.0, demand_mw):
            break
        if total < demand_mw:
            lo = lam
        else:
            hi = lam
    else:
        raise RuntimeError("Economic dispatch lambda iteration did not converge")

    if abs(sum(outputs.values()) - demand_mw) > 1e-5 * max(1.0, demand_mw):
        raise RuntimeError("Economic dispatch failed to meet demand within limits")

    total_cost = 0.0
    for unit in units:
        p = outputs[unit.name]
        total_cost += unit.a * p * p + unit.b * p + unit.c

    return DispatchResult(
        lam=float(lam),
        outputs_mw=outputs,
        total_cost_per_h=float(total_cost),
        total_demand_mw=float(demand_mw),
        iterations=iterations,
    )
