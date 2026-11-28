#!/usr/bin/env python
"""Verify release wheel contents: PEP 561 marker, hygiene and entry-point metadata.

Checks every wheel given on the command line (default: ``dist/*.whl``) for:

* the ``pilotrag/py.typed`` PEP 561 marker file,
* absence of ``tests`` directories and ``.gitignore`` files,
* the ``pilotrag`` console script, the full set of ``pilotrag.*`` plugin
  entry-point groups and every built-in provider entry point in the wheel
  metadata.

Exits ``0`` when all checks pass, ``1`` when any violation is found and ``2``
when no wheel can be checked. Used as a local release gate and in the release
workflow; it is intentionally stricter than ``check-wheel-contents``.
"""

from __future__ import annotations

import argparse
import configparser
import sys
import zipfile
from pathlib import Path, PurePosixPath

PY_TYPED_ENTRY = "pilotrag/py.typed"
CONSOLE_SCRIPT_NAME = "pilotrag"
CONSOLE_SCRIPT_TARGET = "pilotrag.cli.main:app"
ENTRY_POINTS_SUFFIX = ".dist-info/entry_points.txt"

#: Built-in entry points per plugin group; keep in sync with pyproject.
EXPECTED_ENTRY_POINTS: dict[str, frozenset[str]] = {
    "pilotrag.sources": frozenset({"local_directory"}),
    "pilotrag.loaders": frozenset({"markdown"}),
    "pilotrag.chunkers": frozenset({"recursive_markdown"}),
    "pilotrag.embeddings": frozenset({"ollama", "huggingface"}),
    "pilotrag.chat_models": frozenset({"ollama"}),
    "pilotrag.vector_stores": frozenset({"chroma"}),
    "pilotrag.retrievers": frozenset({"dense"}),
    "pilotrag.rerankers": frozenset({"none"}),
    "pilotrag.query_rewriters": frozenset({"identity"}),
}

#: Every plugin group the distribution must publish.
EXPECTED_PLUGIN_GROUPS: frozenset[str] = frozenset(EXPECTED_ENTRY_POINTS)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments (explicit wheel paths, or dist/*.whl)."""
    parser = argparse.ArgumentParser(
        description="Verify PilotRAG wheel contents for release.",
    )
    parser.add_argument(
        "wheels",
        nargs="*",
        help="Wheel files to verify (defaults to every *.whl in dist/).",
    )
    return parser.parse_args(argv)


def resolve_wheels(paths: list[str]) -> list[Path]:
    """Return the wheel files to check, from arguments or the dist/ directory."""
    if paths:
        return [Path(path) for path in paths]
    dist_dir = Path("dist")
    return sorted(dist_dir.glob("*.whl"))


def wheel_violations(wheel_path: Path) -> list[str]:
    """Return one human-readable message per failed check for ``wheel_path``."""
    violations: list[str] = []
    with zipfile.ZipFile(wheel_path) as wheel:
        names = wheel.namelist()
        if PY_TYPED_ENTRY not in names:
            violations.append(
                f"missing {PY_TYPED_ENTRY} (PEP 561): create an empty "
                "src/pilotrag/py.typed and rebuild",
            )
        violations.extend(_hygiene_violations(names))
        violations.extend(_entry_point_violations(wheel, names))
    return violations


def _hygiene_violations(names: list[str]) -> list[str]:
    """Return violations for test directories and VCS files inside the wheel."""
    violations: list[str] = []
    test_entries = sorted(
        name
        for name in names
        if "tests" in PurePosixPath(name).parts or PurePosixPath(name).name == "tests.py"
    )
    if test_entries:
        violations.append(f"wheel contains test files: {', '.join(test_entries)}")
    gitignore_entries = sorted(name for name in names if PurePosixPath(name).name == ".gitignore")
    if gitignore_entries:
        violations.append(f"wheel contains .gitignore files: {', '.join(gitignore_entries)}")
    return violations


def _entry_point_violations(wheel: zipfile.ZipFile, names: list[str]) -> list[str]:
    """Return violations for the wheel's entry_points.txt metadata."""
    metadata_names = [name for name in names if name.endswith(ENTRY_POINTS_SUFFIX)]
    if not metadata_names:
        return ["missing entry_points.txt in the wheel metadata"]
    parser = configparser.ConfigParser()
    parser.optionxform = str  # entry-point names are case sensitive
    parser.read_string(wheel.read(metadata_names[0]).decode("utf-8"))
    violations: list[str] = []
    console_scripts = (
        dict(parser.items("console_scripts")) if parser.has_section("console_scripts") else {}
    )
    actual_target = console_scripts.get(CONSOLE_SCRIPT_NAME)
    if actual_target != CONSOLE_SCRIPT_TARGET:
        violations.append(
            f"console_scripts must map {CONSOLE_SCRIPT_NAME} to "
            f"{CONSOLE_SCRIPT_TARGET}; found {actual_target!r}",
        )
    groups = {section for section in parser.sections() if section.startswith("pilotrag.")}
    missing_groups = sorted(EXPECTED_PLUGIN_GROUPS - groups)
    unexpected_groups = sorted(groups - EXPECTED_PLUGIN_GROUPS)
    if missing_groups:
        violations.append(f"missing pilotrag.* entry-point groups: {', '.join(missing_groups)}")
    if unexpected_groups:
        violations.append(
            f"unexpected pilotrag.* entry-point groups: {', '.join(unexpected_groups)}",
        )
    for group in sorted(EXPECTED_PLUGIN_GROUPS & groups):
        missing_names = sorted(EXPECTED_ENTRY_POINTS[group] - set(parser.options(group)))
        if missing_names:
            violations.append(f"{group} is missing entry points: {', '.join(missing_names)}")
    return violations


def main(argv: list[str] | None = None) -> int:
    """Run the checks and return the process exit code."""
    args = parse_args(argv)
    wheels = resolve_wheels(args.wheels)
    if not wheels:
        print("No wheels found to verify (pass paths or build into dist/).", file=sys.stderr)
        return 2
    failed = False
    for wheel_path in wheels:
        violations = wheel_violations(wheel_path)
        if violations:
            failed = True
            print(f"{wheel_path.name}: FAILED")
            for violation in violations:
                print(f"  - {violation}")
        else:
            print(f"{wheel_path.name}: OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
