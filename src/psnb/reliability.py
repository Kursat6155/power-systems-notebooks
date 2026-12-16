"""Generation capacity reliability: COPT, LOLP and LOLE."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np


@dataclass(frozen=True)
class GeneratingUnit:
    """A generating unit for capacity outage calculations."""

    name: str
    capacity_mw: float
    forced_outage_rate: float


@dataclass(frozen=True)
class CapacityState:
    """One row of the capacity outage probability table (COPT)."""

    capacity_mw: float
    probability: float


@dataclass
class ReliabilityResult:
    """Reliability indices against an hourly load array."""

    copt: list[CapacityState]
    lolp: float
    lole_hours: float
    hours_in_period: int


def build_copt(units: Sequence[GeneratingUnit]) -> list[CapacityState]:
    """Build the capacity outage probability table by recursive unit addition.

    Starting from the state with zero available capacity (probability 1),
    each unit adds an in-service capacity state with probability
    ``p * (1 - FOR)`` and an outage state with probability ``p * FOR``.
    States with the same available capacity are merged.  The table is
    returned sorted by available capacity in descending order.
    """

    if not units:
        raise ValueError("At least one generating unit is required")
    for unit in units:
        if unit.capacity_mw <= 0:
            raise ValueError("Unit capacity must be positive")
        if not 0.0 <= unit.forced_outage_rate <= 1.0:
            raise ValueError("Forced outage rate must be in [0, 1]")

    states: dict[float, float] = {0.0: 1.0}
    for unit in units:
        q = unit.forced_outage_rate
        p = 1.0 - q
        new_states: dict[float, float] = {}
        for capacity, prob in states.items():
            up = capacity + unit.capacity_mw
            new_states[up] = new_states.get(up, 0.0) + prob * p
            down = capacity
            new_states[down] = new_states.get(down, 0.0) + prob * q
        states = new_states

    return [
        CapacityState(capacity_mw=capacity, probability=prob)
        for capacity, prob in sorted(states.items(), key=lambda item: item[0], reverse=True)
    ]


# Alias with an explicit descriptive name used in some textbook notation.
capacity_outage_table = build_copt


def loss_of_load_probability(copt: Sequence[CapacityState], load_mw: float) -> float:
    """Probability that available capacity is below the load (capacity < load)."""

    return float(sum(state.probability for state in copt if state.capacity_mw < load_mw))


def loss_of_load_expectation(copt: Sequence[CapacityState], hourly_loads: Iterable[float]) -> float:
    """Expected hours of lost load over the supplied hourly load sequence.

    For an 8760-entry yearly hourly load array the result is LOLE in
    hours/year: ``LOLE = sum_h P(C < L_h)``.  The order of the hours does not
    matter, so a load duration curve (sorted hourly loads) gives the same value.
    """

    total = 0.0
    for load in hourly_loads:
        total += loss_of_load_probability(copt, float(load))
    return float(total)


def load_duration_curve(hourly_loads: Sequence[float]) -> np.ndarray:
    """Return hourly loads sorted from highest to lowest (load duration curve)."""

    return np.sort(np.asarray(hourly_loads, dtype=float))[::-1]


def reliability_indices(
    units: Sequence[GeneratingUnit], hourly_loads: Sequence[float]
) -> ReliabilityResult:
    """Compute COPT, average hourly LOLP and LOLE (hours/year for 8760 hours)."""

    loads = np.asarray(hourly_loads, dtype=float)
    if loads.size == 0:
        raise ValueError("hourly_loads must not be empty")
    copt = build_copt(units)
    lole = loss_of_load_expectation(copt, loads)
    return ReliabilityResult(
        copt=copt,
        lolp=float(lole / loads.size),
        lole_hours=float(lole),
        hours_in_period=int(loads.size),
    )
