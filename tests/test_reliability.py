import pytest

from psnb.reliability import (
    GeneratingUnit,
    build_copt,
    load_duration_curve,
    loss_of_load_expectation,
    loss_of_load_probability,
    reliability_indices,
)


def test_copt_two_identical_units_hand_calculation():
    units = [
        GeneratingUnit("G1", 100.0, 0.02),
        GeneratingUnit("G2", 100.0, 0.02),
    ]
    copt = build_copt(units)
    probs = {state.capacity_mw: state.probability for state in copt}

    # Hand computation:
    # both up: 0.98^2 = 0.9604 at 200 MW
    # one up one down: 2 * 0.98 * 0.02 = 0.0392 at 100 MW
    # both down: 0.02^2 = 0.0004 at 0 MW
    assert probs[200.0] == pytest.approx(0.9604, abs=1e-12)
    assert probs[100.0] == pytest.approx(0.0392, abs=1e-12)
    assert probs[0.0] == pytest.approx(0.0004, abs=1e-12)
    assert sum(state.probability for state in copt) == pytest.approx(1.0, abs=1e-12)
    assert [state.capacity_mw for state in copt] == [200.0, 100.0, 0.0]


def test_lolp_and_lole_two_identical_units():
    units = [
        GeneratingUnit("G1", 100.0, 0.02),
        GeneratingUnit("G2", 100.0, 0.02),
    ]
    copt = build_copt(units)
    # Load 150 MW: both the 0 MW and 100 MW states are below the load.
    # LOLP = 0.0004 + 0.0392 = 0.0396.
    assert loss_of_load_probability(copt, 150.0) == pytest.approx(0.0396, abs=1e-12)
    # Load 50 MW: only the 0 MW state is below the load.
    assert loss_of_load_probability(copt, 50.0) == pytest.approx(0.0004, abs=1e-12)
    # Load 250 MW exceeds every capacity state.
    assert loss_of_load_probability(copt, 250.0) == pytest.approx(1.0, abs=1e-12)

    hourly = [150.0] * 8760
    lole = loss_of_load_expectation(copt, hourly)
    assert lole == pytest.approx(0.0396 * 8760.0, abs=1e-8)
    assert lole == pytest.approx(346.896, abs=1e-8)

    result = reliability_indices(units, hourly)
    assert result.lolp == pytest.approx(0.0396, abs=1e-12)
    assert result.lole_hours == pytest.approx(346.896, abs=1e-8)


def test_lole_hourly_mixed_load_and_duration_curve():
    units = [GeneratingUnit("G1", 100.0, 0.1)]
    copt = build_copt(units)
    # 0 MW with p=0.1, 100 MW with p=0.9.
    loads = [50.0, 50.0, 50.0, 150.0]  # 3 hours below capacity, 1 hour above
    expected = 3 * 0.1 + 1 * 1.0
    assert loss_of_load_expectation(copt, loads) == pytest.approx(expected, abs=1e-12)
    curve = load_duration_curve(loads)
    assert list(curve) == [150.0, 50.0, 50.0, 50.0]
