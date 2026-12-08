"""Measure fixed-model rolling backtests on every synthetic service/OD pair."""

from collections import Counter
from statistics import median

from gen.demo import demo_demands
from planner.forecast import demo_forecast


def main() -> None:
    demand = demo_demands()
    pairs = {(entry.source, entry.target) for entry in demand}
    scores: dict[int, list[tuple[float, float]]] = {4: [], 12: []}
    pair_wins: dict[int, Counter[str]] = {4: Counter(), 12: Counter()}
    for entry in demand:
        series = f"{entry.source}:{entry.target}"
        report = demo_forecast(entry.service, base_gbps=entry.gbps, series_key=series)
        backtests = {(row["horizon_weeks"], row["model"]): row["wape"] for row in report["backtests"]}
        for horizon, rows in scores.items():
            baseline = backtests[horizon, "Recent median"]
            trend = backtests[horizon, "Damped Holt trend"]
            rows.append((baseline, trend))
            if trend < baseline:
                pair_wins[horizon][series] += 1

    for horizon, rows in scores.items():
        wins = sum(trend < baseline for baseline, trend in rows)
        more_than_half = sum(count >= 3 for count in pair_wins[horizon].values())
        print(
            f"{horizon:2d} weeks | {wins}/{len(rows)} series wins | "
            f"{more_than_half}/{len(pairs)} pairs majority of services | "
            f"median baseline WAPE {median(row[0] for row in rows):.2%} | "
            f"median trend WAPE {median(row[1] for row in rows):.2%}"
        )


if __name__ == "__main__":
    main()
