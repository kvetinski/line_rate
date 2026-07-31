#!/usr/bin/env python3
"""Summarize legacy or v1 LineRate measurements with robust statistics."""

from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


HISTORICAL_LABEL = (
    "Historical exploratory evidence with incomplete environment provenance"
)


@dataclass(frozen=True)
class Observation:
    source: str
    cache_mode: str
    language: str
    variant: str
    workers: int
    repetition: int
    file_bytes: int
    unique: int
    duration_ns: int
    throughput_gib_s: float
    parse_collect_ns: Optional[int]
    merge_count_ns: Optional[int]
    peak_rss_kib: Optional[int]
    minor_page_faults: Optional[int]
    major_page_faults: Optional[int]


@dataclass(frozen=True)
class GroupSummary:
    language: str
    variant: str
    workers: int
    samples: int
    unique: int
    median_duration_ns: float
    median_throughput_gib_s: float
    mad_throughput_gib_s: Optional[float]
    iqr_throughput_gib_s: Optional[float]
    median_parse_collect_ns: Optional[float]
    median_merge_count_ns: Optional[float]
    peak_rss_kib: Optional[int]
    median_minor_faults: Optional[float]
    median_major_faults: Optional[float]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_paths", nargs="+", help="benchmark CSV path(s)")
    parser.add_argument("--markdown", help="optional Markdown output path")
    parser.add_argument(
        "--plain", action="store_true", help="print a compact terminal table"
    )
    parser.add_argument(
        "--historical",
        action="store_true",
        help="label output as provenance-incomplete historical evidence",
    )
    args = parser.parse_args()

    observations: List[Observation] = []
    excluded: List[Dict[str, str]] = []
    for value in args.csv_paths:
        current, current_excluded = read_observations(Path(value))
        observations.extend(current)
        excluded.extend(current_excluded)
    if not observations and not excluded:
        raise SystemExit("no benchmark rows found")
    ensure_compatible_inputs(observations)

    summaries = summarize(observations)
    selected = select_workers(summaries)
    if args.plain:
        lines = render_plain(selected, excluded, args.historical)
    else:
        lines = render_markdown(selected, excluded, args.historical)

    print("\n".join(lines))
    if args.markdown:
        output = Path(args.markdown)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_observations(
    path: Path,
) -> Tuple[List[Observation], List[Dict[str, str]]]:
    if not path.is_file():
        raise SystemExit("missing benchmark CSV: {}".format(path))
    observations: List[Observation] = []
    excluded: List[Dict[str, str]] = []
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        validate_header(path, reader.fieldnames)
        for line_number, row in enumerate(reader, start=2):
            if not eligible(row):
                excluded.append(row)
                continue
            try:
                file_bytes = integer(row, "file_bytes")
                duration_ns = duration(row)
                if duration_ns < 0 or (
                    duration_ns == 0 and row.get("duration_ns", "") != ""
                ):
                    raise ValueError("duration must be positive")
                unique = integer_alias(row, ("observed_unique", "unique"))
                expected = optional_integer(row, "expected_unique")
                if expected is not None and expected != unique:
                    excluded.append(row)
                    continue
                if row.get("duration_ns", "") != "":
                    throughput = (
                        float(file_bytes) / float(1024 ** 3)
                    ) / (float(duration_ns) / 1_000_000_000.0)
                else:
                    # Historical v0 stored only truncated milliseconds but its
                    # misnamed throughput_gb_s field was computed as GiB/s from
                    # the higher-precision in-process duration.
                    throughput = float(required(row, "throughput_gb_s"))
                observations.append(
                    Observation(
                        source=str(path),
                        cache_mode=row.get("cache_mode", "legacy-unavailable"),
                        language=required(row, "language"),
                        variant=required(row, "variant"),
                        workers=integer(row, "workers"),
                        repetition=integer_alias(row, ("repetition", "run")),
                        file_bytes=file_bytes,
                        unique=unique,
                        duration_ns=duration_ns,
                        throughput_gib_s=throughput,
                        parse_collect_ns=optional_duration(
                            row, "parse_collect_ns", "parse_collect_ms"
                        ),
                        merge_count_ns=optional_duration(
                            row, "merge_count_ns", "merge_count_ms"
                        ),
                        peak_rss_kib=optional_integer(row, "peak_rss_kib"),
                        minor_page_faults=optional_integer(
                            row, "minor_page_faults"
                        ),
                        major_page_faults=optional_integer(
                            row, "major_page_faults"
                        ),
                    )
                )
            except ValueError as error:
                raise SystemExit(
                    "invalid value in {} row {}: {}".format(
                        path, line_number, error
                    )
                )
    return observations, excluded


def validate_header(path: Path, fields: Optional[Sequence[str]]) -> None:
    if fields is None:
        raise SystemExit("{} is empty or missing a header".format(path))
    required_fields = {"language", "variant", "workers", "file_bytes"}
    missing = sorted(required_fields.difference(fields))
    if missing:
        raise SystemExit(
            "{} is missing column(s): {}".format(path, ", ".join(missing))
        )
    if "duration_ns" not in fields and "duration_ms" not in fields:
        raise SystemExit("{} has no duration_ns or legacy duration_ms".format(path))
    if "observed_unique" not in fields and "unique" not in fields:
        raise SystemExit("{} has no observed_unique or legacy unique".format(path))


def eligible(row: Dict[str, str]) -> bool:
    status = row.get("status") or "ok"
    if status != "ok":
        return False
    if row.get("exit_code") not in (None, "", "0"):
        return False
    phase = row.get("phase")
    if phase not in (None, "", "measurement"):
        return False
    correctness = row.get("correctness_passed")
    if correctness not in (None, "", "true", "True", "1"):
        return False
    return True


def required(row: Dict[str, str], key: str) -> str:
    value = row.get(key, "")
    if value == "":
        raise ValueError("{} is empty".format(key))
    return value


def integer(row: Dict[str, str], key: str) -> int:
    return int(required(row, key))


def integer_alias(row: Dict[str, str], keys: Iterable[str]) -> int:
    for key in keys:
        value = row.get(key, "")
        if value != "":
            return int(value)
    raise ValueError("{} is empty".format("/".join(keys)))


def optional_integer(row: Dict[str, str], key: str) -> Optional[int]:
    value = row.get(key, "")
    if value in ("", "-1"):
        return None
    return int(value)


def duration(row: Dict[str, str]) -> int:
    if row.get("duration_ns", "") != "":
        return int(row["duration_ns"])
    return int(required(row, "duration_ms")) * 1_000_000


def optional_duration(
    row: Dict[str, str], nanoseconds_key: str, milliseconds_key: str
) -> Optional[int]:
    value = row.get(nanoseconds_key, "")
    if value not in ("", "-1"):
        return int(value)
    value = row.get(milliseconds_key, "")
    if value not in ("", "-1"):
        return int(value) * 1_000_000
    return None


def ensure_compatible_inputs(observations: Sequence[Observation]) -> None:
    if not observations:
        return
    cache_modes = {row.cache_mode for row in observations}
    sizes = {row.file_bytes for row in observations}
    unique_counts = {row.unique for row in observations}
    if len(cache_modes) > 1:
        raise SystemExit(
            "refusing to merge cache modes: {}".format(", ".join(sorted(cache_modes)))
        )
    if len(sizes) > 1:
        raise SystemExit("refusing to merge different dataset byte sizes")
    if len(unique_counts) > 1:
        raise SystemExit("refusing to merge inconsistent unique counts")


def summarize(observations: Sequence[Observation]) -> List[GroupSummary]:
    groups: Dict[Tuple[str, str, int], List[Observation]] = defaultdict(list)
    for row in observations:
        groups[(row.language, row.variant, row.workers)].append(row)

    result = []
    for (language, variant, workers), rows in sorted(groups.items()):
        throughputs = [row.throughput_gib_s for row in rows]
        durations = [row.duration_ns for row in rows]
        parse_values = [
            row.parse_collect_ns
            for row in rows
            if row.parse_collect_ns is not None
        ]
        merge_values = [
            row.merge_count_ns for row in rows if row.merge_count_ns is not None
        ]
        rss = [row.peak_rss_kib for row in rows if row.peak_rss_kib is not None]
        minor = [
            row.minor_page_faults
            for row in rows
            if row.minor_page_faults is not None
        ]
        major = [
            row.major_page_faults
            for row in rows
            if row.major_page_faults is not None
        ]
        result.append(
            GroupSummary(
                language=language,
                variant=variant,
                workers=workers,
                samples=len(rows),
                unique=rows[0].unique,
                median_duration_ns=statistics.median(durations),
                median_throughput_gib_s=statistics.median(throughputs),
                mad_throughput_gib_s=mad(throughputs),
                iqr_throughput_gib_s=iqr(throughputs),
                median_parse_collect_ns=median_optional(parse_values),
                median_merge_count_ns=median_optional(merge_values),
                peak_rss_kib=max(rss) if rss else None,
                median_minor_faults=median_optional(minor),
                median_major_faults=median_optional(major),
            )
        )
    return result


def mad(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return None
    center = statistics.median(values)
    return statistics.median([abs(value - center) for value in values])


def iqr(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        lower = ordered[:middle]
        upper = ordered[middle + 1 :]
    else:
        lower = ordered[:middle]
        upper = ordered[middle:]
    if not lower or not upper:
        return None
    return statistics.median(upper) - statistics.median(lower)


def median_optional(values: Sequence[int]) -> Optional[float]:
    return statistics.median(values) if values else None


def select_workers(
    summaries: Sequence[GroupSummary],
) -> Dict[Tuple[str, str], GroupSummary]:
    selected: Dict[Tuple[str, str], GroupSummary] = {}
    for summary in summaries:
        key = (summary.language, summary.variant)
        current = selected.get(key)
        if current is None or (
            summary.median_throughput_gib_s,
            -summary.workers,
        ) > (
            current.median_throughput_gib_s,
            -current.workers,
        ):
            selected[key] = summary
    return selected


def render_markdown(
    selected: Dict[Tuple[str, str], GroupSummary],
    excluded: Sequence[Dict[str, str]],
    historical: bool,
) -> List[str]:
    title = "# " + (HISTORICAL_LABEL if historical else "Benchmark Summary")
    lines = [title, ""]
    if historical:
        lines.extend(
            [
                "These are robust summaries of the available legacy rows, not verified published results. "
                "The original environment and dataset provenance is incomplete. "
                "Sample counts remain explicit; a one-observation group cannot estimate variability.",
                "",
            ]
        )
    lines.extend(
        [
            "| Language | Variant | Selected workers | n | Median duration ms | Median GiB/s | MAD GiB/s | IQR GiB/s | Unique |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for key in sorted(selected):
        summary = selected[key]
        lines.append(
            "| {} | {} | {} | {} | {:.3f} | {:.4f} | {} | {} | {} |".format(
                summary.language,
                summary.variant,
                summary.workers,
                summary.samples,
                summary.median_duration_ns / 1_000_000.0,
                summary.median_throughput_gib_s,
                variability(summary.mad_throughput_gib_s),
                variability(summary.iqr_throughput_gib_s),
                summary.unique,
            )
        )
    if excluded:
        lines.extend(
            [
                "",
                "## Excluded rows",
                "",
                "{} failed, skipped, warm-up, or incorrect row(s) were excluded.".format(
                    len(excluded)
                ),
            ]
        )
    return lines


def render_plain(
    selected: Dict[Tuple[str, str], GroupSummary],
    excluded: Sequence[Dict[str, str]],
    historical: bool,
) -> List[str]:
    lines = []
    if historical:
        lines.append(HISTORICAL_LABEL)
    lines.extend(
        [
            "{:<6} {:<24} {:>7} {:>4} {:>12} {:>13} {:>10} {:>10} {:>8}".format(
                "Lang",
                "Variant",
                "Workers",
                "n",
                "Median ms",
                "Median GiB/s",
                "MAD",
                "IQR",
                "Unique",
            ),
            "{:<6} {:<24} {:>7} {:>4} {:>12} {:>13} {:>10} {:>10} {:>8}".format(
                "-" * 6,
                "-" * 24,
                "-" * 7,
                "-" * 4,
                "-" * 12,
                "-" * 13,
                "-" * 10,
                "-" * 10,
                "-" * 8,
            ),
        ]
    )
    for key in sorted(selected):
        summary = selected[key]
        lines.append(
            "{:<6} {:<24} {:>7} {:>4} {:>12.3f} {:>13.4f} {:>10} {:>10} {:>8}".format(
                summary.language,
                summary.variant,
                summary.workers,
                summary.samples,
                summary.median_duration_ns / 1_000_000.0,
                summary.median_throughput_gib_s,
                variability(summary.mad_throughput_gib_s),
                variability(summary.iqr_throughput_gib_s),
                summary.unique,
            )
        )
    if excluded:
        lines.append(
            "excluded={} (failed, skipped, warm-up, or incorrect)".format(
                len(excluded)
            )
        )
    return lines


def variability(value: Optional[float]) -> str:
    return "n/a" if value is None else "{:.4f}".format(value)


if __name__ == "__main__":
    main()
