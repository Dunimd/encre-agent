#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""Extract the first-three-seconds storyboard segments from a breakdown result.

This helper builds the structured context used by the hook-analysis skill: it
takes the full multimodal storyboard breakdown of a video and keeps only the
segments that fall within the first three seconds, which is the window that
determines whether a hook retains the viewer.

Usage:
    python scripts/analyze_hook_segments.py <breakdown_json_file>
    cat breakdown.json | python scripts/analyze_hook_segments.py -

Examples:
    python scripts/analyze_hook_segments.py breakdown_result.json
    echo '{"segments":[...]}' | python scripts/analyze_hook_segments.py -
"""

from __future__ import annotations

import json
import sys


def analyze_hook_segments(breakdown_data: dict) -> dict:
    """Extract and analyse the first-three-seconds storyboard segments.

    Walks the segment list in time order and accumulates segments until the
    cumulative end time reaches three seconds, then packs the selected segments
    (with key-frame images where vision data is available) into a context dict
    that the caller can hand to a vision-capable model.

    Args:
        breakdown_data: The full storyboard breakdown result (contains a
            ``segments`` list).

    Returns:
        A dict describing the analysed first-three-seconds context, including
        the selected segments and aggregate statistics. If no segments are
        present, an error context is returned instead.
    """
    segments = breakdown_data.get("segments", [])

    if not segments:
        return {
            "error": "没有分镜数据",
            "segment_count": 0,
            "total_duration": 0,
            "segments": [],
        }

    # Keep only the segments that fall within the first three seconds.
    first_segments = []
    cumulative_time = 0

    for seg in segments:
        end_time = seg.get("end_time", 0)
        if cumulative_time >= 3.0 and first_segments:
            break
        first_segments.append(seg)
        cumulative_time = end_time

    # Build the context with aggregate statistics over the selected window.
    context = {
        "segment_count": len(first_segments),
        "total_duration": cumulative_time,
        "total_video_segments": len(segments),
        "analysis_mode": "multimodal",
        "segments": [],
    }

    # Populate the detail for each retained segment.
    for s in first_segments:
        frame_urls = s.get("frame_urls", [])

        segment_info = {
            "index": s.get("segment_index", 0),
            "start_time": s.get("start_time", 0),
            "end_time": s.get("end_time", 0),
            "duration": s.get("duration", 0),
            "visual_content": s.get("visual_content", ""),
            "speech_text": s.get("speech_text", ""),
            "shot_type": s.get("shot_type", ""),
            "camera_movement": s.get("camera_movement", ""),
            "function_tag": s.get("function_tag", ""),
            "headline": s.get("headline", ""),
            "content_tags": s.get("content_tags", []),
            "voice_type": s.get("voice_type", ""),
            "clip_url": s.get("clip_url", ""),
        }

        # Attach frame images (when vision is available), capped at three.
        if frame_urls:
            segment_info["frame_images"] = [
                {"type": "image_url", "image_url": {"url": url}}
                for url in frame_urls[:3]
            ]
            segment_info["frame_count"] = len(frame_urls)
        else:
            segment_info["frame_images"] = []
            segment_info["frame_count"] = 0

        context["segments"].append(segment_info)

    total_frames = sum(s.get("frame_count", 0) for s in context["segments"])
    print(
        f"First-three-seconds extraction done: {len(first_segments)} segments, "
        f"total {cumulative_time:.1f}s, {total_frames} key frames",
        file=sys.stderr,
    )

    return context


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python analyze_hook_segments.py <breakdown_json_file>")
        print("       cat breakdown.json | python analyze_hook_segments.py -")
        sys.exit(1)

    source = sys.argv[1]

    if source == "-":
        data = json.load(sys.stdin)
    else:
        with open(source, "r", encoding="utf-8") as f:
            data = json.load(f)

    result = analyze_hook_segments(data)
    print(json.dumps(result, ensure_ascii=False, indent=2))
