/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * You may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 * 
 * DISCLAIMER: Users must comply with applicable AI regulations.
 * Non-compliance may result in service termination or legal liability.
 */

/**
 * Platform brand icon helper.
 *
 * Every platform icon lives as a static, official brand-colored SVG file
 * under `assets/platforms/<adapter-id>.svg`. Icons are matched by filename
 * only — no SVG markup is hardcoded here. This helper simply renders an
 * `<img>` element pointing at the corresponding folder file.
 */

export const PLATFORM_ICON_BASE = "assets/platforms";

export const SEARCH_ENGINE_ICON_BASE = "assets/search-engines";

/** Absolute URL of the icon file for the given adapter id. */
export function platformIconSrc(id: string): string {
  return `${PLATFORM_ICON_BASE}/${id}.svg`;
}

/** Absolute URL of the icon file for the given search-engine id (e.g. "bing"). */
export function searchEngineIconSrc(id: string): string {
  return `${SEARCH_ENGINE_ICON_BASE}/${id}.svg`;
}

/**
 * Build an `<img>` tag pointing at an arbitrary static icon file.
 *
 * @param src        icon file URL (folder-based, matched by filename)
 * @param size       rendered width/height in px
 * @param extraClass extra CSS class(es) appended to the element
 * @param extraStyle extra inline CSS appended to the style attribute
 */
export function assetIconHtml(src: string, size = 22, extraClass = "", extraStyle = ""): string {
  const cls = extraClass ? ` class="adapter-platform-icon ${extraClass}"` : ` class="adapter-platform-icon"`;
  const style = `flex-shrink:0;object-fit:contain;user-select:none;-webkit-user-drag:none${extraStyle ? ";" + extraStyle : ""}`;
  return `<img src="${src}" alt="" width="${size}" height="${size}" draggable="false"${cls} style="${style}" />`;
}

/**
 * Build an `<img>` tag pointing at the platform icon file for an adapter id
 * (e.g. "telegram" → assets/platforms/telegram.svg).
 *
 * @param id         adapter id (must match the icon filename, e.g. `qqbot`)
 * @param size       rendered width/height in px
 * @param extraClass extra CSS class(es) appended to the element
 * @param extraStyle extra inline CSS appended to the style attribute
 */
export function platformIconHtml(id: string, size = 22, extraClass = "", extraStyle = ""): string {
  return assetIconHtml(platformIconSrc(id), size, extraClass, extraStyle);
}

/**
 * Official Model Context Protocol (MCP) logo as a single-color inline `<svg>`.
 *
 * The mark is the official favicon geometry (`https://modelcontextprotocol.io/favicon.svg`)
 * with the black rounded-square backdrop removed: three stroked segments in
 * `currentColor` so it inherits the surrounding text color and adapts to the
 * active theme — the same way lucide icons do.  Stroke width stays at the
 * official proportion (11.0667/180) because a presentation attribute beats the
 * `.lucide { stroke-width: 1.8 }` inherited value.
 *
 * @param cls optional CSS class(es), e.g. `"lucide lucide-sm"` to reuse the
 *            project's icon size/color utilities.
 */
export function mcpMarkHtml(cls = ""): string {
  const clsAttr = cls ? ` class="${cls}"` : "";
  return `<svg${clsAttr} viewBox="0 0 180 180" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path d="M23.5996 85.2532L86.2021 22.6507C94.8457 14.0071 108.86 14.0071 117.503 22.6507C126.147 31.2942 126.147 45.3083 117.503 53.9519L70.2254 101.23" stroke="currentColor" stroke-width="11.0667" stroke-linecap="round"/><path d="M70.8789 100.578L117.504 53.952C126.148 45.3083 140.163 45.3083 148.806 53.952L149.132 54.278C157.776 62.9216 157.776 76.9357 149.132 85.5792L92.5139 142.198C89.6327 145.079 89.6327 149.75 92.5139 152.631L104.14 164.257" stroke="currentColor" stroke-width="11.0667" stroke-linecap="round"/><path d="M101.853 38.3013L55.553 84.6011C46.9094 93.2447 46.9094 107.258 55.553 115.902C64.1966 124.546 78.2106 124.546 86.8543 115.902L133.154 69.6025" stroke="currentColor" stroke-width="11.0667" stroke-linecap="round"/></svg>`;
}

/**
 * Encre Agent app mark as an inline `<svg>`.
 *
 * Inline rather than an `<img>` pointing at a raster or even an SVG file so
 * the mark stays crisp at any DPI and inherits the active theme's text color
 * via `currentColor` (the same geometry as the header's Encre-lm/dem mark).
 *
 * @param size rendered width/height in px
 */
export function appMarkHtml(size = 34): string {
  return `<svg class="app-mark-icon" width="${size}" height="${size}" viewBox="0 0 1024 1024" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path d="M237 302C237 279.909 254.909 262 277 262H747C769.091 262 787 279.909 787 302C787 324.091 769.091 342 747 342H277C254.909 342 237 324.091 237 302Z" fill="currentColor"/><path d="M237 702C237 679.909 254.909 662 277 662H747C769.091 662 787 679.909 787 702C787 724.091 769.091 742 747 742H277C254.909 742 237 724.091 237 702Z" fill="currentColor"/><path d="M403 502C403 479.909 420.909 462 443 462H582C604.091 462 622 479.909 622 502C622 524.091 604.091 542 582 542H443C420.909 542 403 524.091 403 502Z" fill="currentColor"/><path d="M277 562C254.909 562 237 544.091 237 522V302C237 279.909 254.909 262 277 262C299.091 262 317 279.909 317 302V522C317 544.091 299.091 562 277 562Z" fill="currentColor"/><path d="M747 742C724.909 742 707 724.091 707 702V482C707 459.909 724.909 442 747 442C769.091 442 787 459.909 787 482V702C787 724.091 769.091 742 747 742Z" fill="currentColor"/></svg>`;
}

/**
 * Full-bleed overlay status glyphs (white check / white refresh) rendered on
 * top of QR scans and connector auth surfaces.  These are deliberately static
 * inline SVG — the overlays appear before lucide hydration runs on their
 * container, so they must never depend on `createIcons()` having visited the
 * node.  White color comes from the surrounding `.connector-*-overlay-icon`
 * CSS (currentColor fill).
 *
 * @param kind "check" (scan succeeded) or "refresh" (scan expired, rescan)
 * @param size rendered width/height in px
 */
export function overlayGlyphSvg(kind: "check" | "refresh", size = 32): string {
  const body = kind === "check"
    ? `<path fill="currentColor" d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z"/>`
    : `<path fill="currentColor" d="M17.65 6.35A7.96 7.96 0 0012 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08A5.99 5.99 0 0112 18c-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z"/>`;
  return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" style="color:#fff;display:block">${body}</svg>`;
}

/**
 * Canonical terminal icon SVG data URI used for every terminal chip / tab
 * across the app: the unframed lucide `terminal` glyph — a chevron plus an
 * underscore, no surrounding box.
 */
export function terminalIconDataUri(): string {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"` +
    ` fill="none" stroke="#71717a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">` +
    `<polyline points="4 17 10 11 4 5"/><line x1="12" x2="20" y1="19" y2="19"/></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}