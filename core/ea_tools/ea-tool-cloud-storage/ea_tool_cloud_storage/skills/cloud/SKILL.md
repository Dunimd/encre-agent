---
name: cloud
description: Choose, organize, sync, share, and back up personal files across iCloud, Google Drive, Dropbox, and OneDrive — storage-full cleanups, backup rules, sharing, and account security.
aliases:
  - personal-cloud
  - consumer-cloud
when_to_use: "icloud google drive dropbox onedrive 网盘 云盘"
user_invocable: true
context: inline
---

# Cloud

Guidance for **consumer cloud storage** — the services regular people use for photos, documents and backups. This skill is advisory only: it ships no scripts and no provider integrations, so answer with concrete steps for the service the user names.

## Triggers

Activate on: iCloud full, cloud storage, backup photos, sync between devices, share folder, Google Drive help, Dropbox issues, "where are my files", storage plan comparison.

## Scope

**Not this skill:** engineering cloud infrastructure (AWS, Azure, S3 buckets, VPS, Docker, APIs). For those use the `cloud_storage` tool (S3 / GCS / Azure Blob objects), the `aws-infra` skill, or the `docker` tool.

## Quick Service Picker

| Your devices | Best fit | Why |
|--------------|----------|-----|
| iPhone + Mac | iCloud | Native integration, seamless |
| Android + Chrome | Google Drive | Included with Gmail, auto photo backup |
| Windows PC | OneDrive | Built into Windows, Office integration |
| Mixed devices | Dropbox | Works equally well everywhere |

## Common Confusions

| What you think | What's actually happening |
|----------------|---------------------------|
| "I deleted it from my phone and now it's gone from my laptop" | Sync works as designed — one file, everywhere |
| "iCloud storage full but my phone has space" | Phone storage ≠ iCloud storage |
| "My photos are duplicated everywhere" | Multiple services backing up the same camera roll |
| "I pay for 3 cloud services" | Pick one primary, cancel the rest |

## Storage Full — What to Do

1. **Check what's using space** — Photos usually dominate (iCloud: Settings → Apple ID → iCloud → Manage Storage; Google: drive.google.com → Storage; OneDrive: Settings → Storage; Dropbox: Settings → Plan → usage breakdown).
2. **Empty trash** — deleted files count until trash is emptied (iCloud: Recently Deleted, Google Drive: Trash, OneDrive: Recycle bin, Dropbox: Deleted files).
3. **Disable duplicate backups** — keep one photo backup service; turn off the backup on the others.
4. **Offload old files** — move archives to an external drive, then delete them from the cloud.
5. **Compare plans** — only if the remaining usage really needs more space; check the current provider's plan page for prices (they change).

## Backup Strategy

- **3-2-1 rule:** 3 copies, 2 different media, 1 offsite.
- **Cloud counts as offsite** — but keep a local backup as well.
- **Check backup status monthly** — don't assume it's working; open the service and confirm the last backup date.
- **What to back up:** photos/videos, documents, contacts and calendars.
- **What NOT to store unencrypted in the cloud:** passwords, government IDs, financial documents, recovery keys.

## Sharing Files

| Need | Method |
|------|--------|
| Quick share with anyone | Link (set expiration and view-only where possible) |
| Ongoing family access | Shared folder with explicit members |
| Sensitive documents | Don't use cloud sharing, or encrypt the file first (password-protected archive, then share the password separately) |

## Security Basics

- **Enable 2FA** on all cloud accounts.
- **Review shared links** quarterly — revoke old ones.
- Use strong, unique passwords via a password manager; revoke app-specific passwords that are no longer used.
- If an account may be compromised: change the password, revoke sessions/app passwords, review recent activity, then contact the provider.

## Limits of This Skill

This skill issues no provider API calls and never claims a file was deleted, shared or restored — walk the user through the steps and let them confirm in their own client or browser.
