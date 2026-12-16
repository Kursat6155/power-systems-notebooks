import pytest

from psnb.dispatch import GeneratorCost, economic_dispatch


def test_dispatch_two_units_analytic_no_limits():
    # a1=0.01,b1=5; a2=0.02,b2=2; demand=100 MW.
    # lambda: (lambda-5)/0.02 + (lambda-2)/0.04 = 100
    # 50 lambda - 250 + 25 lambda - 50 = 100 -> lambda = 400/75.
    units = [
        GeneratorCost("G1", a=0.01, b=5.0, c=100.0),
        GeneratorCost("G2", a=0.02, b=2.0, c=50.0),
    ]
    result = economic_dispatch(units, 100.0)
    lam_expected = 400.0 / 75.0
    p1_expected = (lam_expected - 5.0) / (2.0 * 0.01)
    p2_expected = (lam_expected - 2.0) / (2.0 * 0.02)

    assert result.lam == pytest.approx(lam_expected, abs=1e-7)
    assert result.outputs_mw["G1"] == pytest.approx(p1_expected, abs=1e-6)
    assert result.outputs_mw["G2"] == pytest.approx(p2_expected, abs=1e-6)
    assert sum(result.outputs_mw.values()) == pytest.approx(100.0, abs=1e-7)

    # Equal incremental cost condition.
    ic1 = 2 * units[0].a * result.outputs_mw["G1"] + units[0].b
    ic2 = 2 * units[1].a * result.outputs_mw["G2"] + units[1].b
    assert ic1 == pytest.approx(ic2, abs=1e-6)

    expected_cost = (
        0.01 * p1_expected**2 + 5.0 * p1_expected + 100.0
        + 0.02 * p2_expected**2 + 2.0 * p2_expected + 50.0
    )
    assert result.total_cost_per_h == pytest.approx(expected_cost, abs=1e-5)


def test_dispatch_three_units_equal_incremental_cost():
    # sum 1/(2a) = 25 + 20 + 50 = 95
    # sum b/(2a) = 250 + 160 + 600 = 1010
    # lambda = (150 + 1010) / 95 = 1160/95
    units = [
        GeneratorCost("G1", 0.02, 10.0),
        GeneratorCost("G2", 0.025, 8.0),
        GeneratorCost("G3", 0.01, 12.0),
    ]
    result = economic_dispatch(units, 150.0)
    lam_expected = 1160.0 / 95.0
    assert result.lam == pytest.approx(lam_expected, abs=1e-7)
    assert result.outputs_mw["G1"] == pytest.approx((lam_expected - 10.0) / 0.04, abs=1e-6)
    assert result.outputs_mw["G2"] == pytest.approx((lam_expected - 8.0) / 0.05, abs=1e-6)
    assert result.outputs_mw["G3"] == pytest.approx((lam_expected - 12.0) / 0.02, abs=1e-6)
    for unit in units:
        ic = 2 * unit.a * result.outputs_mw[unit.name] + unit.b
        assert ic == pytest.approx(result.lam, abs=1e-6)


def test_dispatch_respects_generator_limits():
    # Unconstrained optimum for 150 MW would be P1=50 > Pmax=40, so G1 clips.
    units = [
        GeneratorCost("G1", 0.01, 5.0, pmin_mw=0.0, pmax_mw=40.0),
        GeneratorCost("G2", 0.02, 2.0, pmin_mw=0.0, pmax_mw=200.0),
    ]
    result = economic_dispatch(units, 150.0)
    assert result.outputs_mw["G1"] == pytest.approx(40.0, abs=1e-7)
    assert result.outputs_mw["G2"] == pytest.approx(110.0, abs=1e-7)
    assert result.lam == pytest.approx(2 * 0.02 * 110.0 + 2.0, abs=1e-6)
    assert result.lam == pytest.approx(6.4, abs=1e-6)


def test_dispatch_infeasible_demand_raises():
    units = [
        GeneratorCost("G1", 0.01, 5.0, pmin_mw=10.0, pmax_mw=50.0),
        GeneratorCost("G2", 0.02, 2.0, pmin_mw=10.0, pmax_mw=60.0),
    ]
    with pytest.raises(ValueError):
        economic_dispatch(units, 150.0)
    with pytest.raises(ValueError):
        economic_dispatch(units, 5.0)
