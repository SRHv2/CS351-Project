import os
from datetime import datetime, timedelta, timezone
import pandas as pd
import plotly.express as px
import requests
import streamlit as st

BASE = os.environ.get("GRIDSHIFT_API", "http://127.0.0.1:8000")
st.set_page_config(page_title="GridShift AI", page_icon="⚡", layout="wide")
st.sidebar.title("GridShift AI")
area = st.sidebar.radio("Workspace", ["Grid overview", "Energy scheduler", "ML laboratory", "MLOps monitoring"])
mode = st.sidebar.selectbox(
    "Observations",
    ["replay", "live"],
    format_func=lambda x: {"replay": "Historical replay", "live": "Request live data"}[x],
)
st.sidebar.caption("Great Britain · All times UTC")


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
        st.error(f"GridShift API: {msg}")
        if optional:
            return None
        st.stop()


def chart(fig):
    fig.update_layout(margin=dict(l=5, r=10, t=30, b=5), height=340)
    st.plotly_chart(fig, use_container_width=True)


def source(record):
    st.caption(record["source"] + " · " + record.get("origin", record.get("interval_end", "")))
    age = record.get("observation_age_hours", record.get("age_hours"))
    if age is not None:
        label = "Archive age" if record["source"] == "Historical replay" else "Observation age"
        st.caption(f"{label} · {age:g} hours")
    if record.get("fallback_reason"):
        st.warning("Showing historical replay. " + record["fallback_reason"])


if area == "Grid overview":
    st.title("Grid overview")
    g = api("/grid/current", {"mode": mode})
    source(g)
    cols = st.columns(3)
    cols[0].metric("Grid carbon intensity", f"{g['intensity']:.1f} gCO₂/kWh")
    cols[1].metric("Renewable generation", f"{g['renewable_share']:.1f}%")
    cols[2].metric("Observed hour ending", g["interval_end"][11:16] + " UTC")
    c1, c2 = st.columns([3, 2])
    with c1:
        st.subheader("Historical carbon intensity")
        # The archive is explicitly dated even when the user requests current conditions.
        params = {"hours": 168}
        if g["source"] == "Historical replay":
            params["end"] = g["interval_end"]
        frame = pd.DataFrame(api("/grid/history", params))
        chart(px.line(frame, x="start", y="intensity", labels={"start": "UTC", "intensity": "gCO₂/kWh"}))
    with c2:
        st.subheader("Generation mix")
        df = pd.DataFrame(g["mix"].items(), columns=["Fuel", "Share (%)"]).sort_values("Share (%)")
        chart(px.bar(df, x="Share (%)", y="Fuel", orientation="h"))
    if st.button("Fetch official national observations"):
        official = api("/grid/official", {"kind": "current"}, optional=True)
        if official is not None:
            st.json(official)
elif area == "Energy scheduler":
    st.title("Energy scheduler")
    fc = api("/forecast", {"mode": mode})
    source(fc)
    st.caption(fc["model"] + " · Trained project forecast · gCO₂/kWh")
    chart(px.line(pd.DataFrame(fc["intervals"]), x="start", y="intensity", markers=True))
    origin = datetime.fromisoformat(fc["origin"])
    first = 1 if fc["source"].startswith("Live") and origin < datetime.now(timezone.utc) else 0
    with st.form("workload"):
        a, b, c = st.columns(3)
        energy = a.number_input("Energy (kWh)", min_value=0.01, value=12.0)
        power = b.number_input("Power (kW)", min_value=0.01, value=4.0)
        cap = c.number_input("Maximum duration (hours)", min_value=0.01, max_value=24.0, value=24.0)
        window = st.slider("Allowed hours after forecast origin", min_value=first, max_value=24, value=(first, 24))
        submit = st.form_submit_button("Find lowest-carbon window", type="primary")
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
            choice = r["recommended"]
            baseline = r["earliest_feasible"]
            a, b = st.columns(2)
            a.metric("Estimated emissions", f"{choice['emissions_g']:,.2f} g CO₂")
            b.metric("Difference from earliest", f"{r['savings_g']:,.2f} g CO₂ lower")
            st.write(f"Recommended start {choice['start']} · Finish {choice['completion']}")
            st.write(
                f"Earliest feasible run {baseline['start']} to {baseline['completion']} · "
                f"{baseline['emissions_g']:,.2f} g CO₂"
            )
            st.subheader("Alternative windows")
            if r["alternatives"]:
                table = pd.DataFrame(r["alternatives"]).drop(columns="offset")
                st.dataframe(table.rename(columns={"emissions_g": "Estimated g CO₂"}), hide_index=True)
            else:
                st.caption("Only one window meets these constraints.")
            st.caption("Estimates use average grid intensity. Realized outcomes can be higher or lower.")
    with st.expander("Historical analogues"):
        if st.button("Find five similar training profiles"):
            st.dataframe(
                api(
                    "/recommend/analogs",
                    {"origin": fc["origin"]} if fc["source"] == "Historical replay" else {"mode": "live"},
                )
            )
    if st.button("Fetch separate official 24-hour forecast"):
        official = api("/grid/official", {"kind": "forecast"}, optional=True)
        if official is not None:
            st.json(official)
elif area == "ML laboratory":
    st.title("Machine learning laboratory")
    m = api("/metrics")
    part = st.selectbox(
        "Analysis",
        ["Model comparisons", "24-hour forecasts", "PCA and clusters", "Association rules", "Scheduling backtest"],
    )
    if part == "Model comparisons":
        task = st.radio("Task", ["classification", "regression"], horizontal=True)
        metric = "macro_f1" if task == "classification" else "mae"
        rows = [
            {"Model": r["algorithm"], **{k: r[k][metric] for k in ("train", "validation", "test")}}
            for r in m["experiments"]
            if r["task"] == task
        ]
        st.caption(
            "Macro F1 · higher is better" if task == "classification" else "MAE in gCO₂/kWh · lower is better"
        )
        st.dataframe(rows, hide_index=True)
        st.subheader("Training history and generalization")
        chart(
            px.line(
                pd.DataFrame(m["learning_curve"]), x="train_hours", y=["train_mae", "validation_mae"], markers=True
            )
        )
        st.caption(
            "Compare train and validation errors across sample sizes. Seasonal changes can also widen a gap."
        )
        if task == "classification":
            chosen = api("/models")["selected"][task]
            r = next(r for r in m["experiments"] if r["algorithm"] == chosen and r["task"] == task)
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
            st.dataframe(
                pd.Series(m["feature_importance"], name="Increase in test MAE after permutation").sort_values(
                    ascending=False
                )
            )
    elif part == "24-hour forecasts":
        rows = [
            {"Model": r["algorithm"], "Horizon": i + 1, "MAE": h["mae"]}
            for r in m["experiments"]
            if r["task"] == "forecast"
            for i, h in enumerate(r["horizons"])
        ]
        chart(px.line(pd.DataFrame(rows), x="Horizon", y="MAE", color="Model"))
    elif part == "PCA and clusters":
        p = api("/analytics/pca")
        c = api("/analytics/clusters")
        points = pd.DataFrame(p["sample"])
        points["cluster"] = points["cluster"].astype(str)
        chart(px.scatter(points, x="pc1", y="pc2", color="cluster", hover_data=["time"]))
        chart(
            px.line(
                x=list(range(1, len(p["cumulative"]) + 1)),
                y=p["cumulative"],
                labels={"x": "Components", "y": "Cumulative explained variance"},
            )
        )
        st.dataframe(c["candidates"])
        st.dataframe(
            [
                {"Cluster": r["cluster"], "Hours": r["hours"], "Mean carbon": r["mean_carbon"], **r["centroid"]}
                for r in c["profiles"]
            ]
        )
    elif part == "Association rules":
        st.caption("Training and held-out associations. Lift measures co-occurrence.")
        st.dataframe(pd.json_normalize(api("/analytics/associations")["rules"]), hide_index=True)
    else:
        st.caption("Held-out rolling origins · 12 kWh at 4 kW · actual intensity after scheduling")
        st.json(m["scheduling"])
else:
    st.title("MLOps monitoring")
    m = api("/monitoring", {"mode": mode})
    st.metric("Accepted version", m["release"]["version"])
    st.caption("Trained " + m["release"]["trained_at"])
    st.subheader("Data quality")
    st.dataframe(pd.DataFrame([m["quality"]]), hide_index=True)
    st.subheader("Distribution drift")
    st.caption(m["drift_period"] + " · PSI alert ≥ 0.25")
    st.dataframe(m["drift"], hide_index=True)
    st.subheader("Workflow and automated checks")
    st.json({"workflow": m["workflow"], "tests": m["tests"], "release_gates": m["release"]["checks"]})
