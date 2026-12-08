# Standards and validation evidence

The planner models a capacity decision after traffic has rerouted. It represents shared physical risks, measures the resulting directed link loads against operator-selected policies, and reports when capacity is needed. Procurement lead times, thresholds and growth scenarios in the Pacific example are supplied project inputs.

In March 2024, damage to four submarine cables disrupted service across 13 African countries. The Internet Society reports that SEACOM rerouted traffic after two partner networks were affected. The event illustrates why a capacity plan needs both shared-risk inventories and an estimate of diverted demand. The Pacific example uses the circuit inventory declared in this repository. [Internet Society outage report](https://www.internetsociety.org/resources/doc/2024/2024-west-africa-submarine-cable-outage-report/) · [Cloudflare traffic observations](https://blog.cloudflare.com/undersea-cable-failures-cause-internet-disruptions-across-africa-march-14-2024/)

## Network design basis

| Concept | How the model uses it | Reference |
| --- | --- | --- |
| Shared-risk link groups | Remove every directed member of the selected group. A single cable fault can disable multiple circuits. | [RFC 4202 §2.3](https://datatracker.ietf.org/doc/html/rfc4202#section-2.3) |
| Equal-cost multipath | Split aggregate demand among eligible next hops. Per-flow hashing in a device can produce unequal byte totals when flow sizes differ. | [RFC 2992](https://datatracker.ietf.org/doc/html/rfc2992) |
| Directional capacity and routing metric | Store capacity and path cost as separate attributes. Available paths and policy determine placement. Capacity determines utilization. | [RFC 3630 §2.5](https://datatracker.ietf.org/doc/html/rfc3630#section-2.5) |
| Counter discontinuities | Treat reset boundaries and invalid samples as missing measurements when deriving rates. | [RFC 8343 §5](https://datatracker.ietf.org/doc/html/rfc8343#section-5) |

The RFCs describe network concepts and protocol attributes. The planner covers steady-state demand placement. Device validation of reconvergence, queueing, retransmission, and packet loss would require a separate experiment.

## What each experiment establishes

The [data guide](data-sources.md) traces one row from each source to its use in the app.

| Experiment | Comparison | Evidence |
| --- | --- | --- |
| Abilene replay | Compare paths from published static weights with the archival routing matrix. Both load calculations use the same measured origin–destination inputs. | 132 inter-router route vectors match. All 30 directed rates agree at the archive's busiest hour within numerical tolerance. [Abilene provenance and commands](public-replay.md) |
| TCP relay experiment | Compare the model's byte predictions with application payload counted directly by separate receivers on both hops. | Held-out median link error fell from **204.18%** with uniform allocation to **6.00%** with an explicit bulk-traffic pin. [Captured experiment output](../bench/tcp-replay.json) |
| Four-link calibration illustration | Compare equal splitting with a 72.8% east-path share derived from two hand-set flow counts. Score both against four fixed link rates. | Median relative error falls from **53.53%** to **2.25%** on those assigned rates. Field accuracy requires an independently collected trace. [Calibration fixture](../planner/monitor/calibration.py) |
| Routing runtime | Compare fresh and reused plans on an unchanged graph and one-timestamp failure sweeps. | The 1,000-site case covers 2,681 failures and 12 demand pairs. Four workers took **25.817 s** with fresh plans and **5.679 s** with reuse on the recorded host. [Runner and checks](../bench/run.py) · [Host and outcome](../bench/results.json) |

## Validate a failover policy with local TCP

The sender, relay paths and receivers all run on one machine using loopback TCP sockets. It checks that each relay and sink count the same received payload and that the sinks collectively count all sent bytes. It uses deterministic 80-flow setup and holdout batches with different seeds. Device counters, headers and wall-clock throughput require different measurements. [Receiver and acknowledgements](../bench/tcp_replay.py)

When relay A is closed, the local sender routes bulk traffic through B. A model that retains the unavailable bulk pin predicts **335,117 bytes** on B. The receiver observes **1,405,865 bytes**. Declaring the backup pin for this failure gives exact agreement with the tested sender behavior. A real network replay would supply the operator's failover policy.

The four measured link totals come from two branches, each measured at two hops. Relative error on the lightly loaded branch is sensitive to small volumes. In the holdout, B received **151,365 bytes** and the pinned model predicted **167,558.5 bytes**. The overall median error exceeds the 5% design goal in both setup (**5.14%**) and holdout (**6.00%**). These figures characterize the local workload.

```bash
uv run --locked python -m bench.tcp_replay --output /tmp/replay.json
diff -u bench/tcp-replay.json /tmp/replay.json
```
