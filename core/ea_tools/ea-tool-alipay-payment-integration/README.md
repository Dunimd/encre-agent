# Alipay Payment Integration

Best-practice guide for integrating Alipay payment products, covering online and offline payment scenarios.

## What it does

All Alipay payment product documentation is available via **online dynamic links**. Before integrating, always read the corresponding product's online documentation to get the latest API parameters and code examples. The skill provides the integration process, a routing table, a decision tree, keyword matching, a clarification script, and security red lines.

Documentation access workflow:

1. First access the main document URL.
2. Parse links in the document (product introduction, integration preparation, API docs, etc.).
3. Recursively access these links for detailed content.

## How to use

Trigger the skill when the user wants to integrate an Alipay payment product. Determine the scenario (online vs offline, face-to-face vs website), then follow the routing table / decision tree to the correct product, and read its online documentation with `curl` before writing any integration code.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; uses `curl` to fetch Alipay's online documentation.
