#!/usr/bin/env python3
"""Sync a single SemVer version number across all Goose components."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")

PYPROJECT_FILES = [
    ROOT / "shared" / "pyproject.toml",
    ROOT / "backend" / "pyproject.toml",
]
WEB_VERSION_FILE = ROOT / "web" / "src" / "app" / "core" / "version.ts"


def update_pyproject_version(path: Path, version: str) -> None:
    content = path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'^(version\s*=\s*")[^"]+(")',
        rf"\g<1>{version}\g<2>",
        content,
        count=1,
        flags=re.MULTILINE,
    )
    if count != 1:
        raise RuntimeError(f"Could not find version field in {path}")
    path.write_text(updated, encoding="utf-8")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: uv run python scripts/set_version.py <version>")
        return 1

    version = sys.argv[1].strip()
    if not SEMVER_RE.match(version):
        print(f"Error: '{version}' is not a valid SemVer string (e.g. 0.2.0).")
        return 1

    # 1. Root VERSION file
    (ROOT / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    print(f"Updated VERSION -> {version}")

    # 2. Python workspace packages
    for pyproject in PYPROJECT_FILES:
        update_pyproject_version(pyproject, version)
        print(f"Updated {pyproject.relative_to(ROOT)} -> {version}")

    # 3. Angular web package.json & package-lock.json
    subprocess.run(
        [
            "npm",
            "--prefix",
            str(ROOT / "web"),
            "version",
            version,
            "--no-git-tag-version",
            "--allow-same-version",
        ],
        check=True,
    )
    print(f"Updated web/package.json & web/package-lock.json -> {version}")

    # 3b. Angular runtime version constant
    WEB_VERSION_FILE.write_text(
        f"export const APP_VERSION = '{version}';\n",
        encoding="utf-8",
    )
    print(f"Updated web/src/app/core/version.ts -> {version}")

    # 4. Refresh uv.lock without modifying installed .venv packages
    subprocess.run(["uv", "lock", "--offline"], cwd=ROOT, check=True)
    print("Synced uv.lock")

    print(
        f"\nAll components synced to v{version}.\n"
        f"Next steps:\n"
        f"  1. Move [Unreleased] notes into [{version}] in CHANGELOG.md\n"
        f"  2. Commit changes and tag: git tag v{version}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
