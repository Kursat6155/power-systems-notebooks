"""Bus admittance matrix builder for a small dataclass-based network model.

All impedances, charging susceptances and shunts are in per unit on the
network ``base_mva``.  The branch model follows the MATPOWER convention:
the off-nominal tap (magnitude and phase shift) is placed at the ``from``
bus of the branch.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass, field
from typing import Union

import numpy as np


@dataclass
class Bus:
    """A network bus with loads, shunt elements and voltage data."""

    name: str
    bus_type: str = "PQ"  # "PQ", "PV" or "slack"
    vm: float = 1.0
    va_deg: float = 0.0
    pd: float = 0.0
    qd: float = 0.0
    gs: float = 0.0
    bs: float = 0.0
    base_kv: float = 0.0


@dataclass
class Line:
    """A transmission line in per unit: series r + jx and total charging b."""

    from_bus: str
    to_bus: str
    r: float
    x: float
    b: float = 0.0
    rate_a: float = 0.0


@dataclass
class Transformer:
    """A transformer branch modelled as series impedance with an off-nominal tap."""

    from_bus: str
    to_bus: str
    r: float
    x: float
    tap: float = 1.0
    shift_deg: float = 0.0
    b: float = 0.0
    rate_a: float = 0.0


Branch = Union[Line, Transformer]


@dataclass
class Generator:
    """A generator connected to a bus.

    ``pg`` and ``qg`` are in per unit.  ``vg`` is the PV/slack voltage magnitude
    setpoint.  ``x_subtransient`` is used only by the short-circuit module.
    """

    bus: str
    pg: float = 0.0
    qg: float = 0.0
    vg: float | None = None
    x_subtransient: float | None = None


@dataclass
class Network:
    """A compact power-system network description."""

    name: str = "network"
    base_mva: float = 100.0
    buses: list[Bus] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    transformers: list[Transformer] = field(default_factory=list)
    generators: list[Generator] = field(default_factory=list)

    def bus_index(self) -> dict[str, int]:
        """Return a mapping from bus name to matrix row/column index."""

        return {bus.name: i for i, bus in enumerate(self.buses)}

    def branches(self) -> list[Branch]:
        """Return all branches (lines first, then transformers)."""

        return [*self.lines, *self.transformers]


def branch_admittances(branch: Branch) -> tuple[complex, complex, complex, complex]:
    """Return ``(yff, yft, ytf, ytt)`` for the 2x2 branch admittance matrix.

    For an off-nominal tap ``t = tap * exp(j * shift)`` the MATPOWER branch
    model gives::

        yff = (ys + j b / 2) / (t conj(t))
        yft = -ys / conj(t)
        ytf = -ys / t
        ytt = ys + j b / 2
    """

    z = complex(branch.r, branch.x)
    if z == 0:
        raise ValueError(f"Branch {branch.from_bus}-{branch.to_bus} has zero impedance")
    ys = 1.0 / z
    ysh = complex(0.0, branch.b / 2.0)

    if isinstance(branch, Transformer):
        if branch.tap <= 0:
            raise ValueError(f"Transformer {branch.from_bus}-{branch.to_bus} needs tap > 0")
        tap = branch.tap * cmath.exp(1j * math.radians(branch.shift_deg))
    else:
        tap = 1.0 + 0.0j

    ytt = ys + ysh
    yff = ytt / (tap * tap.conjugate())
    yft = -ys / tap.conjugate()
    ytf = -ys / tap
    return yff, yft, ytf, ytt


def build_ybus(network: Network) -> np.ndarray:
    """Build the complex bus admittance matrix in per unit."""

    index = network.bus_index()
    if len(index) != len(network.buses):
        raise ValueError("Duplicate bus names in network")
    n = len(network.buses)
    ybus = np.zeros((n, n), dtype=complex)

    for branch in network.branches():
        try:
            i = index[branch.from_bus]
            j = index[branch.to_bus]
        except KeyError as exc:
            raise ValueError(f"Unknown bus in branch: {exc.args[0]}") from exc
        yff, yft, ytf, ytt = branch_admittances(branch)
        ybus[i, i] += yff
        ybus[i, j] += yft
        ybus[j, i] += ytf
        ybus[j, j] += ytt

    for i, bus in enumerate(network.buses):
        ybus[i, i] += complex(bus.gs, bus.bs)

    return ybus
