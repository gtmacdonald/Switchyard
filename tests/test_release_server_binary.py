# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

import importlib.util
import stat
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

_MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts/release/package_server_binary.py"
_SPEC = importlib.util.spec_from_file_location("package_server_binary", _MODULE_PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
package_server_binary = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = package_server_binary
_SPEC.loader.exec_module(package_server_binary)


def _write_package_inputs(repo_root: Path) -> None:
    for path in package_server_binary.PACKAGE_DOCS:
        full_path = repo_root / path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(f"{path}\n")


def test_creates_tarball_for_unix_targets(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    _write_package_inputs(repo_root)
    binary = repo_root / "target/aarch64-apple-darwin/release/switchyard-server"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)

    archive_path = package_server_binary.create_archive(
        binary=binary,
        target="aarch64-apple-darwin",
        version="0.2.0",
        out_dir=tmp_path / "dist",
        repo_root=repo_root,
    )

    assert archive_path.name == "switchyard-server-0.2.0-aarch64-apple-darwin.tar.gz"
    with tarfile.open(archive_path) as archive:
        names = set(archive.getnames())
        binary_member = archive.getmember(
            "switchyard-server-0.2.0-aarch64-apple-darwin/switchyard-server"
        )

    assert "switchyard-server-0.2.0-aarch64-apple-darwin/BUILDINFO.txt" in names
    assert "switchyard-server-0.2.0-aarch64-apple-darwin/LICENSE" in names
    assert "switchyard-server-0.2.0-aarch64-apple-darwin/NOTICE" in names
    assert binary_member.mode & stat.S_IXUSR


def test_creates_zip_for_windows_targets(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    _write_package_inputs(repo_root)
    binary = repo_root / "target/x86_64-pc-windows-msvc/release/switchyard-server.exe"
    binary.parent.mkdir(parents=True)
    binary.write_text("exe")

    archive_path = package_server_binary.create_archive(
        binary=binary,
        target="x86_64-pc-windows-msvc",
        version="dev-abc123",
        out_dir=tmp_path / "dist",
        repo_root=repo_root,
    )

    assert archive_path.name == "switchyard-server-dev-abc123-x86_64-pc-windows-msvc.zip"
    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())

    assert "switchyard-server-dev-abc123-x86_64-pc-windows-msvc/switchyard-server.exe" in names
    assert "switchyard-server-dev-abc123-x86_64-pc-windows-msvc/BUILDINFO.txt" in names


def test_rejects_missing_package_inputs(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    binary = repo_root / "target/x86_64-unknown-linux-gnu/release/switchyard-server"

    with pytest.raises(ValueError, match="missing package inputs"):
        package_server_binary.create_archive(
            binary=binary,
            target="x86_64-unknown-linux-gnu",
            version="0.2.0",
            out_dir=tmp_path / "dist",
            repo_root=repo_root,
        )
