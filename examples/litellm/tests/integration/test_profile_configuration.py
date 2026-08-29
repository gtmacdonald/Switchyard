# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml
from litellm.proxy.types_utils.utils import get_instance_fn
from switchyard_litellm import RandomRoutingPlugin, StageRoutingPlugin
from switchyard_litellm.configuration import (
    CONFIG_ENV,
    load_routing_plugin_from_environment,
)

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PROFILE_ROOT = PACKAGE_ROOT / "deployment" / "profiles"
MIGRATION_SCRIPT = PACKAGE_ROOT / "scripts" / "migrate_profile_yaml_format.py"
PLUGIN_PATH = "switchyard_litellm.configuration.configured_plugin.ROUTING_PLUGIN"
PROFILE_YAML_CONFIG_FORMAT = "litellm-profile-yaml-v1"
CONFIG_FORMAT_COMMENT_PREFIX = "# switchyard-config-format:"


def _expected_models() -> list[dict[str, object]]:
    return [
        {
            "model_name": "switchyard",
            "litellm_params": {
                "model": "openrouter/openai/gpt-5.6-sol",
                "api_key": "os.environ/OPENROUTER_API_KEY",
            },
        },
        {
            "model_name": "switchyard",
            "litellm_params": {
                "model": "openrouter/openai/gpt-5.6-terra",
                "api_key": "os.environ/OPENROUTER_API_KEY",
            },
        },
    ]


def _yaml_config_format_version(path: Path) -> str | None:
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(CONFIG_FORMAT_COMMENT_PREFIX):
            return stripped.removeprefix(CONFIG_FORMAT_COMMENT_PREFIX).strip()
        if not stripped.startswith("#"):
            return None
    return None


def _run_migration_script(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(MIGRATION_SCRIPT), *(str(arg) for arg in args)],
        check=False,
        text=True,
        capture_output=True,
    )


def test_environment_loader_requires_a_path() -> None:
    with pytest.raises(ValueError, match=CONFIG_ENV):
        load_routing_plugin_from_environment({})


def test_environment_loader_uses_the_configured_path(tmp_path: Path) -> None:
    config_path = tmp_path / "switchyard.toml"
    config_path.write_text('algorithm = "random"\nseed = 9\n')

    plugin = load_routing_plugin_from_environment({CONFIG_ENV: str(config_path)})

    assert isinstance(plugin, RandomRoutingPlugin)


def test_checked_in_profiles_separate_models_from_routing_policy() -> None:
    expected_policies = {
        "stage": {
            "algorithm": "stage",
            "picker": "efficient_first",
            "confidence_threshold": 0.5,
            "recent_window": 3,
            "only_on_wrong_signal_escalation": True,
            "escalation_note": "The efficient tier failed; continue from its work.",
            "deescalation_note": "The capable tier completed the recovery.",
            "capable_system_prompt": "Handle this request as the capable tier.",
            "efficient_system_prompt": "Handle this request as the efficient tier.",
        },
        "random": {"algorithm": "random", "seed": 6},
    }

    for profile, policy in expected_policies.items():
        profile_root = PROFILE_ROOT / profile
        assert tomllib.loads((profile_root / "switchyard.toml").read_text()) == policy
        litellm_yaml = profile_root / "litellm.yaml"
        assert _yaml_config_format_version(litellm_yaml) == PROFILE_YAML_CONFIG_FORMAT
        assert yaml.safe_load(litellm_yaml.read_text()) == {
            "model_list": _expected_models(),
            "router_settings": {"plugins": [PLUGIN_PATH]},
            "litellm_settings": {"callbacks": [PLUGIN_PATH]},
        }


def test_regression_profile_yaml_format_migration_check_then_apply(
    tmp_path: Path,
) -> None:
    profile = tmp_path / "profiles" / "stage"
    profile.mkdir(parents=True)
    litellm_yaml = profile / "litellm.yaml"
    litellm_yaml.write_text("model_list: []\n", encoding="utf-8")

    check = _run_migration_script("--check", tmp_path / "profiles")
    assert check.returncode == 1
    assert "needs migration:" in check.stdout
    assert litellm_yaml.read_text(encoding="utf-8") == "model_list: []\n"

    apply = _run_migration_script(tmp_path / "profiles")
    assert apply.returncode == 0, apply.stderr
    assert "migrated:" in apply.stdout
    assert _yaml_config_format_version(litellm_yaml) == PROFILE_YAML_CONFIG_FORMAT

    clean = _run_migration_script("--check", tmp_path / "profiles")
    assert clean.returncode == 0, clean.stderr
    assert "all profile YAML files already match" in clean.stdout


def test_regression_profile_yaml_format_migration_dry_run_does_not_write(
    tmp_path: Path,
) -> None:
    profile = tmp_path / "profiles" / "stage"
    profile.mkdir(parents=True)
    litellm_yaml = profile / "litellm.yaml"
    source = "model_list: []\n"
    litellm_yaml.write_text(source, encoding="utf-8")

    result = _run_migration_script("--dry-run", tmp_path / "profiles")

    assert result.returncode == 0, result.stderr
    assert "would migrate:" in result.stdout
    assert litellm_yaml.read_text(encoding="utf-8") == source


def test_regression_profile_yaml_format_migration_rejects_missing_paths(
    tmp_path: Path,
) -> None:
    missing_path = tmp_path / "missing"

    result = _run_migration_script("--check", missing_path)

    assert result.returncode == 2
    assert f"profile path does not exist: {missing_path}" in result.stderr


@pytest.mark.parametrize(
    ("profile", "plugin_type"),
    [("stage", StageRoutingPlugin), ("random", RandomRoutingPlugin)],
)
def test_litellm_resolves_the_profile_configured_plugin(
    monkeypatch: pytest.MonkeyPatch,
    profile: str,
    plugin_type: type[StageRoutingPlugin] | type[RandomRoutingPlugin],
) -> None:
    profile_root = PROFILE_ROOT / profile
    monkeypatch.setenv(CONFIG_ENV, str(profile_root / "switchyard.toml"))
    sys.modules.pop("switchyard_litellm.configuration.configured_plugin", None)

    plugin = get_instance_fn(
        value=PLUGIN_PATH,
        config_file_path=str(profile_root / "litellm.yaml"),
    )

    assert isinstance(plugin, plugin_type)
