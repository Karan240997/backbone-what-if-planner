# Abilene public archive replay

The public replay checks the planner against the original Internet2 Abilene research archive. The inputs are the sampling-adjusted OD traffic observations in `X01.gz`, the ordered `demands` and `links` indexes, matrix `A`, and static directed weights from `topo-2003-04-10.txt`. The archive documents the March 1, 2004 nominal week start and five-minute bin ordering. The report uses UTC as the display convention for that archive clock. [Original archive](https://www.cs.utexas.edu/~yzhang/research/AbileneTM/) · [Format and dating](https://www.cs.utexas.edu/~yzhang/research/AbileneTM/readme.txt)

## What the check establishes

1. Convert every measured OD entry from 100-byte units per 300 seconds to Gbps. Exclude self-pairs when selecting the busiest hour because they traverse no backbone links.
2. Sum all concurrent inter-router rates per bin. Select the highest mean across the week's 168 non-overlapping clock hours. The selected 12 bins begin March 1 at 23:00 on the archive clock and yield **4.261 Gbps** of mean inter-router demand.
3. Route that hourly mean vector with the planner using the static OSPF weights. Independently apply the published sparse matrix to the same vector. The planner matches **132 of 132** inter-router route-fraction vectors and **30 of 30** directed link means within a numerical tolerance of (10^{-12}) Gbps. No demand is stranded. The busiest directed link is Chicago → Indianapolis at **1.106 Gbps** mean.
4. The archived demand is based on flow measurements. Both sets of link loads are reconstructions sharing those demand inputs. The static topology file is dated April 2003. Exact agreement establishes parity with matrix `A` under its published topology assumptions, rather than replaying route changes or validating against contemporaneous SNMP measurements. The study authors describe the limitations of simulated reference link loads. [Measurement methodology](https://www.usenix.org/legacy/event/imc05/tech/full_papers/zhang/zhang_html/paper.html)

The app ships a report containing derived aggregates and SHA-256 input fingerprints. The raw archive remains with its publisher. CESNET's HDF5 conversion lists separate limited-use terms and is not an input to this report. [Dataset use and provenance](https://cesnet.github.io/cesnet-tszoo/abilene/)

## Modeled circuit loss on that demand

Remove both Chicago–Indianapolis directions and hold the same measured OD demand fixed. The normal modeled directional loads of 1.106 Gbps and 0.919 Gbps fall to zero. Washington → Atlanta takes the largest increase, from 0.392 to 1.498 Gbps. Forty of 132 inter-router paths change and no demand is stranded in the model.

Chicago → Los Angeles is the largest rerouted OD demand at 0.386 Gbps. It moves from Indianapolis, Kansas City, Denver, and Sunnyvale to New York, Washington, Atlanta, and Houston. This is a counterfactual simulation using the archive demand and static weights. It has no matching observed outage record.

## Reproduce the archive report

From the project root, download the five original source files to a locally controlled directory and run the CLI. Its report also appears under the public replay view and `GET /api/evidence/public-replay`.

```bash
mkdir -p /tmp/abilene-x01
curl --fail --location --output-dir /tmp/abilene-x01 --remote-name-all \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/X01.gz \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/demands \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/links \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/A \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/topo-2003-04-10.txt
uv run python -m planner.data.evidence_cli abilene /tmp/abilene-x01
```

## Replay with independently observed link counters

Provide topology JSON with `sites` and `links` in the topology API format, timezone-aware demand CSV with `timestamp,source,destination,service,gbps`, and a separate interface measurement CSV. Each line of a demand or normalized-rate CSV is an interval-start mean. The reference CSV accepts either `timestamp,link_id,gbps` or `timestamp,link_id,octets,discontinuity`. In raw mode, octet polls mark interval boundaries. The first poll establishes the starting count. Cleaned counter deltas are assigned to the interval start. The replay requires a complete aligned rate for each enabled link and demand interval. Limits or missing measurements should be investigated before using a result for planning.

```bash
uv run python -m planner.data.evidence_cli independent \
  --topology topology.json --demand demand.csv --counters link-counters.csv \
  --interval 5 --name "Replay with separate interface counters" \
  --demand-source "https://example.org/flow-provenance" \
  --counter-source "https://example.org/counter-provenance"
```

This path compares the modeled and supplied mean over the requested interval. Median relative error uses links with positive reference load. WAPE divides the sum of absolute per-link mean errors by the sum of reference loads. The separate collection process and provenance supplied by the operator determine whether the comparison is independent.
