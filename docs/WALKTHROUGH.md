# Backbone What-If Planner: illustrated walkthrough

**[Open the live planner](https://backbone-what-if-planner.onrender.com)** · [Project README](../README.md) · [Two-minute Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) · [Run it on your computer](INSTALL.md)

This guide walks through every page and every decision flow in the planner, with a screenshot at each step. You can read it on its own, or keep the [live planner](https://backbone-what-if-planner.onrender.com) open beside it and click along. Every number quoted here was read from the live application.

> **About the live planner.** It runs on a free hosting plan. If nobody has used it for about 15 minutes, the first page can take up to a minute to load while the server wakes up. After that, each simulation takes about 10 seconds.

## Contents

- [If you only have five minutes](#if-you-only-have-five-minutes)
- [The question the planner answers](#the-question-the-planner-answers)
- [How a user moves through the app](#how-a-user-moves-through-the-app)
- **Part 1. The workspace**
  - [1.1 The start screen](#11-the-start-screen)
  - [1.2 Inspect a circuit](#12-inspect-a-circuit)
  - [1.3 Upgrade plan: what to buy and when](#13-upgrade-plan-what-to-buy-and-when)
  - [1.4 Order timeline](#14-order-timeline)
  - [1.5 Demand impact: who is affected](#15-demand-impact-who-is-affected)
  - [1.6 Quarterly report and exports](#16-quarterly-report-and-exports)
  - [1.7 Planning memo](#17-planning-memo)
- **Part 2. Decision flows**
  - [Flow A. A Pacific cable is cut](#flow-a-a-pacific-cable-is-cut)
  - [Flow B. Fix it by adding capacity](#flow-b-fix-it-by-adding-capacity)
  - [Flow C. Try changing routing instead](#flow-c-try-changing-routing-instead)
  - [Flow D. When capacity cannot help: stranded traffic](#flow-d-when-capacity-cannot-help-stranded-traffic)
  - [Flow E. A 48-hour launch spike](#flow-e-a-48-hour-launch-spike)
  - [Flow F. A new service asks for 400 Gbps](#flow-f-a-new-service-asks-for-400-gbps)
- **Part 3. Supporting analysis**
  - [3.1 Forecast explorer](#31-forecast-explorer)
  - [3.2 Telemetry and a route-aware incident](#32-telemetry-and-a-route-aware-incident)
  - [3.3 Calibration](#33-calibration)
  - [3.4 Benchmarks](#34-benchmarks)
  - [3.5 Public data evidence](#35-public-data-evidence)
- **Part 4. Under the hood**
  - [How a simulation runs](#how-a-simulation-runs)
  - [How the live planner is deployed](#how-the-live-planner-is-deployed)
- **Reference**
  - [Summary of every flow](#summary-of-every-flow)
  - [How to read the results](#how-to-read-the-results)
  - [The example network](#the-example-network)
  - [Glossary](#glossary)

## If you only have five minutes

1. Open the [live planner](https://backbone-what-if-planner.onrender.com) and look at the four numbers at the top ([1.1](#11-the-start-screen)).
2. Follow [Flow A](#flow-a-a-pacific-cable-is-cut): break the Seattle–Tokyo cable and see San Jose → Seoul go to **168.6%** of capacity, with an order date that is already six months late.
3. Follow [Flow B](#flow-b-fix-it-by-adding-capacity): double that circuit to 800 Gbps and see the peak fall to **84.3%**.
4. Skim the [summary of every flow](#summary-of-every-flow).

## The question the planner answers

> *If one of our long-distance cables breaks, which other connection gets overloaded, how much capacity should we add to it, and by when must we order it?*

The planner models a backbone network of 12 sites and 24 circuits. It breaks circuits one at a time (and in groups that share the same fiber route), reroutes the traffic over what survives, and checks every connection against its safe limit for each month of a three-year study. The output is a list of upgrades with sizes and order dates.

The [Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) shows the main result on a single page, with no install:

![The Decision Lab: one Pacific cable cut, December 2029. San Jose to Seoul faces 674.3 Gbps of demand on a 400 Gbps connection, 168.6% of capacity.](walkthrough/30-decision-lab.png)

## How a user moves through the app

```mermaid
flowchart LR
    Start["Start screen<br/>baseline results"] --> Examples["Scenario examples<br/>pick a question"]
    Examples --> Branch["A new branch<br/>(editable copy)"]
    Start --> Edit["Edit topology<br/>or failure tests"]
    Edit --> Branch
    Branch --> Run["Run simulation"]
    Run --> Results["Capacity results<br/>plan · timeline · diff · impact · report"]
    Results --> Export["CSV and PDF exports"]
    Request["Request mode<br/>plain-English request"] --> Verdict["Fits or does not fit"]
    Verdict --> Results
```

The original network, the **baseline**, is never changed. Every example and every edit opens a **branch**: an editable copy with its own saved runs. Each run is compared with the baseline under the same assumptions, so differences come only from the change you made.

## Part 1. The workspace

### 1.1 The start screen

![The Scenario workspace on first load: four summary numbers, the network map and the scenario controls.](walkthrough/01-start-screen.png)

When the planner opens, it has already simulated the original network for three years (January 2027 to December 2029) under every single-circuit failure and every shared-fiber cut.

| Area | What it shows |
| --- | --- |
| **Left menu** | **Planning** pages (where decisions are made) and **Analysis** pages (supporting methods and evidence) |
| **Four summary numbers** | **3** connections go over their safe limit at some point. **0 Gbps** of traffic is ever left without a route. **900 Gbps** of extra capacity is recommended in total. **33** distinct outages were tested (39 named tests, six of which are duplicates) |
| **Backbone topology map** | Each dot is a site, such as **SJC** (San Jose) or **ICN** (Seoul). Each line is a circuit; dashed lines are undersea cables. Green is within the safe limit, amber is near it, red is over it |
| **Map switches** | **Failure peak**: the worst load in any tested failure. **Normal peak**: the worst load with everything working. **Case snapshot**: one chosen failure in one chosen month |
| **Scenario controls** | The assumptions for the next run: demand growth, start month, horizon (1, 3 or 5 years), failure tests and edits to the network |

The two red arcs are the trans-Pacific cables, Seattle–Tokyo and San Jose–Seoul. When either one fails, the other has to carry both cables' traffic.

### 1.2 Inspect a circuit

![The San Jose to Seoul circuit selected on the map, with its details in the controls panel.](walkthrough/02-select-circuit.png)

Click any line on the map. The label at the bottom of the map shows the selected direction, here **SJC → ICN · 400 Gbps · 168.6% peak**. The controls panel shows its installed capacity and routing cost, with an **Edit** link that opens the network editor. Each circuit carries traffic in both directions, and the planner checks each direction separately.

### 1.3 Upgrade plan: what to buy and when

![The Upgrade plan tab listing three directions that need more capacity.](walkthrough/03-upgrade-plan.png)

Scroll down to **Capacity results**. The **Upgrade plan** tab lists every direction that needs more capacity:

| Directed link | Worst peak | Driving case | Exhaustion | Order by | Add |
| --- | --- | --- | --- | --- | --- |
| SEA → NRT | 168.6% | San Jose–Seoul cable cut | Jul 2027 | Jul 2026 | +400 Gbps |
| SJC → ICN | 168.6% | Seattle–Tokyo cable cut | Jul 2027 | Jul 2026 | +400 Gbps |
| SJC → SEA | 91.1% | San Jose–Seoul cable cut | Dec 2029 | Sep 2029 | +100 Gbps |

How to read one row, using SJC → ICN:

- **Worst peak 168.6%:** at the worst point, the traffic that wants to use this connection is 1.686 times what it can carry.
- **Driving case** `n1-links:PAC-SEA-NRT`: the failure that requires the most capacity is the loss of the Seattle–Tokyo cable. Below it, `media-streaming` is the service whose growth adds the most load.
- **Exhaustion Jul 2027:** the first month the connection goes over its safe limit, 90% of capacity during a failure.
- **Order by Jul 2026:** undersea capacity takes 12 months to deliver, so the order is due a year before exhaustion. The study starts in January 2027, so **this order is already six months late**.
- **Add +400 Gbps:** the smallest standard undersea step that covers the worst month of the whole study.

### 1.4 Order timeline

![The Order timeline tab grouping orders by quarter.](walkthrough/04-order-timeline.png)

The **Order timeline** tab regroups the same plan by when the orders are due: two 400 Gbps undersea orders in Q3 2026 and one 100 Gbps land order in Q3 2029. A capacity team can read this as a purchasing calendar.

### 1.5 Demand impact: who is affected

![The Demand impact tab showing each traffic flow's normal and failure path latency.](walkthrough/05-demand-impact.png)

**Demand impact** looks at traffic rather than links. For each site pair and service, it shows the worst failure: how much traffic is stranded (left with no route at all), and the path delay in normal operation and during that failure. For example, London → Amsterdam traffic takes 2.2 ms normally and 6.7 ms when the direct London–Amsterdam circuit fails, because it takes a longer detour.

### 1.6 Quarterly report and exports

![The Quarterly report with assumptions and the physical circuit orders table.](walkthrough/06-quarterly-report.png)

The **Quarterly report** is the hand-off to procurement. It states the assumptions (growth, start, horizon, failure tests and the 70% / 90% limits), then converts the per-direction needs into **physical circuit orders**. Circuits are bought for both directions at once, so each row is one purchase:

| Circuit | Order quarter | Order by | Add each way | Target each way |
| --- | --- | --- | --- | --- |
| PAC-SEA-NRT (Seattle–Tokyo) | Q3 2026 | 2026-07-01 | 400 Gbps | 800 Gbps |
| PAC-SJC-ICN (San Jose–Seoul) | Q3 2026 | 2026-07-01 | 400 Gbps | 800 Gbps |
| SEA-SJC (Seattle–San Jose) | Q3 2029 | 2029-09-01 | 100 Gbps | 500 Gbps |

**Circuit orders CSV**, **Quarterly CSV** and **Print / save PDF** export the report. The **CSV** button at the top of Capacity results exports every link's recommendation.

### 1.7 Planning memo

![The Planning memo: a plain-text summary of the saved run.](walkthrough/07-planning-memo.png)

**Planning memo** gives a short text summary of the saved run that can be pasted into an email or ticket. **Run details** shows exactly which network version, demand data and engine version produced the result, and **Copy link** gives a URL that reopens this exact run.

## Part 2. Decision flows

Flows A to E start from **Scenario examples** in the left menu; Flow F starts from **Request mode**. Each example card states the question, the assumptions and how to read the decision, and has a button that loads it as a new branch.

![The Scenario examples page with five ready-made studies.](walkthrough/08-scenario-examples.png)

### Flow A. A Pacific cable is cut

*Question: what happens when the Seattle–Tokyo cable is unavailable?*

**Step 1. Load the example.** On **Pacific cable outage**, click **Load cable outage**. The workspace opens a new branch with a banner that states the question and assumptions. The four numbers show dashes because nothing has run yet.

![The cable outage branch, loaded and not yet run.](walkthrough/09-outage-loaded.png)

**Step 2. Run it.** Click **Run simulation**. The job goes to a background worker, and a progress bar shows each simulated month. It takes about 10 seconds.

![A simulation waiting for the background worker.](walkthrough/10-run-in-progress.png)

**Step 3. Read the verdict.** The banner now adds **Evidence**: *SJC → ICN peaks at 168.6% against its 400 Gbps capacity. Recommended addition of 400 Gbps. Order by Jul 2026.* The four numbers show **2** overloaded links, **0 Gbps** stranded and **800 Gbps** of additions, for **1** tested outage. The second overloaded link is Seattle → Tokyo itself: every run also checks normal operation, and with everything working that direction passes its 70% normal limit in August 2029.

![The cable outage results with the decision evidence and summary numbers.](walkthrough/11-outage-results.png)

**Step 4. See where the traffic went.** The map switches to **Case snapshot** for the cut in December 2029, with San Jose → Seoul selected:

![Case snapshot for December 2029: 364.2 Gbps normal load plus 310.1 Gbps shifted by the cut gives 674.3 Gbps.](walkthrough/12-case-snapshot.png)

| Reading | Value | Meaning |
| --- | --- | --- |
| Normal load | 364.2 Gbps | San Jose → Seoul traffic with both Pacific cables working |
| Net traffic shift | +310.1 Gbps | Seattle → Tokyo traffic that moves onto San Jose → Seoul after the cut |
| Case load | 674.3 Gbps | The total trying to use a 400 Gbps connection |
| Over policy limit by | 314.3 Gbps | 674.3 minus the 360 Gbps safe limit (90% of 400) |

Every destination is still reachable, so nothing is stranded. The problem is capacity, not connectivity.

**Which failures were tested?** This example tests only the Seattle–Tokyo cable, so the two default failure tests are unticked. **More failure cases** lists the other tests the planner offers:

![The failure tests list with Trans-Pacific cable PAC-1 selected.](walkthrough/13-failure-tests.png)

**Decision:** add 400 Gbps to San Jose–Seoul, and treat the order as overdue.

### Flow B. Fix it by adding capacity

*Question: does doubling San Jose–Seoul to 800 Gbps solve it?*

**Step 1.** In **Scenario examples → Routing cost or capacity**, click **Test capacity 400 → 800 Gbps**. This example tests the full default set of failures (every single circuit and every shared-fiber cut), not only the Seattle–Tokyo cable. To make the same change by hand, click **Edit topology** (or **Edit** on a selected circuit), set **Capacity (Gbps)** to 800, keep **Set capacity on both directions** ticked, and click **Save link edit**:

![The Edit scenario topology dialog for the San Jose to Seoul direction.](walkthrough/14-edit-topology.png)

**Step 2.** Click **Run simulation**, then open the **Baseline diff** tab. The green **Matched baseline comparison** banner confirms that both runs used the same growth, dates and failure tests.

![The Baseline diff: San Jose to Seoul gains 400 Gbps and its peak falls by 84.3 percentage points.](walkthrough/15-baseline-diff.png)

| Column | SJC → ICN | Meaning |
| --- | --- | --- |
| Capacity change | +400 Gbps | Installed capacity went from 400 to 800 Gbps |
| Peak change | −84.3 pp | The worst peak went from 168.6% to 84.3% ("pp" means percentage points) |
| Upgrade change | −400 Gbps | This direction no longer needs an upgrade |
| Risk change | −314.3 Gbps | The 314.3 Gbps overload is gone |

The routes did not change. The same 674.3 Gbps now fits within the 720 Gbps safe limit of an 800 Gbps connection. Two other directions in the default failure sweep still need 500 Gbps between them (Seattle → Tokyo +400 and San Jose → Seattle +100).

**Decision:** one full-duplex 400 Gbps addition clears the San Jose–Seoul risk.

### Flow C. Try changing routing instead

*Question: can we move traffic instead of buying capacity?*

In the same card, click **Test routing cost 34 → 22**, then **Run simulation**. This lowers the routing cost of the San Jose → Seoul direction, so more traffic chooses it even when nothing is broken.

![The routing cost branch: 5 overloaded links (+2) and 1,500 Gbps of additions (+600).](walkthrough/16-routing-cost-option.png)

The result is worse: **5** overloaded links (2 more than the baseline) and **1,500 Gbps** of additions (600 more). San Jose → Seoul now needs **800 Gbps** more, and its order date moves forward to **January 2026**. Routing changes move load around the network; they do not create capacity, and they can make other links hotter.

**Decision:** buy capacity (Flow B) rather than reroute.

### Flow D. When capacity cannot help: stranded traffic

*Question: will another circuit fix the risk, or do we need another path?*

Click **Scenario examples → Load capacity and reachability test**, then **Run simulation**. This uses high growth and tests the Seattle–Tokyo cable plus the loss of each of the 12 sites in turn.

![The reachability test: 722.4 Gbps stranded in the worst case, a San Jose site failure.](walkthrough/17-reachability-test.png)

In the worst case, the loss of the San Jose site, **722.4 Gbps** has no route. When a whole site fails, traffic that starts or ends there has no route at all. **Demand impact** lists the affected flows; *Unreachable* in the **Failure path** column means no path exists:

![Demand impact listing site pairs that become unreachable when a site fails.](walkthrough/18-stranded-pairs.png)

**Decision:** stranded traffic needs a second site or another path for the service, not a bigger circuit. The planner reports overload (fixable with capacity) and stranding (not fixable with capacity) separately for this reason.

### Flow E. A 48-hour launch spike

*Question: can the network absorb a temporary campaign spike?*

Click **Scenario examples → Load 48-hour launch test**, then **Run simulation**, then the **Launch episodes** tab. The example multiplies software-update traffic by four from January 15 to 17, 2027, starting at 09:00 UTC.

![Launch episodes: the 48-hour software update launch needs mitigation.](walkthrough/19-launch-episode.png)

The verdict is **Launch needs mitigation**. The spike adds up to **325.5 Gbps**. If either Pacific cable is cut during the window, the other one reaches **105.3%** against its 90% limit. No traffic is stranded.

**Decision:** stage the rollout over more days, or arrange temporary capacity for the launch window. The monthly upgrade plan stays separate, because a two-day spike is not sustained growth.

### Flow F. A new service asks for 400 Gbps

*Question: can the network take a new request, and what would it cost?*

**Step 1.** Open **Request mode** and type the request in plain English, for example *Add 400 Gbps of media streaming from Seattle to Tokyo starting July 2027.* Click **Review proposed request**. The planner shows what it understood: **SEA → NRT · Media Streaming · +400 Gbps · Jul 2027**.

![Request mode with the typed request and the proposed interpretation.](walkthrough/20-request-proposed.png)

**Step 2.** Click **Use proposed fields** to fill the form (or fill it in directly), then **Evaluate request**.

![The request decision: does not fit as requested, with four affected links.](walkthrough/21-request-decision.png)

The verdict is **Does not fit as requested**. No traffic is stranded, but four directions now go over their limits sooner or further:

| Directed link | Worst peak | Order by | Add |
| --- | --- | --- | --- |
| SEA → NRT | 268.6% | Jul 2026 | +800 Gbps |
| SJC → ICN | 268.6% | Jul 2026 | +800 Gbps |
| SEA → SJC | 177.5% | Apr 2027 | +400 Gbps |
| ICN → NRT | 149.9% | Apr 2027 | +300 Gbps |

**Decision:** approving the request grows the upgrade plan from 900 Gbps to **2,400 Gbps** of directional additions (the summary numbers under the decision), and the two Pacific orders double from 400 to 800 Gbps each. Those orders would have to be committed before the service could launch.

> The **Streaming launch** card on Scenario examples loads this same request, but tests only the Seattle–Tokyo cable instead of the default failure tests. Its totals are therefore smaller: **4** overloaded links and **2,300 Gbps** of additions, with the same verdict.

## Part 3. Supporting analysis

These pages show how the inputs are produced and how the engine is checked. Their data is generated with fixed random seeds unless stated otherwise, so results repeat exactly.

### 3.1 Forecast explorer

![Weekly busy-hour demand for media streaming with a 12-week forecast.](walkthrough/22-forecast-weekly.png)

**Weekly backtest** shows generated weekly busy-hour traffic and a 12-week forecast with a middle estimate (P50) and a high estimate (P90). The **Rolling backtest** table scores each model by repeatedly forecasting from a past date and comparing with what came next. WAPE is the average error as a share of actual traffic, so lower is better. Tick **Include Holt-Winters and gradient boosting** to add two more models; on the live planner this takes a minute or two the first time.

![The long-horizon forecast: APAC media streaming projected to 2031 with a P10 to P90 band.](walkthrough/23-forecast-long-horizon.png)

**Long-horizon forecast** projects monthly busy-hour traffic per service and region for up to 60 months. For APAC media streaming, the fitted trend is **40.1%** growth per year. These projections feed the **Fitted P50** and **Fitted P90 stress** options under **Demand growth** in the workspace.

### 3.2 Telemetry and a route-aware incident

![Link utilization heatmap: 48 directions over eight hours of five-minute samples.](walkthrough/24-telemetry-heatmap.png)

The **heatmap** has one row per direction of the 48 links, with five-minute utilization samples across the columns. Amber means busier. Purple dots mark anomalies the detector flagged. Against the incidents planted in the generated data, the detector scores **75%** precision, **75%** recall and a **10-minute** median detection time.

![Route-aware incident on PAC-2, with service probes on and off the incident path.](walkthrough/25-route-aware-incident.png)

The **route-aware incident** connects operations with planning. During a 30-minute window, the San Jose–Seoul cable (PAC-2) peaks at 99.3% utilization. Two service probes whose modeled routes use that cable see latency rise (+54.3% and +42.7%) at the same time, so they are linked to the incident. A third probe also slowed (+44%) but its route does not use the cable, so it is marked *off the incident path* instead of being blamed on it. The panel also shows maintenance suppression, stale counters and the capacity runway for the affected link.

### 3.3 Calibration

![Calibration: a four-link example where a measured traffic split cuts the median error from 53.5% to 2.2%.](walkthrough/26-calibration.png)

A model is only as good as its assumptions about how traffic splits across paths. This small four-link example (with its own sites, including Hong Kong) starts by splitting traffic equally between two paths, which gives **53.5%** median error against the reference rates. Splitting by the example's flow counts instead (364 flows east, 136 west, standing in for measured flows) cuts the error to **2.2%**. This is why real interface measurements are needed before using the plan for purchasing.

### 3.4 Benchmarks

![Benchmarks: routing runtimes on generated networks of 50, 250 and 1,000 sites.](walkthrough/27-benchmarks.png)

Measured runtimes on larger generated networks. On a 1,000-site network with 2,681 failure cases, reusing routes that a failure does not affect cut the sweep from **25.8 s to 5.7 s** with four workers. The bottom panel draws the generated network.

### 3.5 Public data evidence

![Public data evidence: the engine reproduces all 132 routes of the Internet2 Abilene archive.](walkthrough/28-public-data-evidence.png)

This page uses **real public data**: one hour of traffic from the Internet2 Abilene research network on March 1, 2004. The planner computed routes from the published link weights and matched all **132 of 132** routes in the archive's own routing table, and the resulting link loads agree exactly.

![A modeled Chicago to Indianapolis cut on the archived traffic: 40 of 132 paths change.](walkthrough/29-archive-outage.png)

It then cuts the busiest circuit (Chicago–Indianapolis) with the same traffic held fixed: **40 of 132** paths change, no traffic is stranded, and the table shows where the load moves. A final table compares predicted and measured byte counts from a small TCP experiment on one machine.

## Part 4. Under the hood

### How a simulation runs

```mermaid
flowchart TD
    UI["Browser: React workspace"] -->|"Run simulation"| API["FastAPI: save the branch inputs<br/>and queue a job"]
    API --> DB[("Planning database")]
    Worker["Background worker"] -->|"claim job"| DB
    Worker --> Engine["Routing engine<br/>each failure, each month"]
    Engine --> Sizing["Sizing<br/>limits, steps, lead times"]
    Sizing -->|"save run"| DB
    UI -->|"poll progress, read results"| API
```

1. **Freeze the inputs.** When you click **Run simulation**, the server saves the exact network, traffic and settings for this run, so the result can always be traced back.
2. **Route every case.** For normal operation and each failure, the engine removes the broken links and sends each site pair's traffic over the lowest-cost surviving paths, splitting it equally where paths tie.
3. **Size every link.** For each month, it compares each direction's load with its limit (70% normal, 90% during a failure). The first month over the limit minus the lead time gives the order date. The worst month sets the size, rounded up to the purchase step.
4. **Save and compare.** The result is saved under a run ID and compared with the baseline run that used the same assumptions.

More detail: [Routing and sizing](routing-and-sizing.md) · [Application architecture](architecture.md)

### How the live planner is deployed

```mermaid
flowchart LR
    GitHub["GitHub repository<br/>main branch"] -->|"deploy"| Render["Render build<br/>(Dockerfile)"]
    Render --> Container["One container:<br/>FastAPI + React app<br/>+ background worker"]
    Container --> SQLite[("SQLite file<br/>inside the container")]
    Visitor["Visitor's browser"] -->|"HTTPS"| Container
```

The live planner runs the repository's own `Dockerfile` on Render's free plan. One container serves the web app and the API and runs the background worker, with a SQLite database file inside the container. Each deploy builds the current `main` branch. The same application can also run on a laptop with one command, or as separate PostgreSQL, worker and web containers with Docker Compose ([install guide](INSTALL.md)).

## Summary of every flow

| Flow | Question | Answer from the planner |
| --- | --- | --- |
| [Start screen](#11-the-start-screen) | What needs upgrading under the default failure tests? | 3 directions, 900 Gbps in total, two orders due July 2026 |
| [A. Cable cut](#flow-a-a-pacific-cable-is-cut) | What if the Seattle–Tokyo cable fails? | San Jose → Seoul reaches 168.6%; add 400 Gbps, already six months late |
| [B. Add capacity](#flow-b-fix-it-by-adding-capacity) | Does 800 Gbps fix it? | Yes: peak falls to 84.3%, upgrade need for that direction cleared |
| [C. Change routing](#flow-c-try-changing-routing-instead) | Can rerouting avoid buying? | No: 5 overloaded links and 600 Gbps more needed |
| [D. Reachability](#flow-d-when-capacity-cannot-help-stranded-traffic) | Does capacity fix a site outage? | No: up to 722.4 Gbps has no route; needs another path or site |
| [E. Launch spike](#flow-e-a-48-hour-launch-spike) | Can we absorb a 48-hour 4× update launch? | Only with mitigation: Pacific links reach 105.3% during a cable cut |
| [F. New request](#flow-f-a-new-service-asks-for-400-gbps) | Can we add 400 Gbps Seattle → Tokyo streaming? | Not as requested: the upgrade plan grows from 900 to 2,400 Gbps |

## How to read the results

### Link names

Every circuit carries traffic in both directions, and the planner checks each direction separately. A link ID has three parts:

```text
PAC-SJC-ICN-F
└┬┘ └──┬──┘ └ F = forward (first site → second site), R = reverse (second → first)
 │     └ the two end sites: San Jose and Seoul
 └ cable family for subsea circuits: PAC = Pacific, ATL = Atlantic, IND = Indian Ocean
```

Land (terrestrial) circuits have no prefix. For example, `SEA-SJC-R` is the San Jose → Seattle direction of the Seattle–San Jose circuit. Without the `-F` or `-R`, the name such as `PAC-SJC-ICN` refers to the physical circuit, which is what you actually buy.

### Upgrade plan columns

| Column | Meaning |
| --- | --- |
| **Directed link** | The one-way connection, for example SJC → ICN (`PAC-SJC-ICN-F`) |
| **Capacity** | Capacity installed today |
| **Worst peak** | The highest *utilization* seen in any month and any tested failure. Utilization = traffic that wants to use the link ÷ installed capacity. Above 100% means more traffic is trying to use the link than it can carry |
| **Driving case** | The failure test that requires the most capacity. Below it, the service whose growth adds the most load in that case. Codes are explained [in the next section](#failure-tests-and-the-driving-case) |
| **Exhaustion** | The **first month** the link goes over its safe limit |
| **Order by** | Exhaustion month minus the delivery lead time (12 months for subsea, 3 months for land). If this date is before the study start, the order is already late |
| **Add** | Extra capacity to buy, rounded up to the purchase step (400 Gbps subsea, 100 Gbps land). It covers the worst month across the whole horizon, not just the first breach |

### Safe limits and map colors

The planner leaves spare room on every link:

- **Normal operation:** a link may be at most **70%** full.
- **During a failure:** a link may be at most **90%** full.

So on a 400 Gbps link, the budget is 280 Gbps normally and 360 Gbps during an outage. In **Failure peak** view the map turns a line red above 90%. In **Normal peak** view it turns red above 70%.

### Failure tests and the driving case

Every run includes **normal operation** (case `normal`) plus the failure tests you tick in **Scenario controls → Failure tests**:

| Option in the app | Code in the results | What breaks | Cases in the example network |
| --- | --- | --- | --- |
| **Single physical link** (default on) | `n1-links:<circuit>`, for example `n1-links:PAC-SJC-ICN` | One circuit, both directions, one at a time | 24 |
| **Shared fiber cut** (default on) | `fiber-cuts:<group>`, for example `fiber-cuts:US-WEST` | All circuits that share one fiber route, one group at a time | 15 |
| Trans-Pacific cable PAC-1 (under **More failure cases**) | `trans-pacific-single` | The Seattle–Tokyo cable | 1 |
| Both Trans-Pacific cables | `trans-pacific-double` | Both Pacific cables | 1 |
| Both Trans-Atlantic cables | `trans-atlantic-double` | Both Atlantic cables | 1 |
| Pacific maintenance plus fiber cut | `maint-plus-cut:<group>` | Seattle–Tokyo out for maintenance, plus each fiber group in turn | 15 |
| Single site failure | `n1-sites:<site>` | One whole site, one at a time | 12 |

**Why "33 / 39" on the start screen:** the two default tests give 24 + 15 = 39 named cases. Each of the six subsea cables is in a fiber group on its own, so cutting that group breaks exactly the same links as cutting that one circuit. Those six cases are duplicates, which leaves 33 distinct outages.

### Other terms on screen

- **Stranded demand:** traffic with **no route at all** in some failure, for example when a whole site goes down. Extra capacity on another link cannot fix this; the network needs another path.
- **Overloaded links:** traffic still has a route, but at least one link is over its safe limit. Extra capacity can fix this.
- **Case snapshot → Normal load / Net traffic shift / Case load:** traffic on the selected link with everything working, how much the failure moved onto it, and the total during the failure.
- **pp (percentage points):** the difference between two percentages. 168.6% → 84.3% is a change of −84.3 pp.

## The example network

The bundled study is an invented but realistic three-region network: **12 sites** connected by **24 circuits** (48 one-way links). Every circuit starts at 400 Gbps.

| Code | City | Region | | Code | City | Region |
| --- | --- | --- | --- | --- | --- | --- |
| SEA | Seattle | US | | LHR | London | EU |
| SJC | San Jose | US | | FRA | Frankfurt | EU |
| IAD | Ashburn (near Washington, DC) | US | | AMS | Amsterdam | EU |
| ORD | Chicago | US | | NRT | Tokyo | APAC |
| DUB | Dublin | EU | | ICN | Seoul | APAC |
| SIN | Singapore | APAC | | SYD | Sydney | APAC |

**Six subsea cables** join the regions, two per ocean, so that losing one still leaves a path:

| Cable | Circuit | Joins |
| --- | --- | --- |
| PAC-1 | PAC-SEA-NRT | Seattle – Tokyo |
| PAC-2 | PAC-SJC-ICN | San Jose – Seoul |
| ATL-1 | ATL-IAD-LHR | Ashburn – London |
| ATL-2 | ATL-ORD-DUB | Chicago – Dublin |
| IND-1 | IND-FRA-SIN | Frankfurt – Singapore |
| IND-2 | IND-AMS-SYD | Amsterdam – Sydney |

Inside each region, six land circuits form a mesh, grouped into three shared fiber routes per region (for example `US-WEST` carries Seattle–San Jose and San Jose–Ashburn). Traffic is declared for 21 one-way site pairs, split across five services: messaging, media streaming, software updates, backup sync and corporate. Each service grows at its own yearly rate. [Circuits and starting traffic](../gen/demo.py) · [Growth rates, failures and limits](../scenarios/demo.yaml)

## Glossary

| Term | Plain meaning |
| --- | --- |
| **Backbone** | The long-distance network that connects a company's major sites and data centers |
| **Site** | A location where circuits meet, shown as a dot on the map |
| **Circuit** | A physical connection between two sites that carries traffic both ways |
| **Directed link** | One direction of a circuit. The planner checks each direction separately because traffic is rarely equal both ways |
| **Subsea / terrestrial** | Undersea cable / land-based fiber |
| **Gbps** | Gigabits per second, the unit of traffic rate and capacity |
| **Full-duplex** | Capacity added in both directions at once, which is how circuits are bought |
| **Utilization** | Traffic that wants to use a link ÷ its installed capacity |
| **Shared fiber group (SRLG)** | Circuits that run through the same physical route, so one cut breaks all of them. SRLG stands for *shared risk link group* |
| **Routing cost** | A number on each link. Traffic takes the path with the lowest total cost. When several paths tie, traffic is split equally across them (*equal-cost multipath*, ECMP) |
| **Branch** | An editable copy of the network for one "what if" question. The original is the **baseline** |
| **Run** | One saved simulation of a branch, with its own run ID |
| **Horizon** | How many months ahead the study looks: 1, 3 or 5 years |
| **Lead time** | How long it takes to deliver new capacity after ordering it |
| **Busy hour** | The busiest hour of the day, which is what capacity must be sized for |
| **P50 / P90** | Forecast levels: P50 is the middle estimate, P90 is a high estimate that should only be exceeded 10% of the time |
| **WAPE** | Weighted absolute percentage error, a measure of forecast accuracy (lower is better) |
| **OSPF** | A common routing protocol that picks paths by link cost, used by the Abilene archive |

---

More detail: [Operator guide](using-the-planner.md) · [Routing and sizing](routing-and-sizing.md) · [Where the numbers come from](data-sources.md) · [Model assumptions](model-card.md)
