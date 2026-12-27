# Chart

Turn numbers into a picture — line, bar, pie, scatter, histogram, area or heatmap — that appears right in the chat or is saved as an image file.

## What it does

You give the agent some numbers ("last week's daily sales") and it can draw them:

- **Line** — how something changes over time (trends).
- **Bar** — compare amounts side by side, with the value written on top of each bar.
- **Pie** — how a whole is split into parts, with a legend naming every slice and its share.
- **Scatter** — see whether two things are related.
- **Histogram** — how values are spread out.
- **Area** — like a line chart with shading underneath.
- **Heatmap** — a table of numbers where bigger values glow brighter.

Everything in the picture is labeled: titles, axis names, and a legend entry for every line or group. Chinese (and other CJK) text renders correctly — the right font is picked automatically for Windows, macOS and Linux. The agent can also style things: choose colors, move or hide the legend, pick a dark background, change fonts.

The finished chart is either shown directly in the chat or saved to a file (PNG, SVG or PDF).

## How it's used

Ask in plain language: "画一个最近七天用量的折线图" or "make a pie chart of these categories". The agent passes the numbers to this tool and the picture comes back.

## Permissions

- **Write files** — needed only when the chart is saved to a file. Charts shown directly in chat touch nothing on disk.

## Requirements

Needs `matplotlib` and `numpy` in the Python environment (`python -m pip install matplotlib numpy`). They are not installed automatically: when they are missing the tool returns `Error: matplotlib is required. Install with: pip install matplotlib numpy`. The tool forces the non-interactive `Agg` backend, so it works on machines without a display (servers, CI).
