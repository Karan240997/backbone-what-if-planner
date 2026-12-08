# Abilene traffic and routing replay

The replay uses sampling-adjusted traffic between the 12 Internet2 Abilene routers in the archived `X01.gz` week. The archive supplies the ordered demand and link indexes, routing matrix `A`, and static weights in `topo-2003-04-10.txt`. The week begins on the archive's nominal March 1, 2004 date. The application displays that clock in UTC for reproducibility. [Original archive](https://www.cs.utexas.edu/~yzhang/research/AbileneTM/) · [Format and dating](https://www.cs.utexas.edu/~yzhang/research/AbileneTM/readme.txt)

The raw week has 2,016 rows with 720 numeric fields each. We read the first of five fields for each of 144 directed pairs and exclude the 12 same-router cells from inter-router routing. The other four fields in each group are alternate estimators. A worked row and the provenance of the separate Pacific example are in [Where the traffic numbers come from](data-sources.md).

## How the two load estimates are compared

The loader converts 100-byte units per 300 seconds to Gbps and excludes same-router traffic from the backbone total. It sums inter-router rates at each timestamp and compares the mean of each of the week's 168 clock hours. The busiest hour begins March 1 at 23:00 on the archive clock. Its 12 samples average **4.261 Gbps** of inter-router demand. [Traffic loader](../planner/data/traffic.py) · [Busy-hour selection](../planner/data/evidence.py)

```mermaid
flowchart TD
    OD["Archived traffic for the same hour"] --> Planner["Planner with published static weights"]
    OD --> Archive["Published matrix A applied to demand"]
    Planner --> Check["Compare route fractions and directed loads"]
    Archive --> Check
```

The planner matches **132 of 132** inter-router route fraction vectors and **30 of 30** directed link means within a tolerance of $10^{-12}$ Gbps. Both load calculations share the same demand inputs. Their agreement verifies consistency with the archived forwarding model. Calibration against actual interface rates would require contemporaneous counters and routing snapshots. [Replay comparison](../planner/data/evidence.py) · [Measurement methodology](https://www.usenix.org/legacy/event/imc05/tech/full_papers/zhang/zhang_html/paper.html)

The project distributes a report containing derived aggregates and SHA-256 input fingerprints. The original files are downloaded from the publisher for reproduction. CESNET's converted HDF5 release carries its own limited-use terms. [Reproduced report](../planner/data/abilene_x01_summary.json) · [CESNET dataset terms](https://cesnet.github.io/cesnet-tszoo/abilene/)

## Circuit loss using the same demand

The counterfactual removes both Chicago–Indianapolis directions and holds measured demand fixed. Predicted loads of **1.106 Gbps** and **0.919 Gbps** on those links fall to zero. Washington → Atlanta takes the largest increase, from **0.392 to 1.498 Gbps**. Forty of 132 routes change and every pair retains a route. [Circuit-loss experiment](../planner/data/evidence.py)

The largest rerouted pair is Chicago → Los Angeles at **0.386 Gbps**. Its normal path goes via Indianapolis, Kansas City, Denver and Sunnyvale. Under the cut it goes via New York, Washington, Atlanta and Houston. These are modeled paths over the static archive weights.

## Reproduce the archive report

```bash
mkdir -p /tmp/abilene-x01
curl --fail --location --output-dir /tmp/abilene-x01 --remote-name-all \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/X01.gz \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/demands \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/links \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/A \
  https://www.cs.utexas.edu/~yzhang/research/AbileneTM/topo-2003-04-10.txt
uv run --locked python -m planner.data.evidence_cli abilene /tmp/abilene-x01
```

The public evidence view reads the packaged report from `GET /api/evidence/public-replay`.

## Replay with independently collected interface counters

Supply topology JSON in the API format, demand CSV with `timestamp,source,destination,service,gbps`, and a separate link counter CSV. All timestamps include a timezone. Demand and normalized `timestamp,link_id,gbps` rows label their interval by its start. Raw `timestamp,link_id,octets,discontinuity` rows record a cumulative count at the interval boundary. For example, the 18,750,000,000-octet increase between a poll at 10:00 and a poll at 10:05 yields 0.5 Gbps for the demand bin stamped 10:00. Resets and missing intervals can leave no valid rate for a bin. The replay requires a valid rate for every enabled direction in each demand bin. [Counter cleaning](../planner/data/counters.py) · [Counter replay](../planner/data/evidence.py)

```bash
uv run --locked python -m planner.data.evidence_cli independent \
  --topology topology.json --demand demand.csv --counters link-counters.csv \
  --interval 5 --name "Replay with separate interface counters" \
  --demand-source "https://example.org/flow-provenance" \
  --counter-source "https://example.org/counter-provenance"
```

Align counter direction, window, and byte accounting before comparing. The replay scores mean link loads over the supplied window. Median relative error uses links with positive reference load. WAPE divides the sum of absolute per-link mean errors by the sum of reference loads.
