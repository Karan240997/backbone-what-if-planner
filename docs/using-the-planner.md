# Using the Backbone What-If Planner

> You can follow these steps in the [live planner](https://backbone-what-if-planner.onrender.com) with no install. For the same flows with a screenshot at every step, see the [illustrated walkthrough](WALKTHROUGH.md).

The planner answers three operational questions. What happens if a path fails? Would a capacity or routing change help? Can the network support a new service request under the required failures? Its 12-site inventory, circuit costs and starting service volumes are defined in [the scenario generator](../gen/demo.py). The public archive and lab measurements are available separately under **Public data evidence**.

## 1. Open the scenario workspace

Open the [live planner](https://backbone-what-if-planner.onrender.com), or start your own copy from the project root and open [http://127.0.0.1:8000](http://127.0.0.1:8000):

```bash
uv run --locked --no-dev --extra analytics uvicorn api.main:app --host 127.0.0.1 --port 8000
```

The [install guide](INSTALL.md) covers each step in detail, including the [Docker Compose setup](INSTALL.md#option-b-docker) with PostgreSQL and a separate worker. On a narrow screen, use the menu button beside the page title to open navigation.

![The scenario workspace with the baseline metrics, network map, simulation controls, and capacity results.](screenshots/baseline.png)

1. Start in **Scenario workspace**. Read the four metrics above the map. In the default three-year sweep they show **3 overloaded directed links**, **0 Gbps stranded**, **900 Gbps of directional additions**, and **33 distinct outages across 39 named failures**.
2. Use the switches at the top left of the map. **Failure peak** displays each direction's maximum utilization across the tested failures and months. **Normal peak** uses the normal run across the horizon. **Case snapshot** selects one month and one operating condition for the whole map. Use it when you need to tell where traffic went in a specific failure.
3. Click or keyboard-focus a circuit stroke and press **Enter** to inspect the selected direction. The label **SJC → ICN** means San Jose to Seoul. The reverse direction is a separate result. Dashed map strokes identify subsea circuits. Use the legend for load, failure limit, and disabled styling. **All regions** and **All link types** filter the map view.
4. Below the map, open **Run details** to identify the saved scenario, topology, demand and engine versions. After a branch simulation completes, **Copy link** includes its saved run ID so another operator on the same installation can reopen it. Copying the default baseline view reopens the current default. **Open baseline** returns to the unedited network.

## 2. Trace a cable outage

![The scenario examples page with the Pacific cable outage, capacity and reachability test, service request, and routing versus capacity options.](screenshots/scenario-examples.png)

1. In **Scenario examples**, find **Pacific cable outage** and select **Load cable outage →**. This opens a new branch with expected growth, a three-year horizon and loss of PAC-1, the Seattle–Tokyo cable. Select **Run simulation** and wait for the saved results. The progress display appears while the worker handles the job.
2. In **Backbone topology**, keep **Case snapshot** selected. Set **Failure snapshot** to **Trans-Pacific cable PAC-1** and **Snapshot month** to **Dec 2029**. Select **SJC → ICN** on the map if it is unselected. The selected-direction panel compares normal and failure load for the same month.
   ![Pacific cable cut at the chosen month, with the same-month normal load, traffic shift, case load, and policy headroom for SJC to ICN.](screenshots/pacific-case.png)

3. Read **364.2 Gbps** in normal operation and **674.3 Gbps** under the cut on the surviving SJC → ICN direction. The increase is about **310.1 Gbps**. Its 400 Gbps installed capacity and 90% failure limit give a 360 Gbps planning budget. The snapshot can show **0 Gbps stranded** while the surviving direction is over its budget, because the routing model still finds a path.
4. In **Capacity results → Upgrade plan**, look for `PAC-SJC-ICN-F`. The first monthly breach is July 2027. A 12-month assumed lead time makes the order date July 2026. The late-horizon calculation is `674.3 / 0.90 ≈ 749.2 Gbps` required, rounded to an extra 400 Gbps purchase from 400 Gbps installed.
5. To investigate reachability instead, open **Scenario examples → Load capacity and reachability test** and run it. Choose **Case snapshot → Single site failure · ICN** and read the stranded total for that specific month and case. Then open **Demand impact** below the map. That table summarizes each pair's worst result across the selected failures in the final month. It can mark a pair **Unreachable** even while the map displays a different case. Restore path or service endpoint diversity for the affected demand before sizing capacity.

## 3. Compare a capacity addition with a route change

![The completed capacity branch showing an 800 Gbps SJC to ICN direction, the matched comparison banner, and the baseline diff table.](screenshots/capacity-diff.png)

1. In **Scenario examples → Routing cost or capacity**, choose **Test capacity 400 → 800 Gbps**. The preset adds 400 Gbps each way on the paired San Jose–Seoul circuit. Select **Run simulation**. For a manual change, use **Edit topology → Edit link**, select `PAC-SJC-ICN-F`, set **Capacity (Gbps)** to 800, and leave **Set capacity on both directions of PAC-SJC-ICN** checked. Keep the routing cost at 34, then select **Save link edit** and **Run simulation**.
2. In **Capacity results → Baseline diff**, use the `PAC-SJC-ICN-F` row. It shows **+400 Gbps** capacity, a **−84.3 percentage-point** peak change and **−400 Gbps** in recommended additional capacity for that direction. Its peak falls from 168.6% to 84.3%. The total recommendation drops from 900 to 500 Gbps because two other directions still need review.
3. Open **Scenario examples** again and select **Test routing cost 34 → 22**. Run this new branch under the same assumptions. In **Case snapshot**, choose **Normal operation** and **Jan 2027**. Inspect SJC → ICN and SEA → NRT. The former rises from 175 to 324 Gbps and the latter goes from 149 to 0 Gbps. This option moves load and may change the risk on other directions.
4. Use **Matched baseline comparison** to confirm the reference uses the same demand inputs, growth, dates and failure sets. Use **Planning memo** to read a text summary assembled from that saved run.

## 4. Evaluate a new service request

![The evaluated Seattle to Tokyo streaming request, with the decision, affected links and links' planned order dates.](screenshots/request.png)

1. For a configured example, select **Scenario examples → Load streaming request**. This fills **SEA → NRT**, **Media Streaming**, **400 Gbps** additional sustained load, **July 2027**, and the single PAC-1 cut. Open **Planning assumptions** to check the case before running it.
2. To start from text instead, open **Request mode** and enter `Add 400 Gbps of media streaming from Seattle to Tokyo starting July 2027.` in **Plain-English demand request**. Select **Review proposed request**, check the preview, and select **Use proposed fields**. The proposal fills the demand form. Set the failure assumptions in that form before evaluating. If the parser asks a clarification, update the text or complete the fields directly.
3. Select **Evaluate request**. With the configured PAC-1 example, the verdict is **Does not fit as requested**. The added traffic causes or worsens capacity breaches, with **0 Gbps additional stranded demand**. The **Affected capacity plan** identifies the directions and order dates for follow-up.
4. Select **Inspect this run**. Its comparison uses the same topology and planning assumptions before the request. Use **Baseline diff** to isolate the added demand and **Case snapshot** to trace how load moves under the cut.
5. For an update that lasts two days, open **Scenario examples → Load 48-hour launch test**, run it, and open **Capacity results → Launch episodes**. The result shows the event's utilization and reachability separately from recurring monthly upgrades. Switch **Demand window** on the map to view the event under a selected condition.

## 5. Export the order plan and check supporting evidence

![The quarterly capacity report with order dates, summary by quarter, and CSV and PDF export controls.](screenshots/quarterly-report.png)

The report pictured uses the PAC-1 cut and normal operation over three years. The directional report identifies two 400 Gbps shortfalls, one on each Pacific circuit. The purchase report turns those into two full-duplex orders, each adding 400 Gbps in both directions on its circuit.

1. Under **Capacity results**, select **Quarterly report**. Review the assumptions and order quarters. The dates are grouped by the lead-time-adjusted **Order by** date. Open **Order timeline** for the same scheduling question by individual link. An order date before the run start means the assumed procurement lead time already exceeds the modeled runway.
2. Select **Circuit orders CSV** for one row per physical purchase, including the added capacity each way and the earliest order date. **Quarterly CSV** lists directional engineering totals by order quarter. **Print / save PDF** includes the physical circuit plan and directional details. The **CSV** control in the capacity results header exports individual link recommendations.
3. Open **Telemetry** and scroll to **Route-aware incident**. Compare the two probes that traverse the hot PAC-2 links with the off-path probe. The telemetry heatmap displays one generated five-minute profile for each of the 48 directions in the baseline inventory. The incident panel joins generated application probes to modeled routes by link direction and time. The panel also shows maintenance suppression, stale counters, and the capacity runway. [Telemetry exercise](route-aware-operations.md)
4. Open **Public data evidence** to compare Abilene route reconstruction, the modeled historical-demand outage, and independent local TCP receiver counts. Use these pieces to understand the validation methods. Capacity recommendations in the workspace come from the Pacific scenario configuration and generated starting demand. [Replay method](public-replay.md) · [Local experiment](standards-and-evidence.md)

![The route-aware incident panel with the PAC-2 grouping and how each probe relates to the incident path.](screenshots/operations.png)

## Portable walkthrough

[Launch the Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) or open the downloaded [HTML file](Backbone_Decision_Lab.html) directly in a browser. Use **Operating condition**, **Forecast month** and the **400 Gbps / 800 Gbps** options to compare the two full-duplex San Jose–Seoul capacity options. The lab displays traffic in both directions. The file contains fixed snapshots and needs no server. Use the full planner for a different topology, different demand, saved runs, and exports.

For the code path behind these steps, read [From a branch edit to a saved run](architecture.md#from-a-branch-edit-to-a-saved-run). The [model card](model-card.md) records capacity, routing, forecasting and evidence assumptions.
