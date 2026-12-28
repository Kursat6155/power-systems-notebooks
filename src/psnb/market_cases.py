"""Market test cases for DC optimal power flow and nodal prices.

Data sources
------------
* PJM 5-bus system: F. Li and R. Bo, "Small Test Systems for Power System
  Economic Studies", IEEE PES General Meeting, 2010; data as distributed in
  PGLib-OPF v23.07 (``pglib_opf_case5_pjm``, CC BY 4.0,
  https://github.com/power-grid-lib/pglib-opf).
* IEEE 14-bus market cases: PGLib-OPF v23.07 (``pglib_opf_case14_ieee`` and
  the congested "api" variant, CC BY 4.0,
  https://github.com/power-grid-lib/pglib-opf).

See ``data/NOTICE`` for attribution details.
"""

from __future__ import annotations

from .cases import case14
from .dcopf import MarketGenerator
from .ybus import Bus, Line, Network

__all__ = ["case5_pjm", "case14_market"]


def case5_pjm() -> tuple[Network, list[MarketGenerator]]:
    """Return the PJM 5-bus system (PGLib-OPF ``pglib_opf_case5_pjm``).

    Base 100 MVA.  Loads are 300 MW at bus 2, 300 MW at bus 3 and 400 MW at
    bus 4.  Bus 4 is the reference (slack) bus.
    """

    base = 100.0
    buses = [
        Bus("1", bus_type="PQ", base_kv=230.0),
        Bus("2", bus_type="PQ", pd=300.0 / base, base_kv=230.0),
        Bus("3", bus_type="PQ", pd=300.0 / base, base_kv=230.0),
        Bus("4", bus_type="slack", pd=400.0 / base, base_kv=230.0),
        Bus("5", bus_type="PQ", base_kv=230.0),
    ]
    lines = [
        Line("1", "2", 0.00281, 0.0281, 0.00712, rate_a=400.0),
        Line("1", "4", 0.00304, 0.0304, 0.00658, rate_a=426.0),
        Line("1", "5", 0.00064, 0.0064, 0.03126, rate_a=426.0),
        Line("2", "3", 0.00108, 0.0108, 0.01852, rate_a=426.0),
        Line("3", "4", 0.00297, 0.0297, 0.00674, rate_a=426.0),
        Line("4", "5", 0.00297, 0.0297, 0.00674, rate_a=240.0),
    ]
    generators = [
        MarketGenerator("Alta", "1", 14.0, 40.0),
        MarketGenerator("Park City", "1", 15.0, 170.0),
        MarketGenerator("Solitude", "3", 30.0, 520.0),
        MarketGenerator("Sundance", "4", 40.0, 200.0),
        MarketGenerator("Brighton", "5", 10.0, 600.0),
    ]
    network = Network(
        name="PJM 5-bus (PGLib-OPF case5_pjm)",
        base_mva=base,
        buses=buses,
        lines=lines,
    )
    return network, generators


_IEEE14_API_LOADS_MW = {
    "2": 42.66,
    "3": 185.17,
    "4": 47.80,
    "5": 14.94,
    "6": 22.02,
    "7": 0.0,
    "8": 0.0,
    "9": 57.99,
    "10": 17.69,
    "11": 6.88,
    "12": 11.99,
    "13": 26.54,
    "14": 29.29,
}


def case14_market(congested: bool = False) -> tuple[Network, list[MarketGenerator]]:
    """Return the IEEE 14-bus market case (PGLib-OPF ``pglib_opf_case14_ieee``).

    With ``congested=False`` the MATPOWER case14 loads and generator limits
    are used (two generators: bus 1 up to 340 MW at $7.920951/MWh, bus 2 up
    to 59 MW at $23.269494/MWh).  With ``congested=True`` the PGLib-OPF "api"
    variant is returned: generator limits 398 MW and 230 MW and the published
    bus loads of that variant.
    """

    network = case14()
    if congested:
        base = network.base_mva
        network = Network(
            name="IEEE 14-bus (PGLib-OPF case14 api variant)",
            base_mva=base,
            buses=[
                Bus(
                    bus.name,
                    bus_type=bus.bus_type,
                    vm=bus.vm,
                    va_deg=bus.va_deg,
                    pd=_IEEE14_API_LOADS_MW.get(bus.name, 0.0) / base,
                    qd=bus.qd,
                    gs=bus.gs,
                    bs=bus.bs,
                    base_kv=bus.base_kv,
                )
                for bus in network.buses
            ],
            lines=list(network.lines),
            transformers=list(network.transformers),
            generators=list(network.generators),
        )
        pmax1, pmax2 = 398.0, 230.0
    else:
        pmax1, pmax2 = 340.0, 59.0
    generators = [
        MarketGenerator("G1", "1", 7.920951, pmax1),
        MarketGenerator("G2", "2", 23.269494, pmax2),
    ]
    return network, generators
