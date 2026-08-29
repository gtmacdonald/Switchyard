# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
import yaml

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_SCRIPT = PACKAGE_ROOT / "scripts" / "migrate_profile_yaml_format.py"
PROFILE_YAML_CONFIG_FORMAT = "litellm-profile-yaml-v1"
CONFIG_FORMAT_COMMENT_PREFIX = "# switchyard-config-format:"


@pytest.fixture(scope="module")
def migration():
    spec = spec_from_file_location("migrate_profile_yaml_format", MIGRATION_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_adds_marker_without_changing_yaml_data(migration) -> None:
    source = """model_list:
  - model_name: switchyard
    litellm_params:
      model: provider/model
"""

    updated, changed = migration.migrate_yaml_text(source)

    assert changed is True
    assert updated.startswith(
        f"{CONFIG_FORMAT_COMMENT_PREFIX} {PROFILE_YAML_CONFIG_FORMAT}\n"
    )
    assert yaml.safe_load(updated) == yaml.safe_load(source)


def test_is_idempotent_when_latest_marker_is_present(migration) -> None:
    source = f"{CONFIG_FORMAT_COMMENT_PREFIX} {PROFILE_YAML_CONFIG_FORMAT}\nmodel_list: []\n"

    updated, changed = migration.migrate_yaml_text(source)

    assert changed is False
    assert updated == source


def test_replaces_legacy_marker_and_keeps_other_comments(migration) -> None:
    source = """# switchyard-config-format: litellm-profile-yaml-v0
# profile note
model_list: []
"""

    updated, changed = migration.migrate_yaml_text(source)

    assert changed is True
    assert updated.splitlines()[0] == (
        f"{CONFIG_FORMAT_COMMENT_PREFIX} {PROFILE_YAML_CONFIG_FORMAT}"
    )
    assert "# profile note" in updated
    assert "litellm-profile-yaml-v0" not in updated
    assert updated.count(CONFIG_FORMAT_COMMENT_PREFIX) == 1


def test_removes_late_duplicate_marker_without_changing_yaml_data(migration) -> None:
    source = """model_list: []
# switchyard-config-format: litellm-profile-yaml-v0
"""

    updated, changed = migration.migrate_yaml_text(source)

    assert changed is True
    assert updated.splitlines()[0] == (
        f"{CONFIG_FORMAT_COMMENT_PREFIX} {PROFILE_YAML_CONFIG_FORMAT}"
    )
    assert "litellm-profile-yaml-v0" not in updated
    assert updated.count(CONFIG_FORMAT_COMMENT_PREFIX) == 1
    assert yaml.safe_load(updated) == yaml.safe_load(source)


def test_preserves_crlf_line_endings(migration) -> None:
    source = "model_list: []\r\n"

    updated, changed = migration.migrate_yaml_text(source)

    assert changed is True
    assert updated.startswith(
        f"{CONFIG_FORMAT_COMMENT_PREFIX} {PROFILE_YAML_CONFIG_FORMAT}\r\n"
    )
