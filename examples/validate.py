"""Validate the from-scratch load flow against pandapower and save the README figure.

Run with::

    python examples/validate.py
"""

from __future__ import annotations

import contextlib
import io
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandapower as pp  # noqa: E402
from pandapower.converter.pypower import from_ppc  # noqa: E402

from psnb import case9, case14, run_loadflow  # noqa: E402
from psnb.ybus import Network  # noqa: E402

ORANGE = "#E8803F"
BLUE = "#3FA7E8"
BG = "#0f172a"
FG = "#e5e7eb"
GRID = "#334155"


def network_to_ppc(network: Network) -> dict:
    """Convert a psnb Network to the MATPOWER ppc format expected by pandapower."""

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


def validate_case(case_factory):
    network = case_factory()
    result = run_loadflow(network)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with (
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            pnet = from_ppc(network_to_ppc(network), f_hz=50)
            pp.runpp(pnet, algorithm="nr", init="flat", numba=False)
    pp_vm = pnet.res_bus.vm_pu.to_numpy()
    pp_va = pnet.res_bus.va_degree.to_numpy()
    return network, result, pp_vm, pp_va


def make_voltage_figure(network, result, pp_vm, pp_va, out_path: Path) -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": BG,
            "axes.facecolor": BG,
            "savefig.facecolor": BG,
            "text.color": FG,
            "axes.labelcolor": FG,
            "xtick.color": FG,
            "ytick.color": FG,
            "axes.edgecolor": GRID,
            "grid.color": GRID,
            "font.size": 11,
        }
    )
    names = network.bus_index()
    labels = sorted(names, key=names.get)
    x = np.arange(len(labels))
    width = 0.38

    fig, ax = plt.subplots(figsize=(10.5, 5.2), dpi=160)
    ax.bar(
        x - width / 2,
        result.vm,
        width,
        label="psnb Newton-Raphson",
        color=BLUE,
        edgecolor="none",
    )
    ax.bar(
        x + width / 2,
        pp_vm,
        width,
        label="pandapower (runpp)",
        color=ORANGE,
        edgecolor="none",
    )
    max_dv = float(np.max(np.abs(result.vm - pp_vm)))
    max_da = float(np.max(np.abs(result.va_deg - pp_va)))
    ax.set_xticks(x, labels)
    ax.set_xlabel("Bus")
    ax.set_ylabel("Voltage magnitude (p.u.)")
    ax.set_title("IEEE 14-bus voltage profile: from-scratch NR vs pandapower")
    ax.set_ylim(0.94, 1.10)
    ax.grid(True, axis="y", alpha=0.35, linestyle="--")
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color(GRID)
    ax.legend(frameon=False, loc="upper right")
    ax.text(
        0.01,
        0.02,
        f"max |dV| = {max_dv:.2e} p.u.   max |dtheta| = {max_da:.2e} deg",
        transform=ax.transAxes,
        color=FG,
        fontsize=10,
    )
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)


def main() -> None:
    rows = []
    case14_data = None
    for label, factory in [("case9", case9), ("case14", case14)]:
        network, result, pp_vm, pp_va = validate_case(factory)
        max_dv = float(np.max(np.abs(result.vm - pp_vm)))
        max_da = float(np.max(np.abs(result.va_deg - pp_va)))
        rows.append((label, max_dv, max_da))
        if label == "case14":
            case14_data = (network, result, pp_vm, pp_va)

    print("Validation against pandapower (MATPOWER data via from_ppc)")
    print(f"{'case':<8} {'max |dV| (p.u.)':>18} {'max |dtheta| (deg)':>20}")
    for label, max_dv, max_da in rows:
        print(f"{label:<8} {max_dv:>18.3e} {max_da:>20.3e}")

    out_path = Path(__file__).resolve().parents[1] / "docs" / "img" / "voltage_profile_ieee14.png"
    make_voltage_figure(*case14_data, out_path)
    print(f"Saved figure: {out_path}")


if __name__ == "__main__":
    main()
