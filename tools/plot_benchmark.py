"""Draw docs/accuracy.png from benchmark results (needs matplotlib).

    python -m tools.benchmark_room --json results.json
    python -m tools.plot_benchmark results.json docs/accuracy.png
"""

import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

TITLES = {
    "bare room": "Closed room, bare walls",
    "absorbent walls": "Closed room, absorbent walls",
    "open window": "Window open",
}


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as file:
        scenarios = json.load(file)

    plt.rcParams.update({"font.family": "sans-serif", "text.color": "#18201d"})
    figure, axes = plt.subplots(1, 3, figsize=(11, 4), layout="constrained")
    for axis, (name, results) in zip(axes, scenarios.items()):
        answered = [r for r in results if r["estimate"]]
        limits = (3, 20) if name == "open window" else (0.3, 8)
        ticks = [4, 8, 16] if name == "open window" else [0.5, 1, 2, 4]
        axis.plot(limits, limits, color="#5a6761", linewidth=1, zorder=1)
        axis.scatter(
            [r["true"] for r in answered],
            [r["estimate"] for r in answered],
            s=22, color="#197f89", edgecolor="white", linewidth=0.5, zorder=2,
        )
        axis.set(xscale="log", yscale="log", xlim=limits, ylim=limits, aspect="equal")
        axis.set_xticks(ticks, ticks)
        axis.set_yticks(ticks, ticks)
        axis.minorticks_off()
        axis.set_title(TITLES[name], fontsize=11, fontweight="bold", loc="left")
        axis.set_xlabel("True air changes per hour")
        axis.spines[["top", "right"]].set_visible(False)
        axis.spines[["left", "bottom"]].set_color("#b8c2bd")
        axis.tick_params(color="#b8c2bd", labelcolor="#5a6761")
        axis.grid(color="#e4e9e6", linewidth=0.8)
        axis.set_axisbelow(True)
    axes[0].set_ylabel("Estimated from the DHT11")
    axes[0].annotate("perfect", (0.36, 0.36), (0.55, 0.36), fontsize=9, color="#5a6761", va="center",
                     arrowprops={"arrowstyle": "-", "color": "#5a6761"})
    figure.savefig(sys.argv[2], dpi=150)


if __name__ == "__main__":
    main()
