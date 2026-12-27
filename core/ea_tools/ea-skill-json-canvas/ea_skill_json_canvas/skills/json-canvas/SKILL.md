---
name: json-canvas
description: Create and edit JSON Canvas files (.canvas) — nodes, edges, groups, colors, and connections — for mind maps, flowcharts, project boards, and Obsidian canvases.
aliases:
  - canvas
  - obsidian-canvas
  - mindmap-canvas
when_to_use: ".canvas"
argument_hint: "[canvas file path or the structure to build]"
user_invocable: true
hidden: true
auto_activate: true
context: inline
---

# JSON Canvas (.canvas)

Build and edit `.canvas` files following the [JSON Canvas Spec 1.0](https://jsoncanvas.org/spec/1.0/). A canvas is a plain JSON document with two top-level arrays:

```json
{
  "nodes": [],
  "edges": []
}
```

## When to Use

- Creating mind maps, flowcharts, process diagrams, or project boards as a `.canvas` file.
- Adding nodes, groups, or connections to an existing canvas.
- Laying out related notes, files, and links in Obsidian.

## When NOT to Use

- **Rendered diagram images (PNG/SVG)** — use the `diagram` tool (Mermaid, Graphviz, PlantUML).
- **Free-form vector artwork or a designed poster** — use the `canvas-design` skill.
- **A simple list or outline** — a Markdown file is clearer than a canvas.

## Tools You Use

| Task | Tool | Key params |
|------|------|------------|
| Read the existing canvas | `file_read` | `file_path` |
| Write the canvas | `file_write` | `file_path`, `content` |
| Validate JSON and IDs | `terminal` | `command` — `python -c "import json; ..."` |

## Node Attributes

Array order is z-index: first node is at the bottom, last is on top.

| Attribute | Required | Type | Description |
|-----------|----------|------|-------------|
| `id` | Yes | string | Unique 16-character lowercase hex id |
| `type` | Yes | string | `text`, `file`, `link`, or `group` |
| `x` / `y` | Yes | integer | Top-left position in pixels (may be negative) |
| `width` / `height` | Yes | integer | Size in pixels |
| `color` | No | color | Preset `"1"`-`"6"` or hex, e.g. `"#FF0000"` |

Type-specific fields:

- **`text`** — required `text` (Markdown). Use `\n` for line breaks; a literal `\\n` renders as backslash + `n`.
- **`file`** — required `file` (path); optional `subpath` (heading/block link starting with `#`).
- **`link`** — required `url`.
- **`group`** — optional `label`, `background` (image path), `backgroundStyle` (`cover`, `ratio`, `repeat`). Place child nodes inside the group bounds with 20-50px padding.

```json
{
  "id": "6f0ad84f44ce9c17",
  "type": "text",
  "x": 0,
  "y": 0,
  "width": 400,
  "height": 200,
  "text": "# Hello World\n\nThis is **Markdown** content."
}
```

## Edge Attributes

| Attribute | Required | Default | Description |
|-----------|----------|---------|-------------|
| `id` | Yes | - | Unique identifier |
| `fromNode` / `toNode` | Yes | - | Source / target node id |
| `fromSide` / `toSide` | No | - | `top`, `right`, `bottom`, `left` |
| `fromEnd` / `toEnd` | No | `none` / `arrow` | `none` or `arrow` |
| `color` / `label` | No | - | Line color / text on the edge |

```json
{
  "id": "0123456789abcdef",
  "fromNode": "6f0ad84f44ce9c17",
  "fromSide": "right",
  "toNode": "a1b2c3d4e5f67890",
  "toSide": "left",
  "toEnd": "arrow",
  "label": "leads to"
}
```

## Colors and IDs

Preset colors: `"1"` red, `"2"` orange, `"3"` yellow, `"4"` green, `"5"` cyan, `"6"` purple (applications substitute their own brand colors). IDs are 16-character lowercase hex strings (a 64-bit random value), unique across `nodes` and `edges` together.

## Layout Guidelines

- Coordinates may be negative; the canvas is infinite. `x` increases right, `y` increases down.
- Space nodes 50-100px apart; align to a 10 or 20px grid.

| Node type | Suggested width | Suggested height |
|-----------|-----------------|------------------|
| Small text | 200-300 | 80-150 |
| Medium text | 300-450 | 150-300 |
| Large text | 400-600 | 300-500 |
| File preview | 300-500 | 200-400 |
| Link preview | 250-400 | 100-200 |

## Workflow

1. **Create** — start from `{"nodes": [], "edges": []}`, generate unique ids, add nodes with `id`/`type`/`x`/`y`/`width`/`height` plus the type-specific field, then add edges referencing valid node ids.
2. **Add a node** — read and parse the file, generate a colliding-free id, pick `x`/`y` that avoids overlaps (50-100px gap), append, add edges if any.
3. **Connect nodes** — pick source/target ids, generate a unique edge id, set `fromNode`/`toNode` plus `fromSide`/`toSide` and optional `label`.
4. **Edit** — read, locate the node or edge by `id`, change attributes in place, write back.

## Validation Checklist

Run on every write:

1. All `id` values are unique across `nodes` and `edges`.
2. Every `fromNode` / `toNode` references an existing node id.
3. Required fields are present: `text` for text nodes, `file` for file nodes, `url` for link nodes.
4. `type` is `text`, `file`, `link`, or `group`; sides are `top`/`right`/`bottom`/`left`; ends are `none`/`arrow`.
5. Colors are presets `"1"`-`"6"` or valid hex; the JSON parses.

```shell
python -c "import json,collections;d=json.load(open('board.canvas',encoding='utf-8'));ids=[n['id'] for n in d['nodes']]+[e['id'] for e in d['edges']];dups=[i for i,c in collections.Counter(ids).items() if c>1];refs={n['id'] for n in d['nodes']};bad=[e['id'] for e in d['edges'] if e['fromNode'] not in refs or e['toNode'] not in refs];print('dup ids:',dups,'dangling edges:',bad)"
```

If validation fails, check for duplicate ids, dangling edge references, and malformed JSON strings — unescaped newlines in node text are the most common cause.

## Common Pitfalls

- **Literal `\\n` in text** — renders as backslash and `n`; use a real `\n`.
- **Dangling edge references** — an edge to a nonexistent node id breaks the file.
- **Duplicate ids** — ids must be unique across nodes and edges together.
- **Overlapping nodes** — without 50-100px of spacing the canvas looks like a pile.
- **Huge nodes** — split long content into several nodes.
- **Inventing node types** — only `text`, `file`, `link`, and `group` are valid.

## References

- [JSON Canvas Spec 1.0](https://jsoncanvas.org/spec/1.0/)
- [JSON Canvas repository](https://github.com/obsidianmd/jsoncanvas)
- `references/EXAMPLES.md` — full examples: mind maps, project boards, research canvases, flowcharts.

## Pairing with Other Tools

- `diagram` — Mermaid, Graphviz, and PlantUML for rendered diagram images.
- `canvas-design` — designed posters and visual art.
- `file_read` / `file_write` — read and write the `.canvas` document itself.
