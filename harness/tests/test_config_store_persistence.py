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

"""Regression tests for settings persistence.

The bug class these cover: a panel setting was written to disk but never read
back, or an unrelated settings save erased a group it did not own.  Both made
a setting look like it "was not saved" after an app restart.
"""


from pathlib import Path

import pytest


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Point the active store root at an isolated directory."""
    from encre import config_store
    from encre.kernel import services as kernel_services
    from encre.storage.file_store import FileStore

    kernel_services.set_store(FileStore(root=tmp_path))
    return config_store


def test_save_config_preserves_independent_groups(store) -> None:
    """A config save must not erase plugin settings or hooks."""
    store.set_plugin_config("plugin_config/demo/accent", "dark")
    store.save_group("hooks", {"general": [{"id": "h1", "event": "session_start"}]})

    store.save_config({"language": "zh", "network_proxy_mode": "manual"})

    assert store.load_group("plugin_config") == {"plugin_config/demo/accent": "dark"}
    assert store.load_group("hooks") == {"general": [{"id": "h1", "event": "session_start"}]}
    assert store.load_settings_file()["network_proxy_mode"] == "manual"


def test_encre_config_save_preserves_plugin_config(store) -> None:
    """``EncreConfig.save()`` is the cold-exit path; plugin values must survive."""
    from encre.config import EncreConfig

    store.set_plugin_config("plugin_config/demo/rows", "3")

    EncreConfig().save()

    assert store.load_group("plugin_config") == {"plugin_config/demo/rows": "3"}


def test_set_plugin_config_merges_and_validates(store) -> None:
    """Writes merge single keys and reject keys outside the namespace."""
    store.set_plugin_config("plugin_config/demo/a", "1")
    store.set_plugin_config("plugin_config/demo/b", "2")

    assert store.load_group("plugin_config") == {
        "plugin_config/demo/a": "1",
        "plugin_config/demo/b": "2",
    }
    with pytest.raises(ValueError):
        store.set_plugin_config("language", "en")


def test_panel_keys_cover_every_restored_setting() -> None:
    """The panel snapshot key list must contain the UI keys and the proxy keys."""
    from encre.config_store import PANEL_SETTING_KEYS, UI_SETTING_KEYS

    assert PANEL_SETTING_KEYS >= UI_SETTING_KEYS
    assert {
        "network_proxy_mode",
        "network_proxy_scheme",
        "network_proxy_host",
        "network_proxy_port",
        "network_proxy_username",
        "network_proxy_password",
        "network_proxy_bypass",
        "device_permissions",
    } <= PANEL_SETTING_KEYS
