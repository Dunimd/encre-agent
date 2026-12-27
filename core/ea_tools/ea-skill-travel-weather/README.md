# Travel Weather

Provides destination forecasts, best-season guidance, packing advice, and severe-weather awareness.

## What it does

A travel-research skill for weather planning. It gives the destination forecast for the trip window, the best season to visit, packing advice for the expected conditions, and severe-weather awareness for the region. It combines a forecast data source with **search + fetch** for seasonal context.

## How to use

Trigger it when the user asks about weather for a trip. Get the forecast for the destination and dates with `web_fetch` / `web_search` (or `rest_client` with an optional API key), then render seasonal guidance and packing recommendations in an `info` card (`display: "base"`, self-contained HTML).

## Configuration

No API key required; relies on the agent's `web_search`, `web_fetch`, and `info` tools. An optional OpenWeatherMap / WeatherAPI / QWeather key can be used through `rest_client`. Forecasts come from fetched data — never fabricated.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
