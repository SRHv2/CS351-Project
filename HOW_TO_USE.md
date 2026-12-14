# How to use GridShift AI (plain-English guide)

This is the "I just want to run it and click around" guide. No jargon assumed.

## What this thing actually is

GridShift looks at Great Britain's electricity grid and answers one question:
**"Given a job that needs some energy by some deadline, when is the cleanest
(lowest-carbon) time to run it?"** It also forecasts how dirty the grid will be
over the next 24 hours and shows some data analysis.

It's made of **two programs you run at the same time**:

1. **The API** (the "brain") — does the predictions. You don't click it; other
   programs talk to it. It lives at `http://127.0.0.1:8000`.
2. **The dashboard** (the "website") — the thing you actually click. It asks the
   brain for answers and draws charts. It lives at `http://127.0.0.1:8501`.

"127.0.0.1" just means "this computer." These only run on your machine.

---

## 1. Start it (Linux)

Open a terminal in the project folder (`GridShift-AI`). Run these **two
commands in two separate terminals** (the first one keeps running — that's
normal, leave it open):

**Terminal 1 — the API (brain):**
```bash
PYTHONPATH="$PWD" .venv-linux/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```
Wait until it says `Application startup complete`.

**Terminal 2 — the dashboard (website):**
```bash
PYTHONPATH="$PWD" GRIDSHIFT_API="http://127.0.0.1:8000" .venv-linux/bin/python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

Then open **http://127.0.0.1:8501** in your browser. That's the app.

> `GRIDSHIFT_API=...` just tells the dashboard where the brain is. If you skip
> it, the dashboard can't reach the API and charts won't load.

### Stop it
Press `Ctrl+C` in each terminal, or from any terminal:
```bash
pkill -f "uvicorn api.main"; pkill -f "streamlit run dashboard/app.py"
```

---

## 2. The dashboard — what each page does

On the **left sidebar** there's a **"What do you want to do?"** menu (4 pages)
and a **Data source** dropdown.

**Data source dropdown:**
- **Demo data (recommended, default)** — uses saved real readings shipped with
  the app. Works offline. **Use this for your demo.**
- **Live grid data** — tries to fetch the newest readings from the internet. May
  fail (the grid provider isn't always reachable); if it does, the app clearly
  says so and falls back to demo data. Don't rely on this for the demo.

### Page 1 — ⚡ Schedule a job (the main feature, and the default page)
This is the headline demo. You describe a job and it finds the greenest time.
1. Fill the form: **Energy needed (kWh)**, **Power draw (kW)**, and the **"when
   may it run?"** slider. (Each field has a "?" with examples.)
2. Click **Find the cleanest time**.
3. It shows a plain headline — the best start time and roughly **what % CO₂ you
   save** vs. running as early as possible — plus the emissions numbers and
   other good start times.

**Demo values to try:** Energy **12**, Power **4**, full window. It recommends a
specific low-carbon window and shows the % saved. (The exact time and numbers
change as the model retrains on fresh data each day — that's expected.)

Also here (in expanders): *similar past days* and the *official 24-hour
forecast* for comparison.

### Page 2 — 📊 Live grid
The "what's happening on the grid" page. Shows a rating (🟢/🟡/🔴), carbon
intensity over the past 7 days, and the generation mix (gas, wind, nuclear…).

### Page 3 — 🔬 Model insights
The "show the data science" page. A dropdown picks what to look at:
- **Model comparisons** — how each model scored vs simple baselines (pick
  classification or regression).
- **Walk-forward (test year)** — the rigorous test: it replays the whole final
  year day-by-day, refitting as it goes, and reports accuracy overall and split
  by winter/summer, plus how well the scheduler did across the year.
- **24-hour forecasts** — forecast accuracy by how far ahead it predicts.
- **PCA and clusters** — groups of similar grid conditions (dimensionality
  reduction + clustering).
- **Association rules** — simple "when X, usually Y" patterns in the data.
- **Scheduling backtest** — how good its past decisions were.

### Page 4 — 🩺 System health
The "is the system healthy?" page, with 🟢/🟡/🔴 status. Three parts:
- **Data quality** — counts of missing/duplicate/bad rows.
- **Model drift** — whether recent data looks different from the training
  data. Shows a per-feature table (PSI; a value ≥ 0.25 is flagged). *Note: this
  panel is meant to be a bit noisy — it's a monitor, not a pass/fail gate.*
- **Workflow and automated checks** — last training run status and test results.

---

## 3. The API and `/docs`

Open **http://127.0.0.1:8000/docs** — this is **Swagger**, an auto-generated
page that lists every API endpoint with a **"Try it out"** button, so you can
test the brain directly without writing code.

Useful endpoints to show:
- `GET /health` — is the brain up? (returns the model version)
- `GET /models` — what features and categories the model uses
- `POST /recommend/schedule` — the scheduler (same as dashboard Page 2)
- `GET /forecast` — the 24-hour prediction
- `POST /predict/batch` — upload a CSV file to get predictions for many rows
- `GET /monitoring` — the drift/health data (same as Page 4)

To try one in `/docs`: click the endpoint → **Try it out** → fill the body →
**Execute** → read the response below.

---

## 4. Checks, training, and the pipeline (terminal)

Run these from the project folder (prefix each with `PYTHONPATH="$PWD"`):

```bash
# run the 43 automated tests
PYTHONPATH="$PWD" .venv-linux/bin/python -m pytest -q

# quick end-to-end sanity check (reproduces the 12 kWh schedule)
PYTHONPATH="$PWD" .venv-linux/bin/python -m scripts.smoke_test

# the full Prefect training workflow (downloads data, trains, gates, saves)
PYTHONPATH="$PWD" .venv-linux/bin/python -m flows.training_flow

# verify the workflow handles success AND a controlled failure (safe sandbox)
PYTHONPATH="$PWD" .venv-linux/bin/python -m scripts.verify_prefect
```

**What "training" does:** reads the data → builds features → trains the models →
runs **acceptance gates** (it refuses to publish a worse or badly-drifted model)
→ saves a new timestamped version. The app always serves the last **accepted**
version, so a bad run can't break the live model.

---

## 5. GitHub Actions (the automation) — what the tabs mean

On GitHub, the **Actions** tab shows automated runs. There are three:

- **Checks (`ci.yml`)** — runs automatically on every push. Lints the code,
  runs the 43 tests, builds the Docker containers and health-checks them. A
  green tick = everything still works.
- **Real NESO training (`train.yml`)** — retrains the model. Runs **every day**,
  when training code changes, or when you click **Run workflow**. It downloads
  the latest grid data, retrains, and — only if the quality gates pass — saves
  the new model, commits it back to the repo, and emails you. A bad retrain is
  rejected and the old model keeps running. Any running app picks up a new model
  within ~15 seconds, no restart needed.
- **Publish and deploy (`cd.yml`)** — click **Run workflow** to build the
  Docker image, push it to GitHub's registry, then **deploy and health-check
  it** on GitHub's runners and record how long the deploy took.

**To run one manually:** Actions tab → pick the workflow on the left → **Run
workflow** button (top right) → confirm.

**Jargon, once:** *CI/CD* = automatically test (CI) and ship (CD) your code.
*Docker image* = your whole app packed into one box that runs the same
everywhere. *Artifact* = a file a workflow produces for you to download.

---

## 6. If something breaks

- **Dashboard charts are blank / errors:** the API (Terminal 1) isn't running or
  wasn't ready yet. Check `http://127.0.0.1:8000/health` returns `ready`.
- **"Address already in use" / port busy:** something's already on 8000 or 8501.
  Stop it: `pkill -f "uvicorn api.main"; pkill -f "streamlit run dashboard/app.py"`
  then start again.
- **"Live grid data" fails:** expected if offline or the provider is down —
  switch the Data source dropdown back to **Demo data**.
- **Command not found / import errors:** make sure you're in the `GridShift-AI`
  folder and using `.venv-linux/bin/python` (not plain `python`).

---

## 7. Two-minute viva demo (do it in this order)

1. **⚡ Schedule a job** (the landing page) — enter 12 kWh / 4 kW → *Find the
   cleanest time* → read the headline (best start time + % CO₂ saved). This is
   the whole point of the app.
2. **📊 Live grid** — "here's the real GB grid data right now and over the week."
3. **🔬 Model insights** — flip through Model comparisons, PCA/clusters,
   Association rules → "here are the seven ML tasks."
4. **🩺 System health** — "data quality, drift monitoring, and the last training
   run's status — and it retrains itself daily."
5. **http://127.0.0.1:8000/docs** — "and it's all a real API you can call."

For the deeper "how the code works" and the hard viva questions, see
`docs/viva_guide.md` and the standalone *Code Guide and Viva Prep* PDF.
