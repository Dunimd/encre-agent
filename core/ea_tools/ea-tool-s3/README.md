# S3

Works with S3-compatible object storage with proper security, lifecycle policies, and access patterns.

## What it does

Guides S3 object-storage operations across the concerns that matter:

- **Public access control** — block public buckets, use bucket policies to restrict access.
- **Presigned URLs** — grant temporary, scoped access without making objects public.
- **Lifecycle rules** — transition objects to cheaper tiers and expire old versions automatically.
- **Versioning behavior** — understand how versioning interacts with delete/overwrite.
- **Multipart uploads** — use for large files to avoid single-request limits.
- **CORS for browser access** — configure only the origins that need it.
- **Key naming** — use prefixes to organize objects for cost and access patterns.
- **Cost awareness** — understand storage class, retrieval, and request pricing.
- **Replication** — configure cross-region replication where needed.

## How to use

Trigger when the user needs to upload/download/manage S3 objects, secure a bucket, set lifecycle rules, or design access patterns.

## Configuration

Uses standard AWS / S3-compatible credentials (access key, secret, region, endpoint).

## Requirements

Bundled with Encre Agent; requires AWS or an S3-compatible endpoint.
