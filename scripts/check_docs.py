#!/usr/bin/env python3
"""Check repository Markdown links and documented Make targets."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple
from urllib.parse import unquote


LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
MAKE_RE = re.compile(
    r"(?:^\s*(?:\$\s*)?|`)make(?:\s+--no-print-directory)?\s+([A-Za-z][A-Za-z0-9_-]*)"
)
HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")


def repository_markdown(repo_root: Path) -> List[Path]:
    completed = subprocess.run(
        (
            "git",
            "-C",
            str(repo_root),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "*.md",
        ),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "git ls-files failed")
    return sorted(
        {repo_root / line for line in completed.stdout.splitlines() if line}
    )


def slug(value: str) -> str:
    value = re.sub(r"<[^>]+>", "", value)
    value = re.sub(r"[^\w\s-]", "", value.lower())
    value = re.sub(r"[\s-]+", "-", value).strip("-")
    return value


def anchors(path: Path) -> Set[str]:
    values: Set[str] = set()
    counts: Dict[str, int] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for line in text.splitlines():
        match = HEADING_RE.match(line)
        if not match:
            continue
        base = slug(match.group(1))
        if not base:
            continue
        count = counts.get(base, 0)
        counts[base] = count + 1
        values.add(base if count == 0 else "{}-{}".format(base, count))
    return values


def make_targets(path: Path) -> Set[str]:
    targets: Set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line[0].isspace() or line.startswith("."):
            continue
        if ":" not in line:
            continue
        left = line.split(":", 1)[0]
        if any(marker in left for marker in ("=", "$", "%")):
            continue
        for target in left.split():
            if re.match(r"^[A-Za-z][A-Za-z0-9_-]*$", target):
                targets.add(target)
    return targets


def link_errors(path: Path, repo_root: Path) -> Iterable[str]:
    text = path.read_text(encoding="utf-8")
    for line_number, line in enumerate(text.splitlines(), start=1):
        for raw_target in LINK_RE.findall(line):
            target = raw_target.strip().strip("<>")
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            if " " in target and not target.startswith("#"):
                # Optional Markdown title follows the path.
                target = target.split(" ", 1)[0]
            file_part, separator, anchor = target.partition("#")
            resolved = path if not file_part else (path.parent / unquote(file_part)).resolve()
            try:
                resolved.relative_to(repo_root)
            except ValueError:
                yield "{}:{} link escapes repository: {}".format(
                    path.relative_to(repo_root), line_number, raw_target
                )
                continue
            if not resolved.exists():
                yield "{}:{} missing link target: {}".format(
                    path.relative_to(repo_root), line_number, raw_target
                )
                continue
            if separator and anchor and resolved.is_file():
                available = anchors(resolved)
                if unquote(anchor).lower() not in available:
                    yield "{}:{} missing anchor #{} in {}".format(
                        path.relative_to(repo_root),
                        line_number,
                        anchor,
                        resolved.relative_to(repo_root),
                    )


def command_errors(
    path: Path, repo_root: Path, targets: Set[str]
) -> Iterable[str]:
    text = path.read_text(encoding="utf-8")
    for line_number, line in enumerate(text.splitlines(), start=1):
        for target in MAKE_RE.findall(line):
            if target not in targets:
                yield "{}:{} documents missing make target {!r}".format(
                    path.relative_to(repo_root), line_number, target
                )


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    paths = repository_markdown(repo_root)
    targets = make_targets(repo_root / "Makefile")
    errors: List[str] = []
    for path in paths:
        errors.extend(link_errors(path, repo_root))
        errors.extend(command_errors(path, repo_root, targets))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        raise SystemExit(1)
    print(
        "documentation status=ok files={} make_targets={}".format(
            len(paths), len(targets)
        )
    )


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        print("documentation status=failed error={!r}".format(str(error)), file=sys.stderr)
        raise SystemExit(1)
