"""Exercise the built planner in Chromium and capture a walkthrough on request."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from math import isclose
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import Browser, Page, Response, expect, sync_playwright

from verification_api import REQUEST_SENTENCE

SURVIVOR = "PAC-SJC-ICN-F"


class Walkthrough:
    def __init__(self, base: str, frames: Path | None, screenshots: Path | None):
        self.base = base.rstrip("/")
        self.frames = frames
        self.screenshots = screenshots
        self.cards: list[dict[str, str | int]] = []

    def capture(
        self, page: Page, title: str, caption: str, seconds: int, screenshot: str | None = None
    ) -> None:
        if self.frames is not None:
            self.frames.mkdir(parents=True, exist_ok=True)
            path = self.frames / f"step-{len(self.cards):02}.png"
            page.screenshot(
                path=path,
                animations="disabled",
                caret="hide",
                style=".toast { visibility: hidden !important; }",
            )
            self.cards.append(
                {"file": str(path.resolve()), "title": title, "caption": caption, "seconds": seconds}
            )
        if screenshot is not None and self.screenshots is not None:
            self.screenshots.mkdir(parents=True, exist_ok=True)
            page.screenshot(
                path=self.screenshots / screenshot,
                animations="disabled",
                caret="hide",
                style=".toast { visibility: hidden !important; }",
            )

    def main(self, browser: Browser, *, expanded: bool) -> dict:
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        page.set_default_timeout(12_000)
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        with page.expect_response(
            lambda response: response.request.method == "POST"
            and response.url.partition("?")[0].endswith("/api/scenarios/baseline/runs")
        ) as response:
            page.goto(self.base, wait_until="domcontentloaded")
        baseline = _json(response.value)
        assert baseline["summary"]["failure_count"] == 39
        assert baseline["failure_equivalence"]["distinct_count"] == 33
        assert len(baseline["failure_equivalence"]["alias_groups"]) == 6
        expect(page.get_by_role("heading", name="Backbone What-If Planner", exact=True)).to_be_visible()
        expect(page.get_by_text("12 sites · 48 directed links", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Case snapshot", exact=True)).to_be_visible()
        self.capture(
            page,
            "Start with a capacity decision",
            "The configured 12-site network tests how much demand fits during normal operation and failures.",
            7,
            "baseline.png",
        )
        for circuit in ("PAC-SEA-NRT", "PAC-SJC-ICN"):
            cable = page.get_by_role("button", name=re.compile(rf"circuit {circuit}$"))
            stroke = cable.locator(".link-stroke").get_attribute("d")
            assert stroke and stroke.count("M") == 1, f"{circuit} crosses the map seam"
        _check_case_snapshot(page)
        self.capture(
            page,
            "Replay a trans-Pacific cable failure",
            "Both directions on Seattle to Tokyo are offline. Traffic on San Jose to Seoul reaches 674 Gbps.",
            9,
        )
        page.get_by_role("button", name="Failure peak", exact=True).click()
        active_run, scenario_id = _edit_and_run(page, self.base)
        earlier, later = _capacity(baseline, SURVIVOR), _capacity(active_run, SURVIVOR)
        assert isclose(later["required_gbps"], earlier["required_gbps"])
        assert isclose(later["peak_utilization"], earlier["peak_utilization"] / 2)
        diff_row, old_url = _show_diff(page)
        self.capture(
            page,
            "Quantify the capacity change",
            "A 400 Gbps addition reduces this direction’s modeled peak from 168.6% to 84.3%.",
            10,
            "capacity-diff.png",
        )
        if expanded:
            _check_quarterly_export(page, self.frames, active_run)
            self.capture(
                page,
                "Translate results into a quarterly plan",
                "Order-by dates combine the first forecast breach with each circuit’s planning lead time.",
                8,
            )

        request = _check_request(page, expanded=expanded)
        self.capture(
            page,
            "Evaluate a service launch request",
            "An added 400 Gbps from Seattle to Tokyo exceeds planning limits. Trace the affected links.",
            10,
        )
        if self.screenshots is not None:
            grid = page.locator(".request-grid")
            end = (
                page.locator("section")
                .filter(has=page.get_by_role("heading", name="Affected capacity plan"))
                .last
            )
            assert request["run"]["summary"]["failure_count"] == 1
            assert request["run"]["summary"]["overloaded_links"] == 4
            assert request["run"]["summary"]["total_upgrade_gbps"] == 2300
            page.evaluate("window.scrollTo(0, 0)")
            start_box, end_box = grid.bounding_box(), end.bounding_box()
            assert start_box and end_box
            page.screenshot(
                path=self.screenshots / "request.png",
                full_page=True,
                clip={
                    "x": start_box["x"],
                    "y": start_box["y"],
                    "width": start_box["width"],
                    "height": end_box["y"] + end_box["height"] - start_box["y"],
                },
                animations="disabled",
                style=".toast { visibility: hidden !important; }",
            )
        launch_added = self.expanded_evidence(page) if expanded else None
        self.analytics_and_scale(page, expanded=expanded)
        fitted_required = _check_fitted_sizing(page, self.base) if expanded else None

        _check_history(page, self.base, scenario_id, active_run["id"], old_url)
        assert not errors, errors
        page.close()
        _check_mobile(browser, self.base)

        if self.frames is not None:
            (self.frames / "frames.json").write_text(json.dumps(self.cards), encoding="utf-8")
        return {
            "capacity_delta_gbps": 400,
            "surviving_peak_before": earlier["peak_utilization"],
            "surviving_peak_after": later["peak_utilization"],
            "browser_diff_row": diff_row,
            "request_affected_links": len(request["affected_links"]),
            "historical_run_immutable": True,
            "mobile_navigation": True,
            "expanded_features": expanded,
            "temporary_launch_added_peak_gbps": launch_added,
            "fitted_p90_stress_required_gbps": fitted_required,
        }

    def expanded_evidence(self, page: Page) -> float:
        _navigate(page, "Scenario examples")
        expect(page.get_by_role("heading", name="Scenario examples", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Load streaming request", exact=True)).to_be_visible()
        self.capture(
            page,
            "Work through repeatable engineering examples",
            "Open a prepared scenario, predict the result, and compare it with the simulator.",
            7,
            "scenario-examples.png",
        )

        if self.screenshots is not None:
            page.get_by_role("button", name="Load cable outage", exact=True).click()
            run = _start_run(page, self.base)
            assert run["summary"]["total_upgrade_gbps"] == 800
            expect(page.get_by_label("Failure snapshot")).to_have_value("trans-pacific-single")
            expect(page.get_by_label("Snapshot month")).to_have_value("35")
            expect(page.get_by_label("Selected direction traffic")).to_contain_text("674.3")
            page.mouse.move(0, 0)
            page.locator(".map-panel").screenshot(
                path=self.screenshots / "pacific-case.png",
                animations="disabled",
                style=".toast { visibility: hidden !important; }",
            )
            page.get_by_role("button", name="Quarterly report", exact=True).click()
            page.locator(".quarter-report").screenshot(
                path=self.screenshots / "quarterly-report.png",
                animations="disabled",
                style=".toast { visibility: hidden !important; }",
            )
            _navigate(page, "Scenario examples")
        page.get_by_role("button", name="Load 48-hour launch test", exact=True).click()
        expect(
            page.get_by_role("heading", name="48-hour software update launch", exact=True)
        ).to_be_visible()
        episode_run = _start_run(page, self.base)
        episode = next(item for item in episode_run["episodes"] if item["id"] == "software-launch")
        assert episode["duration_hours"] == 48 and episode["multiplier"] == 4
        assert episode["peak_added_gbps"] > 0
        page.get_by_role("button", name="Launch episodes", exact=True).click()
        expect(page.get_by_role("heading", name="Software update launch", exact=True)).to_be_visible()
        episode_table = page.get_by_role("heading", name="Software update launch", exact=True)
        episode_table.scroll_into_view_if_needed()
        self.capture(
            page,
            "Isolate a temporary 48-hour spike",
            "A fourfold software-update launch has a separate window, so its load stays out of recurring monthly demand.",
            8,
        )
        page.get_by_role("button", name="Case snapshot", exact=True).click()
        expect(page.get_by_label("Demand window", exact=True)).to_have_value("software-launch")
        case = "n1-links:PAC-SEA-NRT"
        with page.expect_response(
            lambda response: f"/failures/{case}?" in unquote(response.url)
            and "episode_id=software-launch" in response.url
        ) as response:
            page.get_by_label("Failure snapshot", exact=True).select_option(case)
        snapshot = _json(response.value)
        assert snapshot["month"] == "2027-01-01" and snapshot["links"]

        with page.expect_response(
            lambda response: response.url.endswith("/api/evidence/public-replay")
        ) as response:
            _navigate(page, "Public data evidence")
        evidence = _json(response.value)
        assert evidence["mode"] == "routing-reconstruction"
        assert evidence["independent_link_measurements"] is False
        assert evidence["metrics"]["matched_routes"] == evidence["metrics"]["compared_routes"] == 132
        assert evidence["sample"]["archive_intervals"] == 2016
        assert evidence["modeled_outage"]["changed_routes"] == 40
        expect(page.get_by_role("heading", name="Public data evidence", exact=True)).to_be_visible()
        expect(page.get_by_role("heading", name="Directed link reconstruction", exact=True)).to_be_visible()
        self.capture(
            page,
            "Trace historical data and measured evidence",
            "See source provenance, evaluation windows, and what was measured in the demonstration.",
            8,
            "public-data.png",
        )
        return float(episode["peak_added_gbps"])

    def analytics_and_scale(self, page: Page, *, expanded: bool) -> None:
        with page.expect_response(lambda response: "/api/forecasts?" in response.url) as response:
            _navigate(page, "Forecast explorer")
        forecast = _json(response.value)
        assert forecast["history"] and forecast["backtests"]
        assert all(point["p90_gbps"] >= point["p50_gbps"] for point in forecast["forecast"])
        expect(page.get_by_role("img", name=re.compile("Generated weekly history"))).to_be_visible()
        if expanded:
            with page.expect_response(
                lambda response: "/api/forecasts/long-horizon?" in response.url
            ) as response:
                page.get_by_role("button", name="Long-horizon forecast", exact=True).click()
            monthly = _json(response.value)
            assert len(monthly["forecast"]) == 60 and monthly["backtests"]
            assert all(
                point["p10_gbps"] <= point["p50_gbps"] <= point["p90_gbps"] for point in monthly["forecast"]
            )
            expect(
                page.get_by_role("heading", name="Regional busy-hour projection", exact=True)
            ).to_be_visible()

        with page.expect_response(lambda response: "/api/telemetry/series?" in response.url) as response:
            _navigate(page, "Telemetry")
        telemetry = _json(response.value)
        assert len(telemetry["series"]) == len({row["id"] for row in telemetry["series"]}) == 48
        assert 0 <= telemetry["scoring"]["precision"] <= 1
        assert 0 <= telemetry["scoring"]["recall"] <= 1
        expect(page.get_by_role("img", name=re.compile("Utilization heatmap"))).to_be_visible()
        incident = page.get_by_role("region", name="Route-aware incident")
        expect(incident.get_by_text("Path and time overlap", exact=True)).to_have_count(2)
        expect(incident.get_by_text("Off the incident path", exact=True)).to_have_count(1)
        if self.screenshots is not None:
            incident.screenshot(path=self.screenshots / "operations.png", animations="disabled")
        scaled = page.get_by_role("button", name="Scaled", exact=True)
        scaled.click()
        expect(scaled).to_have_attribute("aria-pressed", "true")

        with page.expect_response(lambda response: response.url.endswith("/api/calibration")) as response:
            _navigate(page, "Calibration")
        calibration = _json(response.value)
        assert calibration["calibrated_median_error"] <= calibration["median_error"]
        assert calibration["outage_replay"]
        expect(page.get_by_role("img", name=re.compile("Fixture rates versus modeled"))).to_be_visible()

        with page.expect_response(
            lambda response: response.url.endswith("/api/topologies/scale-1000")
        ) as response:
            _navigate(page, "Benchmarks")
        scale = _json(response.value)
        assert len(scale["sites"]) == 1000 and len(scale["links"]) == 4012
        expect(page.get_by_role("img", name=re.compile(r"Schematic of (1,000|1000) sites"))).to_be_visible()
        expect(page.get_by_role("row").filter(has_text="2,681")).to_be_visible()
        dense = page.request.get(f"{self.base}/api/benchmarks").json()["dense_demand"]
        measurement = next(
            row for row in dense["runs"] if row["sites"] == 250 and row["demand_pairs"] == 2000
        )
        assert measurement["failure_cases"] == 681
        dense_row = page.get_by_role("row").filter(has=page.get_by_role("cell", name="2,000", exact=True))
        expect(dense_row.get_by_role("cell", name=dense["cpu"], exact=True)).to_be_visible()
        expect(dense_row.get_by_role("cell", name="681", exact=True)).to_be_visible()

        self.capture(
            page,
            "Review the measured scale",
            "The 1,000-site test sweeps 2,681 physical and shared-fiber cases across 12 demand pairs.",
            9,
        )


def _navigate(page: Page, label: str) -> None:
    page.get_by_role("navigation", name="Main navigation").get_by_role(
        "link", name=label, exact=True
    ).click()


def _json(response: Response) -> dict:
    assert response.ok, f"{response.url} returned {response.status}: {response.text()[:1000]}"
    return response.json()


def _capacity(run: dict, link: str) -> dict:
    return next(row for row in run["links"] if row["link_id"] == link)


def _field(page: Page, name: str):
    return page.locator("label.field").filter(has=page.get_by_text(name, exact=True)).locator("select")


def _check_case_snapshot(page: Page) -> None:
    page.get_by_role("button", name="Case snapshot", exact=True).click()
    case = "n1-links:PAC-SEA-NRT"
    with page.expect_response(
        lambda response: f"/failures/{case}?month_offset=0" in unquote(response.url)
    ) as response:
        page.get_by_label("Failure snapshot", exact=True).select_option(case)
    first = _json(response.value)
    assert first["links"][SURVIVOR]["load_gbps"] == 324
    with page.expect_response(
        lambda response: f"/failures/{case}?month_offset=35" in unquote(response.url)
    ) as response:
        page.get_by_label("Snapshot month", exact=True).select_option("35")
    last = _json(response.value)
    assert isclose(last["links"][SURVIVOR]["load_gbps"], 674.2922006528008), last
    assert all(last["links"][f"PAC-SEA-NRT-{side}"]["active"] is False for side in ("F", "R"))
    expect(page.get_by_role("button", name=re.compile(r"circuit PAC-SEA-NRT$"))).to_have_class(
        re.compile(r"\boffline\b")
    )


def _edit_and_run(page: Page, base: str) -> tuple[dict, str]:
    page.get_by_role("button", name="Edit topology", exact=True).click()
    page.get_by_label("Edit link", exact=True).select_option(SURVIVOR)
    page.get_by_label("Capacity (Gbps)", exact=True).fill("800")
    with page.expect_response(
        lambda response: response.request.method == "PATCH" and response.url.endswith("/edits")
    ) as response:
        page.get_by_role("button", name="Save link edit", exact=True).click()
    changed = _json(response.value)
    scenario = changed["id"]
    saved = {row["id"]: row.get("capacity_gbps") for row in changed["edits"]["links"]}
    reverse = "PAC-SJC-ICN-R"
    assert saved[SURVIVOR] == saved[reverse] == 800
    run = _start_run(page, base)
    assert run["scenario_id"] == scenario
    assert _capacity(run, SURVIVOR)["capacity_gbps"] == _capacity(run, reverse)["capacity_gbps"] == 800
    return run, scenario


def _start_run(page: Page, base: str) -> dict:
    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith(("/runs", "/jobs"))
    ) as response:
        page.get_by_role("button", name="Run simulation", exact=True).click()
    run = _json(response.value)
    if "state" in run:
        expect(page.get_by_text("Scenario results", exact=True)).to_be_visible(timeout=80_000)
        assert "run=" in page.url, page.url
        run_id = parse_qs(urlsplit(page.url).query)["run"][0]
        run = page.request.get(f"{base}/api/runs/{run_id}").json()
    expect(page.get_by_text("Scenario results", exact=True)).to_be_visible()
    return run


def _show_diff(page: Page) -> tuple[str, str]:
    page.get_by_role("button", name="Baseline diff", exact=True).click()
    row = page.get_by_role("row").filter(has_text=SURVIVOR)
    expect(row.get_by_text("+400 Gbps", exact=True)).to_be_visible()
    row.scroll_into_view_if_needed()
    return " ".join(row.inner_text().split()), page.url


def _check_quarterly_export(page: Page, frames: Path | None, run: dict) -> None:
    page.get_by_role("button", name="Quarterly report", exact=True).click()
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Quarterly CSV", exact=True).click()
    with downloaded.value.path().open(newline="", encoding="utf-8-sig") as export:
        rows = list(csv.DictReader(export))
    expected: defaultdict[str, float] = defaultdict(float)
    for upgrade in run["links"]:
        if not upgrade["add_gbps"]:
            continue
        date = upgrade["order_by"]
        key = "Unscheduled"
        if date:
            year, month = date.split("-")[:2]
            key = f"Q{(int(month) - 1) // 3 + 1} {year}"
        expected[key] += upgrade["add_gbps"]
    assert {row["quarter"]: float(row["recommended_add_gbps"]) for row in rows} == dict(expected), rows
    assert all(row["run_id"] == run["id"] for row in rows)
    assert isclose(sum(expected.values()), run["summary"]["total_upgrade_gbps"])

    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Circuit orders CSV", exact=True).click()
    with downloaded.value.path().open(newline="", encoding="utf-8-sig") as export:
        circuits = list(csv.DictReader(export))
    orders = {row["physical_id"]: row for row in run["circuit_procurement"]["orders"]}
    assert orders and not run["circuit_procurement"]["inventory_review"]
    assert len(circuits) == len(orders) and all(row["run_id"] == run["id"] for row in circuits)
    assert {row["physical_id"] for row in circuits} == set(orders)
    for row in circuits:
        order = orders[row["physical_id"]]
        assert row["order_by"] == order["order_by"]
        assert float(row["add_gbps_each_way"]) == order["add_gbps_each_way"]
        assert float(row["target_gbps_each_way"]) == order["target_gbps_each_way"]

    page.evaluate("() => { window.__qaPrint = 0; window.print = () => { window.__qaPrint += 1; }; }")
    page.get_by_role("button", name="Print / save PDF", exact=True).click()
    assert page.evaluate("window.__qaPrint") == 1
    page.emulate_media(media="print")
    expect(page.get_by_role("heading", name="Quarterly capacity plan", exact=True)).to_be_visible()
    expect(page.get_by_role("navigation", name="Main navigation")).not_to_be_visible()
    if frames is not None:
        pdf_path = frames / "quarterly-print-check.pdf"
        page.pdf(path=pdf_path, print_background=True)
        assert pdf_path.read_bytes().startswith(b"%PDF-")
    page.emulate_media(media="screen")


def _check_request(page: Page, *, expanded: bool) -> dict:
    # Load the documented preset on the original inventory, independently of the earlier upgrade branch.
    _navigate(page, "Scenario examples")
    page.get_by_role("button", name="Load streaming request", exact=True).click()
    if expanded:
        form = page.get_by_label("Plain-English demand request", exact=True)
        form.fill(REQUEST_SENTENCE)
        with page.expect_response(lambda response: response.url.endswith("/api/requests/parse")) as preview:
            page.get_by_role("button", name="Review proposed request", exact=True).click()
        candidate = _json(preview.value)
        assert candidate["status"] == "ready" and candidate["proposal"]["extra_gbps"] == 400
        expect(page.get_by_text("Submit a demand request to see if it fits.", exact=True)).to_be_visible()
        page.get_by_role("button", name="Use proposed fields", exact=True).click()
        expect(_field(page, "Source site")).to_have_value("SEA")
        expect(_field(page, "Destination site")).to_have_value("NRT")
        expect(page.get_by_label("Start month", exact=True)).to_have_value("2027-07")
    else:
        _field(page, "Source site").select_option("SEA")
        _field(page, "Destination site").select_option("NRT")
        _field(page, "Service").select_option("media-streaming")
        page.get_by_label("Additional demand (Gbps)", exact=True).fill("400")
        page.get_by_label("Start month", exact=True).fill("2027-07")
    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith("/api/requests")
    ) as response:
        page.get_by_role("button", name="Evaluate request", exact=True).click()
    decision = _json(response.value)
    payload = response.value.request.post_data_json
    assert (payload["source"], payload["target"], payload["service"], payload["extra_gbps"]) == (
        "SEA",
        "NRT",
        "media-streaming",
        400,
    )
    assert payload["failure_sets"] == ["trans-pacific-single"] and payload["start_month"].startswith(
        "2027-07"
    )
    assert payload["horizon_months"] == 36 and payload["growth_case"] == "expected"
    assert decision["fits"] is False and decision["affected_links"], decision
    assert decision["additional_stranded_gbps"] == 0
    expect(page.get_by_text("Does not fit as requested", exact=True)).to_be_visible()
    page.evaluate("window.scrollTo(0, 0)")
    return decision


def _check_fitted_sizing(page: Page, base: str) -> float:
    _navigate(page, "Scenario workspace")
    page.get_by_role("button", name="Open baseline", exact=True).click()
    _field(page, "Demand growth").select_option("fitted-p90")
    run = _start_run(page, base)
    assert run["demand_forecast"]["percentile"] == "P90" and run["demand_forecast"]["groups"] > 0
    return float(_capacity(run, SURVIVOR)["required_gbps"])


def _check_history(page: Page, base: str, branch: str, run_id: str, url: str) -> None:
    patch = page.request.patch(
        f"{base}/api/scenarios/{branch}/edits", data={"links": [{"id": SURVIVOR, "capacity_gbps": 900}]}
    )
    assert patch.ok, patch.text()
    snapshot = page.request.get(f"{base}/api/runs/{run_id}/topology").json()
    assert next(link["capacity_gbps"] for link in snapshot["links"] if link["id"] == SURVIVOR) == 800
    page.goto(url, wait_until="domcontentloaded")
    expect(page.get_by_text("Scenario results", exact=True)).to_be_visible()
    _show_diff(page)
    circuit = page.get_by_role("button", name=re.compile(r"circuit PAC-SJC-ICN$"))
    assert "800 Gbps" in (circuit.locator("title").text_content() or "")


def _check_mobile(browser: Browser, base: str) -> None:
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(base, wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Backbone topology", exact=True)).to_be_visible()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Open navigation", exact=True).click()
    _navigate(page, "Request mode")
    expect(page.get_by_role("heading", name="Request mode", exact=True)).to_be_visible()
    page.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--browser", type=str)
    parser.add_argument("--frames", type=Path)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--expanded", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser)
        try:
            check = Walkthrough(args.base, args.frames, args.screenshots).main(
                browser, expanded=args.expanded
            )
            report = json.dumps({"browser_version": browser.version, **check}, indent=2)
        finally:
            browser.close()
    print(report)
    if args.report is not None:
        args.report.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
