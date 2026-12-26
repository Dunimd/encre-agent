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
 * Shared plugin HTML pipeline.
 *
 * Every plugin-authored fragment — declarative slot template, worker-rendered
 * overlay, iframe srcdoc — passes through this module before touching the
 * first-party DOM. Keeping it in one place means the sanitizer cannot drift
 * between the three entry points, and the EA-UI alias translation always
 * runs after sanitization (translation only rewrites class attributes, so it
 * cannot reintroduce stripped content).
 */

import { translateEaUiClasses } from "../ui/ea_ui.js";
import { escapeAttr } from "./text.js";

export const MAX_PLUGIN_HTML = 256 * 1024;
export const MAX_PLUGIN_CSS = 64 * 1024;

export interface SanitizeOptions {
  /** Keep `<style>` elements. Only safe inside a shadow root; light-DOM
   *  plugin fragments must not be able to restyle the host app. */
  allowStyle?: boolean;
  /** Strip `id` attributes to prevent collisions with first-party ids. */
  stripIds?: boolean;
}

const DROP_TAGS = "script,iframe,frame,frameset,object,embed,applet,link,meta,base,form,noscript,template,svg,math,audio,video,source,track,canvas,dialog,portal";
const URL_ATTRS = new Set([
  "href", "src", "xlink:href", "action", "formaction", "poster",
  "srcset", "ping", "background", "codebase", "cite", "longdesc",
  "usemap", "lowsrc", "dynsrc", "manifest", "profile", "data",
]);
/** The only URLs a plugin fragment may carry: an in-page anchor or one
 *  image file served from the plugin's own asset root. Anything else is
 *  removed so plugin markup cannot make network requests or navigate. */
const SAFE_PLUGIN_URL = /^(?:#|plugin-asset:\/\/assets\/plugin-assets\/[^/?#]+\/[^?#]*\.(?:svg|png|webp|gif|jpe?g|ico)(?:[?#].*)?$)/i;
/** CSS primitives that execute or bind anything; always rejected. */
const DANGEROUS_CSS = /(@import|expression\s*\(|javascript\s*:|vbscript\s*:|-moz-binding|behavior\s*:|<\/?\s*(?:script|style))/i;
/** A `url(...)` in plugin CSS may only target its own plugin-asset files. */
const CSS_URL_RE = /url\s*\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)/gi;
const SAFE_CSS_URL = /^plugin-asset:\/\/assets\/plugin-assets\/[^/?#]+\/[^?#]*$/i;

/**
 * Reject plugin-authored CSS containing any fetch/exec primitive or a `url()`
 * outside the plugin's own asset root.
 * @param css Plugin CSS text (theme, location style or `<style>` body).
 * @returns The CSS unchanged when safe, otherwise "".
 */
export function sanitizePluginCss(css: string): string {
  if (typeof css !== "string" || !css || css.length > MAX_PLUGIN_CSS) return "";
  if (DANGEROUS_CSS.test(css)) return "";
  const urlRe = new RegExp(CSS_URL_RE.source, CSS_URL_RE.flags);
  let match: RegExpExecArray | null;
  while ((match = urlRe.exec(css)) !== null) {
    const target = (match[1] ?? match[2] ?? match[3] ?? "").trim();
    if (!SAFE_CSS_URL.test(target)) return "";
  }
  return css;
}

/**
 * Remove anything that can execute code, navigate the host or replace the
 * document. Attribute handlers and dangerous URL schemes are stripped.
 * @param html Plugin-authored markup; oversized input is clipped to {@link MAX_PLUGIN_HTML}.
 * @param options Toggle `<style>` retention and `id` stripping.
 * @returns Sanitized markup, or "" for empty/non-string input.
 */
export function sanitizePluginHtml(html: string, options: SanitizeOptions = {}): string {
  if (typeof html !== "string" || !html) return "";
  const clipped = html.length > MAX_PLUGIN_HTML ? html.slice(0, MAX_PLUGIN_HTML) : html;
  const tpl = document.createElement("template");
  tpl.innerHTML = clipped;
  tpl.content.querySelectorAll(DROP_TAGS).forEach((el) => el.remove());
  tpl.content.querySelectorAll("style").forEach((el) => {
    if (!options.allowStyle || !sanitizePluginCss(el.textContent || "")) {
      el.remove();
    }
  });
  tpl.content.querySelectorAll("*").forEach((el) => {
    for (const attr of Array.from(el.attributes)) {
      const name = attr.name.toLowerCase();
      if (name.startsWith("on")) {
        el.removeAttribute(attr.name);
      } else if (name === "srcset") {
        // Multi-URL attribute: no safe form for plugin markup.
        el.removeAttribute(attr.name);
      } else if (URL_ATTRS.has(name) && !SAFE_PLUGIN_URL.test(attr.value.trim())) {
        el.removeAttribute(attr.name);
      } else if (name === "style" && (!sanitizePluginCss(attr.value))) {
        el.removeAttribute(attr.name);
      } else if (options.stripIds && name === "id") {
        el.removeAttribute(attr.name);
      }
    }
  });
  return tpl.innerHTML;
}

/**
 * Sanitize, then resolve the plugin-facing `ea-ui-*` class aliases.
 * @param html Plugin-authored markup.
 * @param options Sanitize options applied before alias translation.
 * @returns Sanitized markup with `ea-ui-*` classes resolved to first-party classes.
 */
export function compilePluginHtml(html: string, options: SanitizeOptions = {}): string {
  return translateEaUiClasses(sanitizePluginHtml(html, options));
}

/**
 * Stable DOM-safe token for a plugin id.
 * @param plugin Plugin identifier; falls back to "plugin" when blank.
 * @returns Slug safe for use in `data` attributes and element ids.
 */
export function pluginDomId(plugin: string): string {
  const safe = String(plugin || "plugin").replace(/[^a-z0-9_-]/gi, "-");
  return safe || "plugin";
}

/**
 * Escape one untrusted value for an HTML attribute.
 * @param text Raw value from a plugin or other untrusted source.
 * @returns Attribute-safe string.
 */
export function escapePluginAttr(text: string): string {
  return escapeAttr(text);
}

/**
 * Keep theme contributions to their documented contract: custom-property
 * overrides on `:root` / `html` / `body`. A theme is data, not a stylesheet
 * that may target arbitrary app selectors.
 * @param css Theme stylesheet text; rejected outright over {@link MAX_PLUGIN_CSS}.
 * @returns Only the whitelisted-selector custom-property blocks, or "" when none.
 */
export function sanitizeThemeCss(css: string): string {
  if (typeof css !== "string" || !css || css.length > MAX_PLUGIN_CSS) return "";
  if (!sanitizePluginCss(css) || /<\s*\/?\s*(script|style)/i.test(css)) return "";
  try {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(css);
    const blocks: string[] = [];
    for (const rule of Array.from(sheet.cssRules)) {
      if (!(rule instanceof CSSStyleRule)) continue;
      const selector = rule.selectorText.trim().toLowerCase();
      if (![":root", "html", "body", "html[data-theme]", "html[data-theme='dark']", "html[data-theme='light']"].includes(selector)) {
        continue;
      }
      const decls: string[] = [];
      for (const prop of Array.from(rule.style)) {
        if (prop.startsWith("--")) {
          const value = rule.style.getPropertyValue(prop).trim();
          if (value && !/[;{}]/.test(value)) decls.push(`${prop}:${value}`);
        }
      }
      if (decls.length) blocks.push(`${rule.selectorText}{${decls.join(";")}}`);
    }
    return blocks.join("\n");
  } catch {
    return "";
  }
}
