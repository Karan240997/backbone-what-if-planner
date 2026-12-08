# A Pacific cable cut, in three pictures

A network team has a year to get extra capacity installed. If its Seattle–Tokyo cable failed, would the San Jose–Seoul connection have enough room for the diverted traffic? The saved case uses the 12 sites, 24 circuits and starting traffic rates declared in the project. You can follow the decision on this page without installing the app.

## 1. Follow the diverted traffic

In December 2029 the model sends 364.2 gigabits per second (Gbps) from San Jose to Seoul when both Pacific cables are available. Losing the Seattle–Tokyo cable sends another 310.1 Gbps in that direction. The map labels San Jose as **SJC** and Seoul as **ICN**.

![Saved December outage on the network map. SJC to ICN shows 364.2 Gbps normal demand, a 310.1 Gbps increase and 674.3 Gbps offered after the cut.](screenshots/pacific-case.png)

The case places all regional busy-period traffic in the same monthly snapshot. Every destination still has a route under this cable cut. The surviving connection would face demand of **674.3 Gbps** on **400 Gbps** of installed capacity. A route can exist even when it has too little room for the traffic.

## 2. Compare the two capacity choices

The team's assumed outage policy reserves 10% of capacity as spare room. Open either saved result to see the effect of the decision.

<details>
<summary>Keep the existing 400 Gbps connection</summary>

The policy allows 360 Gbps during a failure. Offered traffic exceeds that limit by **314.3 Gbps** in December 2029. The model reports **168.6%** utilization because it compares all the traffic trying to use the link with its installed capacity. Actual delivered throughput would depend on congestion and traffic handling.

</details>

<details>
<summary>Add 400 Gbps each way on the paired circuit</summary>

At 800 Gbps, the policy allows 720 Gbps. The same 674.3 Gbps of offered traffic uses **84.3%** of installed capacity and leaves **45.7 Gbps** before the policy limit. The upgrade clears the projected breach on this direction. Across the full default set of failures, two other directions still need 500 Gbps combined.

</details>

![Saved before-and-after comparison. Adding a 400 Gbps full-duplex increment halves the forward peak utilization from 168.6% to 84.3%.](screenshots/capacity-diff.png)

## 3. Work back to the order date

The **highest demand** determines how much to buy. At the end of 2029 the team needs 674.3 ÷ 0.90, or about 749.2 Gbps. In this scenario extra subsea capacity comes in 400 Gbps increments, so the proposed total is 800 Gbps.

The **first breach** determines when to order. Under the cut, July 2027 is the first month above the original 360 Gbps policy limit. Subtract the assumed 12-month delivery time and the order was due in **July 2026**, six months before the study starts. An operator seeing this result at the start of the study would already be behind schedule.

![36 monthly snapshots from January 2027 through December 2029. The cable-cut curve first passes 360 Gbps in July 2027, well before peak demand.](figures/pacific-capacity.png)

## What an engineer would check next

The forward direction drives the purchase. The reverse direction faces 241.4 Gbps under the same cut. The full-duplex proposal adds 400 Gbps to both directions of the same physical circuit. A real order still needs verified inventory, supplier lead time and time-aligned traffic. A separate Seattle **site** outage strands 273 Gbps at the start of the study even after this upgrade. Adding capacity to another route cannot bring an offline endpoint back into service.

The planner uses link costs to route traffic, applies the appropriate usage limit for each case, then compares scenarios with matching demand and routing assumptions. Change a routing cost and traffic may move. Change capacity alone and the calculated traffic placement stays the same. [Reproduce the forward and reverse results](routing-and-sizing.md#reproduce-the-pacific-cable-cut) · [Inspect saved runs and worker recovery](architecture.md)

The public Abilene replay tests route reconstruction with historical inputs. A separate local TCP experiment compares predictions with measured bytes. The Pacific dates and capacity figures above use the project’s declared traffic rates and growth assumptions. [Input provenance](data-sources.md) [Validation methods and limits](standards-and-evidence.md) · [Run the scenario in the full app](using-the-planner.md#2-trace-a-cable-outage)
