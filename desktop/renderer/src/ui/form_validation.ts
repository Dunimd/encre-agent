/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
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
 * Shared form validation UI.
 *
 * Replaces the browser's native validation bubble with the renderer's own
 * inline field state: an error border on the control, an inline `.field-error`
 * message under the form row, and focus on the first invalid field.  Callers
 * can supply a per-field validator (`FieldValidationRule.validate`) so each
 * field enforces its own required/format rules while sharing one presentation
 * and error-clearing lifecycle.  Every form that marks inputs with `required`
 * can reuse this without per-dialog styling.
 */

import { t } from "../features/i18n.js";
import { escapeHtml } from "../core/text.js";

export type ValidatableField = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;

/** Per-field validation rule supplied by the form's caller.  `validate`
 *  receives the trimmed value and returns a localized error message when the
 *  value is invalid, or `null`/`undefined` when it passes. */
export interface FieldValidationRule {
  /** Overrides the control's own `required` attribute. */
  required?: boolean;
  validate?: (value: string, field: ValidatableField, label: string) => string | null | undefined;
}

/** Map keyed by `data-connector-key`, then `name`, then `id`. */
export type FieldValidationRules = Record<string, FieldValidationRule>;

export interface FieldValidationIssue {
  field: ValidatableField;
  label: string;
  message: string;
}

export interface FieldValidationResult {
  valid: boolean;
  first: ValidatableField | null;
  issues: FieldValidationIssue[];
}

export interface FieldValidationOptions {
  /** Rules keyed per field, or a resolver receiving each control. */
  rules?: FieldValidationRules | ((field: ValidatableField) => FieldValidationRule | undefined);
  /** Runs before the first invalid field receives focus, e.g. to reveal the
   *  config page/page section that owns it. */
  onBeforeReveal?: (field: ValidatableField) => void;
  /** Custom message builder; defaults to the shared localized
   *  `common.requiredField` template. */
  messages?: (label: string, field: ValidatableField) => string;
}

const INVALID_CLASS = "field-invalid";
const ROW_INVALID_CLASS = "has-field-error";
const ERROR_SELECTOR = ".field-error";
let errorSeq = 0;

function fieldIsEmpty(field: ValidatableField): boolean {
  if (field instanceof HTMLSelectElement) return field.value.trim() === "";
  if (field instanceof HTMLInputElement && (field.type === "checkbox" || field.type === "radio")) {
    return !field.checked;
  }
  return field.value.trim() === "";
}

function cleanLabel(raw: string): string {
  return raw.replace(/\s+/g, " ").replace(/\*/g, "").trim();
}

/** Best human label for a field: aria-label, explicit <label for>, enclosing
 *  `.model-form-row` label, then placeholder/name as a last resort. */
export function fieldLabelText(field: ValidatableField): string {
  const aria = cleanLabel(field.getAttribute("aria-label") || "");
  if (aria) return aria;
  const labelledBy = field.getAttribute("aria-labelledby");
  if (labelledBy) {
    const text = cleanLabel(
      labelledBy
        .split(/\s+/)
        .map((id) => document.getElementById(id)?.textContent || "")
        .join(" "),
    );
    if (text) return text;
  }
  if (field.id) {
    const label = document.querySelector<HTMLLabelElement>(`label[for="${CSS.escape(field.id)}"]`);
    if (label) {
      const clone = label.cloneNode(true) as HTMLElement;
      clone.querySelectorAll(".model-form-required, .model-form-help-btn, .field-error, svg").forEach((el) => el.remove());
      const text = cleanLabel(clone.textContent || "");
      if (text) return text;
    }
  }
  const row = field.closest<HTMLElement>(".model-form-row");
  const rowLabel = row?.querySelector<HTMLElement>(".model-form-label");
  if (rowLabel) {
    const clone = rowLabel.cloneNode(true) as HTMLElement;
    clone.querySelectorAll(".model-form-required, .model-form-help-btn, .field-error, svg").forEach((el) => el.remove());
    const text = cleanLabel(clone.textContent || "");
    if (text) return text;
  }
  return cleanLabel(field.getAttribute("placeholder") || field.getAttribute("name") || "");
}

function fieldErrorElement(field: ValidatableField): HTMLElement | null {
  const id = field.dataset.errorId;
  if (!id) return null;
  return document.getElementById(id);
}

function fieldRule(
  field: ValidatableField,
  rules?: FieldValidationOptions["rules"],
): FieldValidationRule | undefined {
  if (!rules) return undefined;
  if (typeof rules === "function") return rules(field);
  const connectorKey = field.dataset.connectorKey;
  const candidates = [connectorKey, field.name, field.id].filter((k): k is string => !!k);
  for (const key of candidates) {
    if (rules[key]) return rules[key];
  }
  return undefined;
}

/** Clear one field's inline error state and message. */
export function clearFieldError(field: ValidatableField): void {
  field.classList.remove(INVALID_CLASS);
  field.removeAttribute("aria-invalid");
  const old = fieldErrorElement(field);
  if (old) {
    const errorId = old.id;
    old.remove();
    const described = (field.getAttribute("aria-describedby") || "")
      .split(/\s+/)
      .filter((token) => token && token !== errorId);
    if (described.length > 0) field.setAttribute("aria-describedby", described.join(" "));
    else field.removeAttribute("aria-describedby");
  }
  delete field.dataset.errorId;
  const row = field.closest<HTMLElement>(".model-form-row");
  if (row && !row.querySelector(ERROR_SELECTOR)) row.classList.remove(ROW_INVALID_CLASS);
}

/** Clear every inline error inside a form/container. */
export function clearFormErrors(root: ParentNode): void {
  root.querySelectorAll<HTMLElement>(ERROR_SELECTOR).forEach((el) => el.remove());
  root.querySelectorAll<HTMLElement>(`.${INVALID_CLASS}`).forEach((el) => {
    el.classList.remove(INVALID_CLASS);
    el.removeAttribute("aria-invalid");
    delete (el as HTMLElement).dataset.errorId;
  });
  root.querySelectorAll<HTMLElement>(`.${ROW_INVALID_CLASS}`).forEach((el) => el.classList.remove(ROW_INVALID_CLASS));
}

function bindClearOnEdit(field: ValidatableField): void {
  if (field.dataset.validationClearBound === "1") return;
  field.dataset.validationClearBound = "1";
  const onEdit = (): void => clearFieldError(field);
  field.addEventListener("input", onEdit);
  field.addEventListener("change", onEdit);
}

/** Mark one field invalid and place its inline error message under the row. */
export function markFieldError(field: ValidatableField, message: string): void {
  clearFieldError(field);
  const errorId = `field-error-${++errorSeq}`;
  field.dataset.errorId = errorId;
  field.classList.add(INVALID_CLASS);
  field.setAttribute("aria-invalid", "true");
  const described = (field.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
  described.push(errorId);
  field.setAttribute("aria-describedby", described.join(" "));
  bindClearOnEdit(field);

  const errorEl = document.createElement("div");
  errorEl.id = errorId;
  errorEl.className = ERROR_SELECTOR.slice(1);
  errorEl.setAttribute("role", "alert");
  errorEl.title = message;
  errorEl.innerHTML = `<span>${escapeHtml(message)}</span>`;

  const row = field.closest<HTMLElement>(".model-form-row");
  const rowLabel = row?.querySelector<HTMLElement>(".model-form-label");
  if (row && rowLabel) {
    // Place the validation message on the label line, right-aligned beside
    // the field title (e.g. 密码 · 请填写密码).
    row.classList.add(ROW_INVALID_CLASS);
    rowLabel.appendChild(errorEl);
  } else if (row) {
    row.classList.add(ROW_INVALID_CLASS);
    row.appendChild(errorEl);
  } else {
    const anchor = field.closest<HTMLElement>(".model-form-input-wrap, .input-wrapper") ?? field;
    anchor.insertAdjacentElement("afterend", errorEl);
  }
}

/**
 * Validate fields inside `root` that are required or carry a caller-supplied
 * rule.  Empty required fields get the shared localized message; non-empty
 * values run the field's custom `validate` hook, letting every field enforce
 * its own format (URL, e-mail, port, JSON, …).  Marks all invalid fields,
 * clears stale errors on valid ones, and focuses/scrolls to the first issue.
 */
export function validateFields(
  root: ParentNode,
  options: FieldValidationOptions = {},
): FieldValidationResult {
  const fields = Array.from(root.querySelectorAll<ValidatableField>("input, textarea, select"))
    .filter((field) => {
      if (field.disabled) return false;
      if (field instanceof HTMLInputElement && ["hidden", "button", "submit", "reset", "file"].includes(field.type)) {
        return false;
      }
      const rule = fieldRule(field, options.rules);
      return field.required || rule?.required === true || !!rule?.validate;
    });

  clearFormErrors(root);
  const issues: FieldValidationIssue[] = [];
  for (const field of fields) {
    const rule = fieldRule(field, options.rules);
    const label = fieldLabelText(field);
    const required = rule?.required ?? field.required;
    const empty = fieldIsEmpty(field);
    let message = "";
    if (empty) {
      if (!required) continue;
      message = options.messages?.(label, field)
        ?? (label ? t("common.requiredField", { field: label }) : t("common.pleaseFillRequired"));
    } else if (rule?.validate) {
      message = rule.validate(field.value.trim(), field, label) ?? "";
    }
    if (!message) continue;
    markFieldError(field, message);
    issues.push({ field, label, message });
  }

  const first = issues[0]?.field ?? null;
  if (first) {
    options.onBeforeReveal?.(first);
    first.focus({ preventScroll: true });
    first.scrollIntoView({ block: "nearest" });
  }
  return { valid: issues.length === 0, first, issues };
}