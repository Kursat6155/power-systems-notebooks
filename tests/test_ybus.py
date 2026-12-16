import numpy as np
import pytest

from psnb.ybus import Bus, Line, Network, Transformer, build_ybus


def test_ybus_two_bus_line_hand_calculation():
    # z = 0.01 + j0.1, b = 0.2 -> y_series = 1/z, y_shunt_each_end = j0.1
    net = Network(
        buses=[Bus("1"), Bus("2")],
        lines=[Line("1", "2", 0.01, 0.1, 0.2)],
    )
    y = build_ybus(net)
    y_series = 1.0 / complex(0.01, 0.1)
    expected = np.array(
        [
            [y_series + 0.1j, -y_series],
            [-y_series, y_series + 0.1j],
        ]
    )
    np.testing.assert_allclose(y, expected, rtol=1e-12, atol=1e-12)


def test_ybus_transformer_tap_and_bus_shunt():
    # Pure reactance x = 0.1, tap = 1.05 at the from bus, bus 2 shunt j0.2.
    net = Network(
        buses=[Bus("1"), Bus("2", bs=0.2)],
        transformers=[Transformer("1", "2", 0.0, 0.1, tap=1.05)],
    )
    y = build_ybus(net)
    ys = 1.0 / complex(0.0, 0.1)
    tap = 1.05
    expected = np.array(
        [
            [ys / tap**2, -ys / tap],
            [-ys / tap, ys + 0.2j],
        ]
    )
    np.testing.assert_allclose(y, expected, rtol=1e-12, atol=1e-12)


def test_ybus_rejects_zero_impedance_branch():
    net = Network(buses=[Bus("1"), Bus("2")], lines=[Line("1", "2", 0.0, 0.0)])
    with pytest.raises(ValueError):
        build_ybus(net)
