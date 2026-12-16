import math

import pytest

from psnb.fault import symmetrical_fault
from psnb.ybus import Bus, Generator, Line, Network


def _two_bus_network():
    return Network(
        name="two-bus fault example",
        base_mva=100.0,
        buses=[
            Bus("1", bus_type="slack", vm=1.0, base_kv=110.0),
            Bus("2", bus_type="PQ", base_kv=110.0),
        ],
        lines=[Line("1", "2", 0.0, 0.1)],
        generators=[Generator("1", vg=1.0, x_subtransient=0.2)],
    )


def test_fault_two_bus_hand_calculation():
    # Generator subtransient reactance 0.2 pu behind bus 1, line x = 0.1 pu.
    # Looking into bus 2: Zth = j(0.1 + 0.2) = j0.3 pu.
    net = _two_bus_network()
    result = symmetrical_fault(net, "2")
    assert result.z_th_pu == pytest.approx(1j * 0.3, abs=1e-12)
    expected_current = 1.0 / 0.3
    assert result.fault_current_pu == pytest.approx(expected_current, abs=1e-9)
    assert result.fault_mva == pytest.approx(expected_current * 100.0, abs=1e-8)
    expected_ka = expected_current * 100.0 / (math.sqrt(3.0) * 110.0)
    assert result.fault_current_ka == pytest.approx(expected_ka, abs=1e-9)
    assert result.bus_voltage_magnitudes_pu[1] == pytest.approx(0.0, abs=1e-12)


def test_fault_at_generator_bus_open_line_path():
    # Fault at bus 1: the line ends at open bus 2, so looking into bus 1 sees
    # only the generator subtransient reactance j0.2 pu.
    net = _two_bus_network()
    result = symmetrical_fault(net, "1")
    expected_z = 1j * 0.2
    assert result.z_th_pu == pytest.approx(expected_z, abs=1e-12)
    assert result.fault_current_pu == pytest.approx(1.0 / 0.2, abs=1e-9)
    assert result.fault_mva == pytest.approx(500.0, abs=1e-6)


def test_fault_prefault_voltage_scaling_and_mapping_override():
    net = _two_bus_network()
    result = symmetrical_fault(
        net, "2", x_subtransient={"1": 0.3}, prefault_voltage_pu=1.05
    )
    # Zth = j(0.1 + 0.3) = j0.4; I = 1.05 / 0.4.
    assert result.z_th_pu == pytest.approx(1j * 0.4, abs=1e-12)
    assert result.fault_current_pu == pytest.approx(1.05 / 0.4, abs=1e-9)
    assert result.fault_mva == pytest.approx(1.05 * (1.05 / 0.4) * 100.0, abs=1e-8)
