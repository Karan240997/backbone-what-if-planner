# Design note

The planner turns projected demand and failure scenarios into a capacity decision. It shows which link needs more capacity, which case drives the recommendation, and when procurement needs to start. [System architecture](architecture.md)

## One planning decision

Cut both directions of Seattle–Tokyo and hold the demand and routing policies fixed. In the January snapshot, San Jose→Seoul carries 324 Gbps. Expanding that direction from 400 to 800 Gbps leaves its January load unchanged. Across the 36-month study, peak utilization falls from 168.6% to 84.3%. At the final month the cut puts 674.3 Gbps on the surviving direction. The 90% failure limit requires 749.2 Gbps, which fits the 800 Gbps configuration. [Verified comparison](release-verification.md#decision-trace)

Reachability is a separate check. A Seattle site failure strands 273 Gbps in both capacity configurations. A circuit upgrade can provide headroom on a surviving route. Restoring service to an isolated site requires connectivity. [Verified comparison](release-verification.md#decision-trace)

## Planning choices

- **Route by direction.** Each link has its own capacity and cost. A physical circuit or shared-risk group can remove several links in the same case. Reverse shortest paths determine eligible next hops, and the engine records any demand with no route. [Routing decision](adr/001-hop-by-hop-ecmp.md)
- **Size against the most demanding case.** Divide routed load by the applicable utilization limit for each surviving link, month, and failure. Select the maximum requirement and round additions to the available upgrade increment. Subtract procurement lead time from the first breach month to calculate the order-by date. [Model assumptions](model-card.md)
- **Compare matched inputs.** A branch applies its edits to an immutable topology version. A queued run retains its submitted snapshot and input fingerprint. Comparisons can hold demand, horizon, failure set, and policy fixed to isolate a change. [Persistence decision](adr/002-demo-storage.md)

## Validation

Small network fixtures verify directionality, hop-by-hop splitting, correlated failures, and demand conservation. The Abilene replay reproduces published route fractions on archived inputs. A separate local TCP replay compares the modeled distribution with measured payload bytes. A production calibration would align demand, interface counters, forwarding records, and flow samples for the same time windows. [Evidence and limitations](standards-and-evidence.md)
