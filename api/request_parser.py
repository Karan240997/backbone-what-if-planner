"""A deterministic, confirmation-only adapter for single directed demand additions."""

import re
from collections import defaultdict
from decimal import Decimal

from planner.engine import Topology

from .planning import months_between, run_inputs
from .schemas import DemandRequest, ParsedRequest, ParseIssue, ParseRequest, RequestField, RunInput

MONTHS = "January February March April May June July August September October November December".split()
MONTH_NUMBERS = {
    alias: number for number, name in enumerate(MONTHS, 1) for alias in (name.lower(), name[:3].lower())
}
MONTH_NUMBERS["sept"] = 9
DATE = re.compile(
    r"(?<![\w-])(?:(?P<iso>\d{4}-\d{1,2}(?:-\d{1,2})?)|(?P<name>"
    + "|".join(sorted(MONTH_NUMBERS, key=len, reverse=True))
    + r")\.?\s+(?P<year>\d{4}))(?![\w-])",
    re.I | re.ASCII,
)
RATE = re.compile(
    r"(?<![\w.,/+-])(?P<value>[+-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+))\s*"
    r"(?P<unit>[mgt](?:bps|bit/s|b/s)?|(?:mega|giga|tera)bits?\s+per\s+second)\b",
    re.I,
)
FACTORS = {"m": Decimal(".001"), "g": Decimal(1), "t": Decimal(1000)}
SERVICE_ALIASES = {
    "media-streaming": ("streaming", "video streaming"),
    "software-updates": ("software update",),
    "backup-sync": ("backup synchronization",),
}
SITE_TOKEN = r"§s\d+§"
FILLER = set(
    "add additional another extra increase by please can could we support handle accommodate carry "
    "send request need plan a an of for traffic demand bandwidth from to starting start beginning "
    "effective in as on at the is feasible".split()
)


def _alternatives(aliases: dict) -> re.Pattern:
    ordered = sorted(aliases, key=lambda alias: (-len(alias), alias))
    return re.compile(
        r"(?<![\w-])(?:" + "|".join(re.escape(alias) for alias in ordered) + r")(?![\w-])", re.I
    )


def _date(text: str, issues: dict, fields: dict, start: str, horizon: int) -> str:
    matches = list(DATE.finditer(text))
    message = "Give one explicit start month, such as 2027-07 or July 2027."
    if len(matches) == 1:
        match = matches[0]
        month = match["iso"] or f"{match['year']}-{MONTH_NUMBERS[match['name'].lower()]:02d}"
        if re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])", month):
            if 0 <= months_between(start, month) < horizon:
                fields["start_month"] = month
                return DATE.sub(" §month§ ", text)
            message = f"Choose a start month inside the {horizon}-month planning window beginning {start}."
    issues["start_month"] = message
    return DATE.sub(" §month§ ", text)


def _amount(text: str, issues: dict, fields: dict) -> str:
    matches = list(RATE.finditer(text))
    if len(matches) == 1:
        match = matches[0]
        unit = match["unit"]
        value = Decimal(match["value"].replace(",", "")) * FACTORS[unit[0].lower()]
        if not (len(unit) > 1 and unit[1] == "B") and 0 < float(value) <= 1_000_000:
            fields["extra_gbps"] = float(value)
    if "extra_gbps" not in fields:
        issues["extra_gbps"] = (
            "Give one positive additional rate in Mbps, Gbps or Tbps, up to 1,000,000 Gbps. Use bits per second."
        )
    return RATE.sub(" §rate§ ", text)


def _service(text: str, services: dict, issues: dict, fields: dict) -> str:
    aliases: dict[str, set[str]] = defaultdict(set)
    for service in services:
        for name in (service, service.replace("-", " "), *SERVICE_ALIASES.get(service, ())):
            aliases[name.casefold()].add(service)
    pattern = _alternatives(aliases)
    matches = list(pattern.finditer(text))
    if len(matches) == 1 and len(ids := aliases[matches[0].group().casefold()]) == 1:
        fields["service"] = next(iter(ids))
    else:
        issues["service"] = "Name one service from this scenario: " + ", ".join(services) + "."
    return pattern.sub(" §service§ ", text)


def _sites(text: str, topology: Topology, issues: dict, fields: dict) -> str:
    # A branch may add a second site with the same city name. Keep every matching
    # ID until the directed endpoints have been found and ambiguity can be reported.
    aliases: dict[str, set[str]] = defaultdict(set)
    for site in topology.sites:
        for alias in (site.id, site.name):
            aliases[alias.casefold()].add(site.id)
    mentions: dict[str, set[str]] = {}

    def mark(match: re.Match) -> str:
        token = f"§s{len(mentions)}§"
        mentions[token] = aliases[match.group().casefold()]
        return token

    marked = _alternatives(aliases).sub(mark, text)
    route = re.search(rf"({SITE_TOKEN})\s*(?:\bto\b|->|→)\s*({SITE_TOKEN})", marked, re.I)
    if route and len(mentions) == 2:
        source, target = route.groups()
    else:
        source_match = re.search(rf"\bfrom\s+({SITE_TOKEN})", marked, re.I)
        target_match = re.search(rf"\bto\s+({SITE_TOKEN})", marked, re.I)
        source = source_match[1] if len(mentions) <= 1 and source_match else None
        target = target_match[1] if len(mentions) <= 1 and target_match else None
    for field, token in (("source", source), ("target", target)):
        if token is None or not mentions[token]:
            issues[field] = (
                f"Specify one {field} in this scenario using 'from SOURCE to TARGET' or 'SOURCE → TARGET'."
            )
        elif len(mentions[token]) > 1:
            issues[field] = (
                f"The {field} name matches multiple sites. Use a site ID: "
                + ", ".join(sorted(mentions[token]))
                + "."
            )
        else:
            fields[field] = next(iter(mentions[token]))
    if "source" in fields and fields.get("target") == fields["source"]:
        issues["target"] = "Choose a destination different from the source."
        fields.pop("target")
    return re.sub(SITE_TOKEN, " §site§ ", marked)


def parse_demand_request(request: ParseRequest, topology: Topology, config: dict) -> ParsedRequest:
    """Produce a reviewable demand draft using the selected scenario's sites and horizon.

    Resolving the text is a read-only operation. Simulation starts when the client
    separately submits a confirmed DemandRequest.
    """
    options = run_inputs(
        RunInput(
            **request.model_dump(exclude={"text", "scenario_id", "run_start_month"}),
            start_month=request.run_start_month,
        ),
        config,
    )
    issues: dict[RequestField, str] = {}
    fields: dict[str, str | float] = {}
    text = " ".join(request.text.split()).replace("->", " → ")
    if "§" in text:
        issues["intent"] = "Use ordinary text to describe one additional directed demand."
        text = text.replace("§", " ")
    text = _date(text, issues, fields, options["start_month"], options["horizon_months"])
    text = _amount(text, issues, fields)
    text = _service(text, config["services"], issues, fields)
    text = _sites(text, topology, issues, fields)
    # Account for the entire sentence. An unrepresented constraint must survive as a question.
    if not issues:
        remainder = re.sub(r"§(?:month|rate|service|site)§|->|→", " ", text)
        words = re.findall(r"[^\s,.?!]+", remainder.casefold())
        if set(words) - FILLER or re.search(r"\b(?:to\s+§rate§|(?:by|for)\s+§month§)", text, re.I):
            issues["intent"] = (
                "This form measures one additional directed demand. Rephrase the unrecognized operation, qualifier or constraint."
            )
    proposal = None
    if not issues:
        proposal = DemandRequest.model_validate(
            {
                **options,
                **fields,
                "run_start_month": options["start_month"],
                "scenario_id": request.scenario_id,
            }
        )
    return ParsedRequest(
        status="clarification_needed" if issues else "ready",
        issues=[ParseIssue(field=field, message=message) for field, message in issues.items()],
        recognized=fields,
        proposal=proposal,
    )
