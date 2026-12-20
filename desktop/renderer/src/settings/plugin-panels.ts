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
 * Settings → Plugins panel.
 *
 * The list reuses the market's own components (one list, one set of rules —
 * the panel mounts a `Market` with `mode: "installed"`), but the page a click
 * opens is a pure settings sheet rendered by the same class: no store tabs,
 * no install buttons — the identity header and the plugin's README and
 * declared capabilities lie flat in one settings-style scroll.
 *
 * The store front's Settings button hands over here: `__encreOpenSettings`
 * opens this panel, then `__encreOpenInstalledPlugin` brings the plugin's
 * page up.
 */

import { Market } from "../features/market.js";

let _store: Market | null = null;

/** Renders the plugins panel (called on panel switch and snapshot change). */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function renderPluginPanelImpl(this: any): void {
  const panel = this.panels.plugins as HTMLElement | undefined;
  if (!panel) return;
  if (!_store) _store = new Market(panel, { mode: "installed", embedded: true });
  _store.mount();
}

/** Land on one installed plugin's settings page (market Settings hand-off). */
function openInstalledPlugin(name: string): void {
  if (!_store) return;
  _store.mount();
  _store.openPlugin(name);
}

/** Open the add-plugin editor inside this panel (market Add hand-off). */
function openAddPlugin(): void {
  if (!_store) return;
  _store.mount();
  _store.openAddPanel();
}

(window as any).__encreOpenInstalledPlugin = openInstalledPlugin;
(window as any).__encreOpenAddPlugin = openAddPlugin;
