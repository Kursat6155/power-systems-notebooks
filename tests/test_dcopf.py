"""Tests for the DC optimal power flow and nodal prices."""

import numpy as np
import pytest

from psnb.dcopf import DcOpfError, MarketGenerator, dc_opf, ptdf
from psnb.market_cases import case5_pjm, case14_market
from psnb.ybus import Bus, Line, Network


def _five_sig(value: float) -> float:
    return float(f"{value:.5g}")


def _default_demand(network: Network) -> dict[str, float]:
    return {bus.name: bus.pd * network.base_mva for bus in network.buses}


def _net_injections(network, generators, result):
    injection = {bus.name: 0.0 for bus in network.buses}
    for gen in generators:
        injection[gen.bus] += result.dispatch_mw[gen.name]
    for bus in network.buses:
        injection[bus.name] -= bus.pd * network.base_mva
    return np.array([injection[bus.name] for bus in network.buses])


def test_published_baseline_dc_costs_five_significant_digits():
    net5, gens5 = case5_pjm()
    net14, gens14 = case14_market()
    net14_api, gens14_api = case14_market(congested=True)

    assert _five_sig(dc_opf(net5, gens5).cost_per_h) == pytest.approx(1.7480e4)
    assert _five_sig(dc_opf(net14, gens14).cost_per_h) == pytest.approx(2.0515e3)
    assert _five_sig(dc_opf(net14_api, gens14_api).cost_per_h) == pytest.approx(4.7976e3)


def test_unconstrained_cost_equals_merit_order_and_prices_equal():
    cases = [
        (*case5_pjm(), 1000.0),
        (*case14_market(), 259.0),
        (*case14_market(congested=True), 462.97),
    ]
    for network, generators, demand in cases:
        result = dc_opf(network, generators, limits=False)
        merit_cost = 0.0
        remaining = demand
        for gen in sorted(generators, key=lambda g: g.cost):
            take = min(max(remaining, 0.0), gen.pmax_mw)
            merit_cost += take * gen.cost
            remaining -= take
        assert remaining == pytest.approx(0.0, abs=1e-9)
        assert result.cost_per_h == pytest.approx(merit_cost, rel=1e-9)
        prices = list(result.prices.values())
        assert max(prices) - min(prices) < 1e-6


def test_prices_equal_finite_differences_of_cost():
    for network, generators in [case5_pjm(), case14_market(congested=True)]:
        base = dc_opf(network, generators)
        for bus in network.buses:
            demand = _default_demand(network)
            demand[bus.name] += 0.01
            bumped = dc_opf(network, generators, demand_mw=demand)
            finite_difference = (bumped.cost_per_h - base.cost_per_h) / 0.01
            assert finite_difference == pytest.approx(base.prices[bus.name], abs=1e-3)


def test_congestion_rent_identity():
    for network, generators in [case5_pjm(), case14_market(congested=True)]:
        result = dc_opf(network, generators)
        rent_from_limits = sum(
            result.congestion_price[k] * branch.rate_a
            for k, branch in enumerate(network.branches())
            if branch.rate_a is not None and branch.rate_a > 0.0
        )
        assert result.load_payment - result.generator_revenue == pytest.approx(
            rent_from_limits, rel=1e-7, abs=1e-6
        )
        assert result.congestion_rent == pytest.approx(rent_from_limits, rel=1e-7, abs=1e-6)


def test_generator_optimality_conditions():
    for network, generators in [case5_pjm(), case14_market(congested=True)]:
        result = dc_opf(network, generators)
        for gen in generators:
            p = result.dispatch_mw[gen.name]
            price = result.prices[gen.bus]
            if p > gen.pmin_mw + 1e-6 and p < gen.pmax_mw - 1e-6:
                assert gen.cost == pytest.approx(price, abs=1e-5)
            elif p <= gen.pmin_mw + 1e-6:
                assert gen.cost >= price - 1e-5
            elif p >= gen.pmax_mw - 1e-6:
                assert gen.cost <= price + 1e-5


def test_flows_equal_ptdf_times_net_injections():
    net5, gens5 = case5_pjm()
    net14, gens14 = case14_market(congested=True)
    for network, slack, generators in [
        (net5, "4", gens5),
        (net14, "1", gens14),
    ]:
        result = dc_opf(network, generators)
        injection = _net_injections(network, generators, result)
        expected = ptdf(network, slack) @ injection
        actual = np.array(
            [result.flows_mw[k] for k in range(len(network.branches()))]
        )
        np.testing.assert_allclose(actual, expected, atol=1e-6, rtol=1e-9)


def test_three_bus_hand_solved_case():
    # Three buses, all branches x = 0.1 p.u. (pure reactance, b = 10 p.u.),
    # base 100 MVA, bus 1 slack.  Load 100 MW at bus 2.
    # Generators: G1 at bus 1 with cost 10 $/MWh (pmax 200 MW),
    # G2 at bus 3 with cost 30 $/MWh (pmax 100 MW).
    # Line 1-2 has a 50 MW limit; the other two lines are unlimited.
    #
    # By symmetry and KCL the line flow vector for injections
    # [G1, -100, G2] MW is PTDF @ injection, with
    #   F12 = (200 - G2) / 3,  F13 = (100 - 2 G2) / 3,  F23 = -100/3 - G2/3.
    # The 50 MW limit on line 1-2 requires F12 <= 50, hence G2 >= 50.
    # Since G1 = 100 - G2, the cheapest feasible dispatch is G1 = 50 MW,
    # G2 = 50 MW, costing 50*10 + 50*30 = 2000 $/h, with
    # F12 = 50 MW, F13 = 0 MW, F23 = -50 MW.
    # Increasing demand at bus 2 by 1 MW forces G2 up by 2 MW and G1 down by
    # 1 MW to hold F12 at 50 MW, so the bus-2 price is 2*30 - 10 = 50 $/MWh.
    # Bus-1 price is G1's marginal cost 10 $/MWh; bus-3 price is G2's marginal
    # cost 30 $/MWh.  The line 1-2 congestion multiplier is 60 $/MWh, giving
    # congestion rent 60 * 50 = 3000 $/h = load payment 100*50 minus
    # generator revenue (50*10 + 50*30).
    network = Network(
        name="three-bus hand example",
        base_mva=100.0,
        buses=[
            Bus("1", bus_type="slack"),
            Bus("2", pd=1.0),
            Bus("3"),
        ],
        lines=[
            Line("1", "2", 0.0, 0.1, rate_a=50.0),
            Line("1", "3", 0.0, 0.1, rate_a=None),
            Line("2", "3", 0.0, 0.1, rate_a=None),
        ],
    )
    generators = [
        MarketGenerator("G1", "1", 10.0, 200.0),
        MarketGenerator("G2", "3", 30.0, 100.0),
    ]
    result = dc_opf(network, generators, susceptance="reactance")
    assert result.dispatch_mw == pytest.approx({"G1": 50.0, "G2": 50.0}, abs=1e-7)
    assert result.cost_per_h == pytest.approx(2000.0, abs=1e-6)
    assert result.flows_mw == pytest.approx({0: 50.0, 1: 0.0, 2: -50.0}, abs=1e-6)
    assert result.prices == pytest.approx(
        {"1": 10.0, "2": 50.0, "3": 30.0}, abs=1e-6
    )
    assert result.congestion_price[0] == pytest.approx(60.0, abs=1e-6)
    assert result.congestion_price[1] == pytest.approx(0.0, abs=1e-8)
    assert result.congestion_price[2] == pytest.approx(0.0, abs=1e-8)
    assert result.load_payment == pytest.approx(5000.0, abs=1e-6)
    assert result.generator_revenue == pytest.approx(2000.0, abs=1e-6)
    assert result.congestion_rent == pytest.approx(3000.0, abs=1e-6)


def test_reactance_convention_removes_congestion_on_case14_api():
    network, generators = case14_market(congested=True)
    series = dc_opf(network, generators, susceptance="series")
    reactance = dc_opf(network, generators, susceptance="reactance")
    assert reactance.cost_per_h == pytest.approx(4664.3575, rel=1e-6)
    assert reactance.cost_per_h < series.cost_per_h
    assert max(reactance.congestion_price.values()) < 1e-6
    prices = list(reactance.prices.values())
    assert max(prices) - min(prices) < 1e-6
    # The series convention has a binding limit (line 1-5) and is congested.
    assert max(series.congestion_price.values()) > 1.0


def test_outage_of_case5_branch_4_lowers_cost():
    network, generators = case5_pjm()
    base = dc_opf(network, generators)
    outage = dc_opf(network, generators, outage=4)
    assert outage.flows_mw[4] == pytest.approx(0.0, abs=1e-9)
    assert outage.cost_per_h < base.cost_per_h


def test_errors_invalid_input_and_infeasible_and_islanding():
    network, generators = case5_pjm()
    with pytest.raises(ValueError):
        dc_opf(network, [MarketGenerator("X", "99", 10.0, 100.0)])
    with pytest.raises(ValueError):
        dc_opf(network, [MarketGenerator("X", "1", 10.0, 10.0, pmin_mw=20.0)])
    with pytest.raises(ValueError):
        dc_opf(network, generators, susceptance="unknown")
    with pytest.raises(ValueError):
        dc_opf(
            network,
            generators,
            demand_mw={"2": 100.0, "99": 10.0},
        )
    with pytest.raises(DcOpfError):
        dc_opf(
            network,
            generators,
            demand_mw={"2": 1.0e6},
        )

    island_network = Network(
        name="two-bus islanding example",
        base_mva=100.0,
        buses=[Bus("1", bus_type="slack"), Bus("2")],
        lines=[Line("1", "2", 0.0, 0.1, rate_a=100.0)],
    )
    island_generators = [MarketGenerator("G1", "1", 10.0, 100.0)]
    with pytest.raises(DcOpfError):
        dc_opf(island_network, island_generators, outage=0)


def test_bus_price_above_every_offer_comes_from_redispatch():
    # One more MW at bus 5: G1 goes down and G2 up so that line 1-5 stays at its limit.
    network, generators = case14_market(congested=True)
    base = dc_opf(network, generators)
    demand = _default_demand(network)
    demand["5"] += 1.0
    bumped = dc_opf(network, generators, demand_mw=demand)
    down = bumped.dispatch_mw["G1"] - base.dispatch_mw["G1"]
    up = bumped.dispatch_mw["G2"] - base.dispatch_mw["G2"]
    assert down == pytest.approx(-1.403, abs=1e-3)
    assert up == pytest.approx(2.403, abs=1e-3)
    assert base.prices["5"] == pytest.approx(down * 7.920951 + up * 23.269494, abs=1e-6)
    assert base.flows_mw[1] == pytest.approx(bumped.flows_mw[1]) == pytest.approx(128.0)


def test_opening_line_3_4_relieves_line_4_5_per_delivered_mw():
    network, generators = case5_pjm()
    opened = Network(
        name="case5 without line 3-4",
        base_mva=network.base_mva,
        buses=network.buses,
        lines=[line for k, line in enumerate(network.lines) if k != 4],
    )
    before, after = ptdf(network, "4"), ptdf(opened, "4")
    # Share of a transfer from bus 5 (column 4) to bus 3 (column 2) that uses line 4-5.
    assert abs(before[5, 4] - before[5, 2]) == pytest.approx(0.321, abs=1e-3)
    assert abs(after[4, 4] - after[4, 2]) == pytest.approx(0.096, abs=1e-3)
    result = dc_opf(network, generators, outage=4)
    assert abs(result.flows_mw[5]) == pytest.approx(240.0)
    assert result.dispatch_mw["Brighton"] == pytest.approx(593.75)
