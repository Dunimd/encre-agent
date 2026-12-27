# Spotify

Controls Spotify playback on macOS. Play/pause, skip tracks, control volume, and play artists, albums, or playlists.

## What it does

A macOS CLI for Spotify control, with no API key required. Commands:

- **Playback** — `play` / `pause` / `skip` (next track), `status` (current track info).
- **Volume** — `vol up` (+10%), `vol down` (-10%), `vol 50` (set to 50%), `vol N`.
- **Play by name** — play by artist, album, or track.

## How to use

Trigger when a user asks to play music, control playback, change volume, or skip tracks on their macOS machine. Run the `spotify` CLI command for the desired action.

## Configuration

None required — no API key.

## Requirements

Bundled with Encre Agent; requires the `spotify` CLI installed on macOS.
