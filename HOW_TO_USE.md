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

On the **left sidebar** there's a **Workspace** menu (4 pages) and an
**Observations** dropdown.

**Observations dropdown (top-left):**
- **Historical replay** (default) — uses saved real data from the end of 2025.
  Everything works offline. **Use this for your demo.**
- **Request live data** — tries to fetch fresh data from the internet. May fail
  (the grid provider isn't always reachable); if it does, the app clearly says
  so and falls back to replay. Don't rely on this for the demo.

### Page 1 — Grid overview
The "what's happening on the grid" page. Shows historical carbon intensity over
time and the generation mix (how much came from gas, wind, nuclear, etc.).
Button: *Fetch official national observations* pulls the real UK provider's
numbers for comparison.

### Page 2 — Energy scheduler ⭐ (the main feature)
This is the headline demo. You describe a job and it finds the greenest time.
1. Fill the form: **Energy (kWh)**, **Power (kW)**, and the **allowed hours**
   slider.
2. Click **Find lowest-carbon window**.
3. It shows the recommended start time, the estimated emissions, and how much
   you'd save vs starting immediately. It also lists **alternative windows**.

**Demo values that give a known-good result:** Energy **12**, Power **4**, full
window → it recommends **02:00–05:00 UTC**, ~**1585 g**, about **25 g** cleaner
than starting at midnight.

Also here: *Find five similar training profiles* (shows past days that looked
like this one) and *Fetch separate official 24-hour forecast*.

### Page 3 — ML laboratory
The "show the data science" page. A dropdown picks what to look at:
- **Model comparisons** — how each model scored vs simple baselines (pick
  classification or regression).
- **24-hour forecasts** — forecast accuracy by how far ahead it predicts.
- **PCA and clusters** — groups of similar grid conditions (dimensionality
  reduction + clustering).
- **Association rules** — simple "when X, usually Y" patterns in the data.
- At the bottom: the **scheduler backtest** (how good its past decisions were).

### Page 4 — MLOps monitoring
The "is the system healthy?" page. Three parts:
- **Data quality** — counts of missing/duplicate/bad rows.
- **Distribution drift** — whether recent data looks different from the training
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
- **Real NESO training (`train.yml`)** — retrains the model. Runs weekly, when
  training code changes, or when you click **Run workflow**. It uploads the new
  model as a downloadable artifact (a human reviews it before it goes live).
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
- **"Request live data" fails:** expected if offline or the provider is down —
  switch the Observations dropdown back to **Historical replay**.
- **Command not found / import errors:** make sure you're in the `GridShift-AI`
  folder and using `.venv-linux/bin/python` (not plain `python`).

---

## 7. Two-minute viva demo (do it in this order)

1. **Grid overview** — "here's the real GB grid data."
2. **Energy scheduler** — enter 12 kWh / 4 kW → *Find lowest-carbon window* →
   point at 02:00–05:00 UTC and the saving. This is the whole point of the app.
3. **ML laboratory** — flip through Model comparisons, PCA/clusters, Association
   rules → "here are the seven ML tasks."
4. **MLOps monitoring** — "data quality, drift monitoring, and the last
   training run's status."
5. **http://127.0.0.1:8000/docs** — "and it's all a real API you can call."

For the deeper "how the code works" and the hard viva questions, see
`docs/viva_guide.md` and the standalone *Code Guide and Viva Prep* PDF.
