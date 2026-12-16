"""Symmetrical three-phase short-circuit calculation via the Zbus method."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping

import numpy as np

from .ybus import Network, build_ybus


@dataclass
class FaultResult:
    """Result of a balanced three-phase fault at one bus."""

    bus: str
    z_th_pu: complex
    prefault_voltage_pu: float
    fault_current_pu: float
    fault_current_ka: float | None
    fault_mva: float
    bus_voltage_magnitudes_pu: np.ndarray


def symmetrical_fault(
    network: Network,
    bus: str,
    *,
    x_subtransient: Mapping[str, float] | None = None,
    prefault_voltage_pu: float = 1.0,
    base_kv: float | None = None,
) -> FaultResult:
    """Compute a symmetrical three-phase fault at ``bus`` using Zbus.

    The fault network is formed from the line/transformer admittances and
    bus shunts of ``network``, with a generator subtransient reactance
    ``j x''`` connected as a shunt admittance at each generator bus.
    Generator reactances can be given in the ``x_subtransient`` mapping
    (bus name -> x'' in p.u., positive), or on each ``Generator`` object via
    the ``x_subtransient`` attribute.  When both are present the mapping
    takes precedence.

    With ``Zbus = inv(Ybus_fault)``, the Thevenin impedance at the faulted
    bus is ``Z_th = Zbus[k, k]`` and the fault current magnitude is
    ``I_f = V_prefault / |Z_th|``.  The fault apparent power is
    ``S_f = |V_prefault| * |I_f| * base_mva``.
    """

    index = network.bus_index()
    if bus not in index:
        raise KeyError(f"Unknown bus {bus!r}")

    xmap: dict[str, float] = {}
    for gen in network.generators:
        if gen.x_subtransient is not None:
            xmap[gen.bus] = gen.x_subtransient
    if x_subtransient is not None:
        xmap.update(x_subtransient)

    for bus_name, x_value in xmap.items():
        if bus_name not in index:
            raise ValueError(f"Subtransient reactance given for unknown bus {bus_name!r}")
        if x_value <= 0:
            raise ValueError("Subtransient reactance must be positive")

    y_fault = build_ybus(network).copy()
    for bus_name, x_value in xmap.items():
        i = index[bus_name]
        y_fault[i, i] += 1.0 / complex(0.0, x_value)

    try:
        z_bus = np.linalg.inv(y_fault)
    except np.linalg.LinAlgError as exc:
        raise ValueError("Fault admittance matrix is singular") from exc

    k = index[bus]
    z_th = complex(z_bus[k, k])
    if abs(z_th) == 0:
        raise ValueError("Thevenin impedance is zero")
    if prefault_voltage_pu <= 0:
        raise ValueError("Prefault voltage must be positive")

    current_pu = prefault_voltage_pu / abs(z_th)
    fault_mva = abs(prefault_voltage_pu) * current_pu * network.base_mva

    kv = base_kv if base_kv is not None else network.buses[k].base_kv
    current_ka = None
    if kv is not None and kv > 0:
        current_ka = current_pu * network.base_mva / (math.sqrt(3.0) * kv)

    # With a flat prefault voltage, superposition gives the voltage sag at
    # every bus during the solid fault: V_i = V_pref * (1 - Z_ik / Z_kk).
    voltages = np.abs(
        prefault_voltage_pu * (1.0 - z_bus[:, k] / z_bus[k, k])
    )

    return FaultResult(
        bus=bus,
        z_th_pu=z_th,
        prefault_voltage_pu=prefault_voltage_pu,
        fault_current_pu=float(current_pu),
        fault_current_ka=None if current_ka is None else float(current_ka),
        fault_mva=float(fault_mva),
        bus_voltage_magnitudes_pu=voltages,
    )
