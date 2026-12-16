"""Classic IEEE test systems in per unit.

The data below are transcribed from MATPOWER's ``case9.m`` and ``case14.m``
(MATPOWER, https://github.com/MATPOWER/matpower, ``data/case9.m`` and
``data/case14.m``).  MATPOWER's case9 is based on:

    J. H. Chow (ed.), *Time-Scale Modeling of Dynamic Networks with
    Applications to Power Systems*, Springer-Verlag, 1982, p. 70, which in
    turn comes from R. P. Schulz, A. E. Turner and D. N. Ewart,
    "Long Term Power System Dynamics," EPRI Report 90-7-0, 1974.

MATPOWER's case14 was converted from the IEEE Common Data Format file
``ieee14cdf.txt`` (UW Archive, 1962 IEEE 14-bus test case).

Branch thermal ratings in :func:`case14` and :func:`ratings_pglib_case14`
come from PGLib-OPF case ``pglib_opf_case14_ieee`` (IEEE PES PGLib-OPF,
CC BY 4.0, https://github.com/power-grid-lib/pglib-opf); see ``data/NOTICE``.

All values are converted to per unit on a 100 MVA base.  Loads are negative
injections; branch charging and bus shunts follow the MATPOWER conventions.
"""

from __future__ import annotations

from .ybus import Bus, Generator, Line, Network, Transformer

# Published branch thermal limits (rate_a, MVA) from PGLib-OPF case
# pglib_opf_case14_ieee (IEEE PES PGLib-OPF, CC BY 4.0,
# https://github.com/power-grid-lib/pglib-opf), keyed by from-to bus pair.
_PGLIB_CASE14_RATE_A: dict[str, float] = {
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


def ratings_pglib_case14() -> dict[int, float]:
    """Return the published IEEE 14-bus branch thermal ratings in MVA.

    Values are the ``rate_a`` column of PGLib-OPF case
    ``pglib_opf_case14_ieee`` (IEEE PES PGLib-OPF, CC BY 4.0,
    https://github.com/power-grid-lib/pglib-opf).  The returned mapping is
    keyed by branch index in ``case14().branches()`` order (lines first, then
    transformers), matching the ``ratings_mva`` argument accepted by
    :func:`psnb.contingency.assess_base_case` and
    :func:`psnb.contingency.n_minus_1`.
    """

    return {
        index: _PGLIB_CASE14_RATE_A[f"{branch.from_bus}-{branch.to_bus}"]
        for index, branch in enumerate(case14().branches())
    }


def case9() -> Network:
    """Return the WSCC 9-bus, 3-generator test system (MATPOWER case9)."""

    base = 100.0
    buses = [
        Bus("1", bus_type="slack", vm=1.0, va_deg=0.0, pd=0.0, qd=0.0, base_kv=345.0),
        Bus("2", bus_type="PV", vm=1.0, va_deg=0.0, pd=0.0, qd=0.0, base_kv=345.0),
        Bus("3", bus_type="PV", vm=1.0, va_deg=0.0, pd=0.0, qd=0.0, base_kv=345.0),
        Bus("4", bus_type="PQ", vm=1.0, va_deg=0.0, pd=0.0, qd=0.0, base_kv=345.0),
        Bus("5", bus_type="PQ", vm=1.0, va_deg=0.0, pd=90.0 / base, qd=30.0 / base, base_kv=345.0),
        Bus("6", bus_type="PQ", vm=1.0, va_deg=0.0, pd=0.0, qd=0.0, base_kv=345.0),
        Bus("7", bus_type="PQ", vm=1.0, va_deg=0.0, pd=100.0 / base, qd=35.0 / base, base_kv=345.0),
        Bus("8", bus_type="PQ", vm=1.0, va_deg=0.0, pd=0.0, qd=0.0, base_kv=345.0),
        Bus("9", bus_type="PQ", vm=1.0, va_deg=0.0, pd=125.0 / base, qd=50.0 / base, base_kv=345.0),
    ]
    generators = [
        Generator("1", pg=72.3 / base, qg=27.03 / base, vg=1.04),
        Generator("2", pg=163.0 / base, qg=6.54 / base, vg=1.025),
        Generator("3", pg=85.0 / base, qg=-10.95 / base, vg=1.025),
    ]
    lines = [
        Line("4", "5", 0.0170, 0.0920, 0.158, rate_a=250.0),
        Line("5", "6", 0.0390, 0.1700, 0.358, rate_a=150.0),
        Line("6", "7", 0.0119, 0.1008, 0.209, rate_a=150.0),
        Line("7", "8", 0.0085, 0.0720, 0.149, rate_a=250.0),
        Line("8", "9", 0.0320, 0.1610, 0.306, rate_a=250.0),
        Line("9", "4", 0.0100, 0.0850, 0.176, rate_a=250.0),
    ]
    transformers = [
        Transformer("1", "4", 0.0, 0.0576, tap=1.0, rate_a=250.0),
        Transformer("3", "6", 0.0, 0.0586, tap=1.0, rate_a=300.0),
        Transformer("8", "2", 0.0, 0.0625, tap=1.0, rate_a=250.0),
    ]
    return Network(
        name="IEEE 9-bus (WSCC / MATPOWER case9)",
        base_mva=base,
        buses=buses,
        lines=lines,
        transformers=transformers,
        generators=generators,
    )


def case14() -> Network:
    """Return the IEEE 14-bus test system (MATPOWER case14)."""

    base = 100.0
    buses = [
        Bus("1", bus_type="slack", vm=1.06, va_deg=0.0, pd=0.0, qd=0.0),
        Bus("2", bus_type="PV", vm=1.045, va_deg=-4.98, pd=21.7 / base, qd=12.7 / base),
        Bus("3", bus_type="PV", vm=1.01, va_deg=-12.72, pd=94.2 / base, qd=19.0 / base),
        Bus("4", bus_type="PQ", vm=1.019, va_deg=-10.33, pd=47.8 / base, qd=-3.9 / base),
        Bus("5", bus_type="PQ", vm=1.02, va_deg=-8.78, pd=7.6 / base, qd=1.6 / base),
        Bus("6", bus_type="PV", vm=1.07, va_deg=-14.22, pd=11.2 / base, qd=7.5 / base),
        Bus("7", bus_type="PQ", vm=1.062, va_deg=-13.37, pd=0.0, qd=0.0),
        Bus("8", bus_type="PV", vm=1.09, va_deg=-13.36, pd=0.0, qd=0.0),
        Bus(
            "9",
            bus_type="PQ",
            vm=1.056,
            va_deg=-14.94,
            pd=29.5 / base,
            qd=16.6 / base,
            bs=19.0 / base,
        ),
        Bus("10", bus_type="PQ", vm=1.051, va_deg=-15.1, pd=9.0 / base, qd=5.8 / base),
        Bus("11", bus_type="PQ", vm=1.057, va_deg=-14.79, pd=3.5 / base, qd=1.8 / base),
        Bus("12", bus_type="PQ", vm=1.055, va_deg=-15.07, pd=6.1 / base, qd=1.6 / base),
        Bus("13", bus_type="PQ", vm=1.05, va_deg=-15.16, pd=13.5 / base, qd=5.8 / base),
        Bus("14", bus_type="PQ", vm=1.036, va_deg=-16.04, pd=14.9 / base, qd=5.0 / base),
    ]
    generators = [
        Generator("1", pg=232.4 / base, qg=-16.9 / base, vg=1.06),
        Generator("2", pg=40.0 / base, qg=42.4 / base, vg=1.045),
        Generator("3", pg=0.0, qg=23.4 / base, vg=1.01),
        Generator("6", pg=0.0, qg=12.2 / base, vg=1.07),
        Generator("8", pg=0.0, qg=17.4 / base, vg=1.09),
    ]
    rates = _PGLIB_CASE14_RATE_A
    lines = [
        Line("1", "2", 0.01938, 0.05917, 0.0528, rate_a=rates["1-2"]),
        Line("1", "5", 0.05403, 0.22304, 0.0492, rate_a=rates["1-5"]),
        Line("2", "3", 0.04699, 0.19797, 0.0438, rate_a=rates["2-3"]),
        Line("2", "4", 0.05811, 0.17632, 0.0340, rate_a=rates["2-4"]),
        Line("2", "5", 0.05695, 0.17388, 0.0346, rate_a=rates["2-5"]),
        Line("3", "4", 0.06701, 0.17103, 0.0128, rate_a=rates["3-4"]),
        Line("4", "5", 0.01335, 0.04211, 0.0, rate_a=rates["4-5"]),
        Line("6", "11", 0.09498, 0.19890, 0.0, rate_a=rates["6-11"]),
        Line("6", "12", 0.12291, 0.25581, 0.0, rate_a=rates["6-12"]),
        Line("6", "13", 0.06615, 0.13027, 0.0, rate_a=rates["6-13"]),
        Line("7", "8", 0.0, 0.17615, 0.0, rate_a=rates["7-8"]),
        Line("7", "9", 0.0, 0.11001, 0.0, rate_a=rates["7-9"]),
        Line("9", "10", 0.03181, 0.08450, 0.0, rate_a=rates["9-10"]),
        Line("9", "14", 0.12711, 0.27038, 0.0, rate_a=rates["9-14"]),
        Line("10", "11", 0.08205, 0.19207, 0.0, rate_a=rates["10-11"]),
        Line("12", "13", 0.22092, 0.19988, 0.0, rate_a=rates["12-13"]),
        Line("13", "14", 0.17093, 0.34802, 0.0, rate_a=rates["13-14"]),
    ]
    transformers = [
        Transformer("4", "7", 0.0, 0.20912, tap=0.978, rate_a=rates["4-7"]),
        Transformer("4", "9", 0.0, 0.55618, tap=0.969, rate_a=rates["4-9"]),
        Transformer("5", "6", 0.0, 0.25202, tap=0.932, rate_a=rates["5-6"]),
    ]
    return Network(
        name="IEEE 14-bus (MATPOWER case14 data; PGLib-OPF ratings)",
        base_mva=base,
        buses=buses,
        lines=lines,
        transformers=transformers,
        generators=generators,
    )
