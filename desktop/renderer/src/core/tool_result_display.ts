/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 *
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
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
 * Display sanitization for tool results.
 *
 * The backend wraps model-facing tool output in prompt-injection fences
 * (`screen_tool_output` markers and `<untrusted_tool_result>` delimiters).
 * Those fences belong to the model prompt, never to the user interface.
 * Tool cards and sub-agent views must strip them before rendering.
 */

const SAFETY_FENCE_RE =
  /\[encre\.safety\] WARNING: untrusted tool output[^\n]*\r?\n?<<<UNTRUSTED_TOOL_OUTPUT>>>\r?\n?([\s\S]*?)\r?\n?<<<END_UNTRUSTED_TOOL_OUTPUT>>>/;
const UNTRUSTED_TAG_RE = /<\/?untrusted_tool_result(?:\s+[^>]*)?>/g;
const DANGLING_TAG_ATTR_RE = /^\s*source="[^"]*"\s*/;

/** Remove model-facing safety/untrusted envelopes from display text. */
export function stripToolResultEnvelopes(input: string): string {
  let text = typeof input === "string" ? input : "";
  for (let i = 0; i < 4; i++) {
    const before = text;
    text = text.replace(UNTRUSTED_TAG_RE, "").trim();
    const fenced = text.match(SAFETY_FENCE_RE);
    if (fenced) {
      const leading = text.slice(0, fenced.index).replace(DANGLING_TAG_ATTR_RE, "").trim();
      const inner = fenced[1].trim();
      const trailing = text.slice((fenced.index ?? 0) + fenced[0].length).trim();
      text = [leading, inner, trailing].filter(Boolean).join("\n");
    }
    if (text === before) break;
  }
  return text;
}