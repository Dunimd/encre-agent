# Cloud

Helps with consumer cloud storage (iCloud, Google Drive, Dropbox, OneDrive) — storage-full problems, backup strategy, sharing, and security basics.

## What it does

This guidance-only skill answers consumer cloud-storage questions: "iCloud is full", "cloud storage", "backup photos", "sync", "share a folder", "where are my files", and "compare plans". It covers practical decisions:

- **Storage-full** — check usage, empty trash, drop duplicate backups, offload archives, then compare plans if needed.
- **Backup strategy** — the 3-2-1 rule, what to back up, what never to store unencrypted.
- **Sharing files** — expiring links, shared folders, encrypt before sharing sensitive files.
- **Security basics** — 2FA, unique passwords, reviewing shared links.

Engineering cloud infrastructure (AWS / Azure / S3 / Docker) is out of scope — point the user at the `cloud_storage` tool, the `aws-infra` skill, or the `docker` tool instead.

## How to use

Trigger on any consumer cloud-storage question. The skill gives concrete steps for the service the user names; it ships no scripts and makes no provider API calls.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup. No external CLI binary, so the plugin declares no `requires_bins`/`bootstrap`.
