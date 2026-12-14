# Deployment and verification

## Local processes and containers

Use the exact PowerShell commands in [START_HERE.md](../START_HERE.md). The API loads the version identified by `models/active.json` and verifies the bundle hashes at startup. A missing or damaged release gives HTTP 503 at readiness. Restart the API after promotion. Within Compose the dashboard resolves the API as `http://api:8000`. The host browser uses localhost. API/dashboard training is separate.

Local Compose mounts models and reports read-only for inference and read-write for training. The optional Prefect service stores orchestration state in a named volume. The training job can see the original dataset through the data mount. Release Compose instead runs one approved image digest containing the accepted bundle. Both web services have health checks. First build requires a working Docker Linux engine, access to a Python base image and access to PyPI.

## Prefect

The on-demand flow is `python -m flows.training_flow`. It uses the raw CSV first. Use `--path` for another input and `--refresh` to fetch and validate a replacement. Use `python -m scripts.verify_prefect` to exercise promotion and a controlled failure using an isolated registry with local-only status. For a persistent local schedule, start the Prefect server and then a separate flow-serving process with the same Python environment:

```powershell
.\.venv311\Scripts\prefect.exe server start
# In a second terminal
$env:PREFECT_API_URL='http://127.0.0.1:4200/api'
.\.venv311\Scripts\python.exe -m flows.training_flow --serve
```

The local deployment registers a weekly Sunday 03:00 UTC cron schedule. Keep the serving process running. Add `--refresh` to fetch current snapshots automatically. The training filter stays fixed at 2023–2025 for the academic experiment. Transient acquisition errors can retry twice at ten-second intervals. A malformed schema fails immediately. Set `DISCORD_WEBHOOK_URL` only when external notifications are authorized. Prefect writes local workflow status and flow run IDs whether or not a webhook is configured. For separate model and report outputs set `GRIDSHIFT_MODELS` and `GRIDSHIFT_REPORTS` before starting the flow. Direct Python runs record their own runner name in the same status format.

## GitHub Actions and release permissions

The repository is published on GitHub `main` with code, workflows and the accepted model bundle; the raw file is excluded from Git and recoverable via the acquisition script. Review the supplied academic PDFs before publishing them externally.

| Workflow | Trigger and outcome |
|---|---|
| `ci.yml` | Push, PR and reusable workflow. Installs pins, runs pip check, Ruff and pytest, validates the accepted model, builds and health-checks the two web services. |
| `train.yml` | Real-data training with Prefect, release gates (including the `drift_stable` drift gate) and smoke test. Runs weekly, on training-code changes, and on manual dispatch. Uploads candidate evidence and models to the workflow run; promotion is human-in-the-loop — review the artifact and select its accepted bundle for a later published image. |
| `cd.yml` | Manual release from the default branch, after repeating CI. Publishes a GHCR image, then (deploy input, default on) **deploys the published image on the GitHub hosted runner**: logs in to GHCR, pulls the digest, brings up `compose.release.yml`, waits for both health checks, records the pull-to-ready time to the run summary, and tears down. A rollout that fails its health checks is torn down rather than left serving. |

The publish job needs package-write permission; the deploy job needs only package-read and logs in to GHCR with the automatic `GITHUB_TOKEN`. The deploy job runs on GitHub's hosted runner — no self-hosted runner or `ENABLE_GRIDSHIFT_DEPLOY` variable is required. Keep workflow files on a protected default branch. The CI deployment is ephemeral and verifies the published image end to end; a persistent public host (for example a free PaaS) is optional future work and would need the student's account and authorization.

## Repeatable deployment verification

1. Record the commit, image digest, model version and timestamp when triggering CI. Download the JUnit test record.
2. Verify `/health`, the Streamlit health endpoint, one forecast and one schedule. Confirm the model version matches the proposed release.
3. Deployment speed is now recorded automatically: the `cd.yml` deploy job prints the pull-to-both-services-healthy time to the run summary. Compare that CI figure against a manual local `docker compose up --build` to report the CI/CD speed difference.
4. To restore a model, stop training and select an earlier checksum-verified version in `models/active.json`, then restart the API. Release Compose can redeploy a previously approved image digest. A persistent public host requires the student's configuration and authorization.

## Notification evidence (success and failure)

`flows/training_flow.py` posts a Discord message on both success and failure via `notify()`; `train.yml` passes the `DISCORD_WEBHOOK_URL` secret to the training step. To capture evidence:

- **Set the secret.** Add `DISCORD_WEBHOOK_URL` as a GitHub Actions secret (and/or in a local `.env`).
- **Success message.** Run `train.yml` (or locally `DISCORD_WEBHOOK_URL=<url> python -m flows.training_flow`); on promotion it posts `GridShift training success: <version>`.
- **Failure message.** Point the flow at a malformed file so a stage raises: `DISCORD_WEBHOOK_URL=<url> python -m flows.training_flow --path bad.csv`. The validate stage fails and `notify("failure", …)` posts the error. Screenshot both messages.
