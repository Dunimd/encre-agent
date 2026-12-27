# AIHotel

Searches hotels and queries prices via the AIGoHotel MCP server.

## What it does

This skill describes how to use the `aigohotel-mcp` MCP server for hotel search, price detail, and tag metadata. Three tools:

- **searchHotels** — search hotels by destination, dates, and filters.
- **getHotelDetail** — view detailed prices and availability for a specific hotel.
- **getHotelSearchTags** — fetch available hotel tag metadata for filtering.

When you need complex filtering with tags and are not sure about the exact tag names, call `getHotelSearchTags` first, then choose appropriate tags from `tags.name` to fill into `hotelTags`.

## How to use

Trigger the skill on hotel-search requests, then call the MCP tools in order: get tags (if needed) → search → detail. The skill documents the general dialogue and safety constraints for using these tools with the model.

## Configuration

Optionally mount AIGoHotel MCP as a local MCP server in development tools (e.g. add the server config to `mcp.json` in Cursor); the name `aigohotel-mcp-server` is just an example and can be adjusted.

## Requirements

Bundled with Encre Agent; requires the `aigohotel-mcp` MCP server configured.
