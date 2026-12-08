# ADR 001 | Split across eligible next hops

**Decision.** Compute a shortest-path DAG per destination and policy on the surviving graph. Apply equal weights to each eligible outgoing adjacency and cache the fraction carried by each directed link.

**Context.** A router balances over its next hops. A route with additional branching downstream can therefore carry the same share on its first link as a route with fewer complete paths.

**Consequences.** Positive costs ensure descending distance and make the forwarding graph acyclic. The result captures aggregate ECMP under uniform flow hashing. Pinning and excluded link types can override the default model. Flow samples can reveal an assumption that needs refinement.
