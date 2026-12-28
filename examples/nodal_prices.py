"""DC optimal power flow and nodal prices on the PJM 5-bus and IEEE 14-bus cases.

Run with::

    python examples/nodal_prices.py

Prints the market results and writes ``docs/img/nodal_prices.png``.  Data are
from PGLib-OPF v23.07 (CC BY 4.0); see ``data/NOTICE``.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from psnb import case5_pjm, case14_market, dc_opf  # noqa: E402

# Colour-blind safe palette (Okabe-Ito) on the repository's dark background.
BLUE = "#56B4E9"
ORANGE = "#E69F00"
PURPLE = "#CC79A7"
BG = "#0f172a"
FG = "#e5e7eb"
GRID = "#334155"
GREY = "#64748b"


def _print_case(name: str, network, generators, result) -> None:
    print(f"\n{name}")
    print(f"  cost: {result.cost_per_h:.4f} $/h")
    for gen in generators:
        p = result.dispatch_mw[gen.name]
        price = result.prices[gen.bus]
        print(f"  {gen.name:<10} bus {gen.bus:>2}: {p:8.3f} MW at ${gen.cost:8.4f}/MWh"
              f" (bus price ${price:8.4f}/MWh)")
    print(f"  load payment: {result.load_payment:.2f} $/h")
    print(f"  generator revenue: {result.generator_revenue:.2f} $/h")
    print(f"  congestion rent: {result.congestion_rent:.2f} $/h")
    binding = [
        (k, branch, result.flows_mw[k], result.congestion_price[k])
        for k, branch in enumerate(network.branches())
        if result.congestion_price[k] > 1e-6
    ]
    for k, branch, flow, mu in binding:
        print(
            f"  binding branch {k} ({branch.from_bus}-{branch.to_bus}): "
            f"flow {flow:.2f} MW of {branch.rate_a:.0f} MW, "
            f"congestion price {mu:.4f} $/MWh"
        )


def _draw_five_bus(ax, network, result) -> None:
    positions = {
        "1": (0.0, 1.0),
        "2": (1.0, 2.0),
        "3": (2.0, 1.0),
        "4": (1.0, 0.0),
        "5": (0.0, 0.0),
    }
    for k, branch in enumerate(network.branches()):
        x0, y0 = positions[branch.from_bus]
        x1, y1 = positions[branch.to_bus]
        congested = result.congestion_price[k] > 1e-6
        ax.plot(
            [x0, x1],
            [y0, y1],
            color=ORANGE if congested else GREY,
            linewidth=3.6 if congested else 1.8,
            solid_capstyle="round",
            zorder=1,
        )
    for k, branch in enumerate(network.branches()):
        if result.congestion_price[k] > 1e-6:
            x0, y0 = positions[branch.from_bus]
            x1, y1 = positions[branch.to_bus]
            ax.annotate(
                f"line {branch.from_bus}-{branch.to_bus} is full\n"
                f"{abs(result.flows_mw[k]):.0f} of {branch.rate_a:.0f} MW",
                xy=((x0 + x1) / 2, (y0 + y1) / 2),
                xytext=((x0 + x1) / 2, (y0 + y1) / 2 - 0.42),
                ha="center",
                va="top",
                fontsize=9,
                color=ORANGE,
                arrowprops={"arrowstyle": "-", "color": ORANGE, "linewidth": 0.9},
                zorder=4,
            )
    offsets = {
        "1": (-0.20, 0.27),
        "2": (0.0, 0.29),
        "3": (0.30, 0.27),
        "4": (0.42, 0.0),
        "5": (-0.42, 0.0),
    }
    for bus in network.buses:
        x, y = positions[bus.name]
        ax.scatter([x], [y], s=430, color="#1e293b", edgecolors=FG, linewidths=1.2, zorder=3)
        ax.text(x, y, bus.name, ha="center", va="center", color=FG, fontsize=11,
                fontweight="bold", zorder=4)
        dx, dy = offsets[bus.name]
        ax.text(
            x + dx,
            y + dy,
            f"${result.prices[bus.name]:.2f}",
            ha="center",
            va="center",
            fontsize=9,
            color=FG,
            bbox={"boxstyle": "round,pad=0.22", "facecolor": BG, "edgecolor": GRID},
            zorder=5,
        )
    ax.set_xlim(-0.75, 2.6)
    ax.set_ylim(-0.95, 2.5)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(
        f"PJM 5-bus: price at each bus ($/MWh)\ncost {result.cost_per_h:,.0f} $/h",
        fontsize=10.5,
        pad=6,
    )


def _draw_fourteen_bus(ax, network, generators, result) -> None:
    names = [bus.name for bus in network.buses]
    x = list(range(len(names)))
    prices = [result.prices[name] for name in names]
    ax.bar(x, prices, width=0.72, color=BLUE, edgecolor="none", label="nodal price", zorder=3)
    for index, gen in enumerate(generators):
        color = ORANGE if index == 0 else PURPLE
        ax.axhline(
            gen.cost,
            color=color,
            linestyle="--",
            linewidth=1.4,
            label=f"{gen.name} cost ${gen.cost:.2f}",
            zorder=4,
        )
    ax.set_xticks(x, names, fontsize=8.5)
    ax.set_xlabel("Bus")
    ax.set_ylabel("Price ($/MWh)")
    ax.set_ylim(0.0, max(prices) * 1.28)
    ax.set_title(
        "IEEE 14-bus, line 1-5 full: price at each bus\n"
        f"cost {result.cost_per_h:,.1f} $/h",
        fontsize=10.5,
        pad=6,
    )
    ax.grid(True, axis="y", alpha=0.28, linestyle="--")
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", frameon=False, fontsize=8.2, ncol=3,
              handlelength=1.8, columnspacing=1.1)
    for spine in ax.spines.values():
        spine.set_color(GRID)


def main() -> None:
    net5, gens5 = case5_pjm()
    res5 = dc_opf(net5, gens5)
    _print_case("PJM 5-bus (PGLib-OPF case5_pjm)", net5, gens5, res5)

    net14, gens14 = case14_market(congested=True)
    res14 = dc_opf(net14, gens14)
    _print_case("IEEE 14-bus congested api variant", net14, gens14, res14)

    base5 = dc_opf(net5, gens5)
    outage5 = dc_opf(net5, gens5, outage=4)
    print(
        f"\nCase5 outage of branch 4 (3-4): cost {outage5.cost_per_h:.4f} $/h "
        f"vs intact {base5.cost_per_h:.4f} $/h"
    )
    reac14 = dc_opf(net14, gens14, susceptance="reactance")
    print(
        f"Case14 api with 1/x susceptance: cost {reac14.cost_per_h:.4f} $/h "
        f"(series convention {res14.cost_per_h:.4f} $/h)"
    )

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
            "font.size": 9.5,
        }
    )
    fig, (ax_left, ax_right) = plt.subplots(
        1,
        2,
        figsize=(10.4, 4.4),
        dpi=100,
        gridspec_kw={"width_ratios": [1.0, 1.3]},
    )
    _draw_five_bus(ax_left, net5, res5)
    _draw_fourteen_bus(ax_right, net14, gens14, res14)
    fig.tight_layout()

    out_path = Path(__file__).resolve().parents[1] / "docs" / "img" / "nodal_prices.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    print(f"\nSaved figure: {out_path}")


if __name__ == "__main__":
    main()
