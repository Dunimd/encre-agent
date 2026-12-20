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
 * Data center — the Encre Agent Desktop Subwindow (ESD) page that shows and
 * manages everything under the Encre data root.
 *
 * Entry point: `mountDataCenter(container)` is called from `app.ts` when a tab
 * whose view id is `data-center` is rendered — the same tier as `logs` or a
 * legal document, not a webview.
 *
 * Layout of this feature:
 *
 * | file          | responsibility                                        |
 * | ------------- | ----------------------------------------------------- |
 * | `types.ts`    | domain types + the `DataProvider` contract            |
 * | `registry.ts` | what data *can* exist (categories + module metadata)  |
 * | `provider.ts` | what data *does* exist (survey from the core server)  |
 * | `pie.ts`      | the donut chart and its hover behaviour               |
 * | `home.ts`     | landing page: category tiles + chart                  |
 * | `category.ts` | one category's module list (drill-in page)            |
 * | `index.ts`    | mounting + navigation state                           |
 *
 * Navigation mirrors the automation sub-pages: the home page and the category
 * page swap wholesale inside the tab, and the breadcrumb's root is the way
 * back. Reached from Settings → Data → Data Center.
 */

import { onLocaleChange } from "../i18n.js";
import { CategoryPage } from "./category.js";
import { HomeView } from "./home.js";
import { ModulePage } from "./module.js";
import { CoreProvider } from "./provider.js";
import { TracePage } from "./trace.js";
import type { DataProvider } from "./types.js";

/** Returned by {@link mountDataCenter} so the tab can tear the page down. */
export interface DataCenterHandle {
  destroy(): void;
}

/** Statistics come from core; the renderer never scans the disk itself. */
function createProvider(): DataProvider {
  return new CoreProvider();
}

function paintIcons(root: HTMLElement): void {
  const lucide = (window as unknown as { lucide?: { createIcons?: (o: { root: HTMLElement }) => void } }).lucide;
  lucide?.createIcons?.({ root });
}

/**
 * Builds the data center inside *container*.
 *
 * The container is the tab's `.tab-panel`; its previous content is discarded.
 */
export function mountDataCenter(container: HTMLElement): DataCenterHandle {
  const root = document.createElement("div");
  root.className = "dc-root";
  container.appendChild(root);

  const provider = createProvider();

  // --- navigation ---------------------------------------------------------
  // Only one page exists at a time: home, a category page, a module page, or
  // a session trace. Each deeper level keeps its parents' ids so the breadcrumb
  // can rebuild the whole path.
  let home: HomeView | null = null;
  let category: CategoryPage | null = null;
  let module: ModulePage | null = null;
  let trace: TracePage | null = null;
  let surveyLoaded = false;

  const teardown = (): void => {
    home?.destroy();
    home = null;
    category?.root.remove();
    category = null;
    module?.destroy();
    module = null;
    trace?.destroy();
    trace = null;
  };

  const showHome = (): void => {
    teardown();
    home = new HomeView(root, {
      provider,
      onOpen: showCategory,
    });
    home.refresh(surveyLoaded);
    paintIcons(root);
  };

  const showCategory = (categoryId: string): void => {
    teardown();
    category = new CategoryPage(root, {
      provider,
      categoryId,
      onBack: showHome,
      onOpenModule: showModule,
    });
    paintIcons(root);
  };

  const showModule = (categoryId: string, moduleId: string): void => {
    teardown();
    module = new ModulePage(root, {
      provider,
      categoryId,
      moduleId,
      onBack: () => showCategory(categoryId),
      onRoot: showHome,
      onOpenSession: (sid: string) => showTrace(categoryId, moduleId, sid),
      // A workspace's conversation opens INSIDE the workspace branch: the
      // breadcrumb reads Data Center/Runtime/Workspace/<session>, never the sessions
      // module — the entry path stays visible rather than the storage location.
      onOpenWorkspaceSession: (sid: string) => showTrace(categoryId, "workspaces", sid),
    });
    paintIcons(root);
  };

  const showTrace = (categoryId: string, moduleId: string, sid: string): void => {
    teardown();
    trace = new TracePage(root, {
      provider,
      categoryId,
      moduleId,
      sid,
      onBack: () => showModule(categoryId, moduleId),
      onRoot: showHome,
    });
    paintIcons(root);
  };

  showHome();

  // Statistics arrive from core asynchronously; repaint once they land (or
  // fail — the page stays at zero instead of inventing numbers).
  void provider.load().then(() => {
    surveyLoaded = true;
    home?.refresh(true);
    paintIcons(root);
  });

  const offLocale = onLocaleChange(() => {
    // Rebuild whichever page is showing; ids come from the live instance.
    if (home) {
      home.refresh();
    } else if (trace) {
      showTrace(trace.categoryId, trace.moduleId, trace.sid);
    } else if (module) {
      showModule(module.categoryId, module.moduleId);
    } else if (category) {
      showCategory(category.categoryId);
    }
    paintIcons(root);
  });

  return {
    destroy(): void {
      offLocale();
      root.remove();
    },
  };
}
