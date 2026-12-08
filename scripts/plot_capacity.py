"""Render the Pacific example from the planner's monthly snapshots."""

from datetime import date
from pathlib import Path

from api.planning import calculate_run, demo_config, demo_data, failure_snapshot, provenance_for, run_inputs
from api.schemas import RunInput

CIRCUIT = "PAC-SJC-ICN-F"
CUT = "trans-pacific-single"
OUTPUT = Path(__file__).resolve().parents[1] / "docs/figures/pacific-capacity.png"


def pacific_example() -> tuple[list[date], list[float], list[float], dict, float]:
    topology, demands = demo_data()
    config = demo_config()
    inputs = run_inputs(RunInput(horizon_months=36, failure_sets=[CUT]), config)
    provenance = provenance_for(topology, "pacific-example", demands, config, inputs)
    run = calculate_run(topology, demands, config, inputs, provenance)
    plan = next(link for link in run["links"] if link["link_id"] == CIRCUIT)
    months, normal, cut = [], [], []
    for index in range(inputs["horizon_months"]):
        snapshots = [
            failure_snapshot(topology, demands, config, inputs, condition, index)
            for condition in ("normal", CUT)
        ]
        before, after = snapshots
        if before is None or after is None:
            raise ValueError("The example requires a normal snapshot and the PAC-1 cut.")
        months.append(date.fromisoformat(after["month"]))
        normal.append(before["links"][CIRCUIT]["load_gbps"])
        cut.append(after["links"][CIRCUIT]["load_gbps"])
    return months, normal, cut, plan, config["policy"]["util_limit"]["failure"]


def main() -> None:
    # Matplotlib is needed only to regenerate this documentation asset.
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    months, normal, cut, plan, limit = pacific_example()
    existing = plan["capacity_gbps"]
    upgraded = existing + plan["add_gbps"]
    teal, steel, red, ink = "#00645C", "#425B72", "#9A4325", "#20363A"
    fig, ax = plt.subplots(figsize=(11.2, 5.4), layout="constrained")
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_title("Offered load on San Jose → Seoul", loc="left", fontsize=20, color=ink, pad=18)
    ax.set_ylabel("Gbps", color=ink)
    ax.plot(months, cut, color=teal, linewidth=3, label="Seattle–Tokyo cable cut", zorder=4)
    ax.plot(months, normal, color=steel, linewidth=2.5, label="Normal routing", zorder=3)
    for capacity, color, x, offset in (
        (existing, red, months[14], -15),
        (upgraded, "#4F6855", months[0], 6),
    ):
        budget = capacity * limit
        ax.axhline(budget, color=color, linestyle=(0, (5, 4)), linewidth=1.3)
        ax.annotate(
            f"{budget:g} Gbps failure budget  ·  {capacity:g}G installed",
            (x, budget),
            xytext=(3, offset),
            textcoords="offset points",
            color=color,
            fontsize=10,
            bbox={"edgecolor": "none", "facecolor": "white", "pad": 1.4},
        )
    crossing = next((i for i, load in enumerate(cut) if load > existing * limit), None)
    if crossing is not None:
        x, y = months[crossing], cut[crossing]
        ax.scatter(x, y, s=40, color=teal, zorder=5)
        ax.annotate(
            f"First failure-limit breach\n{x:%b %Y}  ·  {y:.1f} Gbps",
            (x, y),
            xytext=(0, 45),
            textcoords="offset points",
            arrowprops={"arrowstyle": "-", "color": teal},
            fontsize=10,
            color=ink,
        )
    for loads, color, vertical_offset in ((cut, teal, -26), (normal, steel, 10)):
        ax.scatter(months[-1], loads[-1], s=36, color=color, zorder=5)
        ax.annotate(
            f"{loads[-1]:.1f} Gbps",
            (months[-1], loads[-1]),
            xytext=(-4, vertical_offset),
            textcoords="offset points",
            ha="right",
            fontsize=11,
            fontweight="bold",
            bbox={"edgecolor": "none", "facecolor": "white", "pad": 1},
            color=color,
        )
    ax.set_xlim(months[0], months[-1])
    ax.set_ylim(0, max(upgraded * limit, *cut) * 1.12)
    ax.set_xticks(months[::6] + [months[-1]])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set_color("#A4B2AD")
    ax.tick_params(colors=ink)
    ax.grid(axis="y", color="#DFE5E2", zorder=0)
    ax.legend(loc="lower center", ncols=2, frameon=False)
    fig.savefig(OUTPUT, dpi=145, metadata={"Software": "Backbone What-If Planner"})
    plt.close(fig)


if __name__ == "__main__":
    main()
