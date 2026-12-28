#!/usr/bin/env python3
"""Increase the version in the manifest and print it. Used by the Release workflow."""

import json
import sys
from pathlib import Path

MANIFEST = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "zendure_mode_switcher"
    / "manifest.json"
)
PARTS = ("major", "minor", "patch")


def bump(version: str, part: str) -> str:
    """Increase one part and reset the following ones."""
    numbers = [int(number) for number in version.split(".")]
    index = PARTS.index(part)
    return ".".join(map(str, [*numbers[:index], numbers[index] + 1, *[0] * (2 - index)]))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PARTS:
        sys.exit("Usage: bump_version.py major|minor|patch")
    manifest = json.loads(MANIFEST.read_text())
    manifest["version"] = bump(manifest["version"], sys.argv[1])
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(manifest["version"])
