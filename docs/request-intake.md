# Reviewing a plain-English demand request

A service team asks, “Add 400 Gbps of media streaming from Seattle to Tokyo starting July 2027.” Open the intended scenario in the workspace, then switch to **Request mode**. Set the horizon in **Planning assumptions**, enter that sentence, and select **Review proposed request**. It resolves to Seattle (`SEA`) → Tokyo (`NRT`), service `media-streaming`, 400 Gbps of additional demand, effective July 2027. Choose **Use proposed fields** to copy the draft into the form. Select **Evaluate request** to run the comparison.

The deterministic parser reads the selected scenario's sites and configured service catalogue. The preview returns a validated draft or field-specific clarification. Confirmation sends the structured request through the same simulation path used by the manual form.

```mermaid
flowchart TD
    A["Enter demand request"] --> B["Resolve sites, service, rate, and month"]
    B -->|"Fields resolved"| C["Review typed draft"]
    B -->|"Clarification needed"| D["Revise request"]
    D --> A
    C -->|"Use proposed fields"| E["Fill demand form"]
    E -->|"Evaluate request"| F["Compare saved results"]
```

| Input | Interpretation |
| --- | --- |
| `from Seattle to Tokyo`, `SEA → NRT`, `SEA->NRT` | Directed endpoints using case-insensitive site IDs or names in the selected scenario |
| `messaging`, `media streaming`, `software-updates`, `backup sync`, `corporate` | One configured service. The parser also recognizes “video streaming”, “software update” and “backup synchronization”. |
| `500 Mbps`, `+200G`, `0.4 Tbps` | Decimal bit rates of 0.5, 200 and 400 Gbps. The form accepts a single positive addition up to 1,000,000 Gbps. |
| `July 2027`, `Jul. 2027`, `2027-07` | Explicit start month inside the selected horizon. The addition continues through the end of the run. |
| `between Seattle and Tokyo` | Clarification asks for a traffic direction. Each direction uses a different set of links. |
| `next month`, `2 GB/s`, `for two days` | Clarification requests an explicit start month, a bit rate or a supported ongoing demand. |
| `messaging +40% in APAC if the Singapore–Tokyo cable fails` | This needs a regional growth case and a failure set. Select them in the scenario controls. The request grammar covers an additional rate on one directed pair. |

If a branch has two sites named Tokyo, the preview lists their matching IDs and asks which one to use. Unknown sites, options such as a finite duration, multiple rates, negation and unrecognized qualifiers keep the draft open for clarification.

## API example

```bash
curl -s http://localhost:8000/api/requests/parse \
  -H 'content-type: application/json' \
  -d '{"scenario_id":"baseline","horizon_months":12,"text":"Add 400 Gbps of media streaming from Seattle to Tokyo starting July 2027."}'
```

A ready response includes `parser`, `status`, the typed `proposal`, recognized fields and an empty issue list. Display the proposal for review. Post the confirmed proposal to `/api/requests` to calculate the matching baseline, assess failures and retrieve the result. A clarification response includes field-specific messages and a null proposal.

## Measured behavior

Run the scorer from the repository root.

```bash
uv run --locked python -m scripts.score_requests
uv run --locked pytest -q tests/test_request_parser.py
```

The checked-in English regression corpus scored **52/52**. All **24 valid requests** matched the complete expected proposal, including the selected scenario, units and planning context. All **28 clarification cases** returned a null proposal and exactly the expected set of fields. The corpus fixes its baseline, start month and horizon so another engineer can reproduce the results. This is a regression score on published examples. Generalization to unseen language would require an independently collected evaluation set.

The HTTP tests cover ambiguous site names, review before simulation, and matching results for a manually submitted request. The release check also verifies that preview leaves the scenario's audit history unchanged. [Verification record](release-verification.md#decision-trace)
