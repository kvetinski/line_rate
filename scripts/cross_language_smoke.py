#!/usr/bin/env python3
"""Fast whole-program Go/Rust differential correctness smoke test."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Sequence, Tuple


def run(
    argv: Sequence[str], cwd: Path, expect_success: bool = True
) -> subprocess.CompletedProcess:
    completed = subprocess.run(
        list(argv),
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        check=False,
    )
    if expect_success and completed.returncode != 0:
        raise RuntimeError(
            "command failed ({}): {}\n{}".format(
                completed.returncode,
                " ".join(argv),
                completed.stdout,
            )
        )
    if not expect_success and completed.returncode == 0:
        raise RuntimeError(
            "command unexpectedly succeeded: {}\n{}".format(
                " ".join(argv), completed.stdout
            )
        )
    return completed


def parse_key_values(output: str) -> Dict[str, str]:
    values = {}
    for line in output.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key] = value.strip().strip('"')
    return values


def validator_unique(repo_root: Path, dataset: Path) -> int:
    completed = run(
        ("go", "run", ".", "--file", str(dataset)),
        repo_root / "tools" / "validator",
    )
    values = parse_key_values(completed.stdout)
    if values.get("status") != "ok" or "unique" not in values:
        raise RuntimeError("validator output is incomplete:\n" + completed.stdout)
    return int(values["unique"])


def benchmark(
    repo_root: Path,
    language: str,
    dataset: Path,
    variant: str,
    workers: int,
) -> Dict[str, object]:
    binary = repo_root / "bin" / ("ipdedup-" + language)
    completed = run(
        (
            str(binary),
            "--variant",
            variant,
            "--workers",
            str(workers),
            "--file",
            str(dataset),
            "--format",
            "json",
        ),
        repo_root,
    )
    try:
        value = json.loads(completed.stdout)
    except ValueError as error:
        raise RuntimeError(
            "{} emitted invalid JSON: {}\n{}".format(language, error, completed.stdout)
        )
    required = {
        "language",
        "variant",
        "workers",
        "file_bytes",
        "unique",
        "duration_ns",
        "throughput_gib_s",
    }
    missing = sorted(required.difference(value))
    if missing:
        raise RuntimeError(
            "{} output missing {}".format(language, ", ".join(missing))
        )
    return value


def assert_valid_dataset(
    repo_root: Path, name: str, dataset: Path, independently_expected: int
) -> int:
    expected = validator_unique(repo_root, dataset)
    if expected != independently_expected:
        raise RuntimeError(
            "{} validator unique={} independent expected={}".format(
                name, expected, independently_expected
            )
        )

    results: List[Tuple[str, str, int, int]] = []
    for language in ("go", "rust"):
        for variant, workers_values in (
            ("local-hashset", (1, 2, 64)),
            ("streaming-hashset", (1,)),
        ):
            for workers in workers_values:
                value = benchmark(
                    repo_root, language, dataset, variant, workers
                )
                unique = int(value["unique"])
                if value["language"] != language:
                    raise RuntimeError("{} reported wrong language".format(language))
                if value["variant"] != variant or int(value["workers"]) != workers:
                    raise RuntimeError("{} reported wrong configuration".format(language))
                if int(value["file_bytes"]) != dataset.stat().st_size:
                    raise RuntimeError("{} reported wrong file size".format(language))
                if unique != expected:
                    raise RuntimeError(
                        "{} {} workers={} returned {}, validator expected {}".format(
                            language, variant, workers, unique, expected
                        )
                    )
                results.append((language, variant, workers, unique))

    go_results = {(variant, workers): unique for language, variant, workers, unique in results if language == "go"}
    rust_results = {(variant, workers): unique for language, variant, workers, unique in results if language == "rust"}
    if go_results != rust_results:
        raise RuntimeError("{} Go/Rust results differ".format(name))
    return len(results)


def assert_invalid_dataset(repo_root: Path, name: str, dataset: Path) -> int:
    run(
        ("go", "run", ".", "--file", str(dataset)),
        repo_root / "tools" / "validator",
        expect_success=False,
    )
    checks = 0
    for language in ("go", "rust"):
        binary = repo_root / "bin" / ("ipdedup-" + language)
        run(
            (
                str(binary),
                "--variant",
                "local-hashset",
                "--workers",
                "3",
                "--file",
                str(dataset),
                "--format",
                "json",
            ),
            repo_root,
            expect_success=False,
        )
        checks += 1
    return checks


def generate_dataset(
    repo_root: Path,
    path: Path,
    distribution: str,
    unique: int,
    seed: int,
) -> None:
    run(
        (
            "go",
            "run",
            ".",
            "--output",
            str(path),
            "--size-gb",
            "0.00002",
            "--unique",
            str(unique),
            "--seed",
            str(seed),
            "--distribution",
            distribution,
        ),
        repo_root / "tools" / "generator",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="use existing bin/ipdedup-go and bin/ipdedup-rust",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    environment = os.environ.copy()
    environment.setdefault(
        "GOCACHE", str(repo_root / ".cache" / "go-build")
    )
    os.environ.update(environment)

    if not args.skip_build:
        run((str(repo_root / "scripts" / "build.sh"),), repo_root)

    checks = 0
    with tempfile.TemporaryDirectory(prefix="linerate-smoke-") as directory:
        root = Path(directory)

        empty = root / "empty.txt"
        empty.write_bytes(b"")
        checks += assert_valid_dataset(repo_root, "empty", empty, 0)

        edges = root / "edges.txt"
        edges.write_bytes(
            b"0.0.0.0\r\n255.255.255.255\n10.0.0.1\n"
            b"0.0.0.0\n192.168.1.1"
        )
        checks += assert_valid_dataset(repo_root, "edges", edges, 4)

        for distribution, seed in (("uniform", 42), ("skewed", 99)):
            generated = root / (distribution + ".txt")
            generate_dataset(repo_root, generated, distribution, 31, seed)
            checks += assert_valid_dataset(
                repo_root, distribution, generated, 31
            )

        high_cardinality = root / "high-cardinality.txt"
        high_cardinality.write_bytes(
            b"".join(
                "10.0.{}.{}\n".format(value >> 8, value & 0xFF).encode("ascii")
                for value in range(257)
            )
        )
        checks += assert_valid_dataset(
            repo_root, "high-cardinality", high_cardinality, 257
        )

        malformed = {
            "octet": b"1.2.3.256\n",
            "excess": b"1.2.3.4.5\n",
            "whitespace": b" 1.2.3.4\n",
            "partial": b"1.2.3\n",
            "overlong-octet": b"0000.1.2.3\n",
        }
        for name, contents in malformed.items():
            path = root / (name + ".txt")
            path.write_bytes(contents)
            checks += assert_invalid_dataset(repo_root, name, path)

    print(
        "smoke status=ok checks={} evidence=non-authoritative "
        "note='correctness only; tiny-file throughput is meaningless'".format(checks)
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        print("smoke status=failed error={!r}".format(str(error)), file=sys.stderr)
        raise SystemExit(1)
