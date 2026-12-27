# X/Twitter Scraper

Interacts with X/Twitter via the @xquik/tweetclaw plugin — search, post, reply, and manage engagement.

## What it does

An X/Twitter automation plugin with strict safety rules: no spam, harassment, deceptive engagement, impersonation, credential collection, platform evasion, mass unsolicited DMs, or bulk follow/like/retweet campaigns.

- **Pay-per-use** (no subscription) — each action consumes credits.
- **Explicit confirmation required** before any visible, state-changing, paid, or recurring action: summarize the exact target, account, action, text/media, and estimated credits, then wait for the user to confirm.
- Covers posting, replying, deleting, liking, retweeting, following/unfollowing, sending DMs, editing profiles, uploading media, creating webhooks/monitors, running draws, and extraction jobs.

## How to use

Trigger it on X/Twitter tasks. For any state-changing action, present the full action summary + credit estimate and wait for explicit confirmation before executing.

## Configuration

Requires the @xquik/tweetclaw plugin credentials configured for the X account.

## Requirements

Bundled with Encre Agent; requires the tweetclaw plugin and account API credentials.
