# Backbone What-If Planner

**[Open the live planner (no install)](https://backbone-what-if-planner.onrender.com)** · [Try the two-minute Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) · [Run it on your computer](#run-the-application) · [Take the 15-minute tour](#your-first-15-minutes-a-guided-tour) · [Glossary](#glossary)

A planning tool for a global network backbone. It answers one question that network capacity teams face every quarter:

> *If one of our long-distance cables breaks, which other connection gets overloaded, how much capacity should we add to it, and by when must we order that capacity?*

You describe the network (sites and the circuits between them), how much traffic flows between sites, and how fast that traffic grows. The planner then breaks each circuit in turn, works out where the traffic would go instead, checks every connection against its safe limit month by month, and tells you what to buy and when.

## Contents

1. [At a glance](#at-a-glance)
2. [Three ways to look at the project](#three-ways-to-look-at-the-project)
3. [Run the application](#run-the-application) (step by step, about 5 minutes)
4. [Your first 15 minutes: a guided tour](#your-first-15-minutes-a-guided-tour)
5. [What each page in the app is for](#what-each-page-in-the-app-is-for)
6. [How to read the results](#how-to-read-the-results)
7. [The example network](#the-example-network)
8. [Glossary](#glossary)
9. [Worked example: the Pacific cable cut in detail](#worked-example-the-pacific-cable-cut-in-detail)
10. [How a planning run works](#how-a-planning-run-works)
11. [Where the numbers come from](#where-the-numbers-come-from)
12. [Validation and limits](#validation-and-limits)
13. [For developers](#for-developers)
14. [How I built this](#how-i-built-this)

## At a glance

- **The headline result.** In the bundled Pacific study, losing the Seattle–Tokyo cable pushes the San Jose → Seoul connection to **168.6%** of its 400 Gbps capacity by December 2029. The planner recommends adding **400 Gbps** (one standard subsea step). The connection first goes over its safe limit in **July 2027**. Subsea capacity takes about 12 months to deliver, so the order had to be placed by **July 2026**, six months *before* the study begins in January 2027. In other words, a team that only noticed this at the start of the study would already be late.
- **What is real and what is example data.** The network, its traffic and its growth rates are a realistic but *invented* 12-site example, declared in the code. The routing engine is separately checked against a real, public traffic archive (Internet2 Abilene, 2004). Details are in [Where the numbers come from](#where-the-numbers-come-from).
- **Stack.** Python 3.12, FastAPI, React and TypeScript, SQLite or PostgreSQL, Docker Compose, GitHub Actions.
- **Author.** Sai Karan Kondapalli · [GitHub profile](https://github.com/Karan240997) · [Email](mailto:saikaran.k97@gmail.com)

## Three ways to look at the project

| | Live planner | Decision Lab | On your computer |
| --- | --- | --- | --- |
| **What it is** | The complete application, hosted online | One web page with saved results for the Pacific cable cut | The same complete application, running privately on your machine |
| **Install needed?** | No. [Open it](https://backbone-what-if-planner.onrender.com) in any browser | No. [Open it](https://karan240997.github.io/backbone-what-if-planner/) in any browser | Yes, about 5 minutes. See [Run the application](#run-the-application) |
| **What you can do** | Everything: run new simulations, change any circuit, choose which failures to test, check a new service request, export the quarterly order plan as CSV or PDF, explore forecasts and telemetry | Switch between four saved conditions (normal operation or the cable cut, with 400 or 800 Gbps installed) and step through the 36 months | Everything the live planner does, with your saved work kept between sessions |
| **Best for** | Trying the planner right away | A two-minute look at the main decision | Longer use, or changing the code |

**About the live planner.** It runs on a free hosting plan, so keep these points in mind:

- **First visit can take up to a minute.** The server goes to sleep after about 15 minutes without visitors and wakes up on the next visit. After that, pages load normally.
- **It is shared.** Everyone who opens the link uses the same copy. Your branches and runs get their own links, but other visitors could open them too.
- **Saved work is temporary.** Branches and runs are cleared whenever the server restarts. The starting network and all the examples are always there.
- **It has a small CPU share.** Each simulation takes about 10 seconds, as on a laptop. The optional **Include Holt-Winters and gradient boosting** forecast takes a minute or two the first time; after that it is cached.

The Decision Lab is also in the repository as a single file, [docs/Backbone_Decision_Lab.html](docs/Backbone_Decision_Lab.html). To use it offline, open that link, click **Download raw file**, then double-click the downloaded file.

## Run the application

You don't have to install anything to try the planner: the [live planner](https://backbone-what-if-planner.onrender.com) is the same application. Run it on your own computer when you want a private copy that keeps your saved work, or want to change the code. It then opens in your web browser at `http://127.0.0.1:8000`. That address means "this computer". Nobody else can see your copy, and nothing you do is sent anywhere.

There are two ways to run it. **Option A is the one to choose if you are not sure.** It was tested on macOS (Apple silicon), where the first start took about one minute. The same commands are expected to work on Linux and Windows.

| | Option A: Python only | Option B: Docker |
| --- | --- | --- |
| You install | uv (one small program) | Docker Desktop |
| Database | One file inside the project folder (SQLite) | A separate PostgreSQL database, like a production setup |
| First start | 1–3 minutes | Several minutes (builds images) |
| Good for | Trying the app | Seeing the production-style setup with a separate worker |

### Before you start: open a terminal

All the steps below type commands into a **terminal**, a window where you type a command and press **Enter**.

- **macOS:** press **Cmd + Space**, type `Terminal`, press **Enter**.
- **Windows:** click **Start**, type `PowerShell`, press **Enter**.
- **Linux:** press **Ctrl + Alt + T**, or open *Terminal* from your applications menu.

To paste a command into the terminal, use **Cmd + V** on macOS, **Ctrl + V** in Windows PowerShell, or **Ctrl + Shift + V** on most Linux terminals. Press **Enter** after each command.

### Option A: Python only (recommended)

You don't need to install Python yourself, Node.js or Docker. The tool uv downloads the right Python version for you, and the web interface is already built and included in the repository.

#### Step 1. Install uv

uv is a free tool that installs Python and this project's packages in one go.

- **macOS or Linux:**
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
  If you use Homebrew on macOS, `brew install uv` works too.
- **Windows (PowerShell):**
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```

**Then close the terminal window and open a new one.** The new window picks up the newly installed program. Check that it worked:

```bash
uv --version
```

You should see something like `uv 0.x.y`. If you see `command not found`, see [If something goes wrong](#if-something-goes-wrong).

#### Step 2. Download the project

Pick **one** of these two ways.

**2a. With Git (recommended, makes later updates easy).** First, choose the folder that will hold the project. This example uses a folder named `Projects` in your home folder.

```bash
mkdir -p ~/Projects
cd ~/Projects
git clone https://github.com/Karan240997/backbone-what-if-planner.git
cd backbone-what-if-planner
```

On Windows PowerShell, replace the first line with `mkdir ~/Projects -Force`.

On macOS, if a window asks you to install the **command line developer tools**, click **Install**. Wait for the install to finish, then run the `git clone` line again.

**2b. Without Git (ZIP download).** At the top of this GitHub page, click the green **Code** button, then **Download ZIP**. Unzip the file. The folder is called `backbone-what-if-planner-main`. In the terminal, move into it. For example, if it is in your Downloads folder:

```bash
cd ~/Downloads/backbone-what-if-planner-main
```

**Check you are in the right folder.** Run `ls` (macOS and Linux) or `dir` (Windows). You should see `README.md`, `pyproject.toml`, `api`, `planner` and `web` among the names listed. Every command from here on must be run from this folder.

#### Step 3. Start the planner

Copy and run this one command:

```bash
uv run --locked --no-dev --extra analytics uvicorn api.main:app --host 127.0.0.1 --port 8000
```

<details>
<summary>What each part of that command means</summary>

| Part | Meaning |
| --- | --- |
| `uv run` | Set up the project's Python environment if needed, then run the command that follows inside it |
| `--locked` | Install exactly the package versions recorded in `uv.lock`, so everyone gets the same versions |
| `--no-dev` | Skip developer-only tools such as the test runner |
| `--extra analytics` | Include the optional forecasting packages used by the **Forecast explorer** page |
| `uvicorn api.main:app` | Start the web server for the planner |
| `--host 127.0.0.1` | Only accept connections from this computer |
| `--port 8000` | Use port 8000, so the address is `http://127.0.0.1:8000` |

</details>

**The first time**, uv downloads Python 3.12 if needed and installs about 30 packages into a hidden `.venv` folder inside the project. The terminal shows lines like these:

```text
Using CPython 3.12.x interpreter at: ...
Creating virtual environment at: .venv
Installed 29 packages in ...
INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

**Wait for the last line, `Uvicorn running on http://127.0.0.1:8000`.** The planner is now running. The terminal stays busy and shows no new prompt; that is normal. **Leave this terminal window open.** Closing it stops the planner.

#### Step 4. Open the planner in your browser

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in Chrome, Safari, Edge or Firefox. You should see the **Scenario workspace**:

![The Scenario workspace right after start-up: four summary numbers, the network map and the scenario controls](docs/screenshots/baseline.png)

**Check that it worked.** The four boxes at the top should read:

| Box | Value | What it means |
| --- | --- | --- |
| Overloaded links | **3** | Three one-way connections go above their safe limit at some point in the next three years |
| Stranded demand | **0 Gbps** | No traffic is left without any route |
| Directional additions | **900 Gbps** | Total extra capacity recommended: 400 + 400 + 100 Gbps |
| Distinct outages | **33 / 39 named** | 39 failure tests ran. Six of them are duplicates that break exactly the same links (see [Failure tests](#failure-tests-and-the-driving-case)), leaving 33 different outages |

If you see these numbers, the installation is complete. Continue with the [guided tour](#your-first-15-minutes-a-guided-tour).

#### Step 5. Stop, restart and reset

- **Stop:** click the terminal window running the planner and press **Ctrl + C** (also on macOS: Control, not Command).
- **Start again later:** open a terminal, go to the project folder, and run the Step 3 command again. It starts in a few seconds because everything is already installed. For example:
  ```bash
  cd ~/Projects/backbone-what-if-planner
  uv run --locked --no-dev --extra analytics uvicorn api.main:app --host 127.0.0.1 --port 8000
  ```
- **Your saved work** (branches and runs) is kept in `.state/planner.sqlite3` inside the project folder. Folders starting with a dot are hidden by default in Finder and File Explorer.
- **Start over from a clean slate:** stop the planner, delete the `.state` folder, and start it again.
- **Get the latest version** (if you used Git): stop the planner, run `git pull` in the project folder, then start it again.

### Option B: Docker

This runs three separate parts, as a production installation would: a PostgreSQL database, a planning worker that runs simulations in the background, and the web service.

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and open it. Wait until Docker Desktop reports that it is running.
2. Download the project as in [Option A, Step 2](#step-2-download-the-project), and open a terminal in the project folder.
3. Run:
   ```bash
   docker compose up --build --detach --wait
   ```
   The first build takes several minutes. When the command finishes and your prompt returns, the services are healthy.
4. Open [http://127.0.0.1:8000](http://127.0.0.1:8000). You should see the same numbers as in [Option A, Step 4](#step-4-open-the-planner-in-your-browser). The interactive API reference is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
5. To stop, run `docker compose down` in the same folder. Your saved runs stay in a Docker volume for next time. To delete them too, run `docker compose down --volumes`.

### If something goes wrong

| What you see | Why | What to do |
| --- | --- | --- |
| `uv: command not found` (macOS, Linux) or `uv is not recognized` (Windows) | The terminal was opened before uv was installed | Close the terminal, open a new one, try again. On macOS or Linux you can also run `export PATH="$HOME/.local/bin:$PATH"` |
| `git: command not found` | Git is not installed | Use the [ZIP download](#step-2-download-the-project) instead, or install Git from [git-scm.com](https://git-scm.com/downloads) |
| An error that mentions `pyproject.toml`, `uv.lock` or `uvicorn` | The terminal is not in the project folder | `cd` into the folder that contains `README.md` and `pyproject.toml`, then retry |
| `address already in use` or `error while attempting to bind on address` | Something else, often an earlier copy of the planner, is using port 8000 | Stop the other copy with **Ctrl + C**. Or change `--port 8000` to `--port 8001` and open `http://127.0.0.1:8001` |
| The browser says **This site can't be reached** | The planner isn't running, or hasn't finished starting | Check the terminal shows `Uvicorn running on ...`, then reload the page |
| A **Run simulation** button stays on *Waiting for a worker...* for more than a minute | The background worker isn't running | Option A: stop with **Ctrl + C** and start again. Option B: run `docker compose ps` and check that the worker container is running |
| The live planner shows a blank or loading page for up to a minute | The free server is waking up after being idle | Wait, then reload the page |
| `Cannot connect to the Docker daemon` | Docker Desktop is not running | Open Docker Desktop and wait until it reports that it is running |
| The page looks cut off or squashed | The browser window is narrow | Widen the window, or use the menu button beside the page title to open the navigation |

## Your first 15 minutes: a guided tour

Use the [live planner](https://backbone-what-if-planner.onrender.com) or your own copy; the steps are identical. Each step below lists exactly what to click and what you should see. All the numbers were checked against both the live planner and a fresh local installation. Each example opens a new **branch**, an editable copy of the network, so you never change the original. To return to the original at any time, click **Open baseline** at the top right, or open the planner's start page again.

### Tour 1. Read the starting screen (2 minutes)

1. Look at the **Backbone topology** map. Each dot is a site, labeled with a three-letter airport-style code (**SJC** is San Jose, **ICN** is Seoul; the full list is in [The example network](#the-example-network)). Each line is a circuit. **Dashed** lines are undersea (subsea) cables. Colors compare load with the safe limit: green is within the limit, amber is near it, red is over it (the legend under the map shows the same).
2. Above the map, three switches change what the colors show:
   - **Failure peak** (default): the worst load each direction reaches in any tested failure over the whole three years.
   - **Normal peak**: the worst load with every circuit working.
   - **Case snapshot**: one chosen month and one chosen failure, for the whole map. Use it to see exactly where traffic went.
3. Click any line on the map to see its details. The circuit runs in two directions, such as **SJC → ICN** and **ICN → SJC**, and each direction has its own result.
4. Scroll down to **Capacity results → Upgrade plan**. It lists the three connections that need more capacity. Their names are explained in [How to read the results](#how-to-read-the-results).

### Tour 2. Simulate the Pacific cable cut (3 minutes)

1. In the left menu, click **Scenario examples**.
2. In the **Pacific cable outage** card, click **Load cable outage**. The workspace opens with a banner titled *Pacific cable outage*. The four boxes show dashes because nothing has run yet.
3. In **Scenario controls** on the right, click **Run simulation**. The button shows *Waiting for a worker...* and then a progress bar. It finishes in about 10 seconds.
4. Check the results:
   - The four boxes now read **2** overloaded links, **0 Gbps** stranded, **800 Gbps** directional additions, **1 / 1 named** outage.
   - The map switches to **Case snapshot** for December 2029 with **SJC → ICN** selected. Under the map you see: **Normal load 364.2 Gbps**, **Net traffic shift +310.1 Gbps**, **Case load 674.3 Gbps**, **Over policy limit by 314.3 Gbps**.
   - In **Capacity results → Upgrade plan**, the row `PAC-SJC-ICN-F` shows **400 Gbps** capacity, **168.6%** worst peak, driving case `trans-pacific-single`, exhaustion **Jul 2027**, order by **Jul 2026**, add **+400 Gbps**.
5. **What this means:** with the Seattle–Tokyo cable cut, its traffic moves to the San Jose → Seoul cable, which cannot carry it. The planner says to add 400 Gbps and to have ordered it by July 2026.

> **Why does this example only show one outage?** The cable-outage example tests just one failure: the Seattle–Tokyo cable, which the app calls **Trans-Pacific cable PAC-1**. That's why the **Single physical link** and **Shared fiber cut** boxes are unticked. The selected case is under **More failure cases**. Normal operation is always included as well. That explains the second row, `PAC-SEA-NRT-F`: with everything working, Seattle → Tokyo passes its 70% normal limit in August 2029.

### Tour 3. Test the fix: double the capacity (3 minutes)

1. Click **Scenario examples** again. In the **Routing cost or capacity** card, click **Test capacity 400 → 800 Gbps**. This raises the San Jose–Seoul circuit from 400 to 800 Gbps in both directions. **Topology edits** shows *2 saved edits*, one per direction.
2. Click **Run simulation** and wait about 10 seconds.
3. Under **Capacity results**, click the **Baseline diff** tab. It compares this branch with the original network, using the same growth and the same failure tests (the green **Matched baseline comparison** banner confirms this).
4. Find the row **SJC → ICN** (`PAC-SJC-ICN-F`). It shows:
   - **Capacity change +400 Gbps**.
   - **Peak change −84.3 pp.** "pp" means *percentage points*. The worst peak went from **168.6%** to **84.3%**, and 168.6 − 84.3 = 84.3 points.
   - **Upgrade change −400 Gbps**: this direction no longer needs an upgrade.
   - **Risk change −314.3 Gbps**: the overload of 314.3 Gbps is gone.

   The table is wider than the page. Scroll it sideways to see the **Order-by shift** and **Driving case** columns.
5. **What this means:** the routes did not change. The same 674.3 Gbps now fits within the 720 Gbps that the 90% failure limit allows on 800 Gbps.

### Tour 4. Check a new service request (3 minutes)

1. In the left menu, click **Request mode**.
2. Click inside the **Plain-English demand request** box and type a request. The grey example text in the empty box is only a hint, so type it yourself:
   ```text
   Add 400 Gbps of media streaming from Seattle to Tokyo starting July 2027.
   ```
3. Click **Review proposed request**. The app shows what it understood: **SEA → NRT · Media Streaming · +400 Gbps · Jul 2027**.
4. If that is right, click **Use proposed fields**. The form below fills in. You can also fill in the form directly without typing a sentence.
5. Optionally, open **Planning assumptions** to choose growth, horizon and failure tests. Leave the defaults for now.
6. Click **Evaluate request** and wait about 10 seconds. With the defaults, the **Request decision** panel says **Does not fit as requested**, with **0 Gbps** additional stranded demand and **4** affected links. The traffic still has a route, but it pushes four connections over their limits sooner or further.
7. Click **Inspect this run** to open the full results for this request in the workspace.

### Tour 5. Get the order plan (2 minutes)

1. Open the planner's start page ([live](https://backbone-what-if-planner.onrender.com) or `http://127.0.0.1:8000`) to return to the original network.
2. Under **Capacity results**, click the **Quarterly report** tab.
3. Find **Physical circuit orders**. There is one purchase per circuit, and each purchase adds the same capacity in both directions:

   | Circuit | Order quarter | Order by | Add each way | Target each way |
   | --- | --- | --- | --- | --- |
   | PAC-SEA-NRT | Q3 2026 | 2026-07-01 | 400 Gbps | 800 Gbps |
   | PAC-SJC-ICN | Q3 2026 | 2026-07-01 | 400 Gbps | 800 Gbps |
   | SEA-SJC | Q3 2029 | 2029-09-01 | 100 Gbps | 500 Gbps |

4. Click **Circuit orders CSV** to download this table for a spreadsheet, or **Print / save PDF** for a report.

For more, including the routing-cost option, the 48-hour launch test, site failures and telemetry incidents, continue with the [full operator guide](docs/using-the-planner.md).

## What each page in the app is for

The left menu has two groups. **Planning** pages are where you make decisions. **Analysis** pages show the supporting methods and evidence.

| Page | What it shows | When to use it | Data behind it |
| --- | --- | --- | --- |
| **Scenario workspace** | Summary numbers, network map, scenario controls and capacity results | Run a study, edit circuits, read the upgrade plan and quarterly report | The 12-site example network and its declared traffic |
| **Request mode** | A form, or a plain-English sentence, for a new traffic request | Ask "can the network take this extra traffic?" | Same example network |
| **Scenario examples** | Five ready-made studies, each with a button that loads it | Learn the app, or repeat a typical decision | Same example network |
| **Forecast explorer** | Weekly and long-range traffic forecasts and how accurate they were in backtests | Check how sensitive the plan is to its traffic forecast | Generated traffic history (seeded, repeatable) |
| **Telemetry** | A heatmap of five-minute link utilization, detected anomalies, and a worked incident that links a latency spike to a hot cable | See how the planner connects to live operations | Generated telemetry with injected incidents |
| **Calibration** | A four-link example showing how the assumed traffic split changes predicted load | Understand why measured data is needed to tune the model | Fixed example values in the code. It uses its own small network, which includes Hong Kong (HKG) |
| **Benchmarks** | Measured runtimes on generated networks of 50, 250 and 1,000 sites | Judge whether the engine scales | Recorded runs on the listed CPUs |
| **Public data evidence** | The routing engine replaying a real week of Internet2 Abilene traffic from 2004, plus a small TCP experiment | Check the routing logic against real, public data | Public archive from the University of Texas at Austin, plus local measurements |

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

Inside each region, six land circuits form a mesh, grouped into three shared fiber routes per region (for example `US-WEST` carries Seattle–San Jose and San Jose–Ashburn). Traffic is declared for 21 one-way site pairs, split across five services: messaging, media streaming, software updates, backup sync and corporate. Each service grows at its own yearly rate. [Circuits and starting traffic](gen/demo.py) · [Growth rates, failures and limits](scenarios/demo.yaml)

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

## Worked example: the Pacific cable cut in detail

Suppose the Seattle → Tokyo cable is unavailable during the expected-growth study. In December 2029, the surviving San Jose → Seoul direction carries **364.2 Gbps of normal traffic plus 310.1 Gbps shifted by the cut**. The combined **674.3 Gbps** is the traffic that would try to use a 400 Gbps connection. A modeled value above 100% signals that the connection is too small for the offered traffic.

![Monthly modeled load on San Jose to Seoul from January 2027 to December 2029. The cable-cut curve first exceeds the 360 Gbps budget in July 2027 and ends at 674.3 Gbps, below the proposed 720 Gbps budget.](docs/figures/pacific-capacity.png)

| Decision | Calculation from the simulation |
| --- | --- |
| How much capacity is required? | The failure limit is 90%. The end-of-horizon load requires **674.2922 ÷ 0.90 = 749.2 Gbps** of installed capacity. |
| What would the change accomplish? | The forward direction drives one full-duplex increment, bringing installed capacity to **800 Gbps each way**. The reverse direction offers 241.4 Gbps under the same cut. Demand on that route is still 674.3 Gbps. Utilization falls from **168.6% to 84.3%**, leaving 45.7 Gbps to the policy limit. |
| When is the order due? | The first breach occurs in **July 2027**. The assumed 12-month subsea lead time gives an order date of **July 2026**, six months before the study begins. |
| What remains elsewhere? | In the full default failure sweep, two other directions still require 500 Gbps combined after the edit. The quarterly report pairs directions by physical circuit and lists inventory that needs manual review. |

The dashed lines show the 90% failure budgets. Under normal routing, the same direction first crosses its separate 70% budget of 280 Gbps in December 2028. Each point comes from the application's monthly snapshots. [The decision in three pictures](docs/design.md) · [Check both directions against the API](docs/routing-and-sizing.md#reproduce-the-pacific-cable-cut) · [Reproduce the figure](docs/development.md#regenerate-the-capacity-figure) · [Recorded walkthrough of the earlier interface](https://karan240997.github.io/backbone-what-if-planner/Backbone_Planner_Demo.mp4)

## How a planning run works

```mermaid
flowchart TD
    Inputs["Topology branch, demand and failure policy"] --> Freeze["Submit a job with a frozen input snapshot"]
    Freeze --> Route["Compute reachable paths for each failure"]
    Route -->|Reachable demand| Size["Compare monthly link loads with their limits"]
    Route -->|No eligible path| Lost["Record stranded demand by site pair"]
    Size --> Result["Save link and pair results under a run ID"]
    Lost --> Result
    Result --> Compare["Compare a branch with its baseline"]
    Result --> Report["Read order dates and quarterly additions"]
```

1. **Define the study.** Choose a growth case, time horizon and failure tests. [Failure tests](#failure-tests-and-the-driving-case)
2. **Route demand.** For each failure, the engine removes the broken links and sends each site pair's traffic over the lowest-cost surviving paths, splitting it equally where paths tie. A surviving link can be overloaded even when every destination is still reachable. [Routing example and split diagram](docs/routing-and-sizing.md)
3. **Size capacity.** For every month and every failure, the engine compares each link's load with its limit. The first month over the limit, minus the delivery lead time, sets the order date. The largest requirement across the horizon sets the upgrade size. [Sizing rules](docs/routing-and-sizing.md)
4. **Compare a change.** Edit a branch, rerun it with the same growth and failure tests, then open **Baseline diff**. The earlier run stays saved, so you can always see what changed. [Job and snapshot lifecycle](docs/architecture.md)

### Other questions the app can answer

| Question | Where to investigate |
| --- | --- |
| Does a 48-hour software rollout need extra capacity during a cable cut? | **Scenario examples → Load 48-hour launch test**, then **Capacity results → Launch episodes**. [Operator guide](docs/using-the-planner.md#4-evaluate-a-new-service-request) |
| Should we change routing instead of buying capacity? | **Scenario examples → Test routing cost 34 → 22**. Traffic moves, and other links may get hotter. [Operator guide](docs/using-the-planner.md#3-compare-a-capacity-addition-with-a-route-change) |
| Will another circuit fix the risk, or do we need another path? | **Scenario examples → Load capacity and reachability test**, then **Demand impact**. [Operator guide](docs/using-the-planner.md#2-trace-a-cable-outage) |
| Is a latency increase on a path that actually uses a hot cable? | **Telemetry → Route-aware incident**. [Route-aware operations](docs/route-aware-operations.md) |
| How sensitive is the plan to its demand forecast? | Choose **Fitted P50** or **Fitted P90 stress** under **Demand growth**, or open **Forecast explorer**. [Monthly forecasting](docs/long-horizon.md) · [Weekly backtests](docs/forecast-backtest.md) |

## Where the numbers come from

| Data | Real or example? | Used for |
| --- | --- | --- |
| The 12-site network, its circuits and starting traffic | **Example**, declared in [gen/demo.py](gen/demo.py) | Everything on the Planning pages |
| Growth rates, limits, purchase steps, lead times, failure tests | **Example assumptions**, in [scenarios/demo.yaml](scenarios/demo.yaml) | Order dates and upgrade sizes |
| Traffic history for forecasts and telemetry | **Generated** with fixed random seeds, so results repeat exactly | Forecast explorer and Telemetry |
| Internet2 Abilene, week of March 1, 2004 | **Real public data**, downloaded from the [University of Texas archive](https://www.cs.utexas.edu/~yzhang/research/AbileneTM/) | Checking the routing engine on the Public data evidence page |
| TCP experiment | **Real measurements** on one machine | Comparing predicted and measured traffic split |

Example rows and the limits of each source are in [Input files, example rows and limits](docs/data-sources.md).

## Validation and limits

- **Historical routing.** The engine matches all 132 inter-router route vectors in the published Abilene matrix. The link-load comparison uses the same historical demand on both sides. It establishes route reconstruction under the archived weights. [Replay the archive](docs/public-replay.md)
- **Independent measurements.** A TCP experiment counts bytes received on two local relay paths. Its policy-aware prediction has **5.995%** held-out median link error, above the 5% target. Actual operator calibration requires aligned demand and interface observations. [Sources, methods and limits](docs/standards-and-evidence.md)
- **Runtime.** The recorded 1,000-site benchmark sweeps 2,681 failures for 12 active origin–destination pairs at one timestamp. Reusing unaffected routes reduced that sweep from **25.817 s to 5.679 s** on an AMD EPYC 9V74 host with four workers. [Sparse workload](bench/results.json)
- **Traffic density.** With 250 sites and 2,000 active directed pairs, a separate four-worker run on an Intel Xeon Platinum 8573C swept 681 named outages in **41.466 s** with fresh plans and **11.706 s** with reuse. Both implementations produced identical per-case summaries. [Dense workload](bench/dense-250.json)
- **Repeatability.** The release record includes browser and API comparisons, independent PostgreSQL checks and recovery of a queued job across container recreation. [Verification record](docs/release-verification.md) · [Model assumptions](docs/model-card.md)
- **Out of scope.** The routing study covers steady-state internal forwarding. Internet-edge exit policy, device convergence, queueing and packet loss need other inputs and models.

## For developers

| To change or trace | Start here |
| --- | --- |
| The web interface | [web/src](web/src) (React and TypeScript). The built copy served by the app is in `web/dist` |
| HTTP API, database and background jobs | [api/main.py](api/main.py), [api/store.py](api/store.py), [api/jobs.py](api/jobs.py) |
| Routing, failures and capacity sizing | [planner/engine](planner/engine) |
| The example network and its assumptions | [gen/demo.py](gen/demo.py), [scenarios/demo.yaml](scenarios/demo.yaml) |
| Forecasting and telemetry | [planner/forecast](planner/forecast), [planner/monitor](planner/monitor) |
| Tests, benchmarks and release checks | [tests](tests), [bench](bench), [scripts](scripts) |

Common commands, run from the project folder (the full test suite and frontend build need [Node.js 24](https://nodejs.org/) as well as uv):

```bash
make install                                   # install Python and web dependencies
make test                                      # run the Python tests with coverage
make lint typecheck                            # style checks, mypy and the frontend build
uv run --locked python -m planner --help       # run the routing engine from the command line
```

The full guide, including frontend live reload and the PostgreSQL test suite, is in [Source tree and development](docs/development.md). The system design is in [Application architecture](docs/architecture.md).

## How I built this

I designed the planning workflow and defined how to validate its results. For the Pacific cable cut, I wanted the planner to answer three questions. Where does the traffic go? How much capacity does the surviving circuit need in each direction? When would the team need to order it?

I used OpenAI Codex to implement the design, iterate on the app, run the tests and revise the documentation. One of my validation criteria was that increasing capacity alone should lower utilization while leaving the routed traffic unchanged. The first public import brought in work from an existing workspace.

Three choices explain the implementation. In the routing engine, reverse Dijkstra finds the eligible next hops to a destination, and the traffic split happens at each hop. In capacity planning, the worst month determines the size while the first breach and delivery time determine the order date. In the worker, a lease token prevents a restarted worker from publishing over a newer attempt. The regression checks exercise fractional-cost ties, the Pacific cut and recovery after process recreation. [Routing](planner/engine/routing.py) · [Sizing](planner/engine/sizing.py) · [Worker](api/jobs.py) · [CI](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml)

The request form uses a small rule-based parser. It shows the interpreted endpoints, rate and month before an operator authorizes a run.
