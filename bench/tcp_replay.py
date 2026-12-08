"""Measure received TCP payload bytes on a four-node diamond on localhost."""

import argparse
import asyncio
import hashlib
import json
from contextlib import AsyncExitStack
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from planner.engine import Demand, Failure, Link, Policy, RoutingPlan, Site, Topology

EDGES = {"SA": ("S", "A"), "SB": ("S", "B"), "AT": ("A", "T"), "BT": ("B", "T")}
TOPOLOGY = Topology(
    tuple(Site(node, node, "loopback") for node in "SABT"),
    tuple(Link(key, *endpoints, 1, 1) for key, endpoints in EDGES.items()),
)
POLICY = Policy(pinned_paths={("S", "T", "bulk"): ("SA", "AT")})
BLOCK = bytes(32768)


@dataclass(frozen=True)
class Flow:
    key: str
    size: int
    traffic_class: str


def traffic(seed: int) -> list[Flow]:
    flows = []
    for i in range(80):
        key = f"{seed}/{i}"
        value = int.from_bytes(hashlib.sha256(key.encode()).digest()[:2], "big")
        bulk = i % 5 == 0
        size = (64000 if bulk else 4096) + value % (8000 if bulk else 2048)
        flows.append(Flow(key, size, "bulk" if bulk else "default"))
    return flows


def next_relay(flow: Flow, cut: bool) -> str:
    if cut:
        return "B"
    if flow.traffic_class == "bulk":
        return "A"
    return "AB"[hashlib.blake2s(flow.key.encode()).digest()[0] % 2]


async def transmit(port: int, flow: Flow) -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        remaining = flow.size
        while remaining:
            part = BLOCK[:remaining]
            writer.write(part)
            remaining -= len(part)
        await writer.drain()
        writer.write_eof()
        if await reader.readexactly(1) != b"K":
            raise RuntimeError("Receiver failed to acknowledge complete stream")
    finally:
        writer.close()
        await writer.wait_closed()


async def observe(flows: list[Flow], cut: bool) -> dict[str, int]:
    counters = dict.fromkeys(EDGES, 0)

    async def listener(stack: AsyncExitStack, edge: str, downstream: int | None) -> int:
        async def receive(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            forward = None
            try:
                if downstream is not None:
                    ack, forward = await asyncio.open_connection("127.0.0.1", downstream)
                while chunk := await reader.read(32768):
                    counters[edge] += len(chunk)
                    if forward is not None:
                        forward.write(chunk)
                        await forward.drain()
                if forward is not None:
                    forward.write_eof()
                    # Delay the source acknowledgement until the downstream receiver confirms EOF.
                    if await ack.readexactly(1) != b"K":
                        raise RuntimeError("Missing sink acknowledgement")
                writer.write(b"K")
                await writer.drain()
            finally:
                if forward is not None:
                    forward.close()
                    await forward.wait_closed()
                writer.close()
                await writer.wait_closed()

        server = await asyncio.start_server(receive, "127.0.0.1", 0)
        await stack.enter_async_context(server)
        return int(server.sockets[0].getsockname()[1])

    async with AsyncExitStack() as stack, asyncio.timeout(45):
        ports = {}
        for relay in ("B",) if cut else ("A", "B"):
            sink = await listener(stack, relay + "T", None)
            ports[relay] = await listener(stack, "S" + relay, sink)
        for offset in range(0, len(flows), 8):
            await asyncio.gather(
                *(transmit(ports[next_relay(flow, cut)], flow) for flow in flows[offset : offset + 8])
            )
    return counters


def predict(flows: list[Flow], cut: bool, policy: Policy) -> dict[str, float]:
    failure = Failure("branch-A-offline", disabled_sites=frozenset({"A"})) if cut else Failure("normal")
    routing = RoutingPlan(TOPOLOGY, failure, policy)
    # The planner takes rates. A fixed one-second window converts byte volume without using socket timings.
    demands = [
        Demand("S", "T", "replay", sum(f.size for f in flows if f.traffic_class == cls) * 8e-9, cls)
        for cls in ("bulk", "default")
    ]
    return {k: round(v.load_gbps / 8e-9, 3) for k, v in routing.simulate(demands).links.items()}


async def replay() -> dict:
    rows = []
    for name, seed, cut in (("setup", 101, False), ("holdout", 202, False), ("cut", 202, True)):
        flows = traffic(seed)
        counts = await observe(flows, cut)
        total = sum(f.size for f in flows)
        if (
            counts["AT"] + counts["BT"] != total
            or counts["SA"] != counts["AT"]
            or counts["SB"] != counts["BT"]
        ):
            raise RuntimeError("TCP payload was lost or counted twice")
        row = {
            "case": name,
            "seed": seed,
            "flows": len(flows),
            "sent_bytes": total,
            "received_bytes": counts,
        }
        failover = Policy(pinned_paths={("S", "T", "bulk"): ("SB", "BT")}) if cut else POLICY
        for label, policy in (
            ("uniform", Policy()),
            ("static_pin", POLICY),
            ("explicit_failover", failover),
        ):
            predicted = predict(flows, cut, policy)
            errors = [abs(predicted[k] - n) / n for k, n in counts.items() if n]
            row[label] = {
                "predicted_bytes": predicted,
                "median_absolute_pct_error": round(100 * median(errors), 3),
            }
        rows.append(row)
    return {
        "scope": "Local TCP application payload. Ingress counts are independently observed at each receiver. No interface overhead or production traffic.",
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(asyncio.run(replay()), indent=2) + "\n"
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    else:
        print(result, end="")
