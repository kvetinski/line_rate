#!/usr/bin/env python3
"""Run a LineRate benchmark matrix into an atomic evidence directory.

This runner deliberately uses only the Python standard library.  It owns the
experiment lifecycle; benchmark binaries only report one typed observation.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import random
import re
import resource
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from benchmark_evidence import SCHEMA_ID as SCHEMA_VERSION, V2_COLUMNS as MEASUREMENT_COLUMNS

BITMAP_BYTES = 512 * 1024 * 1024
SUPPORTED_LANGUAGES = ("go", "rust")
SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
RUNTIME_ENVIRONMENT_NAMES = (
    "GOMAXPROCS",
    "GOGC",
    "GOMEMLIMIT",
    "GODEBUG",
    "LD_PRELOAD",
    "LD_LIBRARY_PATH",
    "MALLOC_ARENA_MAX",
    "GLIBC_TUNABLES",
    "RUST_MIN_STACK",
)
SUPPORTED_VARIANTS = (
    "atomic-bitmap",
    "local-bitmap",
    "local-hashset",
    "streaming-hashset",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_json(path: Path, value: Dict[str, Any]) -> None:
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, str(path))
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def command_output(argv: Sequence[str]) -> Optional[str]:
    try:
        completed = subprocess.run(
            list(argv),
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )
    except (OSError, ValueError):
        return None
    if completed.returncode != 0:
        return None
    value = completed.stdout.strip()
    return value or None


def parse_validator_output(output: str) -> Dict[str, Any]:
    values: Dict[str, str] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    try:
        unique = int(values["unique"])
        lines = int(values["lines"])
    except (KeyError, ValueError):
        raise ValueError("validator output must contain integer lines and unique fields")
    if values.get("status") != "ok":
        raise ValueError("validator output must contain status=ok")
    if unique < 0 or lines < 0:
        raise ValueError("validator lines and unique fields cannot be negative")
    digest = values.get("sha256", "")
    if len(digest) != 64 or any(
        character not in "0123456789abcdef" for character in digest
    ):
        raise ValueError("validator output must contain a lowercase SHA-256")
    return {
        "unique": unique,
        "lines": lines,
        "file": values.get("file"),
        "sha256": digest,
    }


def validate_dataset(repo_root: Path, dataset: Path) -> Dict[str, Any]:
    validator_dir = repo_root / "tools" / "validator"
    argv = ("go", "run", ".", "--file", str(dataset.resolve()))
    environment = os.environ.copy()
    environment.setdefault("GOCACHE", str(repo_root / ".cache" / "go-build"))
    completed = subprocess.run(
        argv,
        cwd=str(validator_dir),
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "dataset validator failed with exit {}: {}".format(
                completed.returncode, compact_error(completed.stdout)
            )
        )
    parsed = parse_validator_output(completed.stdout)
    if not parsed["file"] or Path(parsed["file"]).resolve() != dataset.resolve():
        raise RuntimeError("dataset validator reported a different file path")
    return {
        "status": "ok",
        "observed_unique": parsed["unique"],
        "lines": parsed["lines"],
        "file": parsed["file"],
        "sha256": parsed["sha256"],
        "argv": list(argv),
        "shell": " ".join(shlex.quote(value) for value in argv),
        "working_directory": str(validator_dir),
        "validated_at_utc": utc_now(),
    }


def probe(value: Any, source: str) -> Dict[str, Any]:
    if value is None or value == "":
        return {
            "status": "unavailable",
            "value": None,
            "reason": "{} did not provide a value".format(source),
            "source": source,
        }
    return {"status": "collected", "value": value, "source": source}


def first_line(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    return value.splitlines()[0]


def read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip() or None
    except OSError:
        return None


def parse_meminfo() -> Tuple[Optional[int], Optional[int]]:
    values: Dict[str, int] = {}
    text = read_text(Path("/proc/meminfo"))
    if text is None:
        return None, None
    for line in text.splitlines():
        fields = line.replace(":", "").split()
        if len(fields) >= 2 and fields[0] in ("MemTotal", "MemAvailable"):
            try:
                values[fields[0]] = int(fields[1]) * 1024
            except ValueError:
                pass
    return values.get("MemTotal"), values.get("MemAvailable")


def parse_lscpu() -> Dict[str, str]:
    result: Dict[str, str] = {}
    value = command_output(("lscpu",))
    if value is None:
        return result
    for line in value.splitlines():
        if ":" not in line:
            continue
        key, field_value = line.split(":", 1)
        result[key.strip()] = field_value.strip()
    return result


def os_release() -> Optional[str]:
    text = read_text(Path("/etc/os-release"))
    if text is None:
        return None
    for line in text.splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return None


def cpu_governors() -> Optional[List[str]]:
    governors = set()
    root = Path("/sys/devices/system/cpu")
    try:
        paths = sorted(root.glob("cpu[0-9]*/cpufreq/scaling_governor"))
    except OSError:
        return None
    for path in paths:
        value = read_text(path)
        if value:
            governors.add(value)
    return sorted(governors) or None


def affinity() -> Optional[List[int]]:
    try:
        return sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return None


def detect_virtualization(kind: str) -> Optional[str]:
    try:
        completed = subprocess.run(
            ("systemd-detect-virt", "--" + kind),
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
        )
    except OSError:
        return None
    value = completed.stdout.strip()
    if value:
        return value
    if completed.returncode == 1:
        return "none"
    return None


def container_status() -> Optional[str]:
    value = detect_virtualization("container")
    if value and value != "none":
        return value
    if Path("/.dockerenv").exists():
        return "docker (/.dockerenv)"
    cgroup = read_text(Path("/proc/1/cgroup"))
    if cgroup and any(
        marker in cgroup for marker in ("docker", "containerd", "kubepods", "lxc")
    ):
        return "detected (/proc/1/cgroup)"
    return value


def storage_probe(dataset: Path) -> Dict[str, Any]:
    findmnt = command_output(
        ("findmnt", "-T", str(dataset), "-n", "-o", "SOURCE,FSTYPE,OPTIONS")
    )
    source = None
    filesystem = None
    options = None
    if findmnt:
        fields = findmnt.split(None, 2)
        if fields:
            source = fields[0]
        if len(fields) > 1:
            filesystem = fields[1]
        if len(fields) > 2:
            options = fields[2]
    storage = None
    source_device = source.split("[", 1)[0] if source else None
    if source_device:
        storage = command_output(
            ("lsblk", "-ndo", "NAME,TYPE,ROTA,SIZE,MODEL", source_device)
        )
    return {
        "mount": probe(findmnt, "findmnt -T"),
        "source": probe(source, "findmnt -T"),
        "source_device": probe(source_device, "findmnt source without subpath"),
        "filesystem": probe(filesystem, "findmnt -T"),
        "mount_options": probe(options, "findmnt -T"),
        "storage": probe(storage, "lsblk"),
    }


def cgroup_limits() -> Dict[str, Any]:
    return {
        "cpu_max": probe(read_text(Path("/sys/fs/cgroup/cpu.max")), "cgroup v2"),
        "cpuset_effective": probe(
            read_text(Path("/sys/fs/cgroup/cpuset.cpus.effective")), "cgroup v2"
        ),
        "memory_max": probe(
            read_text(Path("/sys/fs/cgroup/memory.max")), "cgroup v2"
        ),
    }


def version_probe() -> Dict[str, Any]:
    def version(value: Optional[str], source: str) -> Dict[str, Any]:
        if value is None or value == "":
            return {
                "status": "unavailable",
                "version": None,
                "reason": "{} did not return a version".format(source),
                "source": source,
            }
        return {
            "status": "collected",
            "version": value,
            "source": source,
        }

    return {
        "go": version(first_line(command_output(("go", "version"))), "go version"),
        "rustc": version(
            first_line(command_output(("rustc", "--version", "--verbose"))),
            "rustc --version --verbose",
        ),
        "cargo": version(
            first_line(command_output(("cargo", "--version"))), "cargo --version"
        ),
        "python": version(platform.python_version(), "running Python interpreter"),
        "bash": version(
            first_line(command_output(("bash", "--version"))), "bash --version"
        ),
        "cc": version(
            first_line(command_output(("cc", "--version"))), "cc --version"
        ),
    }


def runtime_environment_manifest() -> Dict[str, str]:
    return {
        name: os.environ.get(name, "<unset>")
        for name in RUNTIME_ENVIRONMENT_NAMES
    }


def git_probe(repo_root: Path) -> Dict[str, Any]:
    try:
        commit_result = subprocess.run(
            ("git", "-C", str(repo_root), "rev-parse", "HEAD"),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
            check=False,
        )
        status_result = subprocess.run(
            (
                "git",
                "-C",
                str(repo_root),
                "status",
                "--porcelain=v1",
                "--untracked-files=all",
            ),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
            check=False,
        )
        inside_result = subprocess.run(
            ("git", "-C", str(repo_root), "rev-parse", "--is-inside-work-tree"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        commit_result = None
        status_result = None
        inside_result = None
    git_available = inside_result is not None and inside_result.returncode == 0
    commit = (
        commit_result.stdout.strip()
        if commit_result is not None and commit_result.returncode == 0
        else None
    )
    status_available = (
        git_available
        and status_result is not None
        and status_result.returncode == 0
    )
    status = status_result.stdout.strip() if status_available else None
    return {
        "commit_sha": commit if commit else "unavailable",
        "dirty": bool(status) if status_available else None,
        "status_porcelain": status if status_available else "unavailable",
    }


def machine_probe(dataset: Path) -> Dict[str, Any]:
    lscpu = parse_lscpu()
    total_memory, available_memory = parse_meminfo()
    physical = None
    try:
        sockets = int(lscpu.get("Socket(s)", ""))
        cores_per_socket = int(lscpu.get("Core(s) per socket", ""))
        physical = sockets * cores_per_socket
    except ValueError:
        physical = None
    logical = os.cpu_count()
    return {
        "os": probe(os_release(), "/etc/os-release"),
        "kernel": probe(platform.release(), "platform.release"),
        "architecture": probe(platform.machine(), "platform.machine"),
        "cpu_model": probe(lscpu.get("Model name"), "lscpu"),
        "physical_cores": probe(physical, "lscpu sockets * cores/socket"),
        "logical_threads": probe(logical, "os.cpu_count"),
        "ram_total_bytes": probe(total_memory, "/proc/meminfo"),
        "ram_available_bytes": probe(available_memory, "/proc/meminfo"),
        "cpu_governors": probe(cpu_governors(), "sysfs cpufreq"),
        "numa": probe(
            {
                "nodes": lscpu.get("NUMA node(s)"),
                "node_cpus": {
                    key: value
                    for key, value in lscpu.items()
                    if key.startswith("NUMA node") and key.endswith("CPU(s)")
                },
            }
            if lscpu.get("NUMA node(s)")
            else None,
            "lscpu",
        ),
        "virtualization": probe(
            detect_virtualization("vm"), "systemd-detect-virt --vm"
        ),
        "container": probe(
            container_status(), "systemd-detect-virt --container/proc"
        ),
        "process_affinity_cpus": probe(affinity(), "sched_getaffinity"),
        "cgroup_limits": cgroup_limits(),
        "storage": storage_probe(dataset),
    }


def collected_or_probe(value: Dict[str, Any]) -> Any:
    if value.get("status") == "collected":
        return value.get("value")
    return value


def system_manifest(machine: Dict[str, Any]) -> Dict[str, Any]:
    storage = machine["storage"]
    cpu_model = collected_or_probe(machine["cpu_model"])
    physical = collected_or_probe(machine["physical_cores"])
    logical = collected_or_probe(machine["logical_threads"])
    total = collected_or_probe(machine["ram_total_bytes"])
    available = collected_or_probe(machine["ram_available_bytes"])
    return {
        "os": collected_or_probe(machine["os"]),
        "kernel": collected_or_probe(machine["kernel"]),
        "architecture": collected_or_probe(machine["architecture"]),
        "cpu_model": cpu_model,
        "physical_cores": physical,
        "logical_threads": logical,
        "cpu": {
            "model": cpu_model,
            "physical_cores": physical,
            "logical_threads": logical,
            "governors": machine["cpu_governors"],
            "affinity_cpus": machine["process_affinity_cpus"],
        },
        "memory": {
            "total_bytes": total,
            "available_bytes": available,
        },
        "numa": machine["numa"],
        "filesystem": storage["filesystem"],
        "storage": storage["storage"],
        "mount": storage["mount"],
        "virtualization": machine["virtualization"],
        "container": machine["container"],
        "cpu_limits": machine["cgroup_limits"],
    }


def parse_metadata(path: Path) -> Dict[str, str]:
    result: Dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return result
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key] = value
    return result


def parsed_integer(value: Optional[str], fallback: Any) -> Any:
    candidate = value if value not in (None, "") else fallback
    try:
        return int(candidate)
    except (TypeError, ValueError):
        return "unavailable"


def build_manifest(repo_root: Path) -> Dict[str, Any]:
    path = repo_root / "bin" / "build.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {
            "status": "unavailable",
            "profile": "unavailable",
            "commands": [],
            "go": {"flags": "unavailable"},
            "rust": {"flags": "unavailable"},
        }
    return value


def parse_json_observation(
    output: str, language: str, variant: str, workers: int
) -> Dict[str, Any]:
    try:
        value = json.loads(output)
    except ValueError as error:
        raise ValueError("benchmark output is not valid JSON: {}".format(error))
    if not isinstance(value, dict):
        raise ValueError("benchmark JSON must be an object")
    required = {
        "language",
        "variant",
        "workers",
        "file_bytes",
        "unique",
        "duration_ns",
        "parse_collect_ns",
        "merge_count_ns",
        "throughput_gib_s",
        "peak_rss_kib",
        "minor_page_faults",
        "major_page_faults",
    }
    missing = sorted(required.difference(value))
    if missing:
        raise ValueError("benchmark JSON is missing: {}".format(", ".join(missing)))
    if value["language"] != language:
        raise ValueError("language mismatch in benchmark JSON")
    if value["variant"] != variant:
        raise ValueError("variant mismatch in benchmark JSON")
    if int(value["workers"]) != workers:
        raise ValueError("worker mismatch in benchmark JSON")
    for field in (
        "workers",
        "file_bytes",
        "unique",
        "duration_ns",
        "parse_collect_ns",
        "merge_count_ns",
        "peak_rss_kib",
        "minor_page_faults",
        "major_page_faults",
    ):
        if isinstance(value[field], bool) or not isinstance(value[field], int):
            raise ValueError("{} must be an integer".format(field))
    if not isinstance(value["throughput_gib_s"], (int, float)):
        raise ValueError("throughput_gib_s must be numeric")
    if value["duration_ns"] <= 0:
        raise ValueError("duration_ns must be positive")
    calculated = (
        float(value["file_bytes"]) / float(1024 ** 3)
    ) / (float(value["duration_ns"]) / 1_000_000_000.0)
    tolerance = max(1e-9, calculated * 1e-6)
    if abs(float(value["throughput_gib_s"]) - calculated) > tolerance:
        raise ValueError("throughput_gib_s is inconsistent with bytes/duration_ns")
    value["throughput_gib_s"] = calculated
    return value


def memory_available_bytes() -> Optional[int]:
    return parse_meminfo()[1]


def estimated_peak_bytes(variant: str, workers: int) -> int:
    if variant == "atomic-bitmap":
        return BITMAP_BYTES
    if variant == "local-bitmap":
        return (workers + 1) * BITMAP_BYTES
    return 0


def benchmark_configurations(
    languages: Sequence[str],
    variants: Sequence[str],
    workers: Sequence[int],
) -> List[Tuple[str, str, int]]:
    configurations = []
    for language in languages:
        for variant in variants:
            variant_workers = [1] if variant == "streaming-hashset" else workers
            for worker in variant_workers:
                configurations.append((language, variant, worker))
    return configurations


def build_plan(
    languages: Sequence[str],
    variants: Sequence[str],
    workers: Sequence[int],
    warmups: int,
    repetitions: int,
    seed: int,
) -> List[Tuple[str, int, str, str, int]]:
    configurations = benchmark_configurations(languages, variants, workers)
    if not configurations:
        raise ValueError("benchmark plan has no configurations")
    base = list(configurations)
    random.Random(seed).shuffle(base)
    result: List[Tuple[str, int, str, str, int]] = []
    planned_round = 0
    for phase, count in (("warmup", warmups), ("measurement", repetitions)):
        for repetition in range(1, count + 1):
            offset = planned_round % len(base)
            ordered = base[offset:] + base[:offset]
            for language, variant, worker in ordered:
                result.append((phase, repetition, language, variant, worker))
            planned_round += 1
    return result


def drop_cache(repo_root: Path) -> Tuple[int, str]:
    completed = subprocess.run(
        (str(repo_root / "scripts" / "drop_cache.sh"),),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        check=False,
    )
    return completed.returncode, completed.stdout.strip()


def execute_one(
    binary: Path,
    variant: str,
    workers: int,
    dataset: Path,
) -> Tuple[int, str, Dict[str, int]]:
    argv = (
        str(binary),
        "--variant",
        variant,
        "--workers",
        str(workers),
        "--file",
        str(dataset),
        "--format",
        "json",
    )
    # The matrix is serial. No other child may be reaped in this interval.
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    started = time.monotonic_ns()
    completed = subprocess.run(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        check=False,
    )
    elapsed = time.monotonic_ns() - started
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return completed.returncode, completed.stdout.strip(), {
        "process_wall_ns": elapsed,
        "cpu_user_ns": round((after.ru_utime - before.ru_utime) * 1_000_000_000),
        "cpu_system_ns": round((after.ru_stime - before.ru_stime) * 1_000_000_000),
    }


def compact_error(value: str) -> str:
    compact = " | ".join(part.strip() for part in value.splitlines() if part.strip())
    if len(compact) > 400:
        return compact[:397] + "..."
    return compact


def empty_row(
    phase: str,
    repetition: int,
    execution_order: int,
    cache_mode: str,
    language: str,
    variant: str,
    workers: int,
    expected_unique: int,
) -> Dict[str, Any]:
    return {
        "timestamp_utc": utc_now(),
        "phase": phase,
        "repetition": repetition,
        "execution_index": execution_order,
        "cache_mode": cache_mode,
        "language": language,
        "variant": variant,
        "workers": workers,
        "status": "",
        "exit_code": "",
        "file_bytes": "",
        "expected_unique": expected_unique,
        "observed_unique": "",
        "correctness_passed": "false",
        "duration_ns": "",
        "parse_collect_ns": "",
        "merge_count_ns": "",
        "throughput_gib_s": "",
        "peak_rss_kib": "",
        "process_wall_ns": "",
        "cpu_user_ns": "",
        "cpu_system_ns": "",
        "minor_page_faults": "",
        "major_page_faults": "",
        "error": "",
    }


def append_row(writer: csv.DictWriter, stream: Any, row: Dict[str, Any]) -> None:
    writer.writerow(row)
    stream.flush()
    os.fsync(stream.fileno())


def validate_arguments(args: argparse.Namespace) -> None:
    if not args.dataset.is_file():
        raise SystemExit("dataset is not a file: {}".format(args.dataset))
    if args.repetitions < 1:
        raise SystemExit("--repetitions must be at least 1")
    if args.warmups < 0:
        raise SystemExit("--warmups cannot be negative")
    if args.minimum_publish_repetitions < 1:
        raise SystemExit("--minimum-publish-repetitions must be at least 1")
    if args.expected_unique is not None and args.expected_unique < 0:
        raise SystemExit("--expected-unique cannot be negative")
    invalid_languages = sorted(set(args.languages).difference(SUPPORTED_LANGUAGES))
    if invalid_languages:
        raise SystemExit("unsupported languages: {}".format(", ".join(invalid_languages)))
    invalid_variants = sorted(set(args.variants).difference(SUPPORTED_VARIANTS))
    if invalid_variants:
        raise SystemExit("unsupported variants: {}".format(", ".join(invalid_variants)))
    if any(worker < 1 for worker in args.workers):
        raise SystemExit("worker counts must be positive")
    for name, values in (
        ("languages", args.languages),
        ("variants", args.variants),
        ("workers", args.workers),
    ):
        if len(values) != len(set(values)):
            raise SystemExit("{} cannot contain duplicates".format(name))


def make_run_id(prefix: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    suffix = "{:08x}".format(random.SystemRandom().getrandbits(32))
    clean = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in prefix)
    return "{}-{}-{}".format(timestamp, clean.strip("-_") or "run", suffix)


def validate_run_id(run_id: str) -> None:
    if not SAFE_RUN_ID.fullmatch(run_id):
        raise ValueError(
            "run ID must contain only letters, digits, '.', '_', and '-' "
            "and must start with a letter or digit"
        )


def cache_manifest(mode: str) -> Dict[str, Any]:
    if mode == "preloaded":
        return {
            "mode": "preloaded",
            "semantics": (
                "The validator counted records and computed SHA-256 in one sequential "
                "scan, which was the final intentional preload before the execution "
                "plan. Residency was not measured or guaranteed; this is not a claim "
                "that the full dataset remained warm."
            ),
        }
    return {
        "mode": "cold_dropped",
        "semantics": (
            "Linux page cache was requested to be dropped immediately before every "
            "warm-up and measured execution via scripts/drop_cache.sh."
        ),
    }


def dataset_manifest(
    args: argparse.Namespace,
    digest: str,
    validator: Dict[str, Any],
    metadata_snapshot: Optional[Path] = None,
    metadata_reference: Optional[str] = None,
) -> Dict[str, Any]:
    metadata_source = Path(str(args.dataset) + ".metadata.txt")
    metadata_path = metadata_snapshot or metadata_source
    metadata = parse_metadata(metadata_path)
    size_bytes = args.dataset.stat().st_size
    seed = parsed_integer(metadata.get("seed"), args.dataset_seed)
    requested_cardinality = parsed_integer(
        metadata.get("requested_unique"), args.dataset_requested_unique
    )
    actual_cardinality = parsed_integer(
        metadata.get("actual_unique"), args.expected_unique
    )
    actual_size_bytes = parsed_integer(metadata.get("written_bytes"), size_bytes)
    metadata_sha256 = metadata.get("sha256", "unavailable")
    metadata_checks = {
        "present": metadata_path.is_file(),
        "schema_matches": metadata.get("schema_version")
        == "linerate.dataset/v1",
        "status_ok": metadata.get("status") == "ok",
        "sha256_matches": metadata_sha256 == digest,
        "size_matches": actual_size_bytes == size_bytes,
        "cardinality_matches": actual_cardinality == args.expected_unique,
    }
    metadata_consistent = all(metadata_checks.values())
    return {
        "path": str(args.dataset.resolve()),
        "size_bytes": size_bytes,
        "sha256": digest,
        "expected_unique": args.expected_unique,
        "metadata_path": (
            metadata_reference
            if metadata_path.is_file() and metadata_reference
            else str(metadata_path.resolve()) if metadata_path.is_file() else None
        ),
        "metadata_source_path": (
            str(metadata_source.resolve()) if metadata_source.is_file() else None
        ),
        "generator": {
            "seed": seed,
            "requested_cardinality": requested_cardinality,
            "actual_cardinality": actual_cardinality,
            "distribution": metadata.get(
                "distribution", args.dataset_distribution or "unavailable"
            ),
            "requested_size_gib": metadata.get(
                "size_gb", args.dataset_size_gib or "unavailable"
            ),
            "actual_size_bytes": actual_size_bytes,
            "metadata_schema_version": metadata.get(
                "schema_version", "unavailable"
            ),
            "metadata_status": metadata.get("status", "unavailable"),
            "metadata_sha256": metadata_sha256,
            "metadata_checks": metadata_checks,
            "metadata_consistent": metadata_consistent,
        },
        "validator": validator,
    }


def binary_manifest(repo_root: Path, languages: Iterable[str]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for language in languages:
        path = repo_root / "bin" / ("ipdedup-" + language)
        if not path.is_file():
            raise SystemExit("missing benchmark binary: {}".format(path))
        result[language] = {
            "path": str(path.resolve()),
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
        }
    return result


def snapshot_file(
    source: Path, destination: Path, reference: str
) -> Dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(source), str(destination))
    return {
        "path": reference,
        "source_path": str(source.resolve()),
        "sha256": sha256_file(destination),
        "size_bytes": destination.stat().st_size,
    }


def snapshot_run_inputs(
    repo_root: Path,
    staging: Path,
    build: Dict[str, Any],
    binaries: Dict[str, Any],
    dataset: Path,
) -> Tuple[Dict[str, Any], Dict[str, Any], Optional[Path], Optional[str]]:
    """Copy the exact executable/build inputs into the hidden run transaction."""

    snapshot_binaries: Dict[str, Any] = {}
    for language, source_record in binaries.items():
        source = Path(source_record["path"])
        reference = "binaries/ipdedup-{}".format(language)
        record = snapshot_file(source, staging / reference, reference)
        if (
            record["sha256"] != source_record["sha256"]
            or record["size_bytes"] != source_record["size_bytes"]
        ):
            raise ValueError(
                "{} benchmark binary changed while it was snapshotted".format(
                    language
                )
            )
        snapshot_binaries[language] = record

    build_source = repo_root / "bin" / "build.json"
    build_reference = "provenance/build.json"
    build_record = snapshot_file(
        build_source, staging / build_reference, build_reference
    )
    snapshotted_build = json.loads(json.dumps(build))
    snapshotted_build["source_manifest"] = build_record
    snapshotted_build["binaries"] = snapshot_binaries

    metadata_source = Path(str(dataset) + ".metadata.txt")
    metadata_snapshot: Optional[Path] = None
    metadata_reference: Optional[str] = None
    if metadata_source.is_file():
        metadata_reference = "provenance/dataset.metadata.txt"
        metadata_snapshot = staging / metadata_reference
        snapshot_file(metadata_source, metadata_snapshot, metadata_reference)

    return (
        snapshotted_build,
        snapshot_binaries,
        metadata_snapshot,
        metadata_reference,
    )


def verify_build_binary_binding(
    build: Dict[str, Any], binaries: Dict[str, Any]
) -> None:
    if build.get("status") != "complete":
        raise ValueError("build manifest status is not complete")
    recorded = build.get("binaries")
    if not isinstance(recorded, dict):
        raise ValueError("build manifest does not bind benchmark binaries")
    for language, current in binaries.items():
        built = recorded.get(language)
        if not isinstance(built, dict):
            raise ValueError(
                "build manifest does not contain {} binary".format(language)
            )
        for field in ("sha256", "size_bytes"):
            if built.get(field) != current.get(field):
                raise ValueError(
                    "build manifest {} {} does not match current binary".format(
                        language, field
                    )
                )
        if Path(str(built.get("path", ""))).resolve() != Path(
            current["path"]
        ).resolve():
            raise ValueError(
                "build manifest {} path does not match current binary".format(
                    language
                )
            )


def verify_build_context(
    build: Dict[str, Any],
    git: Dict[str, Any],
    toolchains: Dict[str, Any],
) -> None:
    built_at = build.get("built_at_utc")
    if not isinstance(built_at, str) or not built_at.endswith("Z"):
        raise ValueError("build manifest does not record built_at_utc")
    build_git = build.get("git")
    if not isinstance(build_git, dict):
        raise ValueError("build manifest does not record Git state")
    for field in ("commit_sha", "dirty", "status_porcelain"):
        if build_git.get(field) != git.get(field):
            raise ValueError(
                "build Git {} does not match current repository".format(field)
            )
    build_toolchains = build.get("toolchains")
    if not isinstance(build_toolchains, dict):
        raise ValueError("build manifest does not record compiler toolchains")
    for name in ("go", "rustc", "cargo", "cc"):
        current = toolchains.get(name)
        current_version = (
            current.get("version") if isinstance(current, dict) else None
        )
        if build_toolchains.get(name) != current_version:
            raise ValueError(
                "build {} version does not match current toolchain".format(name)
            )


def limitations(
    args: argparse.Namespace, available_memory: Optional[int], build: Dict[str, Any]
) -> List[Dict[str, str]]:
    values = [
        {
            "id": "cache-residency",
            "detail": cache_manifest(args.cache_mode)["semantics"],
        },
        {
            "id": "cpu-affinity",
            "detail": (
                "The runner records process affinity but does not pin CPUs unless "
                "the caller constrains affinity externally."
            ),
        },
        {
            "id": "frequency-thermal",
            "detail": (
                "CPU governor is recorded when discoverable; instantaneous frequency "
                "and thermal throttling are not controlled by the runner."
            ),
        },
        {
            "id": "measurement-boundary",
            "detail": (
                "mmap variants time scanning after the mapping is created; the "
                "streaming variant includes open/read work. Page faults during scan "
                "remain inside mmap timing."
            ),
        },
        {
            "id": "process-resources",
            "detail": (
                "CPU utilization covers process launch through exit, including startup. "
                "100% means one logical CPU. Peak RSS includes resident mapped pages "
                "and runtime memory."
            ),
        },
        {
            "id": "language-comparison",
            "detail": (
                "Go/Rust numbers are subordinate implementation observations. Build "
                "profile and flags must be read before comparing languages."
            ),
        },
    ]
    if (
        args.cache_mode == "preloaded"
        and available_memory is not None
        and args.dataset.stat().st_size > available_memory
    ):
        values.append(
            {
                "id": "dataset-exceeds-available-memory",
                "detail": (
                    "Dataset size exceeded MemAvailable at run start; a fully "
                    "memory-resident warm-cache condition was impossible."
                ),
            }
        )
    if build.get("profile") == "native":
        values.append(
            {
                "id": "native-build-profile",
                "detail": (
                    "Native profile optimization controls differ between Go and Rust "
                    "and are not a universally fair language comparison."
                ),
            }
        )
    if args.allow_unsafe_memory:
        values.append(
            {
                "id": "unsafe-memory-override",
                "detail": (
                    "The operator enabled --allow-unsafe-memory, bypassing the "
                    "MemAvailable guard for bitmap allocations. Swap pressure or "
                    "out-of-memory termination may affect the run."
                ),
            }
        )
    return values


def run(args: argparse.Namespace) -> Path:
    validate_arguments(args)
    repo_root = Path(__file__).resolve().parent.parent
    try:
        validator = validate_dataset(repo_root, args.dataset)
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit("dataset validation failed: {}".format(error))
    observed_unique = validator["observed_unique"]
    if (
        args.expected_unique is not None
        and observed_unique != args.expected_unique
    ):
        raise SystemExit(
            "validator found {} unique addresses, expected {}".format(
                observed_unique, args.expected_unique
            )
        )
    args.expected_unique = observed_unique
    print(
        "validate dataset={} unique={} lines={}".format(
            args.dataset, observed_unique, validator["lines"]
        ),
        file=sys.stderr,
    )
    output_root = args.output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    run_id = args.run_id or make_run_id(args.label)
    try:
        validate_run_id(run_id)
    except ValueError as error:
        raise SystemExit("invalid run ID: {}".format(error))
    staging = output_root / ("." + run_id + ".incomplete")
    final = output_root / run_id
    if staging.exists() or final.exists():
        raise SystemExit("run directory already exists for {}".format(run_id))
    staging.mkdir(mode=0o755)

    started = utc_now()
    dataset_sha = validator["sha256"]
    machine = machine_probe(args.dataset)
    git = git_probe(repo_root)
    toolchains = version_probe()
    available_probe = machine["ram_available_bytes"]
    available_memory = (
        available_probe["value"]
        if available_probe["status"] == "collected"
        else None
    )
    build = build_manifest(repo_root)
    binaries = binary_manifest(repo_root, args.languages)
    try:
        verify_build_binary_binding(build, binaries)
        verify_build_context(build, git, toolchains)
        (
            build,
            binaries,
            metadata_snapshot,
            metadata_reference,
        ) = snapshot_run_inputs(
            repo_root, staging, build, binaries, args.dataset
        )
    except ValueError as error:
        raise SystemExit("invalid build provenance: {}".format(error))
    order_seed = args.order_seed
    if order_seed is None:
        order_seed = int(hashlib.sha256(run_id.encode("utf-8")).hexdigest()[:16], 16)
    plan = build_plan(
        args.languages,
        args.variants,
        args.workers,
        args.warmups,
        args.repetitions,
        order_seed,
    )
    configurations = benchmark_configurations(
        args.languages, args.variants, args.workers
    )
    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "status": "running",
        "classification": "local_exploratory",
        "started_at_utc": started,
        "completed_at_utc": None,
        "command": {
            "argv": [sys.executable] + sys.argv,
            "shell": " ".join(
                shlex.quote(value) for value in ([sys.executable] + sys.argv)
            ),
            "working_directory": str(Path.cwd()),
            "configuration": {
                "languages": args.languages,
                "variants": args.variants,
                "workers": args.workers,
                "resolved_configurations": [
                    {
                        "language": language,
                        "variant": variant,
                        "workers": worker,
                    }
                    for language, variant, worker in configurations
                ],
                "warmups": args.warmups,
                "repetitions": args.repetitions,
                "cache_mode": args.cache_mode,
                "allow_unsafe_memory": args.allow_unsafe_memory,
            },
        },
        "git": git,
        "toolchains": toolchains,
        "runtime_environment": runtime_environment_manifest(),
        "build": build,
        "binaries": binaries,
        "machine": machine,
        "system": system_manifest(machine),
        "cache": cache_manifest(args.cache_mode),
        "dataset": dataset_manifest(
            args,
            dataset_sha,
            validator,
            metadata_snapshot,
            metadata_reference,
        ),
        "benchmark": {
            "warmups": args.warmups,
            "repetitions": args.repetitions,
            "minimum_repetitions": args.minimum_publish_repetitions,
            "configurations": [
                {
                    "language": language,
                    "variant": variant,
                    "workers": worker,
                }
                for language, variant, worker in configurations
            ],
            "execution_order": [
                {
                    "execution_index": index,
                    "phase": item[0],
                    "repetition": item[1],
                    "language": item[2],
                    "variant": item[3],
                    "workers": item[4],
                }
                for index, item in enumerate(plan, start=1)
            ],
            "ordering_method": "seeded shuffle followed by cyclic rotation across planned rounds",
            "ordering_seed": order_seed,
        },
        "configuration": {
            "languages": args.languages,
            "variants": args.variants,
            "workers": args.workers,
            "warmup_runs": args.warmups,
            "measured_repetitions": args.repetitions,
            "minimum_publish_repetitions": args.minimum_publish_repetitions,
            "execution_order_method": "seeded shuffle followed by cyclic rotation across planned rounds",
            "execution_order_seed": order_seed,
            "planned_executions": len(plan),
            "allow_unsafe_memory": args.allow_unsafe_memory,
        },
        "limitations": limitations(args, available_memory, build),
        "artifacts": {
            "measurements": "measurements.csv",
            "summary_json": "summary.json",
            "summary_markdown": "summary.md",
            "chart": "throughput.svg",
            "checksums": "checksums.sha256",
        },
    }
    atomic_write_json(staging / "manifest.json", manifest)

    interrupted = {"value": False}

    def mark_interrupted(signum: int, _frame: Any) -> None:
        interrupted["value"] = True
        manifest["status"] = "interrupted"
        manifest["interrupted_at_utc"] = utc_now()
        manifest["failure"] = "received signal {}".format(signum)
        atomic_write_json(staging / "manifest.json", manifest)
        raise KeyboardInterrupt

    previous_handlers = {}
    for signum in (signal.SIGINT, signal.SIGTERM):
        previous_handlers[signum] = signal.getsignal(signum)
        signal.signal(signum, mark_interrupted)

    measurements = staging / "measurements.csv"
    failures = 0
    try:
        if args.cache_mode == "preloaded":
            print(
                "preload  dataset={} source=validator-sha256-scan semantics=best-effort".format(
                    args.dataset
                ),
                file=sys.stderr,
            )

        with measurements.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=MEASUREMENT_COLUMNS)
            writer.writeheader()
            stream.flush()
            os.fsync(stream.fileno())
            for execution_order, item in enumerate(plan, start=1):
                phase, repetition, language, variant, workers = item
                row = empty_row(
                    phase,
                    repetition,
                    execution_order,
                    "preloaded" if args.cache_mode == "preloaded" else "cold_dropped",
                    language,
                    variant,
                    workers,
                    args.expected_unique,
                )
                peak = estimated_peak_bytes(variant, workers)
                current_available = memory_available_bytes()
                if (
                    peak > 0
                    and current_available is not None
                    and peak > current_available
                    and not args.allow_unsafe_memory
                ):
                    row["status"] = "skipped"
                    row["exit_code"] = 0
                    row["error"] = (
                        "estimated peak {} bytes exceeds MemAvailable {} bytes".format(
                            peak, current_available
                        )
                    )
                    failures += 1
                    append_row(writer, stream, row)
                    print(
                        "{}/{} {} {} {} workers={} skipped".format(
                            execution_order,
                            len(plan),
                            phase,
                            language,
                            variant,
                            workers,
                        ),
                        file=sys.stderr,
                    )
                    continue

                if args.cache_mode == "cold":
                    exit_code, output = drop_cache(repo_root)
                    if exit_code != 0:
                        row["status"] = "failed"
                        row["exit_code"] = exit_code
                        row["error"] = "drop_cache failed: " + compact_error(output)
                        failures += 1
                        append_row(writer, stream, row)
                        continue

                binary = staging / binaries[language]["path"]
                exit_code, output, usage = execute_one(
                    binary, variant, workers, args.dataset
                )
                row.update(usage)
                row["exit_code"] = exit_code
                if exit_code != 0:
                    row["status"] = "failed"
                    row["error"] = compact_error(output)
                    failures += 1
                else:
                    try:
                        observation = parse_json_observation(
                            output, language, variant, workers
                        )
                        row.update(
                            {
                                "file_bytes": observation["file_bytes"],
                                "observed_unique": observation["unique"],
                                "duration_ns": observation["duration_ns"],
                                "parse_collect_ns": observation["parse_collect_ns"],
                                "merge_count_ns": observation["merge_count_ns"],
                                "throughput_gib_s": "{:.12f}".format(
                                    observation["throughput_gib_s"]
                                ),
                                "peak_rss_kib": observation["peak_rss_kib"],
                                "minor_page_faults": observation["minor_page_faults"],
                                "major_page_faults": observation["major_page_faults"],
                            }
                        )
                        correct = (
                            observation["unique"] == args.expected_unique
                            and observation["file_bytes"] == args.dataset.stat().st_size
                        )
                        row["correctness_passed"] = "true" if correct else "false"
                        if correct:
                            row["status"] = "ok"
                        else:
                            row["status"] = "correctness_failed"
                            row["error"] = (
                                "expected unique={} bytes={}; got unique={} bytes={}".format(
                                    args.expected_unique,
                                    args.dataset.stat().st_size,
                                    observation["unique"],
                                    observation["file_bytes"],
                                )
                            )
                            failures += 1
                    except (KeyError, TypeError, ValueError) as error:
                        row["status"] = "failed"
                        row["error"] = str(error)
                        failures += 1
                append_row(writer, stream, row)
                print(
                    "{}/{} {} {} {} workers={} {}".format(
                        execution_order,
                        len(plan),
                        phase,
                        language,
                        variant,
                        workers,
                        row["status"],
                    ),
                    file=sys.stderr,
                )

        ending_sha = sha256_file(args.dataset)
        manifest["dataset"]["sha256_after"] = ending_sha
        if ending_sha != dataset_sha:
            failures += 1
            manifest["dataset"]["hash_consistent"] = False
            manifest["failure"] = "dataset changed during benchmark"
        else:
            manifest["dataset"]["hash_consistent"] = True
        manifest["measurements_completed_at_utc"] = utc_now()
        manifest["status"] = "finalizing" if failures == 0 else "failed"
        manifest["result_counts"] = {
            "planned": len(plan),
            "failed_or_skipped": failures,
        }
        atomic_write_json(staging / "manifest.json", manifest)

        evidence = repo_root / "scripts" / "evidence.py"
        completed = subprocess.run(
            (sys.executable, str(evidence), "finalize", str(staging)),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            check=False,
        )
        if completed.returncode != 0:
            if completed.stdout.strip():
                print(completed.stdout.strip(), file=sys.stderr)
            raise SystemExit(completed.returncode)
        if failures:
            raise SystemExit(
                "benchmark left incomplete evidence at {} ({} failed/skipped rows)".format(
                    staging, failures
                )
            )

        os.replace(str(staging), str(final))
        return final
    except KeyboardInterrupt:
        if not interrupted["value"]:
            manifest["status"] = "interrupted"
            manifest["interrupted_at_utc"] = utc_now()
            manifest["failure"] = "interrupted"
            atomic_write_json(staging / "manifest.json", manifest)
        raise SystemExit(130)
    finally:
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Run a correctness-checked LineRate benchmark evidence matrix."
    )
    value.add_argument("--dataset", type=Path, required=True)
    value.add_argument("--expected-unique", type=int)
    value.add_argument("--languages", nargs="+", default=["rust", "go"])
    value.add_argument("--variants", nargs="+", default=["local-hashset"])
    value.add_argument("--workers", nargs="+", type=int, default=[1, 2, 4, 8, 16])
    value.add_argument("--repetitions", type=int, default=5)
    value.add_argument("--warmups", type=int, default=1)
    value.add_argument("--minimum-publish-repetitions", type=int, default=5)
    value.add_argument("--cache-mode", choices=("preloaded", "cold"), default="preloaded")
    value.add_argument("--order-seed", type=int)
    value.add_argument("--run-id")
    value.add_argument("--label", default="benchmark")
    value.add_argument(
        "--output-root", type=Path, default=Path("results") / "runs"
    )
    value.add_argument("--allow-unsafe-memory", action="store_true")
    value.add_argument("--dataset-size-gib")
    value.add_argument("--dataset-requested-unique")
    value.add_argument("--dataset-seed")
    value.add_argument("--dataset-distribution")
    value.add_argument("--validator-command", help=argparse.SUPPRESS)
    value.add_argument("--validator-timestamp", help=argparse.SUPPRESS)
    return value


def main() -> None:
    args = parser().parse_args()
    path = run(args)
    print(path)
    print(path / "measurements.csv")
    print(path / "manifest.json")


if __name__ == "__main__":
    main()
