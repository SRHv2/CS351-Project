import argparse
import logging
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from prefect import flow, task
from prefect.cache_policies import NO_CACHE
from prefect.runtime import flow_run
from src import pipeline as p
from src.config import RAW
from src.data import acquire, is_transient_download_error, read_source

log = logging.getLogger("gridshift.flow")


# Data arrays stay in-process. Persisted task results are unnecessary for this local workflow.
def stage(name, fn, **kwargs):
    return task(name=name, cache_policy=NO_CACHE, persist_result=False, **kwargs)(fn)


def retry_acquisition(task, task_run, state):
    try:
        state.result()
    except Exception as exc:
        return is_transient_download_error(exc)
    return False


ingest = stage(
    "Acquire real NESO snapshot",
    acquire,
    retries=2,
    retry_delay_seconds=10,
    retry_condition_fn=retry_acquisition,
)
validate = stage("Validate source and audit half-hours", read_source)
prepare = stage("Prepare hourly grid", p.preprocess)
features = stage("Build past-only features and temporal partitions", p.engineering)
train = stage("Fit classification, regression and forecast candidates", p.fit_models)
evaluate = stage("Score frozen candidates and backtest schedules", p.evaluate)
explore = stage("Fit PCA, clusters and association rules", p.analyses)
check = stage("Evaluate acceptance criteria", p.compute_checks)
version = stage("Write versioned artifacts", p.write_version)
reports = stage("Generate evaluation figures", p.report)
release = stage("Promote accepted version", p.finish)


def send_email(subject, body):
    """Send a notification email over SMTP (e.g. Gmail). Returns False when no
    credentials are configured, so the flow runs fine without notifications set up."""
    user = os.environ.get("EMAIL_USER")
    password = os.environ.get("EMAIL_PASSWORD")
    if not (user and password):
        return False
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "587"))
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = user
    message["To"] = os.environ.get("EMAIL_TO", user)
    message.set_content(body)
    with smtplib.SMTP(host, port, timeout=15) as server:
        server.starttls()
        server.login(user, password)
        server.send_message(message)
    return True


def notify(state, message):
    p.status(state, "Prefect", message, flow_run_id=flow_run.id)
    log.info("%s: %s", state, message)
    if state == "running":
        return
    try:
        if send_email(f"GridShift training {state}", message[:1500]):
            log.info("Notification email sent (%s)", state)
    except (OSError, smtplib.SMTPException) as exc:
        log.warning("Email notification failed (%s); workflow status recorded locally", type(exc).__name__)


@flow(name="gridshift-training", persist_result=False)
def training_flow(path: str = str(RAW), refresh: bool = False):
    notify("running", "Starting real-data workflow")
    try:
        parsed = validate(ingest(Path(path), refresh))
        prepared = prepare(parsed)
        ds = features(prepared)
        candidates = train(*ds)
        results = evaluate(*ds, candidates)
        analysis = explore(prepared, candidates[2])
        checks = check(results, ds, parsed[2], analysis)
        candidate = version(parsed, ds, results, analysis, checks)
        name = release(reports(parsed, results, analysis, candidate))
    except Exception as exc:
        notify("failure", type(exc).__name__ + ": " + str(exc)[:180] if not refresh else type(exc).__name__)
        raise
    notify("success", name)
    return name


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", default=str(RAW), help="Path to the raw NESO CSV")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    if args.serve:
        training_flow.serve(
            name="weekly-gridshift",
            cron="0 3 * * 0",
            parameters={"path": args.path, "refresh": args.refresh},
        )
    else:
        training_flow(path=args.path, refresh=args.refresh)
