# ADR 001 | Split across eligible next hops

## Decision

Compute a shortest-path DAG per destination and routing policy on the surviving directed graph. Divide traffic equally over eligible outgoing adjacencies and cache each demand's directed link fractions.

## Reasoning

Consider five sites, S, A, B, C, and T. Both S→A and S→B are eligible first hops, so each carries half of the demand. A has two eligible next hops, directly to T or via C. B has one next hop, to T. The three complete paths therefore carry 25%, 25%, and 50%.

Positive route costs make the remaining distance strictly decrease at each hop. That lets the simulator distribute in one pass over the DAG. Reusing the same fractions for new demand values saves route computation until the topology, failure, or policy changes.

Configured pins and link exclusions can change eligible paths. The equal split is an aggregate assumption. Observed flow samples can motivate a different policy. [Model card](../model-card.md) · [Engine tests](../../tests/test_engine.py)
