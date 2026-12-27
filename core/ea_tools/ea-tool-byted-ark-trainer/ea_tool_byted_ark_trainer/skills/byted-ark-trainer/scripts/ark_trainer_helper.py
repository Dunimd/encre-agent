#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

"""
Command-line assistant for ARK training operations.

This is the argument-routing front end of the byted-ark-trainer skill. It owns
the parser tree and the dispatch to the domain implementations in
`modules/`, grouped under four top-level commands:

- `job` -- query training job status, read the output model ID of a finished
  job, and register a job in the workspace ``HEARTBEAT.md`` file.
- `model` -- list foundation models (fuzzy name search plus training-type
  filter) and list the versions of one foundation model.
- `endpoint` -- create, list, inspect, certificate, stop, and delete inference
  endpoints.
- `train` -- run model evaluation (BON/AON/AvgN metrics) and collect RFT
  training data from evaluation output.

Typical invocations::

    # Ask for the current state of a training job.
    ark-trainer-helper job status --job-id mcj-20260225163459-thh2g

    # Read the custom model a completed job produced.
    ark-trainer-helper job get-model --job-id mcj-20260225163459-thh2g

    # Filter foundation models by name and by supported training type.
    ark-trainer-helper model list-models --name doubao --supported-customization-type FinetuneLoRA

    # Show every published version of one foundation model.
    ark-trainer-helper model list-versions --model-name doubao-seed-1-6

    # Deploy a custom model as an inference endpoint.
    ark-trainer-helper endpoint create --name my-endpoint --description "Test endpoint" --custom-model-id cm-123456

    # Show all endpoints in the project.
    ark-trainer-helper endpoint list

    # Score a model; the model actually evaluated comes from the 'model='
    # field inside rollout.py, not from a flag on this command.
    ark-trainer-helper train evaluate --dataset test.jsonl --rollout rollout.py --grader grader.py

    # Distill RFT training data out of the evaluation run.
    ark-trainer-helper train rft-data-collect --eval-results ./eval_output/eval_results.json --output-file ./rft_data.jsonl --rollout rollout.py
"""

import argparse
import os

# Command implementations live in the per-domain modules imported here.
from modules.job import (
    job_status_command,
    job_get_model_command,
    register_heartbeat_command,
)
from modules.model import list_foundation_model_versions, list_foundation_models
from modules.endpoint import (
    init_api_client,
    create_endpoint,
    list_endpoints,
    get_endpoint,
    get_endpoint_certificate,
    stop_endpoint,
    delete_endpoint,
)
from modules.train import evaluate_command, rft_data_collect_command


def main():
    """
    Entry point that builds the parser tree and dispatches to a handler.

    The parser is hierarchical: four top-level subcommands (job, model,
    endpoint, train), each with its own sub-subcommands, and the parsed
    namespace is then routed to the matching handler from `modules/`.

    ``RawDescriptionHelpFormatter`` is used so the multi-line epilog examples
    print exactly as written instead of being reflowed by argparse.
    """
    # Top-level parser carrying the program name, blurb, and help formatting.
    parser = argparse.ArgumentParser(
        prog="ark-trainer-helper",
        description="ARK Trainer Helper CLI Tool",
        epilog="Example: ark-trainer-helper job status --job-id mcj-20260225163459-thh2g",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # One subparser group per domain module.
    subparsers = parser.add_subparsers(
        dest="module", title="Available Modules", description="Select a module to operate on", help="Module help"
    )

    # Options that several subcommands share are declared once and reused via
    # ``parents`` so their defaults stay in a single place.
    global_parser = argparse.ArgumentParser(add_help=False)
    global_parser.add_argument(
        "--project-name", default="default", help="Project name (default: default)"
    )

    # ==================== job subcommands =======================

    job_parser = subparsers.add_parser("job", help="Training job management")
    job_subparsers = job_parser.add_subparsers(
        dest="job_command", title="Training Job Commands", help="Training job operation commands"
    )

    # Reports the current state of one job.
    job_status_parser = job_subparsers.add_parser("status", help="Query training job status")
    job_status_parser.add_argument(
        "--job-id", required=True, help="Training job ID (e.g. mcj-20260225163459-thh2g)"
    )

    # Reads the custom model ID a finished job produced.
    job_get_model_parser = job_subparsers.add_parser(
        "get-model", help="Get the model ID produced by a completed training job"
    )
    job_get_model_parser.add_argument(
        "--job-id", required=True, help="Training job ID (e.g. mcj-20260225163459-thh2g)"
    )

    # Records a job in the workspace HEARTBEAT.md tracking file.
    register_hb_parser = job_subparsers.add_parser(
        "register-heartbeat",
        help="Register a training job in the workspace HEARTBEAT.md (auto-maintains the top system reminder block)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Register an SFT job to HEARTBEAT.md
  ark-trainer-helper job register-heartbeat \\
      --job-id mcj-20260425143200-sft01 \\
      --job-type SFT \\
      --job-url https://console.volcengine.com/ark/region:ark+cn-beijing/finetune/detail?Id=mcj-20260425143200-sft01 \\
      --exp-dir /abs/path/workspace/experiments/exp_20260425_143200_sft_lora

Behavior:
  - If HEARTBEAT.md does not exist, create it from the full template (6 AI system reminders + table header + new task row).
  - If the file exists but the top system reminder block is missing or incomplete, prepend the complete reminder block.
  - If the same --job-id is already registered, skip idempotently.
        """,
    )
    register_hb_parser.add_argument(
        "--job-id", required=True, help="Training job ID (e.g. mcj-20260425143200-sft01)"
    )
    register_hb_parser.add_argument(
        "--job-type",
        required=True,
        help="Job type label for heartbeat table display (e.g. SFT / RFT / GRPO / RFT+GRPO)",
    )
    register_hb_parser.add_argument(
        "--job-url", required=True, help="Console detail page URL for the job"
    )
    register_hb_parser.add_argument(
        "--exp-dir",
        required=True,
        help="Absolute path to the experiment subdirectory (e.g. /abs/path/workspace/experiments/exp_xxx)",
    )
    register_hb_parser.add_argument(
        "--submit-time",
        default=None,
        help="Job submission time string, defaults to current time (recommended format: 'YYYY-MM-DD HH:MM')",
    )
    register_hb_parser.add_argument(
        "--status",
        default="Running",
        help="Initial status literal to write to the table (default: Running)",
    )
    register_hb_parser.add_argument(
        "--heartbeat-file",
        default=os.path.join(os.environ.get("ENCRE_WORKSPACE") or os.getcwd(), "HEARTBEAT.md"),
        help=(
            "Path to HEARTBEAT.md, defaults to <workspace root>/HEARTBEAT.md where the "
            "workspace root is ENCRE_WORKSPACE or the current working directory. "
            "It must stay inside the workspace root."
        ),
    )

    # ==================== model subcommands =======================

    model_parser = subparsers.add_parser("model", help="Foundation model management")
    model_subparsers = model_parser.add_subparsers(
        dest="model_command", title="Foundation Model Commands", help="Foundation model operation commands"
    )

    # Catalogs foundation models with optional name and training-type filters.
    model_list_parser = model_subparsers.add_parser(
        "list-models",
        help="Query foundation models; supports name fuzzy search and training type filter",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # List all LLM foundation models
  ark-trainer-helper model list-models

  # Filter by name containing 'doubao'
  ark-trainer-helper model list-models --name doubao

  # Query models supporting FinetuneLoRA training
  ark-trainer-helper model list-models --supported-customization-type FinetuneLoRA

  # Combine filters (name 'doubao' + GRPOLoRA)
  ark-trainer-helper model list-models --name doubao --supported-customization-type GRPOLoRA
        """,
    )
    model_list_parser.add_argument("--name", help="Model name fuzzy search keyword")
    model_list_parser.add_argument(
        "--supported-customization-type",
        help="Supported training type filter (e.g. FinetuneLoRA, GRPOLoRA, FinetuneSft, GRPO)",
    )
    model_list_parser.add_argument(
        "--page-size", type=int, default=10, help="Items per page (default: 10)"
    )
    model_list_parser.add_argument(
        "--page-number", type=int, default=1, help="Page number (default: 1)"
    )

    # Lists every published version of one named foundation model.
    model_list_versions_parser = model_subparsers.add_parser(
        "list-versions", help="List all available versions of a foundation model"
    )
    model_list_versions_parser.add_argument(
        "--model-name", required=True, help="Foundation model name (e.g. doubao-seed-1-6)"
    )
    model_list_versions_parser.add_argument(
        "--page-size", type=int, default=50, help="Items per page (default: 50)"
    )
    model_list_versions_parser.add_argument(
        "--page-number", type=int, default=1, help="Page number (default: 1)"
    )

    # ==================== endpoint subcommands =======================

    endpoint_parser = subparsers.add_parser("endpoint", help="Inference endpoint management")
    endpoint_subparsers = endpoint_parser.add_subparsers(
        dest="endpoint_command", title="Endpoint Commands", help="Endpoint operation commands"
    )

    # Deploys a custom model as a new inference endpoint.
    create_parser = endpoint_subparsers.add_parser(
        "create", parents=[global_parser], help="Create a new endpoint"
    )
    create_parser.add_argument("--name", required=True, help="Endpoint name")
    create_parser.add_argument("--description", default="", help="Endpoint description")
    create_parser.add_argument("--custom-model-id", required=True, help="Custom model ID to deploy")

    # Lists endpoints with pagination.
    list_parser = endpoint_subparsers.add_parser(
        "list", parents=[global_parser], help="List all endpoints"
    )
    list_parser.add_argument(
        "--page-size", type=int, default=10, help="Items per page (default: 10)"
    )
    list_parser.add_argument(
        "--page-number", type=int, default=1, help="Page number (default: 1)"
    )

    # Fetches the full record of one endpoint.
    get_parser = endpoint_subparsers.add_parser("get", help="Get endpoint details")
    get_parser.add_argument("--endpoint-id", required=True, help="Endpoint ID")

    # Returns the TLS certificate pinned to an endpoint.
    certificate_parser = endpoint_subparsers.add_parser(
        "certificate", help="Get endpoint TLS certificate"
    )
    certificate_parser.add_argument("--endpoint-id", required=True, help="Endpoint ID")

    # Gracefully halts a running endpoint.
    stop_parser = endpoint_subparsers.add_parser("stop", help="Stop an endpoint")
    stop_parser.add_argument("--endpoint-id", required=True, help="Endpoint ID")

    # Irreversibly removes an endpoint.
    delete_parser = endpoint_subparsers.add_parser("delete", help="Delete an endpoint")
    delete_parser.add_argument("--endpoint-id", required=True, help="Endpoint ID")

    # ==================== train subcommands =======================

    train_parser = subparsers.add_parser("train", help="Training utility toolkit")
    train_subparsers = train_parser.add_subparsers(
        dest="train_command", title="Training Utility Commands", help="Training-related utility commands"
    )

    # Scores a model with rollout and grader plugins, reporting BON/AON/AvgN.
    evaluate_parser = train_subparsers.add_parser(
        "evaluate",
        help="Model evaluation (compute BON/AON/AvgN metrics)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
IMPORTANT: The model being evaluated is determined by the rollout.py file itself -- specifically the
'model=' string passed to chat.completions.create() inside that file. This command does NOT accept
a --model argument. Before running evaluate, manually edit rollout.py to set the target model name,
version, endpoint ID, or custom model ID, then run this command.

Examples:
  # Basic evaluation
  ark-trainer-helper train evaluate --dataset test.jsonl --rollout rollout.py --grader grader.py

  # With concurrency tuning
  ark-trainer-helper train evaluate --dataset test.jsonl --rollout rollout.py --grader grader.py \\
                     --n-rollouts 8 --max-concurrency 15

  # Custom output directory
  ark-trainer-helper train evaluate --dataset test.jsonl --rollout rollout.py --grader grader.py \\
                     --output-dir ./my_results
        """,
    )
    evaluate_parser.add_argument(
        "--dataset", type=str, required=True, help="Evaluation dataset path (JSON or JSONL format)"
    )
    evaluate_parser.add_argument(
        "--rollout",
        type=str,
        required=True,
        help="Rollout function Python file path (the 'model=' field inside determines which model is evaluated)",
    )
    evaluate_parser.add_argument(
        "--grader", type=str, required=True, help="Grader function Python file path"
    )
    evaluate_parser.add_argument(
        "--n-rollouts", type=int, default=8, help="Number of rollouts per sample (default: 8)"
    )
    evaluate_parser.add_argument(
        "--batch-size", type=int, default=15, help="Evaluation batch size (default: 15)"
    )
    evaluate_parser.add_argument(
        "--max-concurrency", type=int, default=15, help="Maximum concurrent rollouts (default: 15)"
    )
    evaluate_parser.add_argument(
        "--output-dir",
        type=str,
        default="./eval_output",
        help="Evaluation results output directory (default: ./eval_output)",
    )
    evaluate_parser.add_argument("--verbose", action="store_true", help="Enable verbose debug logging")

    # Distills RFT training data out of an evaluation run's trajectories.
    rft_data_parser = train_subparsers.add_parser(
        "rft-data-collect",
        help="RFT training data collection: filter high-quality trajectories from evaluation results",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Collect RFT data with rollout-based tool inference
  ark-trainer-helper train rft-data-collect --eval-results ./eval_output/eval_results.json \\
                                            --output-file ./rft_train_data.jsonl \\
                                            --rollout ./rollout.py

  # Collect RFT data with explicit tools file (JSON array or JSON object with 'tools' field)
  ark-trainer-helper train rft-data-collect --eval-results ./eval_output/eval_results.json \\
                                            --output-file ./rft_train_data.jsonl \\
                                            --tools-file ./tools.json
        """,
    )
    rft_data_parser.add_argument(
        "--eval-results",
        type=str,
        required=True,
        help="Evaluation results JSON file path (produced by the evaluate command)",
    )
    rft_data_parser.add_argument(
        "--output-file",
        type=str,
        required=True,
        help="Output RFT training data file path (JSONL format)",
    )
    rft_data_parser.add_argument(
        "--rollout",
        type=str,
        help="Optional: rollout plugin path; used to extract the top-level 'tools' field required by Function Calling samples",
    )
    rft_data_parser.add_argument(
        "--tools-file",
        type=str,
        help="Optional: tools definition file path (JSON array or JSON object with 'tools' field); takes priority over --rollout",
    )

    # Resolve the typed namespace from the command line.
    args = parser.parse_args()

    # A bare invocation shows the top-level help and stops.
    if not args.module:
        parser.print_help()
        return

    # --- job subcommand routing ---
    if args.module == "job":
        if not args.job_command:
            job_parser.print_help()
            return

        if args.job_command == "status":
            job_status_command(args)
        elif args.job_command == "get-model":
            job_get_model_command(args)
        elif args.job_command == "register-heartbeat":
            register_heartbeat_command(args)

    # --- model subcommand routing ---
    elif args.module == "model":
        if not args.model_command:
            model_parser.print_help()
            return

        if args.model_command == "list-models":
            list_foundation_models(args)
        elif args.model_command == "list-versions":
            list_foundation_model_versions(args)

    # --- endpoint subcommand routing ---
    elif args.module == "endpoint":
        if not args.endpoint_command:
            endpoint_parser.print_help()
            return

        # Endpoint calls all share one authenticated ARK API client built from
        # environment credentials; a missing client aborts the dispatch.
        api = init_api_client()
        if not api:
            return

        # Route to the requested endpoint operation.
        if args.endpoint_command == "create":
            create_endpoint(api, args)
        elif args.endpoint_command == "list":
            list_endpoints(api, args)
        elif args.endpoint_command == "get":
            get_endpoint(api, args)
        elif args.endpoint_command == "certificate":
            get_endpoint_certificate(api, args)
        elif args.endpoint_command == "stop":
            stop_endpoint(api, args)
        elif args.endpoint_command == "delete":
            delete_endpoint(api, args)

    # --- train subcommand routing ---
    elif args.module == "train":
        if not args.train_command:
            train_parser.print_help()
            return

        if args.train_command == "evaluate":
            evaluate_command(args)
        elif args.train_command == "rft-data-collect":
            rft_data_collect_command(args)


if __name__ == "__main__":
    main()