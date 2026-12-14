import os
from datetime import datetime, timedelta, timezone
import pandas as pd
import plotly.express as px
import requests
import streamlit as st

BASE = os.environ.get("GRIDSHIFT_API", "http://127.0.0.1:8000")
st.set_page_config(page_title="GridShift AI", page_icon="⚡", layout="wide")

PAGES = {
    "⚡ Schedule a job": "scheduler",
    "📊 Live grid": "overview",
    "🔬 Model insights": "lab",
    "🩺 System health": "health",
}
BLURB = {
    "scheduler": "Tell us about an electricity job and we'll find the cleanest time in the next 24 hours to run it.",
    "overview": "See how clean or dirty Great Britain's electricity is right now and over the past week.",
    "lab": "A look under the hood at the machine-learning models and how well they perform.",
    "health": "Is the system healthy? Data quality, model drift, and the last training run.",
}

st.sidebar.title("⚡ GridShift AI")
st.sidebar.caption("Carbon-aware scheduling for the GB electricity grid.")
choice = st.sidebar.radio("What do you want to do?", list(PAGES))
area = PAGES[choice]
st.sidebar.divider()
mode = st.sidebar.selectbox(
    "Data source",
    ["replay", "live"],
    format_func=lambda x: {"replay": "Demo data (recommended)", "live": "Live grid data"}[x],
    help=(
        "Demo data uses saved real readings shipped with the app — it always works and is best "
        "for a walkthrough. Live tries to fetch the newest readings from the national grid; it "
        "needs internet and quietly falls back to demo data if the grid can't be reached."
    ),
)
st.sidebar.caption("📍 Great Britain · 🕒 all times in UTC")


def api(route, params=None, body=None, optional=False):
    try:
        r = (
            requests.get(BASE + route, params=params, timeout=25)
            if body is None
            else requests.post(BASE + route, json=body, timeout=25)
        )
        r.raise_for_status()
        return r.json()
    except requests.RequestException as exc:
        msg = str(exc)
        if exc.response is not None:
            try:
                msg = exc.response.json().get("detail", msg)
            except ValueError:
                pass
        st.error(f"Couldn't reach the GridShift service: {msg}")
        if optional:
            return None
        st.stop()


def chart(fig):
    fig.update_layout(margin=dict(l=5, r=10, t=30, b=5), height=340)
    st.plotly_chart(fig, use_container_width=True)


def source(record):
    tag = "📼 Demo data" if record["source"] == "Historical replay" else "🛰️ Live grid data"
    st.caption(tag + " · as of " + record.get("origin", record.get("interval_end", "")) + " UTC")
    if record.get("fallback_reason"):
        st.warning("Live data wasn't available, so this is demo data instead. (" + record["fallback_reason"] + ")")


st.title(choice)
st.caption(BLURB[area])

# ---------------------------------------------------------------- Schedule a job
if area == "scheduler":
    st.info(
        "**How it works:** 1) describe your electricity job below → 2) the model forecasts the grid's "
        "carbon intensity for the next 24 hours → 3) we pick the start time that produces the least CO₂."
    )
    fc = api("/forecast", {"mode": mode})
    source(fc)
    with st.expander("What is this forecast?"):
        st.write(
            "The line below is our model's prediction of grid **carbon intensity** "
            "(grams of CO₂ per kWh of electricity) for each of the next 24 hours. Lower is cleaner. "
            "Running your job during a dip means the same work causes less pollution."
        )
    chart(
        px.line(
            pd.DataFrame(fc["intervals"]),
            x="start",
            y="intensity",
            markers=True,
            labels={"start": "Hour (UTC)", "intensity": "gCO₂/kWh (lower is cleaner)"},
        )
    )

    origin = datetime.fromisoformat(fc["origin"])
    first = 1 if fc["source"].startswith("Live") and origin < datetime.now(timezone.utc) else 0
    st.subheader("Describe your job")
    with st.form("workload"):
        a, b, c = st.columns(3)
        energy = a.number_input(
            "Energy needed (kWh)",
            min_value=0.01,
            value=12.0,
            help="Total electricity the job uses. Examples: a dishwasher ≈ 1.5, a tumble dryer ≈ 2.5, "
            "charging an electric car ≈ 40.",
        )
        power = b.number_input(
            "Power draw (kW)",
            min_value=0.01,
            value=4.0,
            help="How fast it pulls power. Energy ÷ Power = how many hours it runs. "
            "Example: 12 kWh at 4 kW runs for 3 hours.",
        )
        cap = c.number_input(
            "Max time per run (hours)",
            min_value=0.01,
            max_value=24.0,
            value=24.0,
            help="The longest a single run is allowed to take. Leave at 24 if it doesn't matter.",
        )
        window = st.slider(
            "When may it run? (hours from now)",
            min_value=first,
            max_value=24,
            value=(first, 24),
            help="The earliest and latest hours (counting from the forecast start) the job may run between.",
        )
        submit = st.form_submit_button("🔎 Find the cleanest time", type="primary")

    if submit:
        actual_mode = "replay" if fc["source"] == "Historical replay" else "live"
        body = dict(
            energy_kwh=energy,
            power_kw=power,
            max_duration=cap,
            mode=actual_mode,
            expected_forecast_origin=fc["origin"],
            earliest=(origin + timedelta(hours=window[0])).isoformat(),
            deadline=(origin + timedelta(hours=window[1])).isoformat(),
        )
        if actual_mode == "replay":
            body["origin"] = fc["origin"]
        r = api("/recommend/schedule", body=body, optional=True)
        if r is not None:
            choice_r = r["recommended"]
            baseline = r["earliest_feasible"]
            pct = 100 * r["savings_g"] / baseline["emissions_g"] if baseline["emissions_g"] else 0
            start_hhmm = choice_r["start"][11:16]
            st.success(
                f"✅ **Best time to start: {start_hhmm} UTC** "
                f"({choice_r['start'][:10]}). This is about **{pct:.0f}% less CO₂** than running it "
                f"as early as possible."
            )
            a, b = st.columns(2)
            a.metric("CO₂ if you run at the best time", f"{choice_r['emissions_g']:,.0f} g")
            b.metric("CO₂ saved vs. running now", f"{r['savings_g']:,.0f} g", f"-{pct:.0f}%")
            st.write(
                f"🏁 Runs from **{choice_r['start'][11:16]}** to **{choice_r['completion'][11:16]} UTC**. "
                f"The earliest you *could* run it ({baseline['start'][11:16]}) would emit "
                f"{baseline['emissions_g']:,.0f} g."
            )
            if r["alternatives"]:
                with st.expander("Other good start times"):
                    table = pd.DataFrame(r["alternatives"]).drop(columns="offset")
                    st.dataframe(
                        table.rename(columns={"emissions_g": "CO₂ (g)", "start": "Start", "completion": "Finish"}),
                        hide_index=True,
                    )
            st.caption(
                "ℹ️ Estimates assume average grid intensity during the run. Real-world emissions can differ."
            )

    with st.expander("🔁 Show me days in the past that looked similar"):
        st.caption("Finds five historical days whose grid conditions most resembled this forecast.")
        if st.button("Find similar past days"):
            st.dataframe(
                api(
                    "/recommend/analogs",
                    {"origin": fc["origin"]} if fc["source"] == "Historical replay" else {"mode": "live"},
                )
            )
    with st.expander("📑 Compare with the official national 24-hour forecast"):
        if st.button("Fetch official forecast"):
            official = api("/grid/official", {"kind": "forecast"}, optional=True)
            if official is not None:
                st.json(official)

# ---------------------------------------------------------------- Live grid
elif area == "overview":
    g = api("/grid/current", {"mode": mode})
    source(g)
    cols = st.columns(3)
    cols[0].metric(
        "Carbon intensity", f"{g['intensity']:.0f} gCO₂/kWh", help="Grams of CO₂ per unit of electricity. Lower = cleaner."
    )
    cols[1].metric("From renewables", f"{g['renewable_share']:.0f}%", help="Share of generation from wind, solar, hydro.")
    cols[2].metric("Hour ending", g["interval_end"][11:16] + " UTC")
    rating = "🟢 clean" if g["intensity"] < 150 else ("🟡 moderate" if g["intensity"] < 300 else "🔴 dirty")
    st.caption(f"Right now the grid is **{rating}**.")
    c1, c2 = st.columns([3, 2])
    with c1:
        st.subheader("Carbon intensity, past 7 days")
        st.caption("How clean the electricity has been, hour by hour. Dips are the good times to use power.")
        params = {"hours": 168}
        if g["source"] == "Historical replay":
            params["end"] = g["interval_end"]
        frame = pd.DataFrame(api("/grid/history", params))
        chart(px.line(frame, x="start", y="intensity", labels={"start": "UTC", "intensity": "gCO₂/kWh"}))
    with c2:
        st.subheader("Where the power comes from")
        st.caption("Share of each fuel type in the current generation mix.")
        df = pd.DataFrame(g["mix"].items(), columns=["Fuel", "Share (%)"]).sort_values("Share (%)")
        chart(px.bar(df, x="Share (%)", y="Fuel", orientation="h"))
    with st.expander("📑 Compare with official national observations"):
        if st.button("Fetch official current reading"):
            official = api("/grid/official", {"kind": "current"}, optional=True)
            if official is not None:
                st.json(official)

# ---------------------------------------------------------------- Model insights
elif area == "lab":
    m = api("/metrics")
    st.info(
        "This page opens up the machine-learning side of GridShift. Pick a view from the dropdown. "
        "Unless a view says otherwise, every score here is measured on a **test set the model never saw "
        "while training**, so it reflects real-world performance rather than memorising the answers."
    )
    part = st.selectbox(
        "What would you like to look at?",
        [
            "Model comparisons",
            "Walk-forward (test year)",
            "24-hour forecasts",
            "PCA and clusters",
            "Association rules",
            "Scheduling backtest",
        ],
    )
    if part == "Walk-forward (test year)":
        wf = m.get("walk_forward")
        if not wf or "classification" not in wf:
            st.info(
                "No walk-forward results in this model version yet. They appear after the next "
                "training run (the daily job, or `python -m src.pipeline`)."
            )
        else:
            st.caption(
                f"We replay the whole final test year ({wf.get('test_days', '?')} days), refitting the "
                "chosen models each day on only the data available up to that day, then scoring what they "
                "predicted. Broken down by season because the GB grid behaves very differently in winter vs summer."
            )
            seasons = [s for s in ("overall", "winter", "summer") if s in wf.get("regression", {})]
            rows = []
            for s in seasons:
                rows.append(
                    {
                        "Season": s.title(),
                        "Classification macro-F1": round(wf["classification"].get(s, {}).get("macro_f1", float("nan")), 3),
                        "Next-hour MAE": round(wf["regression"].get(s, {}).get("mae", float("nan")), 2),
                        "24h forecast MAE": round(wf["forecast"].get(s, {}).get("mae", float("nan")), 2),
                    }
                )
            st.dataframe(rows, hide_index=True)
            st.caption("MAE is the average error in gCO₂/kWh (lower is better); macro-F1 is 0–1 (higher is better).")
            if wf.get("forecast_by_horizon"):
                st.subheader("Forecast error by how far ahead")
                hz = pd.DataFrame(
                    {"Hours ahead": range(1, len(wf["forecast_by_horizon"]) + 1), "MAE": wf["forecast_by_horizon"]}
                )
                chart(px.line(hz, x="Hours ahead", y="MAE", markers=True))
            if wf.get("scheduler"):
                st.subheader("Scheduler performance across the test year")
                st.caption(
                    "Representative 2–4 hour jobs in 7h and 24h windows on every test day, vs. running immediately "
                    "and vs. the perfect (oracle) choice. Column meanings: **Jobs** = how many job scenarios were "
                    "replayed that season; **Avg CO₂ saved** = grams saved versus starting straight away (higher is "
                    "better); **Avg regret vs oracle** = grams more than the perfect-hindsight slot would have used "
                    "(0 = it found the best slot every time, lower is better); **Worse than immediate** = the number "
                    "of jobs where waiting actually turned out worse than just running now."
                )
                st.dataframe(
                    [
                        {
                            "Season": s.title(),
                            "Jobs": wf["scheduler"][s]["jobs"],
                            "Avg CO₂ saved (g)": round(wf["scheduler"][s]["mean_savings_g"], 1),
                            "Avg regret vs oracle (g)": round(wf["scheduler"][s]["mean_regret_g"], 1),
                            "Worse than immediate": wf["scheduler"][s]["worse_than_immediate"],
                        }
                        for s in seasons
                        if s in wf["scheduler"]
                    ],
                    hide_index=True,
                )
    elif part == "Model comparisons":
        st.markdown(
            "**What this shows.** Each row is one model attempting the same task. We always include a few "
            "deliberately dumb **baselines** (for example *always guess the most common band*, or *assume next "
            "hour equals this hour*) — a model earns its place only by beating them. The three number columns are "
            "the score on the **training**, **validation** and **test** sets:"
        )
        st.markdown(
            "- **Training** — data the model learned from (a high score here alone proves nothing).\n"
            "- **Validation** — held-out data used to *pick* the winning model.\n"
            "- **Test** — data untouched until the very end; **this is the honest score.**"
        )
        task = st.radio("Task", ["classification", "regression"], horizontal=True)
        metric = "macro_f1" if task == "classification" else "mae"
        rows = [
            {"Model": r["algorithm"], **{k: r[k][metric] for k in ("train", "validation", "test")}}
            for r in m["experiments"]
            if r["task"] == task
        ]
        st.caption(
            "📈 **Macro F1** grades how well each carbon band (Low / Medium / High) is identified, averaged across "
            "the three. It runs 0 to 1 — higher is better, 1.0 is perfect."
            if task == "classification"
            else "📉 **MAE** (mean absolute error) is how far off the prediction is on average, in gCO₂/kWh. "
            "Lower is better; 0 would be flawless."
        )
        st.dataframe(rows, hide_index=True)
        st.subheader("Does it generalise?")
        st.caption(
            "As the model is given more training data (x-axis), this tracks its error on data it trained on vs. "
            "held-out validation data. Both lines falling and staying close together means it's learning the real "
            "pattern; a wide gap between them would be a warning sign of overfitting (memorising the training data)."
        )
        chart(
            px.line(
                pd.DataFrame(m["learning_curve"]), x="train_hours", y=["train_mae", "validation_mae"], markers=True
            )
        )
        if task == "classification":
            chosen = api("/models")["selected"][task]
            r = next(r for r in m["experiments"] if r["algorithm"] == chosen and r["task"] == task)
            st.caption(
                "**Per-class scores** break accuracy down for each carbon band on its own. *Precision* = when the "
                "model says a band, how often it's right; *recall* = of the hours that truly were that band, how many "
                "it caught; *f1* combines the two. The *support* column is how many test hours were actually in each band."
            )
            st.dataframe(pd.DataFrame(r["test"]["per_class"]).T)
            st.caption(
                "The **confusion matrix** counts predictions: each row is what actually happened, each column is what "
                "the model guessed. The diagonal (top-left → bottom-right) is correct calls; every off-diagonal cell is "
                "a mistake (e.g. the model said Medium when it was really High)."
            )
            chart(
                px.imshow(
                    r["test"]["confusion"],
                    x=["Low", "Medium", "High"],
                    y=["Low", "Medium", "High"],
                    text_auto=True,
                    labels={"x": "Predicted", "y": "Observed"},
                )
            )
        else:
            st.caption(
                "**Feature importance.** We shuffle each input one at a time and measure how much the test error grows "
                "as a result — the bigger the jump, the more the model leans on that feature. The top of the list is "
                "what the predictions depend on most."
            )
            st.dataframe(
                pd.Series(m["feature_importance"], name="Increase in test error when removed").sort_values(
                    ascending=False
                )
            )
    elif part == "24-hour forecasts":
        st.caption(
            "Each line is one forecasting model. The x-axis is how far ahead it is predicting (1 to 24 hours from "
            "now) and the y-axis is its error (MAE, in gCO₂/kWh). Lines climb to the right because forecasting gets "
            "harder the further out you go — one hour ahead is easy, a full day ahead is much harder. The lowest "
            "line is the strongest model."
        )
        rows = [
            {"Model": r["algorithm"], "Hours ahead": i + 1, "Error (MAE)": h["mae"]}
            for r in m["experiments"]
            if r["task"] == "forecast"
            for i, h in enumerate(r["horizons"])
        ]
        chart(px.line(pd.DataFrame(rows), x="Hours ahead", y="Error (MAE)", color="Model"))
    elif part == "PCA and clusters":
        st.caption(
            "Two 'unsupervised' views — they find structure in the data without being told any answers. **PCA** "
            "(Principal Component Analysis) squeezes all the grid features down to a handful of combined axes so the "
            "data can be plotted and compressed. **Clustering** then groups hours that had similar grid conditions."
        )
        p = api("/analytics/pca")
        c = api("/analytics/clusters")
        points = pd.DataFrame(p["sample"])
        points["cluster"] = points["cluster"].astype(str)
        st.write("**Each dot is one hour**, placed by its two main PCA axes and coloured by the cluster it was put in:")
        st.caption(
            "Dots sitting close together had similar grid conditions. Clear colour groupings mean the clustering "
            "found genuinely distinct types of hour (e.g. windy-and-clean vs. still-and-dirty)."
        )
        chart(px.scatter(points, x="pc1", y="pc2", color="cluster", hover_data=["time"]))
        st.write("**How much of the data's variation the first few PCA components capture (running total):**")
        st.caption(
            "Each component captures some of the variation in the data; this is the cumulative share. If the first "
            "3 components reach ~0.9, those 3 numbers alone preserve about 90% of the information in all the features "
            "— that's the dimensionality reduction paying off."
        )
        chart(
            px.line(
                x=list(range(1, len(p["cumulative"]) + 1)),
                y=p["cumulative"],
                labels={"x": "Number of components", "y": "Share of information kept"},
            )
        )
        st.write("**Choosing how many clusters:**")
        st.caption(
            "We tried several values of k (number of clusters) and scored each with a *silhouette* score — higher "
            "means tidier, better-separated groups. The best-scoring k was chosen automatically."
        )
        st.dataframe(c["candidates"])
        st.write("**The groups it settled on:**")
        st.caption(
            "Each row is a cluster: how many **Hours** fell into it, its average **Mean carbon**, and the 'centroid' "
            "columns — the typical value of each feature for that group (its fingerprint)."
        )
        st.dataframe(
            [
                {"Cluster": r["cluster"], "Hours": r["hours"], "Mean carbon": r["mean_carbon"], **r["centroid"]}
                for r in c["profiles"]
            ]
        )
    elif part == "Association rules":
        st.caption(
            "Market-basket style patterns mined from the data: *when the **antecedent** condition holds, the "
            "**consequent** usually holds too*. The columns: **support** = how often that combination shows up at "
            "all; **confidence** = when the antecedent is true, how often the consequent follows; **lift** = how much "
            "more often they co-occur than if they were unrelated — **lift > 1 signals a real association**, and the "
            "higher it is, the stronger the link."
        )
        st.dataframe(pd.json_normalize(api("/analytics/associations")["rules"]), hide_index=True)
    else:
        st.caption(
            "The scheduler's past decisions replayed over many historical days (a 12 kWh job at 4 kW), to check it "
            "actually makes good calls. Key fields: **regret** is the extra gCO₂ it caused versus the perfect "
            "hindsight slot (0 = it nailed the best time), and the emissions figures compare its choice against simply "
            "running immediately. Lower regret and bigger savings are better."
        )
        st.json(m["scheduling"])

# ---------------------------------------------------------------- System health
else:
    m = api("/monitoring", {"mode": mode})
    st.info(
        "An operations check on the live system: which model is serving right now, whether it passed its safety "
        "gates, whether the data underneath it is clean, and whether recent grid conditions still look like what "
        "the model was trained on. Green everywhere means it's safe to trust."
    )
    c1, c2 = st.columns(2)
    c1.metric(
        "Model in use",
        m["release"]["version"],
        help="The version currently serving predictions. The name is the training timestamp plus a short unique id; "
        "a new one appears automatically after each daily retrain.",
    )
    c2.metric(
        "Last trained",
        m["release"]["trained_at"][:16].replace("T", " ") + " UTC",
        help="When this model was built. It should be recent — the system retrains daily on the newest grid data.",
    )

    gates = m["release"]["checks"]
    if gates and all(gates.values()):
        st.success(f"🟢 All {len(gates)} release safety checks passed for the model in use.")
    else:
        st.error("🔴 Some release checks did not pass.")
    st.caption(
        "Before a freshly trained model is allowed to go live it must pass **every** automatic release gate — for "
        "example: it beats the simple baselines, it doesn't score worse than the model it would replace, it shows no "
        "sign of data leakage, and its input data isn't drifting. If any single gate fails, the new model is rejected "
        "and the previous one keeps serving. So a green result here means the live model cleared all of them."
    )

    st.subheader("Data quality")
    st.caption(
        "An automatic audit of the raw NESO readings this model was trained on. Each number is a count of rows that "
        "had a particular problem — duplicates, missing hours, values outside sensible ranges — and were cleaned out "
        "or quarantined before training. **Zeros or small numbers are good**; a sudden spike would hint the data "
        "source changed and is worth investigating."
    )
    st.dataframe(pd.DataFrame([m["quality"]]), hide_index=True)

    st.subheader("Model drift")
    st.caption(
        "'Drift' means recent grid behaviour has moved away from the data the model learned from — the further it "
        "drifts, the less reliable the predictions become. We measure it for each input feature using a **PSI** "
        "(Population Stability Index) score: roughly, how different the recent distribution is from the training one. "
        "A feature is flagged once its PSI reaches 0.25."
    )
    alerts = [d for d in m["drift"] if d.get("alert")]
    if alerts:
        st.warning(
            f"🟡 {len(alerts)} of {len(m['drift'])} features look different from training data "
            f"({', '.join(d['feature'] for d in alerts)}). This is monitored and gated before any model goes live."
        )
    else:
        st.success("🟢 Recent data looks like the data the model was trained on.")
    st.caption(
        m["drift_period"] + ". Each row below is one input feature with its PSI score; the **alert** column is true "
        "only when that feature crossed the 0.25 threshold."
    )
    st.dataframe(m["drift"], hide_index=True)

    with st.expander("Last training run & automated checks (technical)"):
        st.json({"workflow": m["workflow"], "tests": m["tests"], "release_gates": gates})
