# Run the planner on your computer

[Project README](../README.md) · [Illustrated walkthrough](WALKTHROUGH.md) · [Live planner](https://backbone-what-if-planner.onrender.com)

You don't have to install anything to try the planner: the [live planner](https://backbone-what-if-planner.onrender.com) is the same application. Run it on your own computer when you want a private copy that keeps your saved work, or want to change the code. It then opens in your web browser at `http://127.0.0.1:8000`. That address means "this computer". Nobody else can see your copy, and nothing you do is sent anywhere.

There are two ways to run it. **Option A is the one to choose if you are not sure.** It was tested on macOS (Apple silicon), where the first start took about one minute. The same commands are expected to work on Linux and Windows.

| | Option A: Python only | Option B: Docker |
| --- | --- | --- |
| You install | uv (one small program) | Docker Desktop |
| Database | One file inside the project folder (SQLite) | A separate PostgreSQL database, like a production setup |
| First start | 1–3 minutes | Several minutes (builds images) |
| Good for | Trying the app | Seeing the production-style setup with a separate worker |

## Before you start: open a terminal

All the steps below type commands into a **terminal**, a window where you type a command and press **Enter**.

- **macOS:** press **Cmd + Space**, type `Terminal`, press **Enter**.
- **Windows:** click **Start**, type `PowerShell`, press **Enter**.
- **Linux:** press **Ctrl + Alt + T**, or open *Terminal* from your applications menu.

To paste a command into the terminal, use **Cmd + V** on macOS, **Ctrl + V** in Windows PowerShell, or **Ctrl + Shift + V** on most Linux terminals. Press **Enter** after each command.

## Option A: Python only (recommended)

You don't need to install Python yourself, Node.js or Docker. The tool uv downloads the right Python version for you, and the web interface is already built and included in the repository.

### Step 1. Install uv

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

### Step 2. Download the project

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

### Step 3. Start the planner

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

### Step 4. Open the planner in your browser

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in Chrome, Safari, Edge or Firefox. You should see the **Scenario workspace**:

![The Scenario workspace right after start-up: four summary numbers, the network map and the scenario controls](walkthrough/01-start-screen.png)

**Check that it worked.** The four boxes at the top should read:

| Box | Value | What it means |
| --- | --- | --- |
| Overloaded links | **3** | Three one-way connections go above their safe limit at some point in the next three years |
| Stranded demand | **0 Gbps** | No traffic is left without any route |
| Directional additions | **900 Gbps** | Total extra capacity recommended: 400 + 400 + 100 Gbps |
| Distinct outages | **33 / 39 named** | 39 failure tests ran. Six of them are duplicates that break exactly the same links (see [Failure tests](WALKTHROUGH.md#failure-tests-and-the-driving-case)), leaving 33 different outages |

If you see these numbers, the installation is complete. Continue with the [illustrated walkthrough](WALKTHROUGH.md), which goes through every page and flow step by step.

### Step 5. Stop, restart and reset

- **Stop:** click the terminal window running the planner and press **Ctrl + C** (also on macOS: Control, not Command).
- **Start again later:** open a terminal, go to the project folder, and run the Step 3 command again. It starts in a few seconds because everything is already installed. For example:
  ```bash
  cd ~/Projects/backbone-what-if-planner
  uv run --locked --no-dev --extra analytics uvicorn api.main:app --host 127.0.0.1 --port 8000
  ```
- **Your saved work** (branches and runs) is kept in `.state/planner.sqlite3` inside the project folder. Folders starting with a dot are hidden by default in Finder and File Explorer.
- **Start over from a clean slate:** stop the planner, delete the `.state` folder, and start it again.
- **Get the latest version** (if you used Git): stop the planner, run `git pull` in the project folder, then start it again.

## Option B: Docker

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

## If something goes wrong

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
