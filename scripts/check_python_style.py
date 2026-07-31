#!/usr/bin/env python3
"""Dependency-free style and syntax checks for repository Python sources."""

import ast
import sys
from pathlib import Path


def check_file(path, root):
    errors = []
    relative = path.relative_to(root)
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return ["{}: cannot read as UTF-8: {}".format(relative, exc)]

    try:
        ast.parse(source, filename=str(relative))
    except SyntaxError as exc:
        errors.append(
            "{}:{}: syntax error: {}".format(relative, exc.lineno or 0, exc.msg)
        )

    if source and not source.endswith("\n"):
        errors.append("{}: missing final newline".format(relative))

    for line_number, line in enumerate(source.splitlines(), start=1):
        if line != line.rstrip(" \t"):
            errors.append(
                "{}:{}: trailing whitespace".format(relative, line_number)
            )
        indentation = line[: len(line) - len(line.lstrip(" \t"))]
        if "\t" in indentation:
            errors.append(
                "{}:{}: tab used for indentation".format(relative, line_number)
            )
    return errors


def main():
    root = Path(__file__).resolve().parent.parent
    paths = sorted((root / "scripts").rglob("*.py"))
    errors = []
    for path in paths:
        errors.extend(check_file(path, root))

    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    print("python lint status=ok files={}".format(len(paths)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
