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
                    "and vs. the perfect (oracle) choice."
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
        st.caption("How our chosen models score against simple baselines, on data they were never trained on.")
        task = st.radio("Task", ["classification", "regression"], horizontal=True)
        metric = "macro_f1" if task == "classification" else "mae"
        rows = [
            {"Model": r["algorithm"], **{k: r[k][metric] for k in ("train", "validation", "test")}}
            for r in m["experiments"]
            if r["task"] == task
        ]
        st.caption(
            "📈 Macro F1 — higher is better (1.0 is perfect)."
            if task == "classification"
            else "📉 MAE (average error in gCO₂/kWh) — lower is better."
        )
        st.dataframe(rows, hide_index=True)
        st.subheader("Does it generalise?")
        st.caption("Training vs. validation error as the model sees more data. A small gap means it isn't overfitting.")
        chart(
            px.line(
                pd.DataFrame(m["learning_curve"]), x="train_hours", y=["train_mae", "validation_mae"], markers=True
            )
        )
        if task == "classification":
            chosen = api("/models")["selected"][task]
            r = next(r for r in m["experiments"] if r["algorithm"] == chosen and r["task"] == task)
            st.caption("Per-class scores, then a confusion matrix (observed vs. predicted) for Low / Medium / High.")
            st.dataframe(pd.DataFrame(r["test"]["per_class"]).T)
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
            st.caption("Which inputs matter most: how much the error grows when each feature is shuffled.")
            st.dataframe(
                pd.Series(m["feature_importance"], name="Increase in test error when removed").sort_values(
                    ascending=False
                )
            )
    elif part == "24-hour forecasts":
        st.caption("Forecast error at each hour ahead. Predicting 1 hour out is easier than 24 hours out.")
        rows = [
            {"Model": r["algorithm"], "Hours ahead": i + 1, "Error (MAE)": h["mae"]}
            for r in m["experiments"]
            if r["task"] == "forecast"
            for i, h in enumerate(r["horizons"])
        ]
        chart(px.line(pd.DataFrame(rows), x="Hours ahead", y="Error (MAE)", color="Model"))
    elif part == "PCA and clusters":
        st.caption(
            "Unsupervised views of the data: PCA squashes many features into 2 dimensions, and clustering "
            "groups hours with similar grid conditions."
        )
        p = api("/analytics/pca")
        c = api("/analytics/clusters")
        points = pd.DataFrame(p["sample"])
        points["cluster"] = points["cluster"].astype(str)
        st.write("**Each dot is an hour**, coloured by the group it falls into:")
        chart(px.scatter(points, x="pc1", y="pc2", color="cluster", hover_data=["time"]))
        st.write("**How much information the first few PCA components keep:**")
        chart(
            px.line(
                x=list(range(1, len(p["cumulative"]) + 1)),
                y=p["cumulative"],
                labels={"x": "Number of components", "y": "Share of information kept"},
            )
        )
        st.write("**The groups the model found:**")
        st.dataframe(c["candidates"])
        st.dataframe(
            [
                {"Cluster": r["cluster"], "Hours": r["hours"], "Mean carbon": r["mean_carbon"], **r["centroid"]}
                for r in c["profiles"]
            ]
        )
    elif part == "Association rules":
        st.caption(
            "Simple 'when X happens, Y usually happens too' patterns mined from the data. "
            "Lift > 1 means the two occur together more often than by chance."
        )
        st.dataframe(pd.json_normalize(api("/analytics/associations")["rules"]), hide_index=True)
    else:
        st.caption(
            "How good the scheduler's past decisions were, replayed over many historical days "
            "(a 12 kWh job at 4 kW). 'Regret' is how much extra CO₂ it caused vs. the perfect choice."
        )
        st.json(m["scheduling"])

# ---------------------------------------------------------------- System health
else:
    m = api("/monitoring", {"mode": mode})
    c1, c2 = st.columns(2)
    c1.metric("Model in use", m["release"]["version"])
    c2.metric("Last trained", m["release"]["trained_at"][:16].replace("T", " ") + " UTC")

    gates = m["release"]["checks"]
    if gates and all(gates.values()):
        st.success(f"🟢 All {len(gates)} release safety checks passed for the model in use.")
    else:
        st.error("🔴 Some release checks did not pass.")

    st.subheader("Data quality")
    st.caption("Basic sanity checks on the raw data the model was trained on. Zeros/low numbers are good.")
    st.dataframe(pd.DataFrame([m["quality"]]), hide_index=True)

    st.subheader("Model drift")
    alerts = [d for d in m["drift"] if d.get("alert")]
    if alerts:
        st.warning(
            f"🟡 {len(alerts)} of {len(m['drift'])} features look different from training data "
            f"({', '.join(d['feature'] for d in alerts)}). This is monitored and gated before any model goes live."
        )
    else:
        st.success("🟢 Recent data looks like the data the model was trained on.")
    st.caption(m["drift_period"] + " · a feature is flagged when its PSI score is 0.25 or higher.")
    st.dataframe(m["drift"], hide_index=True)

    with st.expander("Last training run & automated checks (technical)"):
        st.json({"workflow": m["workflow"], "tests": m["tests"], "release_gates": gates})
