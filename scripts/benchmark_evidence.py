#!/usr/bin/env python3
"""Versioned benchmark-evidence support for LineRate.

The module deliberately uses only the Python 3.8 standard library.  New runs
use ``linerate.benchmark_evidence/v2`` and nanosecond durations.  The legacy
CSV reader exists only so the repository's historical exploratory data can
still be rendered; legacy data is never eligible for publication.
"""

from __future__ import annotations

import copy
import csv
import datetime as _datetime
import hashlib
import json
import math
import os
import re
import shutil
import statistics
import tempfile
import uuid
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple
from xml.sax.saxutils import escape as xml_escape

from scaling_chart import render_scaling_svg


V1_SCHEMA_ID = "linerate.benchmark_evidence/v1"
SCHEMA_ID = "linerate.benchmark_evidence/v2"
SUPPORTED_SCHEMAS = (V1_SCHEMA_ID, SCHEMA_ID)
LEGACY_SCHEMA_ID = "linerate.benchmark_csv/v0"

MANIFEST_NAME = "manifest.json"
MEASUREMENTS_NAME = "measurements.csv"
SUMMARY_JSON_NAME = "summary.json"
SUMMARY_MARKDOWN_NAME = "summary.md"
CHART_NAME = "throughput.svg"
SCALING_NAME = "scaling.svg"
CHECKSUMS_NAME = "checksums.sha256"

CANONICAL_ARTIFACTS = {
    "measurements": MEASUREMENTS_NAME,
    "summary_json": SUMMARY_JSON_NAME,
    "summary_markdown": SUMMARY_MARKDOWN_NAME,
    "chart": CHART_NAME,
    "checksums": CHECKSUMS_NAME,
}

V2_ARTIFACTS = dict(CANONICAL_ARTIFACTS, scaling=SCALING_NAME)


def _artifacts(manifest):
    return V2_ARTIFACTS if _manifest_schema(manifest) == SCHEMA_ID else CANONICAL_ARTIFACTS


V1_COLUMNS = (
    "timestamp_utc",
    "phase",
    "execution_index",
    "cache_mode",
    "language",
    "variant",
    "workers",
    "repetition",
    "status",
    "exit_code",
    "file_bytes",
    "expected_unique",
    "observed_unique",
    "correctness_passed",
    "duration_ns",
    "parse_collect_ns",
    "merge_count_ns",
    "throughput_gib_s",
    "peak_rss_kib",
    "minor_page_faults",
    "major_page_faults",
    "error",
)

PROCESS_COLUMNS = ("process_wall_ns", "cpu_user_ns", "cpu_system_ns")
V2_COLUMNS = V1_COLUMNS[:-1] + PROCESS_COLUMNS + ("error",)

LEGACY_REQUIRED_COLUMNS = {
    "language",
    "variant",
    "workers",
    "duration_ms",
    "throughput_gb_s",
    "unique",
}

_HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_GIT_SHA = re.compile(r"^[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?$")
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_RUNTIME_ENVIRONMENT_NAMES = (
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
_RUST_BUILD_ENVIRONMENT_NAMES = (
    "CARGO_BUILD_TARGET",
    "CARGO_ENCODED_RUSTFLAGS",
    "CARGO_INCREMENTAL",
    "CARGO_PROFILE_RELEASE_CODEGEN_UNITS",
    "CARGO_PROFILE_RELEASE_DEBUG",
    "CARGO_PROFILE_RELEASE_LTO",
    "CARGO_PROFILE_RELEASE_OPT_LEVEL",
    "CARGO_PROFILE_RELEASE_PANIC",
    "CARGO_PROFILE_RELEASE_STRIP",
    "RUSTC_WRAPPER",
)


class EvidenceError(Exception):
    """Raised when benchmark evidence is malformed or cannot be finalized."""


@dataclass(frozen=True)
class Observation:
    """One normalized benchmark observation."""

    source_schema: str
    timestamp_utc: str
    phase: str
    execution_index: int
    cache_mode: str
    language: str
    variant: str
    workers: int
    repetition: int
    status: str
    exit_code: int
    file_bytes: Optional[int]
    expected_unique: Optional[int]
    observed_unique: Optional[int]
    correctness_passed: Optional[bool]
    duration_ns: Optional[int]
    parse_collect_ns: Optional[int]
    merge_count_ns: Optional[int]
    throughput_gib_s: Optional[float]
    peak_rss_kib: Optional[int]
    minor_page_faults: Optional[int]
    major_page_faults: Optional[int]
    error: str
    precision_lost: bool
    source_line: int
    process_wall_ns: Optional[int] = None
    cpu_user_ns: Optional[int] = None
    cpu_system_ns: Optional[int] = None

    def canonical_throughput_gib_s(self) -> Optional[float]:
        """Return throughput derived from raw values where possible."""

        if (
            self.source_schema in SUPPORTED_SCHEMAS
            and self.file_bytes is not None
            and self.duration_ns is not None
            and self.duration_ns > 0
        ):
            seconds = float(self.duration_ns) / 1_000_000_000.0
            return (float(self.file_bytes) / float(1024 ** 3)) / seconds
        return self.throughput_gib_s

    def is_correct(self) -> bool:
        if self.source_schema == LEGACY_SCHEMA_ID:
            return True
        return (
            self.correctness_passed is True
            and self.expected_unique is not None
            and self.observed_unique is not None
            and self.expected_unique == self.observed_unique
        )

    def is_summary_eligible(self) -> bool:
        return (
            self.phase == "measurement"
            and self.status == "ok"
            and self.exit_code == 0
            and self.is_correct()
            and self.duration_ns is not None
            and self.duration_ns > 0
            and self.canonical_throughput_gib_s() is not None
        )


@dataclass(frozen=True)
class Summary:
    """Robust statistics for one cache/language/variant/worker group."""

    source_schema: str
    cache_mode: str
    language: str
    variant: str
    workers: int
    sample_count: int
    expected_unique: Optional[int]
    precision_lost: bool
    median_duration_ns: float
    mad_duration_ns: float
    q1_duration_ns: float
    q3_duration_ns: float
    iqr_duration_ns: float
    median_throughput_gib_s: float
    mad_throughput_gib_s: float
    q1_throughput_gib_s: float
    q3_throughput_gib_s: float
    iqr_throughput_gib_s: float
    cpu_percent: Optional[Dict[str, float]] = None
    peak_rss_mib: Optional[Dict[str, float]] = None

    def as_dict(self) -> Dict[str, Any]:
        group = {
            "source_schema": self.source_schema,
            "cache_mode": self.cache_mode,
            "language": self.language,
            "variant": self.variant,
            "workers": self.workers,
            "sample_count": self.sample_count,
            "expected_unique": self.expected_unique,
            "precision_lost": self.precision_lost,
            "duration_ns": {
                "median": self.median_duration_ns,
                "mad": self.mad_duration_ns,
                "q1": self.q1_duration_ns,
                "q3": self.q3_duration_ns,
                "iqr": self.iqr_duration_ns,
            },
            "throughput_gib_s": {
                "median": self.median_throughput_gib_s,
                "mad": self.mad_throughput_gib_s,
                "q1": self.q1_throughput_gib_s,
                "q3": self.q3_throughput_gib_s,
                "iqr": self.iqr_throughput_gib_s,
            },
        }
        if self.cpu_percent is not None:
            group.update(cpu_percent=self.cpu_percent, peak_rss_mib=self.peak_rss_mib)
        return group


def read_measurements(path: Any) -> List[Observation]:
    """Read canonical v2, v1 or historical v0 CSV rows.

    ``throughput_gb_s`` in a v0 file is interpreted as GiB/s because that is
    how the historical binaries computed it.  Milliseconds are promoted to
    nanoseconds, with ``precision_lost=True`` retained on every legacy row.
    """

    csv_path = Path(path)
    if not csv_path.is_file():
        raise EvidenceError("measurement CSV does not exist: {}".format(csv_path))

    try:
        handle = csv_path.open("r", encoding="utf-8", newline="")
    except OSError as exc:
        raise EvidenceError("cannot open measurement CSV {}: {}".format(csv_path, exc))

    with handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames
        if fieldnames is None:
            raise EvidenceError("measurement CSV is empty: {}".format(csv_path))
        if len(fieldnames) != len(set(fieldnames)):
            raise EvidenceError(
                "measurement CSV has duplicate header names: {}".format(csv_path)
            )

        headers = set(fieldnames)
        if "duration_ns" in headers or "throughput_gib_s" in headers:
            v2 = bool(headers.intersection(PROCESS_COLUMNS))
            required = V2_COLUMNS if v2 else V1_COLUMNS
            missing = [name for name in required if name not in headers]
            if missing:
                raise EvidenceError(
                    "measurement CSV {} is missing columns: {}".format(
                        csv_path, ", ".join(missing)
                    )
                )
            parser = _parse_run_row
        else:
            missing_legacy = sorted(LEGACY_REQUIRED_COLUMNS.difference(headers))
            if missing_legacy:
                raise EvidenceError(
                    "legacy measurement CSV {} is missing columns: {}".format(
                        csv_path, ", ".join(missing_legacy)
                    )
                )
            parser = _parse_legacy_row

        observations = []
        for row_number, row in enumerate(reader, start=2):
            if None in row:
                raise EvidenceError(
                    "{} row {} has more values than header columns".format(
                        csv_path, row_number
                    )
                )
            try:
                observations.append(parser(row, row_number))
            except EvidenceError as exc:
                raise EvidenceError("{} row {}: {}".format(csv_path, row_number, exc))

    return observations


def _parse_run_row(row: Mapping[str, str], row_number: int) -> Observation:
    status = _required_text(row, "status")
    phase = _required_text(row, "phase")
    if phase not in ("warmup", "measurement"):
        raise EvidenceError("phase must be warmup or measurement, got {!r}".format(phase))
    timestamp_utc = _required_text(row, "timestamp_utc")
    if not _is_utc_timestamp(timestamp_utc):
        raise EvidenceError(
            "timestamp_utc must be an RFC3339 UTC timestamp, got {!r}".format(
                timestamp_utc
            )
        )

    v2 = "process_wall_ns" in row
    observation = Observation(
        source_schema=SCHEMA_ID if v2 else V1_SCHEMA_ID,
        process_wall_ns=_optional_int(row, "process_wall_ns", minimum=1),
        cpu_user_ns=_optional_int(row, "cpu_user_ns", minimum=0),
        cpu_system_ns=_optional_int(row, "cpu_system_ns", minimum=0),
        timestamp_utc=timestamp_utc,
        phase=phase,
        execution_index=_required_int(row, "execution_index", minimum=1),
        cache_mode=_required_text(row, "cache_mode"),
        language=_required_text(row, "language"),
        variant=_required_text(row, "variant"),
        workers=_required_int(row, "workers", minimum=1),
        repetition=_required_int(row, "repetition", minimum=1),
        status=status,
        exit_code=_required_int(row, "exit_code"),
        file_bytes=_optional_int(row, "file_bytes", minimum=0),
        expected_unique=_optional_int(row, "expected_unique", minimum=0),
        observed_unique=_optional_int(row, "observed_unique", minimum=0),
        correctness_passed=_optional_bool(row, "correctness_passed"),
        duration_ns=_optional_int(row, "duration_ns", minimum=0),
        parse_collect_ns=_optional_int(row, "parse_collect_ns", minimum=0),
        merge_count_ns=_optional_int(row, "merge_count_ns", minimum=0),
        throughput_gib_s=_optional_float(row, "throughput_gib_s", minimum=0.0),
        peak_rss_kib=_optional_int(row, "peak_rss_kib", minimum=-1),
        minor_page_faults=_optional_int(row, "minor_page_faults", minimum=-1),
        major_page_faults=_optional_int(row, "major_page_faults", minimum=-1),
        error=(row.get("error") or "").strip(),
        precision_lost=False,
        source_line=row_number,
    )

    if status == "ok":
        missing = []
        for name, value in (
            ("file_bytes", observation.file_bytes),
            ("expected_unique", observation.expected_unique),
            ("observed_unique", observation.observed_unique),
            ("correctness_passed", observation.correctness_passed),
            ("duration_ns", observation.duration_ns),
            ("throughput_gib_s", observation.throughput_gib_s),
        ):
            if value is None:
                missing.append(name)
        if v2:
            missing.extend(key for key in PROCESS_COLUMNS if getattr(observation, key) is None)
            if observation.peak_rss_kib is None or observation.peak_rss_kib <= 0:
                raise EvidenceError("successful v2 row requires positive peak_rss_kib")
        if missing:
            raise EvidenceError(
                "successful row has blank fields: {}".format(", ".join(missing))
            )
        if observation.duration_ns == 0:
            raise EvidenceError("successful row must have duration_ns > 0")
        if v2:
            if observation.process_wall_ns < observation.duration_ns:
                raise EvidenceError("process_wall_ns is shorter than algorithm duration")
            if observation.cpu_user_ns + observation.cpu_system_ns == 0:
                raise EvidenceError("successful v2 row requires positive CPU time")

    return observation


def _parse_legacy_row(row: Mapping[str, str], row_number: int) -> Observation:
    duration_text = _required_text(row, "duration_ms")
    try:
        duration_ns = int(Decimal(duration_text) * Decimal(1_000_000))
    except (InvalidOperation, ValueError):
        raise EvidenceError("duration_ms is not numeric: {!r}".format(duration_text))
    if duration_ns < 0:
        raise EvidenceError("duration_ms must not be negative")

    run_value = row.get("repetition") or row.get("run") or "1"
    execution_value = row.get("execution_index") or str(row_number - 1)
    unique = _required_int(row, "unique", minimum=0)
    status = (row.get("status") or "ok").strip()
    exit_code = _parse_int_text(row.get("exit_code") or "0", "exit_code")

    return Observation(
        source_schema=LEGACY_SCHEMA_ID,
        timestamp_utc=(row.get("timestamp_utc") or row.get("timestamp") or "").strip(),
        phase=(row.get("phase") or "measurement").strip(),
        execution_index=_parse_int_text(execution_value, "execution_index", minimum=1),
        cache_mode=(row.get("cache_mode") or "historical-unspecified").strip(),
        language=_required_text(row, "language"),
        variant=_required_text(row, "variant"),
        workers=_required_int(row, "workers", minimum=1),
        repetition=_parse_int_text(run_value, "run", minimum=1),
        status=status,
        exit_code=exit_code,
        file_bytes=_optional_int(row, "file_bytes", minimum=0),
        expected_unique=None,
        observed_unique=unique,
        correctness_passed=None,
        duration_ns=duration_ns,
        parse_collect_ns=_legacy_ms_to_ns(row.get("parse_collect_ms")),
        merge_count_ns=_legacy_ms_to_ns(row.get("merge_count_ms")),
        throughput_gib_s=_required_float(row, "throughput_gb_s", minimum=0.0),
        peak_rss_kib=_optional_int(row, "peak_rss_kib", minimum=-1),
        minor_page_faults=_optional_int(row, "minor_page_faults", minimum=-1),
        major_page_faults=_optional_int(row, "major_page_faults", minimum=-1),
        error=(row.get("error") or "").strip(),
        precision_lost=True,
        source_line=row_number,
    )


def _legacy_ms_to_ns(value: Optional[str]) -> Optional[int]:
    if value is None or value.strip() == "" or value.strip() == "-1":
        return None
    try:
        result = int(Decimal(value.strip()) * Decimal(1_000_000))
    except (InvalidOperation, ValueError):
        raise EvidenceError("legacy millisecond value is not numeric: {!r}".format(value))
    if result < 0:
        raise EvidenceError("legacy millisecond value must not be negative")
    return result


def _required_text(row: Mapping[str, str], name: str) -> str:
    value = row.get(name)
    if value is None or value.strip() == "":
        raise EvidenceError("{} is required".format(name))
    return value.strip()


def _required_int(
    row: Mapping[str, str], name: str, minimum: Optional[int] = None
) -> int:
    return _parse_int_text(_required_text(row, name), name, minimum)


def _optional_int(
    row: Mapping[str, str], name: str, minimum: Optional[int] = None
) -> Optional[int]:
    value = row.get(name)
    if value is None or value.strip() == "":
        return None
    return _parse_int_text(value.strip(), name, minimum)


def _parse_int_text(value: str, name: str, minimum: Optional[int] = None) -> int:
    try:
        parsed = int(value, 10)
    except ValueError:
        raise EvidenceError("{} is not an integer: {!r}".format(name, value))
    if minimum is not None and parsed < minimum:
        raise EvidenceError("{} must be >= {}, got {}".format(name, minimum, parsed))
    return parsed


def _required_float(
    row: Mapping[str, str], name: str, minimum: Optional[float] = None
) -> float:
    value = _optional_float(row, name, minimum)
    if value is None:
        raise EvidenceError("{} is required".format(name))
    return value


def _optional_float(
    row: Mapping[str, str], name: str, minimum: Optional[float] = None
) -> Optional[float]:
    value = row.get(name)
    if value is None or value.strip() == "":
        return None
    try:
        parsed = float(value)
    except ValueError:
        raise EvidenceError("{} is not numeric: {!r}".format(name, value))
    if not math.isfinite(parsed):
        raise EvidenceError("{} must be finite, got {!r}".format(name, value))
    if minimum is not None and parsed < minimum:
        raise EvidenceError("{} must be >= {}, got {}".format(name, minimum, parsed))
    return parsed


def _optional_bool(row: Mapping[str, str], name: str) -> Optional[bool]:
    value = row.get(name)
    if value is None or value.strip() == "":
        return None
    normalized = value.strip().lower()
    if normalized in ("true", "1"):
        return True
    if normalized in ("false", "0"):
        return False
    raise EvidenceError("{} must be true or false, got {!r}".format(name, value))


def summarize_observations(rows: Sequence[Observation]) -> List[Summary]:
    """Summarize eligible observations using median, MAD, and IQR."""

    grouped = defaultdict(list)  # type: Dict[Tuple[str, str, str, int], List[Observation]]
    for row in rows:
        if row.is_summary_eligible():
            grouped[
                (row.cache_mode, row.language, row.variant, row.workers)
            ].append(row)

    summaries = []
    for key in sorted(grouped):
        cache_mode, language, variant, workers = key
        group = grouped[key]
        durations = [float(row.duration_ns) for row in group if row.duration_ns is not None]
        throughputs = [
            float(row.canonical_throughput_gib_s())
            for row in group
            if row.canonical_throughput_gib_s() is not None
        ]
        duration_stats = _robust_statistics(durations)
        throughput_stats = _robust_statistics(throughputs)
        schemas = sorted(set(row.source_schema for row in group))
        cpu = rss = None
        if schemas == [SCHEMA_ID]:
            cpu = _robust_statistics([
                100.0 * (row.cpu_user_ns + row.cpu_system_ns) / row.process_wall_ns
                for row in group
            ])
            rss = _robust_statistics([row.peak_rss_kib / 1024.0 for row in group])
        unique_values = sorted(
            set(
                row.expected_unique
                if row.expected_unique is not None
                else row.observed_unique
                for row in group
            )
        )
        expected_unique = unique_values[0] if len(unique_values) == 1 else None

        summaries.append(
            Summary(
                source_schema=",".join(schemas),
                cache_mode=cache_mode,
                language=language,
                variant=variant,
                workers=workers,
                sample_count=len(group),
                expected_unique=expected_unique,
                precision_lost=any(row.precision_lost for row in group),
                median_duration_ns=duration_stats["median"],
                mad_duration_ns=duration_stats["mad"],
                q1_duration_ns=duration_stats["q1"],
                q3_duration_ns=duration_stats["q3"],
                iqr_duration_ns=duration_stats["iqr"],
                median_throughput_gib_s=throughput_stats["median"],
                mad_throughput_gib_s=throughput_stats["mad"],
                q1_throughput_gib_s=throughput_stats["q1"],
                q3_throughput_gib_s=throughput_stats["q3"],
                iqr_throughput_gib_s=throughput_stats["iqr"],
                cpu_percent=cpu,
                peak_rss_mib=rss,
            )
        )

    return summaries


def _robust_statistics(values: Sequence[float]) -> Dict[str, float]:
    if not values:
        raise EvidenceError("cannot summarize an empty sample")
    ordered = sorted(float(value) for value in values)
    median = float(statistics.median(ordered))
    deviations = [abs(value - median) for value in ordered]
    mad = float(statistics.median(deviations))
    q1 = _percentile(ordered, 0.25)
    q3 = _percentile(ordered, 0.75)
    return {
        "median": median,
        "mad": mad,
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
    }


def _percentile(ordered: Sequence[float], fraction: float) -> float:
    """Linear-interpolation percentile, stable on Python 3.8."""

    if not ordered:
        raise EvidenceError("cannot compute percentile of an empty sample")
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * fraction
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return float(ordered[lower])
    weight = position - lower
    return float(ordered[lower] * (1.0 - weight) + ordered[upper] * weight)


def build_summary_document(
    run_dir_or_manifest: Any, rows: Sequence[Observation]
) -> Dict[str, Any]:
    """Build the deterministic machine-readable summary document."""

    if isinstance(run_dir_or_manifest, Mapping):
        manifest = dict(run_dir_or_manifest)
    else:
        run_dir = Path(run_dir_or_manifest)
        manifest = load_manifest(run_dir)

    excluded = {
        "warmup": 0,
        "non_ok_status": 0,
        "nonzero_exit": 0,
        "correctness": 0,
        "invalid_measurement": 0,
    }
    eligible = 0
    for row in rows:
        if row.phase != "measurement":
            excluded["warmup"] += 1
        elif row.status != "ok":
            excluded["non_ok_status"] += 1
        elif row.exit_code != 0:
            excluded["nonzero_exit"] += 1
        elif not row.is_correct():
            excluded["correctness"] += 1
        elif (
            row.duration_ns is None
            or row.duration_ns <= 0
            or row.canonical_throughput_gib_s() is None
        ):
            excluded["invalid_measurement"] += 1
        else:
            eligible += 1

    summaries = summarize_observations(rows)
    document = {
        "schema": _manifest_schema(manifest),
        "run_id": manifest.get("run_id", ""),
        "classification": manifest.get("classification", "local_exploratory"),
        "completed_at_utc": manifest.get("completed_at_utc"),
        "published_at_utc": manifest.get("published_at_utc"),
        "source_measurements": MEASUREMENTS_NAME,
        "source_schemas": sorted(set(row.source_schema for row in rows)),
        "statistics": {
            "primary": "median",
            "variability": ["median_absolute_deviation", "interquartile_range"],
            "iqr_method": "linear interpolation at p25 and p75",
            "throughput_source": "file_bytes divided by duration_ns for " + (
                "v2" if _manifest_schema(manifest) == SCHEMA_ID else "v1"
            ),
            "warmups_included": False,
            "correctness_required": True,
        },
        "row_counts": {
            "raw": len(rows),
            "eligible_measurements": eligible,
            "excluded": excluded,
        },
        "groups": [summary.as_dict() for summary in summaries],
        "limitations": copy.deepcopy(manifest.get("limitations", [])),
    }
    if _manifest_schema(manifest) == SCHEMA_ID:
        dataset = manifest["dataset"]
        document["dataset"] = {
            "size_bytes": dataset["size_bytes"],
            "expected_unique": dataset["expected_unique"],
        }
    return document


def render_summary_markdown(document: Mapping[str, Any]) -> str:
    lines = [
        "# Benchmark Summary",
        "",
        "- Run: `{}`".format(document.get("run_id") or "unknown"),
        "- Schema: `{}`".format(document.get("schema") or "unknown"),
        "- Classification: `{}`".format(
            document.get("classification") or "unknown"
        ),
        ("- Median with MAD and IQR." if document.get("schema") == SCHEMA_ID else
         "- Primary statistic: median; variability: MAD and IQR."),
        "- Warm-ups, failed rows, and correctness mismatches are excluded.",
        "",
    ]
    groups = document.get("groups") or []
    if groups:
        lines.extend(
            [
                "| Cache | Language | Variant | Workers | n | Median duration ms | MAD ms | IQR ms | Median GiB/s | MAD GiB/s | IQR GiB/s | Unique |",
                "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for group in groups:
            duration = group["duration_ns"]
            throughput = group["throughput_gib_s"]
            unique = group.get("expected_unique")
            lines.append(
                "| {cache} | {language} | {variant} | {workers} | {n} | "
                "{duration:.3f} | {duration_mad:.3f} | {duration_iqr:.3f} | "
                "{throughput:.6f} | {throughput_mad:.6f} | "
                "{throughput_iqr:.6f} | {unique} |".format(
                    cache=_escape_markdown_cell(group["cache_mode"]),
                    language=_escape_markdown_cell(group["language"]),
                    variant=_escape_markdown_cell(group["variant"]),
                    workers=group["workers"],
                    n=group["sample_count"],
                    duration=duration["median"] / 1_000_000.0,
                    duration_mad=duration["mad"] / 1_000_000.0,
                    duration_iqr=duration["iqr"] / 1_000_000.0,
                    throughput=throughput["median"],
                    throughput_mad=throughput["mad"],
                    throughput_iqr=throughput["iqr"],
                    unique="" if unique is None else unique,
                )
            )
    else:
        lines.append("No eligible measured, successful, correctness-checked rows.")

    if groups and all("cpu_percent" in group for group in groups):
        for key, label in (("cpu_percent", "Process CPU (%)"), ("peak_rss_mib", "Peak RSS (MiB)")):
            lines.extend([
                "", "## " + label, "",
                "| Cache | Language | Variant | Workers | n | Median | Q1 | Q3 | IQR | MAD |",
                "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
            ])
            for group in groups:
                cells = [
                    _escape_markdown_cell(group[field])
                    for field in ("cache_mode", "language", "variant", "workers", "sample_count")
                ]
                cells.extend(
                    "{:.2f}".format(group[key][stat])
                    for stat in ("median", "q1", "q3", "iqr", "mad")
                )
                lines.append("| " + " | ".join(cells) + " |")

    counts = document.get("row_counts") or {}
    excluded = counts.get("excluded") or {}
    lines.extend(
        [
            "",
            "## Row Accounting",
            "",
            "- Raw rows: {}".format(counts.get("raw", 0)),
            "- Eligible measured rows: {}".format(
                counts.get("eligible_measurements", 0)
            ),
            "- Warm-ups excluded: {}".format(excluded.get("warmup", 0)),
            "- Non-OK rows excluded: {}".format(
                excluded.get("non_ok_status", 0)
            ),
            "- Nonzero-exit rows excluded: {}".format(
                excluded.get("nonzero_exit", 0)
            ),
            "- Correctness failures excluded: {}".format(
                excluded.get("correctness", 0)
            ),
            "- Invalid measurements excluded: {}".format(
                excluded.get("invalid_measurement", 0)
            ),
        ]
    )
    limitations = document.get("limitations") or []
    if limitations:
        lines.extend(["", "## Limitations", ""])
        for limitation in limitations:
            if isinstance(limitation, Mapping):
                text = (
                    limitation.get("description")
                    or limitation.get("detail")
                    or limitation.get("reason")
                )
                if not text:
                    text = json.dumps(
                        limitation, sort_keys=True, separators=(",", ":")
                    )
            else:
                text = str(limitation)
            lines.append("- {}".format(text))
    return "\n".join(lines) + "\n"


def _escape_markdown_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_throughput_svg(document: Mapping[str, Any]) -> str:
    """Render deterministic median-throughput bars with IQR whiskers and n."""

    groups = list(document.get("groups") or [])
    width = max(960, 130 + len(groups) * 92)
    height = 600
    left = 82
    right = 36
    top = 96
    bottom = 185
    plot_width = width - left - right
    plot_height = height - top - bottom
    text_color = "#1f2937"
    muted = "#64748b"
    grid = "#d9dee7"
    colors = {"go": "#d95f02", "rust": "#1f77b4"}

    upper_values = [
        float(group["throughput_gib_s"]["q3"]) for group in groups
    ]
    max_y = max(upper_values) if upper_values else 1.0
    if max_y <= 0:
        max_y = 1.0
    max_y *= 1.12

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="{0}" height="{1}" viewBox="0 0 {0} {1}" role="img" aria-labelledby="title desc">'.format(
            width, height
        ),
        '<title id="title">LineRate measured throughput</title>',
        '<desc id="desc">Median GiB per second with interquartile range whiskers; only measured successful correctness-checked observations are included.</desc>',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        _svg_text(
            "Measured Throughput", left, 38, 24, "start", text_color, bold=True
        ),
        _svg_text(
            "Median GiB/s with IQR whiskers; n is the measured sample count.",
            left,
            64,
            13,
            "start",
            muted,
        ),
    ]

    for tick in range(5):
        value = max_y * tick / 4.0
        y = top + plot_height - (value / max_y) * plot_height
        parts.append(
            '<line x1="{:.1f}" y1="{:.1f}" x2="{:.1f}" y2="{:.1f}" stroke="{}" stroke-width="1"/>'.format(
                left, y, left + plot_width, y, grid
            )
        )
        parts.append(
            _svg_text("{:.2f}".format(value), left - 12, y + 4, 12, "end", muted)
        )

    parts.append(
        '<line x1="{0}" y1="{1}" x2="{0}" y2="{2}" stroke="#94a3b8" stroke-width="1.2"/>'.format(
            left, top, top + plot_height
        )
    )
    parts.append(
        '<line x1="{0}" y1="{1}" x2="{2}" y2="{1}" stroke="#94a3b8" stroke-width="1.2"/>'.format(
            left, top + plot_height, left + plot_width
        )
    )

    if not groups:
        parts.append(
            _svg_text(
                "No eligible measured rows.",
                left + plot_width / 2.0,
                top + plot_height / 2.0,
                18,
                "middle",
                muted,
            )
        )
    else:
        group_width = plot_width / len(groups)
        bar_width = min(50.0, group_width * 0.55)
        for index, group in enumerate(groups):
            center = left + group_width * index + group_width / 2.0
            stats = group["throughput_gib_s"]
            median = float(stats["median"])
            q1 = float(stats["q1"])
            q3 = float(stats["q3"])
            median_y = top + plot_height - median / max_y * plot_height
            q1_y = top + plot_height - q1 / max_y * plot_height
            q3_y = top + plot_height - q3 / max_y * plot_height
            bar_height = max(0.0, top + plot_height - median_y)
            color = colors.get(group["language"], "#6366f1")
            parts.append(
                '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="4" fill="{}"/>'.format(
                    center - bar_width / 2.0,
                    median_y,
                    bar_width,
                    bar_height,
                    color,
                )
            )
            parts.append(
                '<line x1="{0:.1f}" y1="{1:.1f}" x2="{0:.1f}" y2="{2:.1f}" stroke="#111827" stroke-width="2"/>'.format(
                    center, q3_y, q1_y
                )
            )
            parts.append(
                '<line x1="{:.1f}" y1="{:.1f}" x2="{:.1f}" y2="{:.1f}" stroke="#111827" stroke-width="2"/>'.format(
                    center - 8, q3_y, center + 8, q3_y
                )
            )
            parts.append(
                '<line x1="{:.1f}" y1="{:.1f}" x2="{:.1f}" y2="{:.1f}" stroke="#111827" stroke-width="2"/>'.format(
                    center - 8, q1_y, center + 8, q1_y
                )
            )
            label_y = max(top + 12, min(median_y - 8, q3_y - 8))
            parts.append(
                _svg_text(
                    "{:.3f}".format(median),
                    center,
                    label_y,
                    10,
                    "middle",
                    text_color,
                    bold=True,
                )
            )
            parts.append(
                _svg_text(
                    "n={}".format(group["sample_count"]),
                    center,
                    top + plot_height + 20,
                    11,
                    "middle",
                    muted,
                )
            )
            label = "{} / {} / {}w".format(
                group["language"], group["variant"], group["workers"]
            )
            parts.append(
                '<text x="{x:.1f}" y="{y:.1f}" font-size="11" text-anchor="end" fill="{color}" transform="rotate(-45 {x:.1f} {y:.1f})">{label}</text>'.format(
                    x=center + 3,
                    y=top + plot_height + 46,
                    color=text_color,
                    label=xml_escape(label),
                )
            )

    parts.append(
        '<text x="20" y="{:.1f}" font-size="13" text-anchor="middle" fill="{}" transform="rotate(-90 20 {:.1f})">Throughput, GiB/s</text>'.format(
            top + plot_height / 2.0, muted, top + plot_height / 2.0
        )
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _svg_text(
    value: Any,
    x: float,
    y: float,
    size: int,
    anchor: str,
    color: str,
    bold: bool = False,
) -> str:
    return (
        '<text x="{:.1f}" y="{:.1f}" font-size="{}" font-weight="{}" '
        'text-anchor="{}" fill="{}" font-family="Inter,ui-sans-serif,system-ui,sans-serif">{}</text>'
    ).format(
        x,
        y,
        size,
        "700" if bold else "400",
        anchor,
        color,
        xml_escape(str(value)),
    )


def load_manifest(run_dir: Any) -> Dict[str, Any]:
    path = Path(run_dir) / MANIFEST_NAME
    if not path.is_file():
        raise EvidenceError("missing manifest: {}".format(path))
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError) as exc:
        raise EvidenceError("cannot read manifest {}: {}".format(path, exc))
    if not isinstance(value, dict):
        raise EvidenceError("manifest must contain a JSON object: {}".format(path))
    return value


def _derived_files(document: Mapping[str, Any]) -> Dict[str, bytes]:
    files = {
        SUMMARY_JSON_NAME: _canonical_json_bytes(document),
        SUMMARY_MARKDOWN_NAME: render_summary_markdown(document).encode("utf-8"),
        CHART_NAME: render_throughput_svg(document).encode("utf-8"),
    }
    if document["schema"] == SCHEMA_ID:
        files[SCALING_NAME] = render_scaling_svg(document).encode("utf-8")
    return files


def write_summary_files(run_dir: Any) -> Dict[str, Any]:
    run_path = Path(run_dir)
    manifest = load_manifest(run_path)
    rows = read_measurements(run_path / MEASUREMENTS_NAME)
    document = build_summary_document(manifest, rows)
    for name, data in _derived_files(document).items():
        _atomic_write_bytes(run_path / name, data)
    return document


def write_checksums(
    run_dir: Any, overrides: Optional[Mapping[str, bytes]] = None
) -> Dict[str, str]:
    """Checksum every evidence file except the checksum index itself."""

    run_path = Path(run_dir)
    if not run_path.is_dir():
        raise EvidenceError("run directory does not exist: {}".format(run_path))
    override_map = dict(overrides or {})
    files = _evidence_files(run_path)
    for relative_name in override_map:
        if relative_name == CHECKSUMS_NAME:
            raise EvidenceError("checksums file cannot checksum itself")
        if relative_name not in files:
            files.append(relative_name)
    checksums = {}
    for relative_name in sorted(set(files)):
        if relative_name in override_map:
            digest = hashlib.sha256(override_map[relative_name]).hexdigest()
        else:
            digest = _sha256_file(run_path / relative_name)
        checksums[relative_name] = digest
    contents = "".join(
        "{}  {}\n".format(checksums[name], name) for name in sorted(checksums)
    )
    _atomic_write_text(run_path / CHECKSUMS_NAME, contents)
    return checksums


def _evidence_files(run_dir: Path) -> List[str]:
    result = []
    for path in run_dir.rglob("*"):
        if path.is_symlink():
            continue
        if not path.is_file():
            continue
        relative = path.relative_to(run_dir).as_posix()
        if relative == CHECKSUMS_NAME:
            continue
        if any(part.startswith(".") for part in Path(relative).parts):
            continue
        if relative.endswith(".tmp"):
            continue
        result.append(relative)
    return sorted(result)


def _unexpected_bundle_entry_errors(run_dir: Path) -> List[str]:
    errors = []
    try:
        entries = list(run_dir.rglob("*"))
    except OSError as exc:
        return ["cannot enumerate evidence directory: {}".format(exc)]
    for path in entries:
        relative = path.relative_to(run_dir)
        display = relative.as_posix()
        if path.is_symlink():
            errors.append("evidence bundle cannot contain symlink {}".format(display))
            continue
        if any(part.startswith(".") for part in relative.parts):
            errors.append(
                "evidence bundle cannot contain hidden entry {}".format(display)
            )
        elif any(part.endswith(".tmp") for part in relative.parts):
            errors.append(
                "evidence bundle cannot contain temporary entry {}".format(display)
            )
        elif path.exists() and not path.is_file() and not path.is_dir():
            errors.append(
                "evidence bundle cannot contain special entry {}".format(display)
            )
    return errors


def _read_checksums(path: Path) -> Dict[str, str]:
    if not path.is_file():
        raise EvidenceError("missing checksum index: {}".format(path))
    result = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise EvidenceError("cannot read checksum index {}: {}".format(path, exc))
    for line_number, line in enumerate(lines, start=1):
        if not line:
            continue
        match = re.match(r"^([0-9a-f]{64})  (.+)$", line)
        if not match:
            raise EvidenceError(
                "{} line {} is not '<sha256>  <path>'".format(path, line_number)
            )
        digest, relative = match.groups()
        relative_path = Path(relative)
        if (
            relative_path.is_absolute()
            or ".." in relative_path.parts
            or relative == CHECKSUMS_NAME
        ):
            raise EvidenceError(
                "{} line {} has unsafe path {!r}".format(path, line_number, relative)
            )
        if relative in result:
            raise EvidenceError(
                "{} contains duplicate path {!r}".format(path, relative)
            )
        result[relative] = digest
    return result


def _featured_errors(manifest: Mapping[str, Any]) -> List[str]:
    """Check the predeclared comparison after validating the complete bundle."""
    errors = []
    if _manifest_schema(manifest) != SCHEMA_ID:
        errors.append("featured comparison requires v2 process measurements")
    if manifest["build"]["profile"] != "portable" or manifest["cache"]["mode"] != "preloaded":
        errors.append("featured comparison requires portable builds and preloaded input")
    dataset = manifest["dataset"]
    generator = dataset["generator"]
    # The generator finishes the last record, which can add up to 15 bytes.
    if not (
        2 ** 30 <= dataset["size_bytes"] < 2 ** 30 + 16
        and generator.get("requested_size_gib") == "1"
        and generator.get("requested_cardinality") == dataset["expected_unique"]
        and dataset["expected_unique"] in (1100, 1_000_000)
        and generator["seed"] == 42 and generator["distribution"] == "uniform"
        and dataset.get("sha256_after") == dataset["sha256"]
    ):
        errors.append("featured comparison requires the 1 GiB uniform seed-42 workload")
    benchmark = manifest["benchmark"]
    expected = {
        (language, "local-hashset", workers)
        for language in ("go", "rust") for workers in (1, 2, 4, 8, 16)
    }
    actual = {
        (item["language"], item["variant"], item["workers"])
        for item in benchmark["configurations"]
    }
    if actual != expected:
        errors.append("featured comparison requires matched Go and Rust local-hashset sweeps")
    if (benchmark["warmups"], benchmark["repetitions"], benchmark.get("ordering_seed")) != (1, 10, 42):
        errors.append("featured comparison requires 1 warm-up, 10 measurements and order seed 42")
    # Each configuration must occupy each execution position exactly once.
    plan = _execution_plan(benchmark)
    if any(item.get("execution_index") != i for i, item in enumerate(plan, 1)):
        errors.append("featured comparison needs sequential execution indexes")
    measured = [item for item in plan if item["phase"] == "measurement"]
    for position in range(len(expected)):
        column = measured[position::len(expected)]
        if {(r["language"], r["variant"], r["workers"]) for r in column} != expected:
            errors.append("featured comparison has unbalanced execution order")
            break
    return errors


def validate_run(
    run_dir: Any, publication: bool = False, featured: bool = False
) -> List[str]:
    """Return every validation error found for a run directory."""

    run_path = Path(run_dir)
    errors = []
    if publication and _is_staging_or_incomplete_path(run_path):
        errors.append(
            "staging, hidden, .publishing, or incomplete paths cannot be published"
        )
    errors.extend(_validate_run_contents(run_path, publication=publication))
    if featured and not errors:
        manifest = load_manifest(run_path)
        if not publication and manifest.get("classification") != "verified_published":
            errors.append("offline featured check requires a verified published run")
        else:
            errors.extend(_featured_errors(manifest))
    return _deduplicate(errors)


def _validate_run_contents(run_path: Path, publication: bool) -> List[str]:
    """Validate evidence contents independently of their transient location.

    ``publish_run`` needs this private form to validate a hidden staging copy
    before its atomic rename.  Public publication validation always adds the
    location guard in ``validate_run``.
    """

    errors = []
    if not run_path.is_dir():
        return ["run directory does not exist: {}".format(run_path)]

    try:
        manifest = load_manifest(run_path)
    except EvidenceError as exc:
        return errors + [str(exc)]

    strict = publication or manifest.get("classification") == "verified_published"
    errors.extend(_manifest_errors(manifest, publication=strict))
    if manifest.get("status") != "complete":
        errors.append(
            "manifest status must be complete, got {!r}".format(
                manifest.get("status")
            )
        )

    try:
        rows = read_measurements(run_path / MEASUREMENTS_NAME)
    except EvidenceError as exc:
        rows = []
        errors.append(str(exc))

    if rows:
        if any(row.source_schema != _manifest_schema(manifest) for row in rows):
            errors.append("measurements do not match manifest schema")
        errors.extend(_execution_errors(manifest, rows, require_success=True))
    else:
        errors.append("measurements.csv contains no observations")

    errors.extend(_derived_artifact_errors(run_path, manifest, rows))
    errors.extend(_unexpected_bundle_entry_errors(run_path))
    errors.extend(_checksum_errors(run_path))

    if strict:
        errors.extend(_publication_errors(run_path, manifest, rows, rehash_dataset=publication))

    return _deduplicate(errors)


def require_valid_run(run_dir: Any, publication: bool = False) -> None:
    errors = validate_run(run_dir, publication=publication)
    if errors:
        raise EvidenceError(_format_errors(errors))


def finalize_run(run_dir: Any) -> Dict[str, Any]:
    """Finalize a complete planned execution without exposing partial evidence.

    The runner should create ``manifest.json`` with ``status="running"`` and a
    full execution plan, then write ``measurements.csv``.  This function marks
    the manifest ``finalizing``, derives all artifacts, writes checksums as if
    the final manifest were already present, and atomically writes the
    ``complete`` manifest last.
    """

    run_path = Path(run_dir)
    if not run_path.is_dir():
        raise EvidenceError("run directory does not exist: {}".format(run_path))
    manifest = load_manifest(run_path)
    try:
        rows = read_measurements(run_path / MEASUREMENTS_NAME)
    except EvidenceError as exc:
        _mark_finalization_failed(run_path, manifest, [str(exc)])
        raise

    errors = _finalization_input_errors(manifest, rows)
    if errors:
        _mark_finalization_failed(run_path, manifest, errors)
        raise EvidenceError(_format_errors(errors))

    finalizing = copy.deepcopy(manifest)
    finalizing["status"] = "finalizing"
    finalizing.pop("completed_at_utc", None)
    finalizing.pop("finalization_errors", None)
    finalizing["artifacts"] = dict(_artifacts(manifest))
    _atomic_write_bytes(
        run_path / MANIFEST_NAME, _canonical_json_bytes(finalizing)
    )

    final_manifest = copy.deepcopy(finalizing)
    final_manifest["status"] = "complete"
    final_manifest["completed_at_utc"] = _utc_now()
    final_manifest_bytes = _canonical_json_bytes(final_manifest)

    try:
        document = build_summary_document(final_manifest, rows)
        for name, data in _derived_files(document).items():
            _atomic_write_bytes(run_path / name, data)
        write_checksums(
            run_path, overrides={MANIFEST_NAME: final_manifest_bytes}
        )
        _atomic_write_bytes(run_path / MANIFEST_NAME, final_manifest_bytes)
    except BaseException:
        # The visible manifest remains "finalizing"; it is never publishable.
        raise

    errors = validate_run(run_path, publication=False)
    if errors:
        failed = copy.deepcopy(final_manifest)
        failed["status"] = "failed"
        failed.pop("completed_at_utc", None)
        failed["finalization_errors"] = errors
        _atomic_write_bytes(run_path / MANIFEST_NAME, _canonical_json_bytes(failed))
        raise EvidenceError(_format_errors(errors))
    return final_manifest


def _mark_finalization_failed(
    run_path: Path, manifest: Mapping[str, Any], errors: Sequence[str]
) -> None:
    failed = copy.deepcopy(dict(manifest))
    failed["status"] = "failed"
    failed.pop("completed_at_utc", None)
    failed["finalization_errors"] = list(errors)
    failed["artifacts"] = dict(_artifacts(manifest))
    _atomic_write_bytes(run_path / MANIFEST_NAME, _canonical_json_bytes(failed))


def publish_run(run_dir: Any, destination: Any) -> Path:
    """Validate and atomically copy a run into an explicit publication area."""

    source = Path(run_dir).resolve()
    require_valid_run(source, publication=True)
    manifest = load_manifest(source)
    run_id = manifest["run_id"]
    destination_path = Path(destination).resolve()
    if destination_path == source or source in destination_path.parents:
        raise EvidenceError(
            "publication destination cannot be the source or a descendant of it"
        )
    destination_path.mkdir(parents=True, exist_ok=True)
    target = destination_path / run_id
    if target.exists():
        raise EvidenceError("publication target already exists: {}".format(target))

    staging = destination_path / (
        ".{}.{}.publishing".format(run_id, uuid.uuid4().hex)
    )
    try:
        shutil.copytree(str(source), str(staging))
        published_manifest = load_manifest(staging)
        published_manifest["classification"] = "verified_published"
        published_manifest["published_at_utc"] = _utc_now()
        published_manifest["status"] = "running"
        published_manifest.pop("finalization_errors", None)
        _atomic_write_bytes(
            staging / MANIFEST_NAME, _canonical_json_bytes(published_manifest)
        )
        finalize_run(staging)
        staging_errors = _validate_run_contents(staging, publication=True)
        if staging_errors:
            raise EvidenceError(_format_errors(staging_errors))
        os.replace(str(staging), str(target))
    except BaseException:
        if staging.exists():
            shutil.rmtree(str(staging))
        raise
    return target


def _finalization_input_errors(
    manifest: Mapping[str, Any], rows: Sequence[Observation]
) -> List[str]:
    errors = []
    if _manifest_schema(manifest) not in SUPPORTED_SCHEMAS:
        errors.append(
            "manifest schema must be {}, got {!r}".format(
                SUPPORTED_SCHEMAS, _manifest_schema(manifest)
            )
        )
    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or not _SAFE_RUN_ID.fullmatch(run_id):
        errors.append("manifest run_id is missing or unsafe")
    if manifest.get("status") not in ("running", "finalizing"):
        errors.append(
            "finalization requires manifest status running or finalizing, got {!r}".format(
                manifest.get("status")
            )
        )
    if not _is_utc_timestamp(manifest.get("started_at_utc")):
        errors.append("manifest started_at_utc must be an RFC3339 UTC timestamp")
    if not isinstance(manifest.get("dataset"), Mapping):
        errors.append("manifest dataset must be an object")
    elif manifest["dataset"].get("hash_consistent") is not True:
        errors.append("finalization requires dataset.hash_consistent=true")
    if not isinstance(manifest.get("benchmark"), Mapping):
        errors.append("manifest benchmark must be an object")
    if not rows:
        errors.append("measurements.csv contains no observations")
    if any(row.source_schema != _manifest_schema(manifest) for row in rows):
        errors.append("observations must match manifest schema; legacy v0 is historical only")
    if not errors:
        errors.extend(_execution_errors(manifest, rows, require_success=True))
    return _deduplicate(errors)


def _manifest_errors(
    manifest: Mapping[str, Any], publication: bool
) -> List[str]:
    errors = []
    if _manifest_schema(manifest) not in SUPPORTED_SCHEMAS:
        errors.append(
            "manifest schema must be {}, got {!r}".format(
                SUPPORTED_SCHEMAS, _manifest_schema(manifest)
            )
        )
    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or not _SAFE_RUN_ID.fullmatch(run_id):
        errors.append("manifest run_id is missing or unsafe")
    if not _is_utc_timestamp(manifest.get("started_at_utc")):
        errors.append("manifest started_at_utc must be an RFC3339 UTC timestamp")
    if manifest.get("status") == "complete" and not _is_utc_timestamp(
        manifest.get("completed_at_utc")
    ):
        errors.append("complete manifest needs completed_at_utc in RFC3339 UTC")
    if manifest.get("status") == "complete":
        measurements_completed = manifest.get("measurements_completed_at_utc")
        if not _is_utc_timestamp(measurements_completed):
            errors.append(
                "complete manifest needs measurements_completed_at_utc in RFC3339 UTC"
            )
        else:
            started = _parse_utc_timestamp(manifest.get("started_at_utc"))
            measured = _parse_utc_timestamp(measurements_completed)
            completed = _parse_utc_timestamp(manifest.get("completed_at_utc"))
            if (
                started is not None
                and measured is not None
                and completed is not None
                and not (started <= measured <= completed)
            ):
                errors.append(
                    "manifest timestamps must satisfy started <= measurements_completed <= completed"
                )
    artifacts = manifest.get("artifacts")
    if artifacts != _artifacts(manifest):
        errors.append("manifest artifacts must name the canonical evidence files")

    dataset = manifest.get("dataset")
    if not isinstance(dataset, Mapping):
        errors.append("manifest dataset must be an object")
    else:
        for name in ("path", "size_bytes", "sha256", "expected_unique", "validator"):
            if name not in dataset:
                errors.append("manifest dataset.{} is required".format(name))
        if not _is_nonnegative_int(dataset.get("size_bytes")):
            errors.append("manifest dataset.size_bytes must be a non-negative integer")
        if not _valid_sha256(dataset.get("sha256")):
            errors.append("manifest dataset.sha256 must be a lowercase SHA-256")
        if not _is_nonnegative_int(dataset.get("expected_unique")):
            errors.append(
                "manifest dataset.expected_unique must be a non-negative integer"
            )
        errors.extend(_validator_errors(dataset))

    cache = manifest.get("cache")
    if not isinstance(cache, Mapping):
        errors.append("manifest cache must be an object")
    else:
        if cache.get("mode") not in ("preloaded", "cold_dropped"):
            errors.append(
                "manifest cache.mode must be preloaded or cold_dropped"
            )
        if not _nonempty(cache.get("semantics")):
            errors.append("manifest cache.semantics is required")

    benchmark = manifest.get("benchmark")
    if not isinstance(benchmark, Mapping):
        errors.append("manifest benchmark must be an object")
    else:
        for name in (
            "warmups",
            "repetitions",
            "minimum_repetitions",
            "configurations",
            "execution_order",
        ):
            if name not in benchmark:
                errors.append("manifest benchmark.{} is required".format(name))
        for name in ("warmups", "repetitions", "minimum_repetitions"):
            if not _is_nonnegative_int(benchmark.get(name)):
                errors.append(
                    "manifest benchmark.{} must be a non-negative integer".format(
                        name
                    )
                )
        if not isinstance(benchmark.get("configurations"), list) or not benchmark.get(
            "configurations"
        ):
            errors.append(
                "manifest benchmark.configurations must be a non-empty list"
            )
        if not _execution_plan(benchmark):
            errors.append(
                "manifest benchmark.execution_order must contain the realized plan"
            )

    if publication:
        errors.extend(_publication_manifest_errors(manifest))
    return errors


def _publication_manifest_errors(manifest: Mapping[str, Any]) -> List[str]:
    errors = []
    classification = manifest.get("classification")
    if classification not in ("local_exploratory", "verified_published"):
        errors.append(
            "publication validation requires an explicit evidence classification"
        )
    if classification == "verified_published" and not _is_utc_timestamp(
        manifest.get("published_at_utc")
    ):
        errors.append("verified_published evidence requires published_at_utc")

    command = manifest.get("command")
    if not isinstance(command, Mapping):
        errors.append("publication requires manifest command object")
    else:
        argv = command.get("argv")
        if (
            not isinstance(argv, list)
            or not argv
            or any(not isinstance(value, str) or not value for value in argv)
        ):
            errors.append("publication requires command.argv as a non-empty string list")
        command_configuration = command.get("configuration")
        if not isinstance(command_configuration, Mapping):
            errors.append("publication requires command.configuration object")
        else:
            benchmark = manifest.get("benchmark")
            cache = manifest.get("cache")
            configurations = (
                benchmark.get("configurations")
                if isinstance(benchmark, Mapping)
                else None
            )
            if isinstance(configurations, list):
                for field in ("language", "variant"):
                    expected = []
                    for configuration in configurations:
                        if (
                            isinstance(configuration, Mapping)
                            and configuration.get(field) not in expected
                        ):
                            expected.append(configuration.get(field))
                    command_field = field + "s"
                    if command_configuration.get(command_field) != expected:
                        errors.append(
                            "command.configuration.{} does not match benchmark".format(
                                command_field
                            )
                        )
                if command_configuration.get(
                    "resolved_configurations"
                ) != configurations:
                    errors.append(
                        "command.configuration.resolved_configurations does not match benchmark"
                    )
                requested_workers = command_configuration.get("workers")
                if (
                    not isinstance(requested_workers, list)
                    or not requested_workers
                    or any(
                        not isinstance(worker, int)
                        or isinstance(worker, bool)
                        or worker < 1
                        for worker in requested_workers
                    )
                ):
                    errors.append(
                        "command.configuration.workers must be positive integers"
                    )
                else:
                    for configuration in configurations:
                        if not isinstance(configuration, Mapping):
                            continue
                        worker = configuration.get("workers")
                        if (
                            worker not in requested_workers
                            and not (
                                configuration.get("variant")
                                == "streaming-hashset"
                                and worker == 1
                            )
                        ):
                            errors.append(
                                "command.configuration.workers does not cover resolved benchmark workers"
                            )
                            break
            if isinstance(benchmark, Mapping):
                for command_field, benchmark_field in (
                    ("warmups", "warmups"),
                    ("repetitions", "repetitions"),
                ):
                    if command_configuration.get(
                        command_field
                    ) != benchmark.get(benchmark_field):
                        errors.append(
                            "command.configuration.{} does not match benchmark".format(
                                command_field
                            )
                        )
                actual_allow_unsafe_memory = command_configuration.get(
                    "allow_unsafe_memory"
                )
                expected_allow_unsafe_memory = bool(
                    benchmark.get("allow_unsafe_memory", False)
                )
                if (
                    not isinstance(actual_allow_unsafe_memory, bool)
                    or actual_allow_unsafe_memory != expected_allow_unsafe_memory
                ):
                    errors.append(
                        "command.configuration.allow_unsafe_memory does not match benchmark"
                    )
            if isinstance(cache, Mapping) and command_configuration.get(
                "cache_mode"
            ) != cache.get("mode"):
                errors.append(
                    "command.configuration.cache_mode does not match manifest cache"
                )

    git = manifest.get("git")
    if not isinstance(git, Mapping):
        errors.append("publication requires manifest git object")
    else:
        if not isinstance(git.get("commit_sha"), str) or not _GIT_SHA.fullmatch(
            git.get("commit_sha", "")
        ):
            errors.append("publication requires an exact git.commit_sha")
        if not isinstance(git.get("dirty"), bool):
            errors.append("publication requires boolean git.dirty")
        elif git.get("dirty") is True:
            errors.append(
                "publication rejects git.dirty=true because source is not reconstructible"
            )

    toolchains = manifest.get("toolchains")
    required_tools = ("go", "rustc", "cargo", "python", "bash", "cc")
    if not isinstance(toolchains, Mapping):
        errors.append("publication requires manifest toolchains object")
    else:
        for tool in required_tools:
            version = _version_value(toolchains.get(tool))
            if not version or _looks_unavailable(version):
                errors.append(
                    "publication requires available toolchains.{} version".format(tool)
                )

    runtime_environment = manifest.get("runtime_environment")
    if not isinstance(runtime_environment, Mapping):
        errors.append("publication requires runtime_environment object")
    else:
        for name in _RUNTIME_ENVIRONMENT_NAMES:
            if not isinstance(runtime_environment.get(name), str):
                errors.append(
                    "publication requires runtime_environment.{}".format(name)
                )

    build = manifest.get("build")
    if not isinstance(build, Mapping):
        errors.append("publication requires manifest build object")
    else:
        if build.get("status") != "complete":
            errors.append("publication requires build.status=complete")
        if build.get("profile") not in ("portable", "native"):
            errors.append("publication requires build.profile portable or native")
        if not _is_utc_timestamp(build.get("built_at_utc")):
            errors.append("publication requires build.built_at_utc")
        commands = build.get("commands")
        if (
            not isinstance(commands, list)
            or not commands
            or any(not isinstance(value, str) or not value for value in commands)
        ):
            errors.append("publication requires exact build.commands")
        go_build = build.get("go")
        if not isinstance(go_build, Mapping):
            errors.append("publication requires build.go object")
        else:
            errors.extend(
                _resolved_build_log_errors(
                    go_build.get("resolved_build_log"),
                    "build.go.resolved_build_log",
                )
            )
            for field in (
                "flags",
                "goamd64",
                "goos",
                "goarch",
                "cgo_enabled",
                "goexperiment",
                "effective_goflags",
                "environment_goflags",
                "gotoolchain",
                "cc",
                "cxx",
            ):
                value = go_build.get(field)
                if (
                    not isinstance(value, str)
                    or _looks_unavailable(value)
                    or (field != "flags" and not value)
                ):
                    errors.append(
                        "publication requires string build.go.{}".format(field)
                    )
        rust_build = build.get("rust")
        if not isinstance(rust_build, Mapping):
            errors.append("publication requires build.rust object")
        else:
            errors.extend(
                _resolved_build_log_errors(
                    rust_build.get("resolved_build_log"),
                    "build.rust.resolved_build_log",
                )
            )
            for field in ("flags", "cargo_profile"):
                value = rust_build.get(field)
                if (
                    not isinstance(value, str)
                    or _looks_unavailable(value)
                    or (field != "flags" and not value)
                ):
                    errors.append(
                        "publication requires string build.rust.{}".format(field)
                    )
            rust_environment = rust_build.get("environment")
            if not isinstance(rust_environment, Mapping):
                errors.append("publication requires build.rust.environment object")
            else:
                for name in _RUST_BUILD_ENVIRONMENT_NAMES:
                    if not isinstance(rust_environment.get(name), str):
                        errors.append(
                            "publication requires string build.rust.environment.{}".format(
                                name
                            )
                        )
        if build.get("profile") == "portable":
            if isinstance(go_build, Mapping) and go_build.get("goamd64") != "v1":
                errors.append("portable build requires GOAMD64=v1")
            if isinstance(rust_build, Mapping):
                rust_controls = "{} {}".format(
                    rust_build.get("flags", ""),
                    " ".join(
                        str(value)
                        for value in (
                            rust_build.get("environment", {}).values()
                            if isinstance(rust_build.get("environment"), Mapping)
                            else ()
                        )
                    ),
                )
                resolved_build_log = rust_build.get("resolved_build_log")
                if isinstance(resolved_build_log, Mapping) and isinstance(
                    resolved_build_log.get("invocations"), list
                ):
                    rust_controls += " " + " ".join(
                        str(value)
                        for value in resolved_build_log.get("invocations", ())
                    )
                if "target-cpu" in rust_controls or "target-feature" in rust_controls:
                    errors.append(
                        "portable build cannot contain Rust target-cpu/target-feature overrides"
                    )
        build_git = build.get("git")
        if not isinstance(build_git, Mapping):
            errors.append("publication requires build.git object")
        elif isinstance(git, Mapping):
            for field in ("commit_sha", "dirty", "status_porcelain"):
                if build_git.get(field) != git.get(field):
                    errors.append(
                        "build.git.{} does not match run Git state".format(field)
                    )
        build_toolchains = build.get("toolchains")
        if not isinstance(build_toolchains, Mapping):
            errors.append("publication requires build.toolchains object")
        elif isinstance(toolchains, Mapping):
            for tool in ("go", "rustc", "cargo", "cc"):
                if build_toolchains.get(tool) != _version_value(
                    toolchains.get(tool)
                ):
                    errors.append(
                        "build.toolchains.{} does not match run toolchain".format(
                            tool
                        )
                    )
        binaries = build.get("binaries")
        if not isinstance(binaries, Mapping):
            errors.append("publication requires build.binaries object")
        else:
            for language in _manifest_languages(manifest):
                binary = binaries.get(language)
                if not isinstance(binary, Mapping) or not _valid_sha256(
                    binary.get("sha256")
                ):
                    errors.append(
                        "publication requires build.binaries.{}.sha256".format(
                            language
                        )
                    )
                elif not _is_bundle_reference(binary.get("path"), "binaries"):
                    errors.append(
                        "publication requires build.binaries.{}.path under binaries/".format(
                            language
                        )
                    )
        source_manifest = build.get("source_manifest")
        if not isinstance(source_manifest, Mapping):
            errors.append("publication requires build.source_manifest object")
        elif not _is_bundle_reference(
            source_manifest.get("path"), "provenance"
        ):
            errors.append(
                "publication requires build.source_manifest.path under provenance/"
            )

    manifest_binaries = manifest.get("binaries")
    if not isinstance(manifest_binaries, Mapping):
        errors.append("publication requires manifest binaries object")
    elif isinstance(build, Mapping) and isinstance(
        build.get("binaries"), Mapping
    ):
        for language in _manifest_languages(manifest):
            if manifest_binaries.get(language) != build["binaries"].get(language):
                errors.append(
                    "manifest binaries.{} must match build.binaries.{}".format(
                        language, language
                    )
                )

    system = manifest.get("system")
    if not isinstance(system, Mapping):
        errors.append("publication requires manifest system object")
    else:
        for name in (
            "os",
            "kernel",
            "architecture",
            "cpu",
            "memory",
            "numa",
            "filesystem",
            "storage",
            "virtualization",
            "container",
            "cpu_limits",
        ):
            if name not in system or not _explicit_value(system.get(name)):
                errors.append(
                    "publication requires explicit system.{} value".format(name)
                )
        cpu = system.get("cpu")
        if isinstance(cpu, Mapping):
            for name in ("model", "physical_cores", "logical_threads"):
                if name not in cpu or not _explicit_value(cpu.get(name)):
                    errors.append(
                        "publication requires explicit system.cpu.{} value".format(
                            name
                        )
                    )
            governors = cpu.get("governor", cpu.get("governors"))
            if not _explicit_value(governors):
                errors.append(
                    "publication requires explicit system.cpu.governor(s) value"
                )
        memory = system.get("memory")
        if isinstance(memory, Mapping):
            for name in ("total_bytes", "available_bytes"):
                if not _explicit_value(memory.get(name)):
                    errors.append(
                        "publication requires explicit system.memory.{} value".format(
                            name
                        )
                    )

    cache = manifest.get("cache")
    if not isinstance(cache, Mapping):
        errors.append("publication requires manifest cache object")
    else:
        if not _nonempty(cache.get("mode")):
            errors.append("publication requires cache.mode")
        if not _nonempty(cache.get("semantics")):
            errors.append("publication requires cache.semantics")

    limitations = manifest.get("limitations")
    if not isinstance(limitations, list) or not limitations:
        errors.append("publication requires at least one recorded limitation")
    elif any(not _explicit_value(value) for value in limitations):
        errors.append("publication limitations cannot contain empty values")
    else:
        limitation_ids = {
            value.get("id")
            for value in limitations
            if isinstance(value, Mapping)
        }
        build_for_limitations = manifest.get("build")
        if (
            isinstance(build_for_limitations, Mapping)
            and build_for_limitations.get("profile") == "native"
            and "native-build-profile" not in limitation_ids
        ):
            errors.append(
                "native builds require the native-build-profile limitation"
            )
        command_for_limitations = manifest.get("command")
        command_configuration = (
            command_for_limitations.get("configuration")
            if isinstance(command_for_limitations, Mapping)
            else None
        )
        if (
            isinstance(command_configuration, Mapping)
            and command_configuration.get("allow_unsafe_memory") is True
            and "unsafe-memory-override" not in limitation_ids
        ):
            errors.append(
                "unsafe memory override requires the unsafe-memory-override limitation"
            )

    dataset = manifest.get("dataset")
    if isinstance(dataset, Mapping):
        if dataset.get("hash_consistent") is not True:
            errors.append("publication requires dataset.hash_consistent=true")
        if not _is_bundle_reference(
            dataset.get("metadata_path"), "provenance"
        ):
            errors.append(
                "publication requires dataset.metadata_path under provenance/"
            )
        generator = dataset.get("generator")
        if not isinstance(generator, Mapping):
            errors.append("publication requires dataset.generator object")
        else:
            if not _usable_required_value(generator.get("seed")):
                errors.append("publication requires dataset.generator.seed")
            requested = generator.get(
                "requested_unique", generator.get("requested_cardinality")
            )
            actual = generator.get(
                "actual_unique", generator.get("actual_cardinality")
            )
            if not _usable_required_value(requested):
                errors.append(
                    "publication requires dataset.generator.requested cardinality"
                )
            if not _usable_required_value(actual):
                errors.append(
                    "publication requires dataset.generator.actual cardinality"
                )
            if not _usable_required_value(generator.get("distribution")):
                errors.append("publication requires dataset.generator.distribution")
            if (
                generator.get("metadata_schema_version")
                != "linerate.dataset/v1"
            ):
                errors.append(
                    "publication requires generator metadata schema linerate.dataset/v1"
                )
            if generator.get("metadata_status") != "ok":
                errors.append("publication requires generator metadata status=ok")
            if generator.get("metadata_consistent") is not True:
                errors.append(
                    "publication requires generator metadata_consistent=true"
                )
            if generator.get("metadata_sha256") != dataset.get("sha256"):
                errors.append(
                    "generator metadata SHA-256 does not match dataset"
                )
            if generator.get("actual_size_bytes") != dataset.get("size_bytes"):
                errors.append(
                    "generator actual_size_bytes does not match dataset"
                )
            if actual != dataset.get("expected_unique"):
                errors.append(
                    "generator actual cardinality does not match validator"
                )
    return errors


def _validator_errors(dataset: Mapping[str, Any]) -> List[str]:
    errors = []
    validator = dataset.get("validator")
    if not isinstance(validator, Mapping):
        return ["manifest dataset.validator must be an object"]
    if validator.get("status") != "ok":
        errors.append("manifest dataset.validator.status must be ok")
    observed = _first_int(
        validator, ("observed_unique", "expected_unique", "unique")
    )
    expected = dataset.get("expected_unique")
    if observed is None:
        errors.append("manifest dataset.validator must record its unique count")
    elif _is_nonnegative_int(expected) and observed != expected:
        errors.append(
            "dataset validator unique {} does not match expected_unique {}".format(
                observed, expected
            )
        )
    validator_hash = validator.get("sha256")
    if not _valid_sha256(validator_hash):
        errors.append("manifest dataset.validator.sha256 must be a lowercase SHA-256")
    elif validator_hash != dataset.get("sha256"):
        errors.append("dataset validator SHA-256 does not match dataset")
    if not _is_nonnegative_int(validator.get("lines")):
        errors.append("manifest dataset.validator.lines must be a non-negative integer")
    return errors


def _execution_errors(
    manifest: Mapping[str, Any],
    rows: Sequence[Observation],
    require_success: bool,
) -> List[str]:
    errors = []
    benchmark = manifest.get("benchmark")
    dataset = manifest.get("dataset")
    if not isinstance(benchmark, Mapping) or not isinstance(dataset, Mapping):
        return ["cannot validate executions without benchmark and dataset objects"]
    cache = manifest.get("cache")
    if not isinstance(cache, Mapping) or not _nonempty(cache.get("mode")):
        errors.append("cannot validate executions without manifest cache.mode")
        expected_cache_mode = None
    else:
        expected_cache_mode = cache["mode"]

    plan = _execution_plan(benchmark)
    if not plan:
        return ["benchmark.execution_order has no planned executions"]

    actual_by_index = {}  # type: Dict[int, Observation]
    for row in rows:
        if row.execution_index in actual_by_index:
            errors.append(
                "duplicate execution_index {} in measurements".format(
                    row.execution_index
                )
            )
        else:
            actual_by_index[row.execution_index] = row

    planned_by_index = {}
    for position, entry in enumerate(plan, start=1):
        if not isinstance(entry, Mapping):
            errors.append("execution_order entry {} must be an object".format(position))
            continue
        index = entry.get("execution_index", position)
        if not isinstance(index, int) or isinstance(index, bool) or index < 1:
            errors.append(
                "execution_order entry {} has invalid execution_index".format(position)
            )
            continue
        if index in planned_by_index:
            errors.append("duplicate planned execution_index {}".format(index))
        planned_by_index[index] = entry

    if set(actual_by_index) != set(planned_by_index):
        missing = sorted(set(planned_by_index).difference(actual_by_index))
        extra = sorted(set(actual_by_index).difference(planned_by_index))
        if missing:
            errors.append("missing planned execution indexes: {}".format(missing))
        if extra:
            errors.append("unplanned execution indexes: {}".format(extra))

    expected_unique = dataset.get("expected_unique")
    expected_bytes = dataset.get("size_bytes")
    started_at = _parse_utc_timestamp(manifest.get("started_at_utc"))
    measurements_completed_at = _parse_utc_timestamp(
        manifest.get("measurements_completed_at_utc")
    )
    for index in sorted(set(actual_by_index).intersection(planned_by_index)):
        row = actual_by_index[index]
        entry = planned_by_index[index]
        row_timestamp = _parse_utc_timestamp(row.timestamp_utc)
        if (
            started_at is not None
            and measurements_completed_at is not None
            and row_timestamp is not None
            and not (started_at <= row_timestamp <= measurements_completed_at)
        ):
            errors.append(
                "execution {} timestamp is outside the measurement interval".format(
                    index
                )
            )
        for field in ("phase", "language", "variant", "workers", "repetition"):
            planned_value = entry.get(field)
            actual_value = getattr(row, field)
            if planned_value != actual_value:
                errors.append(
                    "execution {} {} mismatch: planned {!r}, observed {!r}".format(
                        index, field, planned_value, actual_value
                    )
                )
        if (
            expected_cache_mode is not None
            and row.cache_mode != expected_cache_mode
        ):
            errors.append(
                "execution {} cache_mode mismatch: manifest {!r}, observed {!r}".format(
                    index, expected_cache_mode, row.cache_mode
                )
            )
        if require_success:
            if row.status != "ok":
                errors.append(
                    "execution {} status is {}, not ok".format(index, row.status)
                )
            if row.exit_code != 0:
                errors.append(
                    "execution {} exit_code is {}, not 0".format(
                        index, row.exit_code
                    )
                )
            if not row.is_correct():
                errors.append(
                    "execution {} did not pass unique-count correctness".format(index)
                )
        if _is_nonnegative_int(expected_unique):
            if row.expected_unique != expected_unique:
                errors.append(
                    "execution {} expected_unique {} does not match dataset {}".format(
                        index, row.expected_unique, expected_unique
                    )
                )
            if row.observed_unique != expected_unique:
                errors.append(
                    "execution {} observed_unique {} does not match dataset {}".format(
                        index, row.observed_unique, expected_unique
                    )
                )
        if _is_nonnegative_int(expected_bytes) and row.file_bytes != expected_bytes:
            errors.append(
                "execution {} file_bytes {} does not match dataset {}".format(
                    index, row.file_bytes, expected_bytes
                )
            )
        if row.status == "ok":
            if row.duration_ns is None or row.duration_ns <= 0:
                errors.append("execution {} has invalid duration_ns".format(index))
            canonical = row.canonical_throughput_gib_s()
            recorded = row.throughput_gib_s
            if canonical is None or recorded is None:
                errors.append(
                    "execution {} has incomplete throughput data".format(index)
                )
            elif not _close_throughput(canonical, recorded):
                errors.append(
                    "execution {} throughput_gib_s is inconsistent with bytes/ns".format(
                        index
                    )
                )

    errors.extend(_configuration_count_errors(benchmark, rows))
    return _deduplicate(errors)


def _configuration_count_errors(
    benchmark: Mapping[str, Any], rows: Sequence[Observation]
) -> List[str]:
    errors = []
    configurations = benchmark.get("configurations")
    if not isinstance(configurations, list) or not configurations:
        return ["benchmark.configurations must be a non-empty list"]
    warmups = benchmark.get("warmups")
    repetitions = benchmark.get("repetitions")
    if not _is_nonnegative_int(warmups) or not _is_nonnegative_int(repetitions):
        return ["benchmark warmups/repetitions must be non-negative integers"]

    expected_configs = set()
    for position, config in enumerate(configurations, start=1):
        if not isinstance(config, Mapping):
            errors.append("configuration {} must be an object".format(position))
            continue
        key = (config.get("language"), config.get("variant"), config.get("workers"))
        if (
            not isinstance(key[0], str)
            or not key[0]
            or not isinstance(key[1], str)
            or not key[1]
            or not isinstance(key[2], int)
            or isinstance(key[2], bool)
            or key[2] < 1
        ):
            errors.append("configuration {} is invalid".format(position))
            continue
        if key in expected_configs:
            errors.append("duplicate benchmark configuration {}".format(key))
        expected_configs.add(key)

    seen = defaultdict(list)
    for row in rows:
        key = (row.language, row.variant, row.workers)
        seen[(key, row.phase)].append(row.repetition)

    actual_configs = set(key for key, _phase in seen)
    if expected_configs != actual_configs:
        missing = sorted(expected_configs.difference(actual_configs))
        extra = sorted(actual_configs.difference(expected_configs))
        if missing:
            errors.append("configurations missing measurements: {}".format(missing))
        if extra:
            errors.append("measurements contain unconfigured groups: {}".format(extra))

    for key in sorted(expected_configs):
        for phase, count in (("warmup", warmups), ("measurement", repetitions)):
            actual_repetitions = sorted(seen.get((key, phase), []))
            wanted = list(range(1, count + 1))
            if actual_repetitions != wanted:
                errors.append(
                    "{} {} repetitions are {}, expected {}".format(
                        key, phase, actual_repetitions, wanted
                    )
                )
    return errors


def _execution_plan(benchmark: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    value = benchmark.get("execution_order")
    if isinstance(value, list):
        return value
    if isinstance(value, Mapping):
        for name in ("entries", "plan", "executions"):
            entries = value.get(name)
            if isinstance(entries, list):
                return entries
    return []


def _derived_artifact_errors(
    run_path: Path,
    manifest: Mapping[str, Any],
    rows: Sequence[Observation],
) -> List[str]:
    if not rows:
        return []
    errors = []
    dataset = manifest.get("dataset")
    if not isinstance(dataset, Mapping) or not all(
        _is_nonnegative_int(dataset.get(key)) for key in ("size_bytes", "expected_unique")
    ):
        return ["cannot regenerate artifacts for an invalid dataset"]
    expected_document = build_summary_document(manifest, rows)
    if any(row.source_schema != _manifest_schema(manifest) for row in rows):
        return ["cannot regenerate artifacts for mismatched evidence schemas"]
    expected_files = _derived_files(expected_document)
    for name, expected in expected_files.items():
        path = run_path / name
        if not path.is_file():
            errors.append("missing derived artifact {}".format(name))
            continue
        try:
            actual = path.read_bytes()
        except OSError as exc:
            errors.append("cannot read derived artifact {}: {}".format(name, exc))
            continue
        if actual != expected:
            errors.append(
                "{} does not deterministically match raw measurements".format(name)
            )
    return errors


def _checksum_errors(run_path: Path) -> List[str]:
    errors = []
    try:
        recorded = _read_checksums(run_path / CHECKSUMS_NAME)
    except EvidenceError as exc:
        return [str(exc)]
    actual_names = set(_evidence_files(run_path))
    recorded_names = set(recorded)
    missing = sorted(actual_names.difference(recorded_names))
    extra = sorted(recorded_names.difference(actual_names))
    if missing:
        errors.append("checksum index is missing files: {}".format(", ".join(missing)))
    if extra:
        errors.append(
            "checksum index references absent files: {}".format(", ".join(extra))
        )
    for relative in sorted(actual_names.intersection(recorded_names)):
        try:
            actual = _sha256_file(run_path / relative)
        except OSError as exc:
            errors.append("cannot hash {}: {}".format(relative, exc))
            continue
        if actual != recorded[relative]:
            errors.append("checksum mismatch for {}".format(relative))
    return errors


def _publication_errors(
    run_path: Path,
    manifest: Mapping[str, Any],
    rows: Sequence[Observation],
    rehash_dataset: bool,
) -> List[str]:
    errors = []
    benchmark = manifest.get("benchmark")
    if isinstance(benchmark, Mapping):
        minimum = benchmark.get("minimum_repetitions")
        repetitions = benchmark.get("repetitions")
        if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 5:
            errors.append(
                "publication minimum_repetitions must be at least 5"
            )
        elif (
            not isinstance(repetitions, int)
            or isinstance(repetitions, bool)
            or repetitions < minimum
        ):
            errors.append(
                "publication repetitions must meet configured minimum {}".format(
                    minimum
                )
            )

    if any(row.source_schema != _manifest_schema(manifest) for row in rows):
        errors.append("legacy observations are not publishable")
    for row in rows:
        if (
            row.status != "ok"
            or row.exit_code != 0
            or not row.is_correct()
        ):
            errors.append(
                "all planned warmup and measurement rows must pass for publication"
            )
            break

    dataset = manifest.get("dataset")
    if isinstance(dataset, Mapping):
        errors.extend(_dataset_metadata_snapshot_errors(run_path, dataset))
    if rehash_dataset and isinstance(dataset, Mapping):
        dataset_path = _resolve_dataset_path(run_path, dataset.get("path"))
        if dataset_path is None or not dataset_path.is_file():
            errors.append("dataset path is unavailable for publication hash validation")
        else:
            expected_size = dataset.get("size_bytes")
            try:
                actual_size = dataset_path.stat().st_size
            except OSError as exc:
                errors.append("cannot stat publication dataset: {}".format(exc))
            else:
                if actual_size != expected_size:
                    errors.append(
                        "dataset size changed: expected {}, found {}".format(
                            expected_size, actual_size
                        )
                    )
            try:
                actual_hash = _sha256_file(dataset_path)
            except OSError as exc:
                errors.append("cannot hash publication dataset: {}".format(exc))
            else:
                if actual_hash != dataset.get("sha256"):
                    errors.append("dataset SHA-256 does not match manifest")

    build = manifest.get("build")
    if isinstance(build, Mapping) and isinstance(build.get("binaries"), Mapping):
        binaries = build["binaries"]
        languages = _manifest_languages(manifest)
        errors.extend(_build_snapshot_errors(run_path, build, languages))
        for language in languages:
            binary = binaries.get(language)
            _path, binary_errors = _bundle_record_errors(
                run_path,
                binary,
                "binaries",
                "{} benchmark binary".format(language),
                executable=True,
            )
            errors.extend(binary_errors)
    return errors


def _resolve_dataset_path(run_path: Path, value: Any) -> Optional[Path]:
    return _resolve_external_path(run_path, value)


def _resolve_external_path(run_path: Path, value: Any) -> Optional[Path]:
    if not isinstance(value, str) or not value:
        return None
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate
    candidates = [run_path / candidate]
    for parent in (run_path,) + tuple(run_path.parents):
        if (parent / ".git").exists():
            candidates.append(parent / candidate)
            break
    candidates.append(Path.cwd() / candidate)
    for resolved in candidates:
        if resolved.exists():
            return resolved
    return candidates[0]


def _is_bundle_reference(value: Any, prefix: str) -> bool:
    if not isinstance(value, str) or not value:
        return False
    path = Path(value)
    return (
        not path.is_absolute()
        and path.parts
        and path.parts[0] == prefix
        and all(part not in ("", ".", "..") for part in path.parts)
    )


def _bundle_path(
    run_path: Path, value: Any, prefix: str, label: str
) -> Tuple[Optional[Path], List[str]]:
    if not _is_bundle_reference(value, prefix):
        return None, [
            "{} must be a relative path under {}/".format(label, prefix)
        ]
    target = run_path / str(value)
    try:
        resolved_root = run_path.resolve()
        resolved_target = target.resolve()
        resolved_target.relative_to(resolved_root)
    except (OSError, ValueError):
        return None, ["{} escapes the evidence directory".format(label)]
    current = run_path
    for part in Path(str(value)).parts:
        current = current / part
        if current.is_symlink():
            return None, ["{} cannot traverse a symbolic link".format(label)]
    if not target.is_file():
        return None, ["{} is missing from the evidence directory".format(label)]
    return target, []


def _bundle_record_errors(
    run_path: Path,
    record: Any,
    prefix: str,
    label: str,
    executable: bool = False,
) -> Tuple[Optional[Path], List[str]]:
    if not isinstance(record, Mapping):
        return None, ["{} must be an object".format(label)]
    path, errors = _bundle_path(run_path, record.get("path"), prefix, label + ".path")
    if path is None:
        return None, errors
    if not _valid_sha256(record.get("sha256")):
        errors.append("{} requires a lowercase SHA-256".format(label))
    if not _is_nonnegative_int(record.get("size_bytes")):
        errors.append("{} requires a non-negative size_bytes".format(label))
    try:
        actual_size = path.stat().st_size
        actual_hash = _sha256_file(path)
    except OSError as exc:
        errors.append("cannot inspect {}: {}".format(label, exc))
        return path, errors
    if _valid_sha256(record.get("sha256")) and actual_hash != record.get("sha256"):
        errors.append("{} SHA-256 does not match manifest".format(label))
    if (
        _is_nonnegative_int(record.get("size_bytes"))
        and actual_size != record.get("size_bytes")
    ):
        errors.append("{} size does not match manifest".format(label))
    if executable and not os.access(str(path), os.X_OK):
        errors.append("{} is not executable".format(label))
    return path, errors


def _build_snapshot_errors(
    run_path: Path, build: Mapping[str, Any], languages: Sequence[str]
) -> List[str]:
    snapshot_path, errors = _bundle_record_errors(
        run_path,
        build.get("source_manifest"),
        "provenance",
        "build.source_manifest",
    )
    if snapshot_path is None:
        return errors
    try:
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        errors.append("cannot read build manifest snapshot: {}".format(exc))
        return errors
    if not isinstance(snapshot, Mapping):
        errors.append("build manifest snapshot must contain a JSON object")
        return errors
    for field in (
        "status",
        "built_at_utc",
        "profile",
        "commands",
        "go",
        "rust",
        "git",
        "toolchains",
    ):
        if snapshot.get(field) != build.get(field):
            errors.append(
                "build manifest snapshot {} does not match manifest".format(field)
            )
    snapshot_binaries = snapshot.get("binaries")
    current_binaries = build.get("binaries")
    if not isinstance(snapshot_binaries, Mapping) or not isinstance(
        current_binaries, Mapping
    ):
        errors.append("build manifest snapshot must bind benchmark binaries")
        return errors
    for language in languages:
        snapshot_binary = snapshot_binaries.get(language)
        current_binary = current_binaries.get(language)
        if not isinstance(snapshot_binary, Mapping) or not isinstance(
            current_binary, Mapping
        ):
            errors.append(
                "build manifest snapshot is missing {} binary".format(language)
            )
            continue
        for field in ("sha256", "size_bytes"):
            if snapshot_binary.get(field) != current_binary.get(field):
                errors.append(
                    "build manifest snapshot {} {} does not match manifest".format(
                        language, field
                    )
                )
    return errors


def _dataset_metadata_snapshot_errors(
    run_path: Path, dataset: Mapping[str, Any]
) -> List[str]:
    path, errors = _bundle_path(
        run_path,
        dataset.get("metadata_path"),
        "provenance",
        "dataset.metadata_path",
    )
    if path is None:
        return errors
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return errors + ["cannot read dataset metadata snapshot: {}".format(exc)]
    metadata = {}
    for line in lines:
        if "=" in line:
            key, value = line.split("=", 1)
            metadata[key] = value
    generator = dataset.get("generator")
    if not isinstance(generator, Mapping):
        return errors + ["dataset.generator must be an object"]
    expected = {
        "schema_version": generator.get("metadata_schema_version"),
        "status": generator.get("metadata_status"),
        "sha256": dataset.get("sha256"),
        "written_bytes": dataset.get("size_bytes"),
        "requested_unique": generator.get("requested_cardinality"),
        "actual_unique": generator.get("actual_cardinality"),
        "seed": generator.get("seed"),
        "distribution": generator.get("distribution"),
    }
    for field, value in expected.items():
        if metadata.get(field) != str(value):
            errors.append(
                "dataset metadata snapshot {} does not match manifest".format(field)
            )
    return errors


def _manifest_languages(manifest: Mapping[str, Any]) -> List[str]:
    benchmark = manifest.get("benchmark")
    languages = set()
    if isinstance(benchmark, Mapping):
        configurations = benchmark.get("configurations")
        if isinstance(configurations, list):
            for config in configurations:
                if isinstance(config, Mapping) and isinstance(
                    config.get("language"), str
                ):
                    languages.add(config["language"])
    return sorted(languages or {"go", "rust"})


def _manifest_schema(manifest: Mapping[str, Any]) -> Any:
    """Accept the runner's explicit key and the early prototype alias."""

    return manifest.get("schema_version", manifest.get("schema"))


def _is_staging_or_incomplete_path(path: Path) -> bool:
    """Return whether any path component marks unpublished transient state."""

    for part in path.parts:
        normalized = part.lower()
        if normalized in (
            "staging",
            ".staging",
            "publishing",
            ".publishing",
            "incomplete",
            ".incomplete",
        ):
            return True
        if normalized.endswith((".staging", ".publishing", ".incomplete")):
            return True
    # Preserve the original guard against a hidden run directory even when it
    # uses an unexpected suffix.
    return path.name.startswith(".")


def _version_value(value: Any) -> Optional[str]:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Mapping):
        version = value.get("version")
        if isinstance(version, str):
            return version.strip()
    return None


def _looks_unavailable(value: str) -> bool:
    normalized = value.strip().lower()
    return normalized in ("unknown", "unavailable", "missing", "not found")


def _looks_unavailable_value(value: Any) -> bool:
    if isinstance(value, str):
        return _looks_unavailable(value)
    if isinstance(value, Mapping):
        return value.get("status") == "unavailable"
    return False


def _usable_required_value(value: Any) -> bool:
    return _explicit_value(value) and not _looks_unavailable_value(value)


def _explicit_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, Mapping):
        if not value:
            return False
        if value.get("status") == "unavailable":
            return bool(value.get("reason"))
        return True
    if isinstance(value, (list, tuple)):
        return bool(value)
    return True


def _nonempty(value: Any) -> bool:
    return _explicit_value(value)


def _is_nonnegative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(_HEX_SHA256.fullmatch(value))


def _resolved_build_log_errors(value: Any, field: str) -> List[str]:
    if not isinstance(value, Mapping):
        return ["publication requires {} object".format(field)]
    errors = []
    invocations = value.get("invocations")
    if value.get("status") != "captured":
        errors.append("publication requires {}.status=captured".format(field))
    if (
        not isinstance(invocations, list)
        or not invocations
        or any(not isinstance(line, str) or not line for line in invocations)
    ):
        errors.append("publication requires non-empty {}.invocations".format(field))
        return errors
    normalized = "\n".join(invocations) + "\n"
    expected_sha256 = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    if not _valid_sha256(value.get("sha256")):
        errors.append("publication requires {}.sha256".format(field))
    elif value.get("sha256") != expected_sha256:
        errors.append("{} checksum does not match invocations".format(field))
    return errors


def _first_int(mapping: Mapping[str, Any], names: Iterable[str]) -> Optional[int]:
    for name in names:
        value = mapping.get(name)
        if _is_nonnegative_int(value):
            return value
    return None


def _close_throughput(expected: float, recorded: float) -> bool:
    tolerance = max(0.0001, abs(expected) * 0.001)
    return abs(expected - recorded) <= tolerance


def _is_utc_timestamp(value: Any) -> bool:
    return _parse_utc_timestamp(value) is not None


def _parse_utc_timestamp(value: Any) -> Optional[_datetime.datetime]:
    if not isinstance(value, str) or not value.endswith("Z"):
        return None
    body = value[:-1]
    formats = ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f")
    for fmt in formats:
        try:
            return _datetime.datetime.strptime(body, fmt)
        except ValueError:
            pass
    return None


def _utc_now() -> str:
    return (
        _datetime.datetime.now(_datetime.timezone.utc)
        .replace(tzinfo=None)
        .isoformat(timespec="microseconds")
        + "Z"
    )


def _canonical_json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False)
        + "\n"
    ).encode("utf-8")


def _atomic_write_text(path: Path, contents: str) -> None:
    _atomic_write_bytes(path, contents.encode("utf-8"))


def _atomic_write_bytes(path: Path, contents: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix=".{}.".format(path.name), suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, str(path))
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _format_errors(errors: Sequence[str]) -> str:
    return "evidence validation failed:\n{}".format(
        "\n".join("- {}".format(error) for error in errors)
    )


def _deduplicate(values: Sequence[str]) -> List[str]:
    seen = set()
    result = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result
