# Chart Visualization

Turns numbers into a picture that answers one question, using the `chart` tool's declarative renderer.

## What it does

The primary path is the **`chart` tool** (shipped by the bundled `ea-tool-chart` plugin) — a declarative, static chart renderer covering line, bar, scatter, pie, histogram, area, and heatmap. When the need falls outside that catalogue, it drops to `notebook` or `bash` and uses matplotlib directly.

- Choose the chart type from the **question being asked**, not from the data shape.
- Pass `data.x` for axis labels, `data.series` for multi-series plots, and `data.matrix` + `data.y_labels` for heatmaps.
- Set `output_path` to save a file (verify it exists after), or omit it to get a base64 payload.

## How to use

1. Load the data (via `spreadsheet` or `notebook`).
2. Pick the chart type that answers the question.
3. Call `chart` with `chart_type`, `data`, and axes labels; give each series a `name`.
4. Use `dpi` 100–150 for chat rendering, 300 for print.
5. Keep `dpi` at 100 and the dataset small when relying on the base64 inline path, to protect context.

## Configuration

Requires the `chart` tool (which needs `matplotlib` + `numpy`) or a matplotlib-capable `notebook` / `bash` environment for the escape hatch.

## Requirements

Bundled with Encre Agent. `matplotlib` and `numpy` must be present in the Python environment (`python -m pip install matplotlib numpy` when the `chart` tool reports them missing); they are not installed automatically. No external CLI binary is declared.
