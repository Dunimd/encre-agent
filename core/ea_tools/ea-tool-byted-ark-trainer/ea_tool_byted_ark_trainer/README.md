# Byted Ark Trainer

Automates model training with `ark_sdk` — SFT, RFT+GRPO, and direct GRPO — plus dataset validation, evaluation and job tracking.

## What it does

A training-automation skill for the Ark (Volcano Engine) SDK. It guides the training, status-tracking, and evaluation loop through one bundled helper script, `skills/byted-ark-trainer/scripts/ark_trainer_helper.py`:

- **Training types** — SFT with user data, RFT+GRPO, and direct GRPO.
- **Model discovery** — `model list-models` / `model list-versions` query foundation models (fuzzy name match, e.g. `--name doubao`) and the versions of one model; hyperparameters come from `ark get foundation-model --fields hyperparameters`.
- **Dataset validation** — every JSONL line must be valid JSON, the file path must be absolute with no `*?[]`, the sample structure must match the model type, and required fields must exist with correct types. Multimodal resource paths / TOS / base64 formats are checked against the format guides in `skills/byted-ark-trainer/references/模型精调数据集格式指南/`.
- **Job tracking** — `job status` / `job get-model` query a job over the ARK SDK; `job register-heartbeat` maintains `HEARTBEAT.md` in the Encre workspace (`ENCRE_WORKSPACE` or the current working directory) so a later session can pick the job up.

## How to use

Trigger it when the user wants to fine-tune or train a model on Ark. Run the helper with `--help` (or `<module> <subcommand> --help`) to see options, validate the dataset, then launch and monitor the training run. There is no console script: always call the helper by its script path with the Python environment that has the dependencies installed.

## Configuration

- `ARK_API_KEY` — Ark API key (required before any API call).
- `VOLCENGINE_ACCESS_KEY` / `VOLCENGINE_SECRET_KEY` — Volcengine AK/SK for signature-signed ARK API requests.
- Export these into the process environment (or `set -a; source .env; set +a`) so Python subprocesses inherit them.

## Requirements

Bundled with Encre Agent. Python dependencies (`ark-sdk`, `volcengine-sdk-ark`, `volcengine-sdk-core`, `python-dotenv`, `tqdm`, `requests`) are declared in the package `pyproject.toml`; no external CLI is installed. A valid Ark account and dataset are required for the training workflow.
