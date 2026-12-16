"""Generate the illustrative LOLE vs peak-load curve for the README.

All units, outage rates and load-shape parameters here are synthetic
illustrative inputs, not measured or benchmark data.

Run with::

    python examples/lole_curve.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from psnb.reliability import GeneratingUnit, reliability_indices  # noqa: E402

ORANGE = "#E8803F"
BLUE = "#3FA7E8"
BG = "#0f172a"
FG = "#e5e7eb"
GRID = "#334155"


def illustrative_hourly_shape(hours: int = 8760) -> np.ndarray:
    """Deterministic synthetic hourly load shape normalised to peak 1.0."""

    t = np.arange(hours, dtype=float)
    daily = 0.14 * np.sin(2.0 * np.pi * (t - 8.0) / 24.0)
    weekly = 0.05 * np.sin(2.0 * np.pi * t / 168.0)
    seasonal = 0.04 * np.cos(2.0 * np.pi * t / 8760.0)
    raw = 0.72 + daily + weekly + seasonal
    raw = np.clip(raw, 0.45, None)
    return raw / np.max(raw)


def main() -> None:
    # Illustrative fleet only: 4 units, 500 MW total.
    units = [
        GeneratingUnit("Unit A", 200.0, 0.05),
        GeneratingUnit("Unit B", 150.0, 0.06),
        GeneratingUnit("Unit C", 100.0, 0.08),
        GeneratingUnit("Unit D", 50.0, 0.10),
    ]
    shape = illustrative_hourly_shape()
    peaks = np.linspace(300.0, 560.0, 27)
    lole_values = []
    for peak in peaks:
        result = reliability_indices(units, shape * peak)
        lole_values.append(result.lole_hours)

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
    fig, ax = plt.subplots(figsize=(9.5, 5.2), dpi=160)
    ax.plot(peaks, lole_values, color=ORANGE, linewidth=2.4, label="LOLE")
    ax.fill_between(peaks, lole_values, color=BLUE, alpha=0.18)
    ax.set_yscale("log")
    ax.set_xlabel("Annual peak load (MW)")
    ax.set_ylabel("LOLE (hours/year, log scale)")
    ax.set_title("Illustrative LOLE vs peak load (synthetic units and load shape)")
    ax.grid(True, which="both", alpha=0.3, linestyle="--")
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color(GRID)
    ax.legend(frameon=False, loc="upper left")
    ax.text(
        0.99,
        0.03,
        "Illustrative data only - not a benchmark or measured fleet",
        transform=ax.transAxes,
        ha="right",
        color=FG,
        fontsize=9,
    )
    fig.tight_layout()

    out_path = Path(__file__).resolve().parents[1] / "docs" / "img" / "lole_vs_peak_load.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    print("Illustrative LOLE curve (hours/year):")
    for peak, lole in zip(peaks[::4], lole_values[::4]):
        print(f"  peak {peak:6.1f} MW -> LOLE {lole:10.3f} h/year")
    print(f"Saved figure: {out_path}")


if __name__ == "__main__":
    main()
