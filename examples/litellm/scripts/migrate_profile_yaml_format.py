# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Stamp LiteLLM profile YAML files with the Switchyard config-format marker."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CONFIG_FORMAT_COMMENT_PREFIX = "# switchyard-config-format:"
LATEST_PROFILE_YAML_CONFIG_FORMAT = "litellm-profile-yaml-v1"


def _default_profiles_root() -> Path:
    return Path(__file__).resolve().parents[1] / "deployment" / "profiles"


def _line_break(source: str) -> str:
    first_break = source.find("\n")
    if first_break > 0 and source[first_break - 1] == "\r":
        return "\r\n"
    return "\n"


def profile_yaml_paths(root: Path) -> list[Path]:
    """Return profile YAML files below a deployment profile root."""
    if root.is_file():
        return [root]
    if not root.exists():
        raise FileNotFoundError(f"profile path does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"profile path is not a file or directory: {root}")
    return sorted(path for path in root.glob("*/litellm.yaml") if path.is_file())


def migrate_yaml_text(
    source: str,
    *,
    version: str = LATEST_PROFILE_YAML_CONFIG_FORMAT,
) -> tuple[str, bool]:
    """Return YAML text with exactly one leading config-format comment."""
    marker = f"{CONFIG_FORMAT_COMMENT_PREFIX} {version}"
    newline = _line_break(source)
    lines = source.splitlines(keepends=True)
    marker_newline = newline
    kept_lines: list[str] = []

    for line in lines:
        if line.strip().startswith(CONFIG_FORMAT_COMMENT_PREFIX):
            if line.endswith("\r\n"):
                marker_newline = "\r\n"
            elif line.endswith("\n"):
                marker_newline = "\n"
            continue
        kept_lines.append(line)

    updated = marker + marker_newline + "".join(kept_lines)
    return updated, updated != source


def migrate_file(path: Path, *, version: str, write: bool) -> bool:
    source = path.read_text(encoding="utf-8")
    updated, changed = migrate_yaml_text(source, version=version)
    if changed and write:
        path.write_text(updated, encoding="utf-8")
    return changed


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Migrate Switchyard LiteLLM profile YAML config-format comments.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="YAML files or profile roots to migrate. Defaults to deployment/profiles.",
    )
    parser.add_argument(
        "--version",
        default=LATEST_PROFILE_YAML_CONFIG_FORMAT,
        help="Config-format version to stamp.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="Exit nonzero if any YAML file needs migration.",
    )
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Report files that would change without writing them.",
    )
    args = parser.parse_args(argv)

    inputs = args.paths or [_default_profiles_root()]
    files: list[Path] = []
    try:
        for path in inputs:
            files.extend(profile_yaml_paths(path))
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 2
    files = sorted(dict.fromkeys(files))

    changed: list[Path] = []
    for path in files:
        if migrate_file(path, version=args.version, write=not (args.check or args.dry_run)):
            changed.append(path)

    for path in changed:
        action = "needs migration" if args.check else "would migrate" if args.dry_run else "migrated"
        print(f"{action}: {_display_path(path)}")

    if args.check and changed:
        return 1
    if not changed:
        print("all profile YAML files already match")
    return 0


if __name__ == "__main__":
    sys.exit(main())
