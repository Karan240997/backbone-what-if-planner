# ADR 001 | Split across eligible next hops

## Decision

Compute a shortest-path DAG per destination and routing policy on the surviving directed graph. Divide traffic equally over eligible outgoing adjacencies and cache each demand's directed link fractions.

## Reasoning

Consider five sites, S, A, B, C, and T. Both S→A and S→B are eligible first hops, so each carries half of the demand. A sends its share directly to T. B divides its share between T and C, and C forwards to T. For 120 Gbps offered at S, S→A→T carries 60 Gbps, S→B→T carries 30 Gbps and S→B→C→T carries 30 Gbps. [Five-node split](../routing-and-sizing.md#five-node-split)

Positive route costs make the remaining distance strictly decrease at each hop. That lets the simulator distribute in one pass over the DAG. Reusing the same fractions for new demand values saves route computation until the topology, failure, or policy changes.

Configured pins and link exclusions can change eligible paths. The equal split is an aggregate assumption. Observed flow samples can motivate a different policy. [Model card](../model-card.md) · [Engine tests](../../tests/test_engine.py)
