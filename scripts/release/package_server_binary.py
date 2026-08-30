#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Package a built switchyard-server binary for GitHub release artifacts."""

from __future__ import annotations

import argparse
import io
import stat
import sys
import tarfile
import zipfile
from pathlib import Path

PACKAGE_NAME = "switchyard-server"
PACKAGE_DOCS = (
    Path("README.md"),
    Path("LICENSE"),
    Path("NOTICE"),
    Path("crates/switchyard-server/README.md"),
    Path("crates/switchyard-server/CONFIGURATION.md"),
)


def archive_format(target: str) -> str:
    """Return the archive format for a Rust target triple."""
    if "windows" in target:
        return "zip"
    return "tar.gz"


def packaged_binary_name(target: str) -> str:
    """Return the binary name that should appear inside the archive."""
    if "windows" in target:
        return f"{PACKAGE_NAME}.exe"
    return PACKAGE_NAME


def archive_stem(version: str, target: str) -> str:
    """Return the release archive stem."""
    safe_version = version.replace("/", "-")
    return f"{PACKAGE_NAME}-{safe_version}-{target}"


def build_info(version: str, target: str) -> str:
    """Return the small provenance file included in every archive."""
    return (
        f"package: {PACKAGE_NAME}\n"
        f"version: {version}\n"
        f"target: {target}\n"
        "binary: switchyard-server\n"
    )


def _payload(repo_root: Path, binary: Path, version: str, target: str) -> list[tuple[Path, str]]:
    root = archive_stem(version, target)
    payload = [(binary, f"{root}/{packaged_binary_name(target)}")]
    payload.extend((repo_root / path, f"{root}/{path.as_posix()}") for path in PACKAGE_DOCS)
    return payload


def _validate_payload(payload: list[tuple[Path, str]]) -> None:
    missing = [str(path) for path, _ in payload if not path.is_file()]
    if missing:
        raise ValueError(f"missing package inputs: {', '.join(missing)}")


def _write_tar_gz(
    archive_path: Path,
    payload: list[tuple[Path, str]],
    *,
    version: str,
    target: str,
) -> None:
    with tarfile.open(archive_path, "w:gz") as archive:
        for source, arcname in payload:
            info = archive.gettarinfo(source, arcname)
            if arcname.endswith(packaged_binary_name(target)):
                info.mode |= stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
            with source.open("rb") as file:
                archive.addfile(info, file)

        data = build_info(version, target).encode()
        info = tarfile.TarInfo(f"{archive_stem(version, target)}/BUILDINFO.txt")
        info.size = len(data)
        info.mode = 0o644
        archive.addfile(info, fileobj=io.BytesIO(data))


def _write_zip(
    archive_path: Path,
    payload: list[tuple[Path, str]],
    *,
    version: str,
    target: str,
) -> None:
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for source, arcname in payload:
            archive.write(source, arcname)
        archive.writestr(f"{archive_stem(version, target)}/BUILDINFO.txt", build_info(version, target))


def create_archive(
    *,
    binary: Path,
    target: str,
    version: str,
    out_dir: Path,
    repo_root: Path,
) -> Path:
    """Create a switchyard-server release archive and return its path."""
    payload = _payload(repo_root, binary, version, target)
    _validate_payload(payload)
    out_dir.mkdir(parents=True, exist_ok=True)

    suffix = archive_format(target)
    archive_path = out_dir / f"{archive_stem(version, target)}.{suffix}"
    if suffix == "zip":
        _write_zip(archive_path, payload, version=version, target=target)
    else:
        _write_tar_gz(archive_path, payload, version=version, target=target)
    return archive_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path, help="Built switchyard-server binary.")
    parser.add_argument("--target", required=True, help="Rust target triple.")
    parser.add_argument("--version", required=True, help="Version label to include in the archive name.")
    parser.add_argument("--out", default=Path("dist"), type=Path, help="Output directory.")
    parser.add_argument("--repo-root", default=Path("."), type=Path, help="Repository root.")
    args = parser.parse_args(argv)

    try:
        archive = create_archive(
            binary=args.binary,
            target=args.target,
            version=args.version,
            out_dir=args.out,
            repo_root=args.repo_root,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
