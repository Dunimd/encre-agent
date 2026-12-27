# Travel Transit

Gets city transit directions — metro, buses, taxi/ride-hail, walking — and real-time traffic.

## What it does

A travel-research skill for getting around a city. It provides metro and bus routes, taxi/ride-hail guidance, walking directions, and real-time traffic conditions. With no open API, it uses **search + fetch** against transit and mapping sources.

## How to use

Trigger it when the user asks how to get between two points in a city. Run the search workflow with `web_search` + `web_fetch`, compare transit modes, and render the best route with the `info` tool (`display: "base"`, self-contained HTML) including realistic travel time and transfers.

## Configuration

None required; relies on the agent's `web_search`, `web_fetch`, and `info` tools. Routes, fares, and schedules come from fetched pages — never fabricated.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
