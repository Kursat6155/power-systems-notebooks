"""Newton-Raphson AC load flow in polar form (PQ, PV and slack buses)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .ybus import Generator, Network, branch_admittances, build_ybus


class LoadFlowError(RuntimeError):
    """Raised when the Newton-Raphson load flow fails to converge."""


@dataclass
class BranchFlow:
    """Branch power flows and losses in MW / Mvar."""

    from_bus: str
    to_bus: str
    p_from_mw: float
    q_from_mvar: float
    p_to_mw: float
    q_to_mvar: float
    p_loss_mw: float
    q_loss_mvar: float


@dataclass
class LoadFlowResult:
    """Solution of an AC load flow."""

    bus_names: list[str]
    vm: np.ndarray
    va_rad: np.ndarray
    va_deg: np.ndarray
    p_inj_pu: np.ndarray
    q_inj_pu: np.ndarray
    p_gen_mw: np.ndarray
    q_gen_mvar: np.ndarray
    branch_flows: list[BranchFlow]
    iterations: int
    converged: bool
    total_loss_mw: float
    total_loss_mvar: float
    total_gen_mw: float
    total_load_mw: float


def _generators_by_bus(network: Network) -> dict[str, list[Generator]]:
    grouped: dict[str, list[Generator]] = {bus.name: [] for bus in network.buses}
    for gen in network.generators:
        if gen.bus not in grouped:
            raise ValueError(f"Generator at unknown bus {gen.bus!r}")
        grouped[gen.bus].append(gen)
    return grouped


def _voltage_setpoint(bus_name: str, network: Network, gens: dict[str, list[Generator]]) -> float:
    bus = next(b for b in network.buses if b.name == bus_name)
    for gen in gens[bus_name]:
        if gen.vg is not None:
            return gen.vg
    return bus.vm


def run_loadflow(
    network: Network,
    tol: float = 1e-8,
    max_iter: int = 30,
) -> LoadFlowResult:
    """Solve the AC load flow with a polar Newton-Raphson iteration.

    Parameters
    ----------
    network:
        Network with exactly one slack bus; bus types are ``"PQ"``, ``"PV"``
        and ``"slack"``.  Generator ``vg`` values set PV/slack voltage
        magnitudes (falling back to ``bus.vm``).
    tol:
        Convergence tolerance on the largest active/reactive power mismatch
        in per unit.
    max_iter:
        Maximum number of Newton updates.  A :class:`LoadFlowError` is raised
        if convergence is not reached.

    Returns
    -------
    LoadFlowResult
        Bus voltages/angles, injections, generator outputs, branch flows and
        losses, plus the iteration count.
    """

    n = len(network.buses)
    if n == 0:
        raise ValueError("Network has no buses")
    index = network.bus_index()
    if len(index) != n:
        raise ValueError("Duplicate bus names in network")

    ybus = build_ybus(network)
    g_mat = ybus.real
    b_mat = ybus.imag
    gens = _generators_by_bus(network)

    slack_buses = [i for i, bus in enumerate(network.buses) if bus.bus_type == "slack"]
    if len(slack_buses) != 1:
        raise ValueError("Network must contain exactly one slack bus")
    slack = slack_buses[0]
    pv = [i for i, bus in enumerate(network.buses) if bus.bus_type == "PV"]
    pq = [i for i, bus in enumerate(network.buses) if bus.bus_type == "PQ"]
    invalid = [
        bus.name
        for bus in network.buses
        if bus.bus_type not in {"PQ", "PV", "slack"}
    ]
    if invalid:
        raise ValueError(f"Invalid bus type for buses: {invalid}")

    p_spec = np.array(
        [sum(g.pg for g in gens[bus.name]) - bus.pd for bus in network.buses],
        dtype=float,
    )
    q_spec = np.array(
        [sum(g.qg for g in gens[bus.name]) - bus.qd for bus in network.buses],
        dtype=float,
    )

    vm = np.ones(n, dtype=float)
    va = np.zeros(n, dtype=float)
    for i, bus in enumerate(network.buses):
        if bus.bus_type in {"PV", "slack"}:
            vm[i] = _voltage_setpoint(bus.name, network, gens)
        else:
            vm[i] = bus.vm if bus.vm > 0 else 1.0
    va[slack] = np.deg2rad(network.buses[slack].va_deg)

    pvpq = pv + pq
    npvpq = len(pvpq)
    npq = len(pq)

    def solve_result(iterations: int) -> LoadFlowResult:
        voltage = vm * np.exp(1j * va)
        s_bus = voltage * np.conj(ybus @ voltage)
        p_calc = s_bus.real
        q_calc = s_bus.imag

        pd_pu = np.array([bus.pd for bus in network.buses], dtype=float)
        qd_pu = np.array([bus.qd for bus in network.buses], dtype=float)
        p_gen_mw = (p_calc + pd_pu) * network.base_mva
        q_gen_mvar = (q_calc + qd_pu) * network.base_mva

        flows: list[BranchFlow] = []
        total_loss_mw = 0.0
        total_loss_mvar = 0.0
        for branch in network.branches():
            i = index[branch.from_bus]
            j = index[branch.to_bus]
            yff, yft, ytf, ytt = branch_admittances(branch)
            i_from = yff * voltage[i] + yft * voltage[j]
            i_to = ytf * voltage[i] + ytt * voltage[j]
            s_from = voltage[i] * np.conj(i_from) * network.base_mva
            s_to = voltage[j] * np.conj(i_to) * network.base_mva
            p_loss = float(s_from.real + s_to.real)
            q_loss = float(s_from.imag + s_to.imag)
            total_loss_mw += p_loss
            total_loss_mvar += q_loss
            flows.append(
                BranchFlow(
                    from_bus=branch.from_bus,
                    to_bus=branch.to_bus,
                    p_from_mw=float(s_from.real),
                    q_from_mvar=float(s_from.imag),
                    p_to_mw=float(s_to.real),
                    q_to_mvar=float(s_to.imag),
                    p_loss_mw=p_loss,
                    q_loss_mvar=q_loss,
                )
            )

        return LoadFlowResult(
            bus_names=[bus.name for bus in network.buses],
            vm=vm.copy(),
            va_rad=va.copy(),
            va_deg=np.rad2deg(va),
            p_inj_pu=p_calc,
            q_inj_pu=q_calc,
            p_gen_mw=p_gen_mw,
            q_gen_mvar=q_gen_mvar,
            branch_flows=flows,
            iterations=iterations,
            converged=True,
            total_loss_mw=total_loss_mw,
            total_loss_mvar=total_loss_mvar,
            total_gen_mw=float(np.sum(p_gen_mw)),
            total_load_mw=float(np.sum(pd_pu) * network.base_mva),
        )

    for iteration in range(max_iter + 1):
        voltage = vm * np.exp(1j * va)
        s_bus = voltage * np.conj(ybus @ voltage)
        p_calc = s_bus.real
        q_calc = s_bus.imag

        mismatch = np.concatenate(
            [p_spec[pvpq] - p_calc[pvpq], q_spec[pq] - q_calc[pq]]
        )
        if mismatch.size == 0 or float(np.max(np.abs(mismatch))) < tol:
            return solve_result(iteration)
        if iteration == max_iter:
            break

        if not np.all(np.isfinite(mismatch)):
            raise LoadFlowError("Load flow diverged: non-finite mismatch")

        angle_diff = va[:, None] - va[None, :]
        cos_d = np.cos(angle_diff)
        sin_d = np.sin(angle_diff)
        vv = vm[:, None] * vm[None, :]

        h_mat = vv * (g_mat * sin_d - b_mat * cos_d)
        np.fill_diagonal(h_mat, -q_calc - np.diag(b_mat) * vm**2)

        n_mat = vm[:, None] * (g_mat * cos_d + b_mat * sin_d)
        np.fill_diagonal(n_mat, p_calc / vm + np.diag(g_mat) * vm)

        m_mat = -vv * (g_mat * cos_d + b_mat * sin_d)
        np.fill_diagonal(m_mat, p_calc - np.diag(g_mat) * vm**2)

        l_mat = vm[:, None] * (g_mat * sin_d - b_mat * cos_d)
        np.fill_diagonal(l_mat, q_calc / vm - np.diag(b_mat) * vm)

        jacobian = np.block(
            [
                [h_mat[np.ix_(pvpq, pvpq)], n_mat[np.ix_(pvpq, pq)]],
                [m_mat[np.ix_(pq, pvpq)], l_mat[np.ix_(pq, pq)]],
            ]
        )
        if npq == 0:
            jacobian = jacobian[:, :npvpq]

        try:
            delta = np.linalg.solve(jacobian, mismatch)
        except np.linalg.LinAlgError as exc:
            raise LoadFlowError("Load flow diverged: singular Jacobian") from exc
        if not np.all(np.isfinite(delta)):
            raise LoadFlowError("Load flow diverged: non-finite update")

        delta_theta = delta[:npvpq]
        delta_v = delta[npvpq:]
        va[pvpq] += delta_theta
        vm[pq] += delta_v

        if np.any(vm <= 0) or np.any(vm > 3.0) or not np.all(np.isfinite(vm)):
            raise LoadFlowError("Load flow diverged: voltage moved out of range")

    raise LoadFlowError(f"Load flow did not converge in {max_iter} iterations")
