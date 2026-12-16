import math
import warnings
from dataclasses import replace

import numpy as np
import pytest

from psnb import (
    BranchLoading,
    Bus,
    ContingencyResult,
    Generator,
    Line,
    Network,
    VoltageViolation,
    assess_base_case,
    case9,
    case14,
    n_minus_1,
    ratings_from_base_case,
    ratings_pglib_case14,
    resilience_summary,
    run_loadflow,
    severity_index,
)

try:  # pragma: no cover - availability depends on the environment
    import pandapower as pp
    from pandapower.converter.pypower import from_ppc
except ImportError:  # pragma: no cover
    pp = None
    from_ppc = None


def _radial_three_bus():
    return Network(
        name="radial 3-bus",
        buses=[
            Bus("1", bus_type="slack", vm=1.0),
            Bus("2", bus_type="PQ", pd=0.3, qd=0.1),
            Bus("3", bus_type="PQ", pd=0.4, qd=0.1),
        ],
        lines=[Line("1", "2", 0.01, 0.1), Line("2", "3", 0.01, 0.1)],
        generators=[Generator("1", vg=1.0)],
    )


def _mesh_three_bus():
    return Network(
        name="meshed 3-bus",
        buses=[
            Bus("1", bus_type="slack", vm=1.0),
            Bus("2", bus_type="PQ", pd=0.8, qd=0.2),
            Bus("3", bus_type="PQ", pd=0.0, qd=0.0),
        ],
        lines=[
            Line("1", "2", 0.0, 0.1),
            Line("1", "3", 0.0, 0.1),
            Line("3", "2", 0.0, 0.1),
        ],
        generators=[Generator("1", vg=1.0)],
    )


def test_radial_outage_detects_islanding():
    net = _radial_three_bus()
    results = n_minus_1(net)
    assert [result.status for result in results] == ["islanding", "islanding"]
    assert all(not result.converged for result in results)
    assert all(result.vm is None for result in results)
    assert all(severity_index(result) is None for result in results)

    summary = resilience_summary(results)
    assert summary.total == 2
    assert summary.islanding == 2
    assert summary.secure == summary.violations == summary.diverged == 0
    assert summary.worst == []


def test_meshed_outage_increases_loading_on_parallel_path():
    net = _mesh_three_bus()
    base = run_loadflow(net)
    ratings = ratings_from_base_case(net, margin=2.0, min_rating_mva=1.0)
    results = n_minus_1(net, ratings_mva=ratings, v_min=0.8, v_max=1.2)
    summary = resilience_summary(results)
    assert summary.islanding == 0
    assert summary.total == 3

    # Remove the direct 1-2 line (branch 0); all power must use 1-3 and 3-2.
    outage = results[0]
    loadings = {loading.branch_index: loading for loading in outage.branch_loadings}
    assert set(loadings) == {1, 2}
    base_13 = math.hypot(base.branch_flows[1].p_from_mw, base.branch_flows[1].q_from_mvar)
    assert loadings[1].s_mva > base_13 * 1.5
    assert loadings[2].s_mva > base_13 * 1.5
    assert outage.voltage_violations == []


def test_summary_counts_add_up_to_number_of_branches():
    net = case14()
    results = n_minus_1(net, ratings_mva=ratings_from_base_case(net))
    summary = resilience_summary(results)
    assert summary.total == len(results) == len(net.branches()) == 20
    assert (
        summary.secure + summary.violations + summary.islanding + summary.diverged
        == len(net.branches())
    )
    assert len(summary.worst) == 5
    assert summary.base_case is not None
    assert [v.bus for v in summary.base_case.voltage_violations] == ["7"]
    severities = [severity_index(result) for result in summary.worst]
    assert all(severity is not None for severity in severities)
    assert severities == sorted(severities, reverse=True)
    assert all(result.status != "islanding" for result in summary.worst)
    islanded = [result for result in results if result.status == "islanding"]
    assert len(islanded) == 1
    assert islanded[0].branch_label == "7-8"


def test_base_case_only_violation_not_counted_as_contingency_violation():
    net = case14()
    base = assess_base_case(net, v_min=0.94, v_max=1.06)
    # Only PQ bus 7 is pre-existing outside the band; PV/slack setpoint buses
    # (buses 1, 2, 3, 6, 8) must not be flagged.
    assert [violation.bus for violation in base.voltage_violations] == ["7"]
    assert base.overloads == []
    assert base.status == "base-case conditions"

    results = n_minus_1(net, v_min=0.94, v_max=1.06, base_case=base)
    # Outage 15 (line 12-13) leaves bus 7 at a slightly lower pre-existing high
    # voltage and creates no new or worsened violation.
    outage = results[15]
    assert outage.status == "secure"
    assert outage.new_violations == []
    assert outage.worsened_violations == []
    assert [violation.bus for violation in outage.voltage_violations] == ["7"]
    assert severity_index(outage) == 0.0

    # Outage 11 (line 7-9) worsens bus 7 by more than 0.005 p.u.
    worsened = results[11]
    assert worsened.status == "violations"
    assert worsened.new_violations == []
    assert [violation.bus for violation in worsened.worsened_violations] == ["7"]


def test_severity_index_zero_when_no_violations():
    net = _mesh_three_bus()
    ratings = ratings_from_base_case(net, margin=100.0, min_rating_mva=1.0)
    results = n_minus_1(net, ratings_mva=ratings, v_min=0.5, v_max=2.0)
    assert results
    for result in results:
        assert result.status == "secure"
        assert result.voltage_violations == []
        assert result.overloads == []
        assert severity_index(result) == 0.0


def test_severity_index_hand_calculation():
    voltage_violation = VoltageViolation("2", 0.90, "low", 0.94)
    overload = BranchLoading(0, "1", "2", 140.0, 100.0, 140.0, True)
    result = ContingencyResult(
        outage_id=0,
        branch_label="1-2",
        from_bus="1",
        to_bus="2",
        branch_type="Line",
        status="violations",
        converged=True,
        iterations=3,
        min_vm=0.90,
        max_vm=1.0,
        vm=np.array([1.0, 0.90]),
        va_deg=np.array([0.0, -1.0]),
        voltage_violations=[voltage_violation],
        branch_loadings=[overload],
        overloads=[overload],
        v_min=0.94,
        v_max=1.06,
        new_violations=[voltage_violation, overload],
        worsened_violations=[],
    )
    expected = (140.0 / 100.0) ** 4 + ((0.90 - 0.94) / 0.94) ** 2
    assert severity_index(result) == pytest.approx(expected, abs=1e-12)
    assert result.severity == pytest.approx(expected, abs=1e-12)


def test_ratings_pglib_case14_matches_published_values_and_case14():
    expected = {
        "1-2": 472.0,
        "1-5": 128.0,
        "2-3": 145.0,
        "2-4": 158.0,
        "2-5": 161.0,
        "3-4": 160.0,
        "4-5": 664.0,
        "4-7": 141.0,
        "4-9": 53.0,
        "5-6": 117.0,
        "6-11": 134.0,
        "6-12": 104.0,
        "6-13": 201.0,
        "7-8": 167.0,
        "7-9": 267.0,
        "9-10": 325.0,
        "9-14": 99.0,
        "10-11": 141.0,
        "12-13": 99.0,
        "13-14": 76.0,
    }
    net = case14()
    ratings = ratings_pglib_case14()
    reported = {
        f"{branch.from_bus}-{branch.to_bus}": ratings[index]
        for index, branch in enumerate(net.branches())
    }
    assert reported == expected
    assert all(branch.rate_a == expected[f"{branch.from_bus}-{branch.to_bus}"]
               for branch in net.branches())


def test_summary_breaks_down_violations_by_type():
    net = case14()
    base = assess_base_case(net, v_min=0.94, v_max=1.06)
    results = n_minus_1(net, v_min=0.94, v_max=1.06, base_case=base)
    summary = resilience_summary(results)
    new_total = sum(len(result.new_violations) for result in results)
    worsened_total = sum(len(result.worsened_violations) for result in results)
    assert (summary.pq_voltage_high, summary.pq_voltage_low, summary.overload) == (
        9,
        0,
        1,
    )
    assert (
        summary.pq_voltage_high + summary.pq_voltage_low + summary.overload
        == new_total + worsened_total
    )
    assert summary.voltage_high == summary.pq_voltage_high
    assert summary.voltage_low == summary.pq_voltage_low


def test_ratings_from_base_case_is_130_percent_with_floor():
    net = case9()
    base = run_loadflow(net)
    ratings = ratings_from_base_case(net)
    assert len(ratings) == len(net.branches())
    for index, flow in enumerate(base.branch_flows):
        s_from = math.hypot(flow.p_from_mw, flow.q_from_mvar)
        s_to = math.hypot(flow.p_to_mw, flow.q_to_mvar)
        expected = max(1.3 * max(s_from, s_to), 10.0)
        assert ratings[index] == pytest.approx(expected, rel=1e-12)
    floor_ratings = ratings_from_base_case(net, margin=1.3, min_rating_mva=500.0)
    assert all(value == pytest.approx(500.0) for value in floor_ratings.values())


def _remove_branch(network, outage_index):
    n_lines = len(network.lines)
    if outage_index < n_lines:
        lines = [line for i, line in enumerate(network.lines) if i != outage_index]
        return replace(network, lines=lines)
    transformers = [
        tr for i, tr in enumerate(network.transformers) if i != outage_index - n_lines
    ]
    return replace(network, transformers=transformers)


def _network_to_ppc(network):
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
    return {
        "version": "2",
        "baseMVA": base,
        "bus": np.array(bus_rows, dtype=float),
        "gen": np.array(gen_rows, dtype=float),
        "branch": np.array(branch_rows, dtype=float),
    }


@pytest.mark.skipif(pp is None, reason="pandapower is not installed")
@pytest.mark.parametrize("outage_id", [0, 2])
def test_post_contingency_voltages_match_pandapower(outage_id):
    net = case14()
    results = n_minus_1(net)
    contingency = results[outage_id]
    assert contingency.converged and contingency.vm is not None

    outage_net = _remove_branch(net, outage_id)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pnet = from_ppc(_network_to_ppc(outage_net), f_hz=50)
        pp.runpp(pnet, algorithm="nr", init="flat", numba=False)
    pp_vm = pnet.res_bus.vm_pu.to_numpy()
    assert np.max(np.abs(contingency.vm - pp_vm)) < 1e-4
