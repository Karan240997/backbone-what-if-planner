# What a reviewer can verify

The Pacific case asks a representative planning question. An operator has two subsea routes, a service forecast, a failure policy, and a procurement lead time. The operator must identify the surviving bottleneck before ordering a circuit. Site names are geographic. The network, thresholds, costs and forecast in that case are project inputs. No employer network, traffic, savings or incident records were used.

## A real incident behind the planning question

On 14 March 2024, damage to four submarine cables disrupted service across 13 African countries. The Internet Society reports that SEACOM rerouted traffic after two partner networks were affected, even though its own cable avoided direct damage. That event gives a planner two specific questions. Which seemingly independent paths share a physical risk? What headroom is available when a partner diverts traffic? The portfolio app lets a reviewer test those questions on a synthetic Pacific network. Reconstructing the West African outage itself would require the actual operator topology, traffic, timing and policies. [Internet Society outage report](https://www.internetsociety.org/resources/doc/2024/2024-west-africa-submarine-cable-outage-report/) · [Cloudflare’s traffic observations](https://blog.cloudflare.com/undersea-cable-failures-cause-internet-disruptions-across-africa-march-14-2024/)

## Engineering basis

| Design choice | How the project uses it | Reference |
| --- | --- | --- |
| Shared-risk link groups | Remove every directed member of a group together. Two circuits on one cable can fail in the same event. | [RFC 4202 §2.3](https://datatracker.ietf.org/doc/html/rfc4202#section-2.3) |
| Hop-by-hop ECMP | Split aggregate demand among equal-cost eligible next hops. A few large flows can make actual byte shares unequal. | [RFC 2992](https://datatracker.ietf.org/doc/html/rfc2992) |
| TE attributes | Store directed capacity and routing metric separately. Only a metric or topology change can move traffic in this model. | [RFC 3630 §2.5](https://datatracker.ietf.org/doc/html/rfc3630#section-2.5) |
| Counter discontinuities | Drop invalid intervals before converting an octet delta into an interval rate. Preserve the distinction between missing data and zero measured traffic. | [RFC 8343 §5](https://datatracker.ietf.org/doc/html/rfc8343#section-5) |

These RFCs explain the network concepts. Operators choose their own service thresholds, hardware increments, installation lead times, restoration targets and risk tolerance. The app models steady-state forwarding after a fault. Protocol timers, packet loss, queuing, retransmits and vendor implementations need separate evidence.

## Three ways to test a capacity model

| Evidence | Independent quantity | Result | Boundary |
| --- | --- | --- | --- |
| Archive replay on real Abilene traffic | Archived routing matrix compared with paths computed from static directed weights | All 132 inter-router fraction vectors match. At the busiest clock hour all 30 directed reconstructed rates agree within the reported numerical tolerance. | The comparison shares the same traffic matrix. Actual interface counters were unavailable in these source files. |
| TCP experiment with two relay paths on localhost | Application payload bytes counted by TCP receivers on both hops, separately from the model | Held-out median link error fell from 204.18% under uniform allocation to 6.00% after including the bulk class's pinned route. | This small deterministic localhost workload measures payload volume. Uneven flow hashes still matter. It does not establish production accuracy. |
| Synthetic calibration fixture | Generated flow split and held-out generated link counters | Inspect before/after errors in the calibration view and reproduce with the tests. | The injected bias and observations share a simulated environment. |

The TCP experiment is deliberately capable of disagreeing with the planner. The simulator normally treats a failed pinned path as unavailable. The local relay switches bulk traffic to its backup. When A is offline, a model with the static pin predicts just 335,117 bytes on B. The sink actually receives 1,405,865 bytes. Selecting a backup pin for that failure reproduces the observed total. This check is a practical way to discover a missing failover policy before trusting a capacity order. The example declares the backup in the failure-specific experiment; the generic engine does not infer an operator's backup.

The four link-level errors in the diamond include inbound and outbound observations of each branch. They represent two distinct load splits. The lightly used branch makes the percentage metric especially sensitive to small absolute changes. On the held-out case it carried 151,365 bytes versus 167,558.5 predicted with the policy. Report these volumes alongside the percentage. The measured 6.00% exceeds the project’s aspirational 5% median-error threshold on that holdout. The setup batch also exceeds it at 5.14%.

## Reproduce the receiver experiment

From the checkout, run:

```bash
uv run --locked python -m bench.tcp_replay --output /tmp/replay.json
diff -u bench/tcp-replay.json /tmp/replay.json
```

The runner binds ephemeral TCP ports on the loopback interface, records each incoming payload independently at the relay and sink, waits for end-to-end acknowledgements and verifies conservation. The setup and holdout batches contain 80 flows each and use different published seeds. The third case repeats the holdout with one branch closed. It reports application bytes; wall-clock throughput, TCP headers and device interface counters are outside its measurement. [Raw outcome table](../bench/tcp-replay.json) · [Source and independent-counter replay instructions](public-replay.md)
