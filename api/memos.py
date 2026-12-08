"""Render review notes from stored facts and return the source rows alongside them."""

from planner.monitor.demo import Telemetry


def planning_memo(run: dict) -> dict:
    rows = sorted(
        (row for row in run["links"] if row["add_gbps"] > 0),
        key=lambda row: (row["order_by"] or "9999", -row["traffic_at_risk_gbps"], row["link_id"]),
    )
    facts = [
        {k: row[k] for k in ("link_id", "add_gbps", "order_by", "exhaustion_month", "driving_failure_id")}
        for row in rows[:5]
    ]
    lines = [
        f"{run['growth_case']} growth across {run['horizon_months']} months. "
        f"{len(rows)} directions require {sum(row['add_gbps'] for row in rows):g} Gbps of additional capacity."
    ]
    for row in facts:
        lines.append(
            f"{row['link_id']}: order {row['add_gbps']:g} Gbps by {row['order_by']}; "
            f"first breach {row['exhaustion_month']}; sizing case {row['driving_failure_id']}."
        )
    return {
        "source_run": run["id"],
        "input_hash": run["provenance"]["input_hash"],
        "text": "\n".join(lines),
        "records": facts,
    }


def incident_memo(telemetry: Telemetry) -> dict:
    from collections import Counter

    alerts = telemetry["alerts"]
    counts = Counter(alert["label"] for alert in alerts)
    details = ", ".join(f"{count} {label.lower()}" for label, count in sorted(counts.items()))
    text = f"{len(alerts)} alerts in {telemetry['timestamps'][0]} to {telemetry['timestamps'][-1]}."
    if details:
        text += " Detected groups by alert label: " + details + "."
    return {"source": telemetry["source"], "text": text, "records": list(alerts)}
