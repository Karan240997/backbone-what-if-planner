"""Score exact demand drafts and clarification fields on the published regression corpus."""

import json
from pathlib import Path

from api.planning import demo_config, demo_data
from api.request_parser import parse_demand_request
from api.schemas import ParseRequest


def score() -> dict:
    fixture = Path(__file__).resolve().parents[1] / "scenarios" / "request_parser_cases.json"
    corpus = json.loads(fixture.read_text())
    config, (topology, _) = demo_config(), demo_data()
    context = corpus["context"]
    counts = {"proposals": 0, "exact_proposals": 0, "clarifications": 0, "exact_clarifications": 0}
    failures = []
    for case in corpus["cases"]:
        result = parse_demand_request(ParseRequest(text=case["text"], **context), topology, config)
        actual: object
        expected: object
        if "fields" in case:
            counts["proposals"] += 1
            expected = {**context, **case["fields"]}
            actual = result.proposal.model_dump() if result.proposal else None
            matches = result.status == "ready" and actual == expected and not result.issues
            counts["exact_proposals"] += int(matches)
        else:
            counts["clarifications"] += 1
            actual = sorted(issue.field for issue in result.issues)
            expected = sorted(case["clarify"])
            matches = (
                result.status == "clarification_needed" and result.proposal is None and actual == expected
            )
            counts["exact_clarifications"] += int(matches)
        if not matches:
            failures.append({"text": case["text"], "expected": expected, "actual": actual})
    return {
        **counts,
        "total": len(corpus["cases"]),
        "exact": len(corpus["cases"]) - len(failures),
        "failures": failures,
    }


if __name__ == "__main__":
    result = score()
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["failures"]))
