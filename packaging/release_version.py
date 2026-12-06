"""Read, update and verify LogScope's single release-version source."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "src" / "logscope" / "_version.py"
VERSION_INFO = ROOT / "packaging" / "version_info.txt"
VERSION_RE = re.compile(r'^__version__ = "([^"]+)"$', re.MULTILINE)
TAG_RE = re.compile(r"^v(\d+\.\d+\.\d+(?:[A-Za-z0-9.-]+)?)$")


def read_version() -> str:
    match = VERSION_RE.search(VERSION_FILE.read_text(encoding="utf-8"))
    if match is None:
        raise ValueError(f"Cannot read version from {VERSION_FILE}")
    return match.group(1)


def version_from_tag(tag: str) -> str:
    match = TAG_RE.fullmatch(tag)
    if match is None:
        raise ValueError(f"Invalid release tag '{tag}'; expected vMAJOR.MINOR.PATCH")
    return match.group(1)


def exact_tag() -> str:
    return subprocess.run(
        ["git", "describe", "--tags", "--exact-match", "HEAD"],
        cwd=ROOT, check=False, capture_output=True, text=True,
    ).stdout.strip()


def latest_tag() -> str:
    result = subprocess.run(
        ["git", "tag", "--list", "--sort=-version:refname", "v*"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    )
    tags = [line.strip() for line in result.stdout.splitlines() if TAG_RE.fullmatch(line.strip())]
    if not tags:
        raise ValueError("No version tag matching vMAJOR.MINOR.PATCH was found")
    return tags[0]


def write_version(tag: str) -> str:
    version = version_from_tag(tag)
    VERSION_FILE.write_text(
        '"""Single release-version source, shared by packaging and the application."""\n\n'
        f'__version__ = "{version}"\n',
        encoding="utf-8",
    )
    return version


def write_version_info() -> None:
    version = read_version()
    parts = version.split(".", 2)
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise ValueError(f"Windows resource versions require MAJOR.MINOR.PATCH, got '{version}'")
    resource = f"{parts[0]}, {parts[1]}, {parts[2]}, 0"
    VERSION_INFO.write_text(
        "VSVersionInfo(\n"
        f"  ffi=FixedFileInfo(filevers=({resource}), prodvers=({resource}), mask=0x3f, flags=0x0, "
        "OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),\n"
        "  kids=[\n"
        "    StringFileInfo([StringTable('040904B0', [StringStruct('CompanyName', 'Ting Li'), "
        "StringStruct('FileDescription', 'A lightweight local tool for analyzing log files, with "
        "flexible highlighting and filtering plus live monitoring.'), "
        f"StringStruct('FileVersion', '{version}'), StringStruct('InternalName', 'LogScope'), "
        "StringStruct('LegalCopyright', 'Copyright (c) 2026 Ting Li'), "
        "StringStruct('OriginalFilename', 'LogScope.exe'), StringStruct('ProductName', 'LogScope'), "
        f"StringStruct('ProductVersion', '{version}')])]),\n"
        "    VarFileInfo([VarStruct('Translation', [1033, 1200])])\n"
        "  ]\n"
        ")\n",
        encoding="utf-8",
    )


def check_exact_tag() -> str:
    version = read_version()
    tag = exact_tag()
    if tag and tag != f"v{version}":
        raise ValueError(
            f"HEAD tag '{tag}' does not match src/logscope/_version.py version '{version}' "
            f"(expected 'v{version}')."
        )
    return version


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("print", "set", "set-latest-tag", "check", "write-resource"))
    parser.add_argument("tag", nargs="?")
    args = parser.parse_args()
    if args.command == "print":
        print(read_version())
    elif args.command == "set":
        if not args.tag:
            parser.error("set requires a tag such as v0.1.3")
        print(write_version(args.tag))
        write_version_info()
    elif args.command == "set-latest-tag":
        tag = latest_tag()
        print(write_version(tag))
        write_version_info()
    elif args.command == "check":
        print(check_exact_tag())
    else:
        write_version_info()


if __name__ == "__main__":
    main()
