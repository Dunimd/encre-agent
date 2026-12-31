#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

"""Google Chat ``cardsV2`` conversion helpers and card outbound mixin."""

from typing import Any, Dict, List, Optional

from googleapiclient.errors import HttpError

from encre.pluginapi.gateway import SendResult

from .common import (
    _CARD_WIDGET_TYPES,
    _RETRYABLE_HTTP_STATUSES,
    _is_retryable_error,
    _redact_sensitive,
    format_message,
    logger,
)


def _required_str(mapping: Dict[str, Any], key: str, context: str) -> str:
    """Fetch a non-empty string field from *mapping* or raise ``ValueError``.

    Card/widget validation is deliberately strict: Google silently drops
    cards containing malformed widgets, so failing at authoring time with a
    ``ValueError`` that names the owning context is preferable to shipping a
    silently-empty Chat card.
    """
    value = mapping.get(key)
    if value is None:
        raise ValueError(f"{context}.{key} is required")
    value = str(value).strip()
    if not value:
        raise ValueError(f"{context}.{key} is required")
    return value


def _button_to_chat(button: Dict[str, Any]) -> Dict[str, Any]:
    """Convert an Encre button spec to a Chat ``buttonList`` button."""
    text = _required_str(button, "text", "button")
    action = _required_str(button, "action", "button")
    raw_params = button.get("parameters") or {}
    if not isinstance(raw_params, dict):
        raise ValueError("button.parameters must be an object")
    parameters = [{"key": str(key), "value": str(value)} for key, value in sorted(raw_params.items())]
    return {
        "text": text,
        "onClick": {"action": {"function": action, "parameters": parameters}},
    }


def _widget_to_chat(widget: Dict[str, Any]) -> Dict[str, Any]:
    """Convert one Encre card widget spec to a Chat ``cardsV2`` widget."""
    if not isinstance(widget, dict):
        raise ValueError("card widgets must be objects")
    widget_type = str(widget.get("type") or "").strip()
    if widget_type not in _CARD_WIDGET_TYPES:
        raise ValueError(f"unsupported widget type: {widget_type or '<missing>'}")

    if widget_type in {"text", "text_paragraph"}:
        return {"textParagraph": {"text": format_message(_required_str(widget, "text", "widget"))}}
    if widget_type == "decorated_text":
        decorated: Dict[str, Any] = {
            "text": format_message(_required_str(widget, "text", "widget")),
            "wrapText": bool(widget.get("wrap_text", True)),
        }
        if widget.get("top_label"):
            decorated["topLabel"] = str(widget["top_label"])
        if widget.get("bottom_label"):
            decorated["bottomLabel"] = str(widget["bottom_label"])
        return {"decoratedText": decorated}
    if widget_type == "divider":
        return {"divider": {}}
    if widget_type == "image":
        image = {"imageUrl": _required_str(widget, "image_url", "widget")}
        if widget.get("alt_text"):
            image["altText"] = str(widget["alt_text"])
        return {"image": image}
    if widget_type in {"buttons", "button_list"}:
        raw_buttons = widget.get("buttons") or []
        if not isinstance(raw_buttons, list) or not raw_buttons:
            raise ValueError("button widgets require at least one button")
        return {"buttonList": {"buttons": [_button_to_chat(btn) for btn in raw_buttons]}}
    if widget_type in {"selection", "selection_input"}:
        name = _required_str(widget, "name", "widget")
        raw_items = widget.get("items") or []
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError("selection widgets require at least one item")
        items: List[Dict[str, Any]] = []
        for item in raw_items:
            if not isinstance(item, dict):
                raise ValueError("selection items must be objects")
            items.append(
                {
                    "text": _required_str(item, "text", "selection item"),
                    "value": _required_str(item, "value", "selection item"),
                    "selected": bool(item.get("selected", False)),
                }
            )
        return {
            "selectionInput": {
                "name": name,
                "label": str(widget.get("label") or name),
                "type": str(widget.get("selection_type") or "CHECK_BOX"),
                "items": items,
            }
        }
    raise ValueError(f"unsupported widget type: {widget_type}")


def card_spec_to_cards_v2(card_spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compile a whole Encre card spec into a Chat ``cardsV2`` element."""
    if not isinstance(card_spec, dict):
        raise ValueError("card must be an object")

    raw_sections = card_spec.get("sections") or []
    if not isinstance(raw_sections, list) or not raw_sections:
        raise ValueError("card.sections must contain at least one section")

    sections: List[Dict[str, Any]] = []
    for section in raw_sections:
        if not isinstance(section, dict):
            raise ValueError("card sections must be objects")
        widgets = section.get("widgets") or []
        if not isinstance(widgets, list) or not widgets:
            raise ValueError("card section widgets must contain at least one widget")
        rendered: Dict[str, Any] = {"widgets": [_widget_to_chat(w) for w in widgets]}
        if section.get("header"):
            rendered["header"] = str(section["header"])
        sections.append(rendered)

    card: Dict[str, Any] = {"sections": sections}
    header = card_spec.get("header")
    if header:
        if not isinstance(header, dict):
            raise ValueError("card.header must be an object")
        rendered_header: Dict[str, Any] = {"title": _required_str(header, "title", "card.header")}
        if header.get("subtitle"):
            rendered_header["subtitle"] = str(header["subtitle"])
        if header.get("image_url"):
            rendered_header["imageUrl"] = str(header["image_url"])
            rendered_header["imageType"] = str(header.get("image_type") or "SQUARE")
        if header.get("image_alt_text"):
            rendered_header["imageAltText"] = str(header["image_alt_text"])
        card["header"] = rendered_header

    return {"cardId": str(card_spec.get("card_id") or "encre-card"), "card": card}


class _GoogleChatCardsMixin:
    """Card and clarification outbound methods for ``GoogleChatAdapter``."""

    async def send_card(
        self,
        chat_id: str,
        card: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a rich card compiled by `card_spec_to_cards_v2`."""
        body: Dict[str, Any] = {"cardsV2": [card]}
        thread_id = self._resolve_thread_id(None, metadata, chat_id=chat_id)
        if thread_id:
            body["thread"] = {"name": thread_id}
        try:
            result = await self._create_message(chat_id, body)
            result.raw_response = result.raw_response or {"cardsV2": body["cardsV2"]}
            return result
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            return SendResult(
                success=False,
                error=_redact_sensitive(str(exc)),
                retryable=status in _RETRYABLE_HTTP_STATUSES,
            )
        except Exception as exc:
            logger.debug("send_card failed", exc_info=True)
            return SendResult(
                success=False,
                error=_redact_sensitive(str(exc)),
                retryable=_is_retryable_error(exc),
            )

    async def send_clarify(
        self,
        chat_id: str,
        question: str,
        choices: Optional[list],
        clarify_id: str,
        session_key: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Render an agent clarification as a Chat card with reply buttons.

        Google Chat has no native quick-reply or poll widget, so choices
        become a ``buttonList`` where each button fires the synthetic
        ``encre_clarify`` action. Button labels are capped at 80 chars (Chat
        truncates silently beyond that) and an explicit "Other / type
        answer" escape hatch is always appended, since Chat buttons cannot
        capture free text.
        """
        if not choices:
            return await self.send(chat_id, question, metadata=metadata)

        buttons: List[Dict[str, Any]] = []
        for choice in choices:
            choice_text = str(choice).strip()
            if not choice_text:
                continue
            label = choice_text if len(choice_text) <= 80 else choice_text[:77] + "..."
            buttons.append(
                {
                    "text": label,
                    "action": "encre_clarify",
                    "parameters": {
                        "clarify_id": clarify_id,
                        "choice": choice_text,
                    },
                }
            )
        buttons.append(
            {
                "text": "Other / type answer",
                "action": "encre_clarify",
                "parameters": {
                    "clarify_id": clarify_id,
                    "choice": "__other__",
                },
            }
        )

        card = card_spec_to_cards_v2(
            {
                "card_id": f"clarify-{clarify_id}",
                "header": {"title": "Question"},
                "sections": [
                    {
                        "widgets": [
                            {"type": "text", "text": f"❌{question}"},
                            {"type": "buttons", "buttons": buttons},
                        ]
                    }
                ],
            }
        )
        result = await self.send_card(chat_id, card, metadata=metadata)
        if result.success:
            self._clarify_state[clarify_id] = session_key
            return result
        return await self.send(chat_id, question, metadata=metadata)
