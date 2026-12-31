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

from __future__ import annotations

__doc__ = """Multimodal backend SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'AudioResult': 'encre.backends.multimodal',
    'BatchListResponse': 'encre.backends.multimodal',
    'BatchObject': 'encre.backends.multimodal',
    'BatchRequest': 'encre.backends.multimodal',
    'EmbeddingResponse': 'encre.backends.multimodal',
    'EmbeddingResult': 'encre.backends.multimodal',
    'FileListResponse': 'encre.backends.multimodal',
    'FileObject': 'encre.backends.multimodal',
    'FineTuneEvent': 'encre.backends.multimodal',
    'FineTuneHyperparameters': 'encre.backends.multimodal',
    'FineTuneJob': 'encre.backends.multimodal',
    'FineTuneJobList': 'encre.backends.multimodal',
    'IMAGE_EXTENSION_MIMES': 'encre.backends.multimodal',
    'IMAGE_PART_TYPES': 'encre.backends.multimodal',
    'ImageGenerationResponse': 'encre.backends.multimodal',
    'ImageResult': 'encre.backends.multimodal',
    'MULTIMODAL_INPUT_KINDS': 'encre.backends.multimodal',
    'ModerationCategory': 'encre.backends.multimodal',
    'ModerationResponse': 'encre.backends.multimodal',
    'ModerationResult': 'encre.backends.multimodal',
    'MultimodalMixin': 'encre.backends.multimodal',
    'PROBE_CHAT_TIMEOUT': 'encre.backends.multimodal',
    'PROBE_REASONING_TIMEOUT': 'encre.backends.multimodal',
    'PROBE_TOTAL_TIMEOUT': 'encre.backends.multimodal',
    'ProbeTimeoutError': 'encre.backends.multimodal',
    'ProviderFileContent': 'encre.backends.multimodal',
    'RealtimeSession': 'encre.backends.multimodal',
    'RealtimeSessionConfig': 'encre.backends.multimodal',
    'ResponseObject': 'encre.backends.multimodal',
    'build_text_attachments': 'encre.backends.multimodal',
    'build_user_content_blocks': 'encre.backends.multimodal',
    'declared_multimodal_kinds': 'encre.backends.multimodal',
    'dehydrate_image_paths': 'encre.backends.multimodal',
    'describe_image_attachment': 'encre.backends.multimodal',
    'extract_image_source': 'encre.backends.multimodal',
    'extract_image_url': 'encre.backends.multimodal',
    'extract_media_source': 'encre.backends.multimodal',
    'hydrate_image_paths': 'encre.backends.multimodal',
    'image_mime_for_path': 'encre.backends.multimodal',
    'lru_cache': 'encre.backends.multimodal',
    'media_kind_of': 'encre.backends.multimodal',
    'media_mime_for_attachment': 'encre.backends.multimodal',
    'normalize_image_payload': 'encre.backends.multimodal',
    'probe_backend_capabilities': 'encre.backends.multimodal',
    'probe_multimodal_support': 'encre.backends.multimodal',
    'probe_reasoning_levels': 'encre.backends.multimodal',
    'read_attachment_payload': 'encre.backends.multimodal',
    'sniff_image_mime': 'encre.backends.multimodal',
    'validate_chat': 'encre.backends.multimodal',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)
