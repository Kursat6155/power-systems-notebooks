import warnings

import numpy as np
import pytest

from psnb import case9, case14, run_loadflow
from psnb.loadflow import LoadFlowError
from psnb.ybus import Bus, Generator, Line, Network

try:  # pragma: no cover - availability depends on the environment
    import pandapower as pp
    from pandapower.converter.pypower import from_ppc
except ImportError:  # pragma: no cover
    pp = None
    from_ppc = None


def _network_to_ppc(network):
    """Convert a Network to a MATPOWER ppc dict for pandapower's from_ppc."""

    base = network.base_mva
    index = {bus.name: i + 1 for i, bus in enumerate(network.buses)}
    type_map = {"PQ": 1, "PV": 2, "slack": 3}

    bus_rows = []
    for bus in network.buses:
        kv = bus.base_kv if bus.base_kv > 0 else 135.0
        va = bus.va_deg if bus.bus_type == "slack" else 0.0
        bus_rows.append(
            [
                index[bus.name],
                type_map[bus.bus_type],
                bus.pd * base,
                bus.qd * base,
                bus.gs * base,
                bus.bs * base,
                1,
                bus.vm,
                va,
                kv,
                1,
                1.1,
                0.9,
            ]
        )
    bus = np.array(bus_rows, dtype=float)

    gen_rows = []
    for gen in network.generators:
        bus_obj = next(b for b in network.buses if b.name == gen.bus)
        vg = gen.vg if gen.vg is not None else bus_obj.vm
        gen_rows.append(
            [
                index[gen.bus],
                gen.pg * base,
                gen.qg * base,
                9999.0,
                -9999.0,
                vg,
                base,
                1,
                9999.0,
                0.0,
            ]
            + [0.0] * 11
        )
    generators = np.array(gen_rows, dtype=float)

    branch_rows = []
    for branch in network.branches():
        ratio = getattr(branch, "tap", 1.0)
        shift = getattr(branch, "shift_deg", 0.0)
        if ratio == 1.0:
            ratio = 0.0
        branch_rows.append(
            [
                index[branch.from_bus],
                index[branch.to_bus],
                branch.r,
                branch.x,
                getattr(branch, "b", 0.0),
                branch.rate_a,
                0.0,
                0.0,
                ratio,
                shift,
                1,
                -360.0,
                360.0,
            ]
        )
    branches = np.array(branch_rows, dtype=float)
    return {
        "version": "2",
        "baseMVA": base,
        "bus": bus,
        "gen": generators,
        "branch": branches,
    }


@pytest.mark.skipif(pp is None, reason="pandapower is not installed")
@pytest.mark.parametrize(
    ("case_factory", "expected_iterations_at_most"),
    [(case9, 6), (case14, 6)],
)
def test_loadflow_matches_pandapower(case_factory, expected_iterations_at_most):
    network = case_factory()
    result = run_loadflow(network)
    assert result.converged
    assert result.iterations <= expected_iterations_at_most

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pnet = from_ppc(_network_to_ppc(network), f_hz=50)
        pp.runpp(pnet, algorithm="nr", init="flat", numba=False)

    pp_vm = pnet.res_bus.vm_pu.to_numpy()
    pp_va = pnet.res_bus.va_degree.to_numpy()
    assert np.max(np.abs(result.vm - pp_vm)) < 1e-4
    assert np.max(np.abs(result.va_deg - pp_va)) < 0.01


def test_loadflow_power_balance_and_losses():
    result = run_loadflow(case9())
    # Active power balance: generation = load + losses.
    assert result.total_gen_mw == pytest.approx(
        result.total_load_mw + result.total_loss_mw, abs=1e-6
    )
    assert result.total_loss_mw > 0
    # Branch losses sum to the reported total.
    assert sum(flow.p_loss_mw for flow in result.branch_flows) == pytest.approx(
        result.total_loss_mw, abs=1e-9
    )
    # Slack and PV setpoints are honoured.
    network = case9()
    assert result.vm[0] == pytest.approx(1.04)
    assert result.vm[1] == pytest.approx(1.025)
    assert result.vm[2] == pytest.approx(1.025)
    assert network.base_mva == 100.0


def test_loadflow_two_bus_textbook_angle():
    # Two-bus lossless system: bus 1 slack 1.0 pu, line x = 0.2 pu,
    # bus 2 load 0.5 + j0.1 pu.
    net = Network(
        buses=[
            Bus("1", bus_type="slack", vm=1.0, va_deg=0.0),
            Bus("2", bus_type="PQ", pd=0.5, qd=0.1),
        ],
        lines=[Line("1", "2", 0.0, 0.2)],
        generators=[Generator("1", vg=1.0)],
    )
    result = run_loadflow(net)
    # No real losses on a lossless line; reactive balance includes charging (b=0).
    assert result.total_loss_mw == pytest.approx(0.0, abs=1e-8)
    # Hand-check the AC power flow equations at the solved voltage.
    v1 = result.vm[0] * np.exp(1j * result.va_rad[0])
    v2 = result.vm[1] * np.exp(1j * result.va_rad[1])
    current_into_bus2 = (v1 - v2) / complex(0.0, 0.2)
    s_delivered_to_bus2 = v2 * np.conj(current_into_bus2)
    assert s_delivered_to_bus2.real == pytest.approx(0.5, abs=1e-7)
    assert s_delivered_to_bus2.imag == pytest.approx(0.1, abs=1e-7)


def test_loadflow_raises_on_divergence():
    # An extremely heavy load on a weak line cannot be solved and must raise.
    net = Network(
        buses=[
            Bus("1", bus_type="slack", vm=1.0),
            Bus("2", bus_type="PQ", pd=50.0, qd=50.0),
        ],
        lines=[Line("1", "2", 0.0, 0.5)],
        generators=[Generator("1", vg=1.0)],
    )
    with pytest.raises(LoadFlowError):
        run_loadflow(net, max_iter=10)
