# Cloud Storage

Provides cloud object-storage operations for AWS S3, Google Cloud Storage (GCS), and Azure Blob Storage behind a single tool interface.

## What it does

A single `cloud_storage` tool with an `action` selector for the provider (`s3`, `gcs`, `azure`) that performs object-storage operations — upload, download, list, delete, and metadata — across the three major clouds behind one schema.

- **s3** — AWS S3 objects (via the AWS SDK).
- **gcs** — Google Cloud Storage buckets/objects.
- **azure** — Azure Blob Storage containers/blobs.

## How to use

Call `cloud_storage` with the provider action plus the operation, bucket/container, and object key. Credentials come from the configured cloud provider (env vars or the gateway config), not from chat.

## Configuration

Provider credentials come from the standard SDK environment variables (or explicit tool arguments that override them):

- S3 — `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION` / `AWS_DEFAULT_REGION` (default `us-east-1`); `access_key` / `secret_key` / `region` args override.
- GCS — `GOOGLE_APPLICATION_CREDENTIALS` (`credentials_path` arg overrides).
- Azure — `AZURE_STORAGE_CONNECTION_STRING` (`connection_string` arg overrides).

## Requirements

Bundled with Encre Agent. SDKs declared in `pyproject.toml`: `boto3>=1.34`, `google-cloud-storage>=2.10`, `azure-storage-blob>=12.19`; each provider SDK is imported lazily when its provider is used. Manual fallback if an import fails: `python -m pip install boto3` (or the matching provider package). No CLI binary is required or declared.
