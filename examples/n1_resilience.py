"""Run N-1 screening on IEEE 14-bus and save the README severity figure.

Run with::

    python examples/n1_resilience.py

Branch ratings are the published thermal limits (rate_a, MVA) from PGLib-OPF
case pglib_opf_case14_ieee (IEEE PES PGLib-OPF, CC BY 4.0,
https://github.com/power-grid-lib/pglib-opf).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from psnb import (  # noqa: E402
    BranchLoading,
    ContingencyResult,
    VoltageViolation,
    assess_base_case,
    case14,
    n_minus_1,
    ratings_pglib_case14,
    resilience_summary,
    severity_index,
)

ORANGE = "#E8803F"
BLUE = "#3FA7E8"
BG = "#0f172a"
FG = "#e5e7eb"
GRID = "#334155"
ISLANDING_ANNOTATION = "islanding — loss of bus 8 (synchronous condenser)"


def _severity_text(severity: float | None) -> str:
    return "n/a" if severity is None else f"{severity:.4g}"


def _status_text(result: ContingencyResult) -> str:
    if result.status == "islanding":
        return ISLANDING_ANNOTATION
    return result.status


def _type_counts(result: ContingencyResult) -> tuple[int, int, int]:
    """Count new + worsened violation entries by type."""

    violations = [*result.new_violations, *result.worsened_violations]
    high = sum(
        1
        for violation in violations
        if isinstance(violation, VoltageViolation) and violation.kind == "high"
    )
    low = sum(
        1
        for violation in violations
        if isinstance(violation, VoltageViolation) and violation.kind == "low"
    )
    overload = sum(1 for violation in violations if isinstance(violation, BranchLoading))
    return high, low, overload


def main() -> None:
    network = case14()
    ratings = ratings_pglib_case14()
    base = assess_base_case(network, v_min=0.94, v_max=1.06, ratings_mva=ratings)
    results = n_minus_1(
        network,
        v_min=0.94,
        v_max=1.06,
        ratings_mva=ratings,
        base_case=base,
    )
    summary = resilience_summary(results)

    print("IEEE 14-bus N-1 screening (PGLib-OPF pglib_opf_case14_ieee thermal ratings)")
    print("\nBase-case conditions (assessed first; PQ buses only)")
    print(
        f"  status={base.status}  minVm={base.min_vm:.4f}  maxVm={base.max_vm:.4f}  "
        f"conditions={base.condition_count}"
    )
    if base.voltage_violations:
        for violation in base.voltage_violations:
            print(
                f"  pre-existing voltage violation: bus {violation.bus} = "
                f"{violation.vm:.4f} p.u. ({violation.kind}, limit {violation.limit:.3f})"
            )
    else:
        print("  pre-existing voltage violations: none")
    if base.overloads:
        for loading in base.overloads:
            print(
                f"  pre-existing overload: {loading.from_bus}-{loading.to_bus} "
                f"at {loading.loading_pct:.1f}%"
            )
    else:
        print("  pre-existing overloads: none")
    print("  (PV/slack buses are held at setpoint and excluded from voltage-limit checks)")

    new_total = sum(len(result.new_violations) for result in results)
    worsened_total = sum(len(result.worsened_violations) for result in results)
    print(
        f"\nContingency summary: total={summary.total} secure={summary.secure} "
        f"violations={summary.violations} islanding={summary.islanding} "
        f"diverged={summary.diverged}"
    )
    print(f"Contingency violations: new={new_total} worsened={worsened_total}")
    print(
        f"Violation types (new+worsened): PQ voltage high={summary.pq_voltage_high} "
        f"PQ voltage low={summary.pq_voltage_low} overload={summary.overload}"
    )

    print("\nAll contingencies")
    status_width = max(len(_status_text(result)) for result in results)
    print(
        f"{'id':>2} {'branch':<7} {'type':<11} {'status':<{status_width}} "
        f"{'minVm':>7} {'maxVm':>7} {'new':>3} {'worse':>5} "
        f"{'PQhi':>4} {'PQlo':>4} {'ovl':>3} {'severity':>9}"
    )
    for result in results:
        severity_text = _severity_text(severity_index(result))
        min_vm = "-" if result.min_vm is None else f"{result.min_vm:.4f}"
        max_vm = "-" if result.max_vm is None else f"{result.max_vm:.4f}"
        high, low, overload = _type_counts(result)
        print(
            f"{result.outage_id:>2} {result.branch_label:<7} "
            f"{result.branch_type:<11} {_status_text(result):<{status_width}} "
            f"{min_vm:>7} {max_vm:>7} {len(result.new_violations):>3} "
            f"{len(result.worsened_violations):>5} {high:>4} {low:>4} {overload:>3} "
            f"{severity_text:>9}"
        )

    print("\nWorst 5 numeric contingencies (islanding excluded from severity ranking)")
    for result in summary.worst:
        print(
            f"  {result.outage_id:>2} {result.branch_label:<7} "
            f"{result.status:<10} severity={_severity_text(severity_index(result))}"
        )

    bus_types = {bus.name: bus.bus_type for bus in network.buses}
    base_max_pq = max(
        float(vm)
        for name, vm in zip(base.bus_names, base.vm)
        if bus_types[name] == "PQ"
    )
    x_positions = list(range(len(results)))
    branch_labels = [result.branch_label for result in results]
    island_x = [
        index for index, result in enumerate(results) if result.status == "islanding"
    ]
    converged = [
        (index, result)
        for index, result in enumerate(results)
        if result.status != "islanding"
    ]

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
            "font.size": 10,
        }
    )

    fig, (ax_load, ax_volt) = plt.subplots(
        2,
        1,
        figsize=(13.0, 7.6),
        dpi=160,
        sharex=True,
        gridspec_kw={"height_ratios": [1.25, 1.0]},
    )
    grey = "#64748b"

    loadings: list[float] = []
    for index, result in converged:
        worst = max(
            (
                loading.loading_pct
                for loading in result.branch_loadings
                if loading.loading_pct is not None
            ),
            default=0.0,
        )
        loadings.append(worst)
        ax_load.bar(
            index,
            worst,
            width=0.72,
            color=ORANGE if worst > 100.0 else BLUE,
            alpha=1.0 if worst > 100.0 else 0.55,
            edgecolor="none",
            zorder=3,
        )
    load_ceiling = max(max(loadings, default=100.0) * 1.12, 120.0)
    ax_load.set_ylim(0.0, load_ceiling)
    for index in island_x:
        ax_load.bar(
            index,
            load_ceiling,
            width=0.72,
            color=grey,
            edgecolor=grey,
            hatch="///",
            alpha=0.35,
            linewidth=0.0,
            zorder=2,
        )
        ax_load.text(
            index,
            load_ceiling * 0.96,
            "islanding",
            ha="center",
            va="top",
            rotation=90,
            fontsize=8,
            color=FG,
            zorder=5,
        )
    ax_load.axhline(100.0, color=FG, linestyle="--", linewidth=1.2, zorder=4)
    ax_load.text(
        len(results) - 0.5,
        102.0,
        "100 % rating",
        ha="right",
        va="bottom",
        fontsize=8,
        color=FG,
    )
    ax_load.set_ylabel("Worst branch loading\n(% of PGLib rating)")
    ax_load.set_title(
        "IEEE 14-bus N-1 screening with PGLib-OPF ratings — what fails and why",
        fontsize=13,
        pad=10,
    )

    volt_y: list[float] = []
    violation_x: list[int] = []
    violation_y: list[float] = []
    other_x: list[int] = []
    other_y: list[float] = []
    for index, result in converged:
        pq_values = [
            float(vm)
            for name, vm in zip(base.bus_names, result.vm)
            if bus_types[name] == "PQ"
        ]
        value = max(pq_values)
        violated = bool(
            result.new_voltage_violations or result.worsened_voltage_violations
        )
        volt_y.append(value)
        if value > 1.06 and violated:
            violation_x.append(index)
            violation_y.append(value)
        else:
            other_x.append(index)
            other_y.append(value)

    ax_volt.scatter(
        other_x,
        other_y,
        s=52,
        color=BLUE,
        alpha=0.65,
        edgecolors="none",
        zorder=4,
        label="other outages",
    )
    ax_volt.scatter(
        violation_x,
        violation_y,
        s=62,
        color=ORANGE,
        edgecolors="none",
        zorder=5,
        label="new/worsened violation",
    )
    ax_volt.axhline(
        1.06,
        color=FG,
        linestyle="--",
        linewidth=1.2,
        label="1.06 p.u. limit",
        zorder=2,
    )
    ax_volt.axhline(
        base_max_pq,
        color=BLUE,
        linestyle="-",
        linewidth=0.9,
        alpha=0.8,
        label="base case",
        zorder=2,
    )
    y_values = [*volt_y, base_max_pq, 1.06]
    ax_volt.set_ylim(min(y_values) - 0.004, max(y_values) + 0.003)
    ax_volt.set_ylabel("Max PQ-bus |V| (p.u.)")
    ax_volt.set_xlabel("Outage branch")
    ax_volt.set_xticks(x_positions, branch_labels, rotation=45, ha="right", fontsize=8.5)
    ax_volt.set_xlim(-0.6, len(results) - 0.4)
    ax_volt.legend(
        loc="upper left",
        frameon=True,
        facecolor=BG,
        edgecolor=GRID,
        fontsize=8,
        labelcolor=FG,
    )

    for axes in (ax_load, ax_volt):
        axes.grid(True, axis="y", alpha=0.25, linestyle="--")
        axes.set_axisbelow(True)
        for spine in axes.spines.values():
            spine.set_color(GRID)

    fig.tight_layout()

    out_path = Path(__file__).resolve().parents[1] / "docs" / "img" / "n1_severity_ieee14.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    print(f"\nSaved figure: {out_path}")


if __name__ == "__main__":
    main()
