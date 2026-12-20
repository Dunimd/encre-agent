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
 * Data-arrival registry.
 *
 * Every data-backed surface shows the unified circular spinner until its first
 * authoritative snapshot (even an empty one) has arrived. A surface with at
 * least one real record already in hand is never treated as loading, so an
 * incremental push drops the spinner the moment the first item lands.
 *
 * Arrival is marked only at the state/stream boundary that applies the real
 * response (including empty responses), never by the view. Views call
 * `isDataLoading(domain, hasData)` and render `loadingCenter()` while true.
 */

export type DataDomain =
  | "sessions"
  | "archivedSessions"
  | "workspaces"
  | "config"
  | "gateway"
  | "hooks"
  | "memory"
  | "memoryGraph"
  | "globalRules"
  | "library"
  | "usage"
  | "automationJobs"
  | "automationHistory"
  | "notifications";

const arrived = new Set<DataDomain>();

/** Marks a domain's first authoritative snapshot as received. */
export function markDataArrived(domain: DataDomain): boolean {
  if (arrived.has(domain)) return false;
  arrived.add(domain);
  return true;
}

/** True once the domain's first snapshot has been applied. */
export function dataArrived(domain: DataDomain): boolean {
  return arrived.has(domain);
}

/**
 * Whether a surface for `domain` is still waiting on its first data.
 * `hasData` means at least one real record is already present — any value
 * there immediately ends the loading state without waiting for the snapshot.
 */
export function isDataLoading(domain: DataDomain, hasData = false): boolean {
  return !hasData && !arrived.has(domain);
}