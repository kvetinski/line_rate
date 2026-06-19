#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


REQUIRED_COLUMNS = {
    "language",
    "variant",
    "workers",
    "duration_ms",
    "throughput_gb_s",
    "unique",
}


@dataclass(frozen=True)
class GroupSummary:
    language: str
    variant: str
    workers: str
    runs: int
    unique: str
    median_duration_ms: float
    median_throughput: float
    best_throughput: float
    median_parse_collect_ms: float | None
    median_merge_count_ms: float | None
    peak_rss_kib: int | None
    median_minor_faults: float | None
    median_major_faults: float | None


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize a LineRate benchmark CSV.")
    parser.add_argument("csv_paths", nargs="+", help="benchmark CSV path(s)")
    parser.add_argument("--markdown", help="optional Markdown summary output path")
    parser.add_argument(
        "--plain",
        action="store_true",
        help="print a compact terminal table instead of Markdown",
    )
    args = parser.parse_args()

    rows = []
    for csv_path in args.csv_paths:
        rows.extend(read_rows(Path(csv_path)))
    if not rows:
        raise SystemExit("no benchmark rows found")

    successful_rows = [row for row in rows if row_status(row) == "ok"]
    failed_rows = [row for row in rows if row_status(row) != "ok"]

    summaries = summarize_successful_rows(successful_rows)
    best = best_by_language_variant(summaries)
    if args.plain:
        lines = render_plain_summary(best, failed_rows)
    else:
        lines = render_summary(best, failed_rows)

    print("\n".join(lines))

    if args.markdown:
        output = Path(args.markdown)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_rows(path: Path) -> list[dict[str, str]]:
    require_csv(path)
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        validate_header(path, reader.fieldnames)
        return list(reader)


def require_csv(path: Path) -> None:
    if not path.exists():
        raise SystemExit(f"missing benchmark CSV: {path}")
    if not path.is_file():
        raise SystemExit(f"benchmark CSV path is not a file: {path}")


def validate_header(path: Path, fieldnames: list[str] | None) -> None:
    if fieldnames is None:
        raise SystemExit(f"benchmark CSV is empty or missing a header row: {path}")
    missing = sorted(REQUIRED_COLUMNS.difference(fieldnames))
    if missing:
        raise SystemExit(
            f"benchmark CSV {path} is missing required column(s): {', '.join(missing)}"
        )


def row_status(row: dict[str, str]) -> str:
    return row.get("status") or "ok"


def summarize_successful_rows(rows: list[dict[str, str]]) -> list[GroupSummary]:
    groups: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[(row["language"], row["variant"], row["workers"])].append(row)

    summaries = []
    for (language, variant, workers), group in sorted(groups.items()):
        throughputs = [to_float(row["throughput_gb_s"]) for row in group]
        durations = [to_float(row["duration_ms"]) for row in group]
        parse_collect = optional_values(group, "parse_collect_ms")
        merge_count = optional_values(group, "merge_count_ms")
        rss_values = optional_values(group, "peak_rss_kib")
        minor_faults = optional_values(group, "minor_page_faults")
        major_faults = optional_values(group, "major_page_faults")

        summaries.append(
            GroupSummary(
                language=language,
                variant=variant,
                workers=workers,
                runs=len(group),
                unique=group[0]["unique"],
                median_duration_ms=statistics.median(durations),
                median_throughput=statistics.median(throughputs),
                best_throughput=max(throughputs),
                median_parse_collect_ms=median_optional(parse_collect),
                median_merge_count_ms=median_optional(merge_count),
                peak_rss_kib=int(max(rss_values)) if rss_values else None,
                median_minor_faults=median_optional(minor_faults),
                median_major_faults=median_optional(major_faults),
            )
        )

    return summaries


def best_by_language_variant(
    summaries: list[GroupSummary],
) -> dict[tuple[str, str], GroupSummary]:
    best: dict[tuple[str, str], GroupSummary] = {}
    for summary in summaries:
        key = (summary.language, summary.variant)
        current = best.get(key)
        if current is None or summary.median_throughput > current.median_throughput:
            best[key] = summary
    return best


def render_summary(
    best: dict[tuple[str, str], GroupSummary],
    failed_rows: list[dict[str, str]],
) -> list[str]:
    lines = [
        "# Benchmark Summary",
        "",
    ]

    if best:
        lines.extend(
            [
                "| Language | Variant | Workers | Runs | Median ms | Median GiB/s | Best GiB/s | Unique | Parse/collect ms | Merge/count ms | Peak RSS KiB | Minor faults | Major faults |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )

        for key in sorted(best):
            summary = best[key]
            lines.append(
                f"| {summary.language} | {summary.variant} | {summary.workers} | "
                f"{summary.runs} | {summary.median_duration_ms:.0f} | "
                f"{summary.median_throughput:.4f} | {summary.best_throughput:.4f} | "
                f"{summary.unique} | {format_optional(summary.median_parse_collect_ms)} | "
                f"{format_optional(summary.median_merge_count_ms)} | "
                f"{format_optional_int(summary.peak_rss_kib)} | "
                f"{format_optional(summary.median_minor_faults)} | "
                f"{format_optional(summary.median_major_faults)} |"
            )
    else:
        lines.append("No successful benchmark rows found.")

    ratios = render_speedup_ratios(best)
    if ratios:
        lines.extend(["", "## Speedup Ratios", "", *ratios])

    if failed_rows:
        lines.extend(["", "## Skipped Or Failed Rows", ""])
        lines.append(
            f"{len(failed_rows)} benchmark row(s) were skipped or failed and were excluded from the summary table."
        )
        lines.extend(
            [
                "",
                "| Language | Variant | Workers | Run | Exit | Error |",
                "|---|---|---:|---:|---:|---|",
            ]
        )
        for row in failed_rows[:20]:
            lines.append(
                f"| {row.get('language', '')} | {row.get('variant', '')} | "
                f"{row.get('workers', '')} | {row.get('run', '')} | "
                f"{row.get('exit_code', '')} | {short_error(row.get('error', ''))} |"
            )
        if len(failed_rows) > 20:
            lines.append(
                f"| ... | ... | ... | ... | ... | {len(failed_rows) - 20} more failed row(s) |"
            )

    return lines


def render_plain_summary(
    best: dict[tuple[str, str], GroupSummary],
    failed_rows: list[dict[str, str]],
) -> list[str]:
    lines = []
    if best:
        lines.append(
            f"{'Lang':<6} {'Approach':<28} {'Workers':>7} {'Runs':>4} "
            f"{'Median ms':>9} {'Median GiB/s':>13} {'Best GiB/s':>10} {'Unique':>8}"
        )
        lines.append(
            f"{'-' * 6:<6} {'-' * 28:<28} {'-' * 7:>7} {'-' * 4:>4} "
            f"{'-' * 9:>9} {'-' * 13:>13} {'-' * 10:>10} {'-' * 8:>8}"
        )
        for key in sorted(best):
            summary = best[key]
            lines.append(
                f"{summary.language:<6} {summary.variant:<28} {summary.workers:>7} "
                f"{summary.runs:>4} {summary.median_duration_ms:>9.0f} "
                f"{summary.median_throughput:>13.4f} {summary.best_throughput:>10.4f} "
                f"{summary.unique:>8}"
            )
    else:
        lines.append("No successful benchmark rows found.")

    if failed_rows:
        lines.extend(["", "Skipped or failed rows"])
        lines.append(
            f"{'Lang':<6} {'Approach':<28} {'Workers':>7} {'Run':>4} {'Exit':>5} Error"
        )
        lines.append(
            f"{'-' * 6:<6} {'-' * 28:<28} {'-' * 7:>7} {'-' * 4:>4} {'-' * 5:>5} {'-' * 24}"
        )
        for row in failed_rows[:20]:
            lines.append(
                f"{row.get('language', ''):<6} {row.get('variant', ''):<28} "
                f"{row.get('workers', ''):>7} {row.get('run', ''):>4} "
                f"{row.get('exit_code', ''):>5} {short_error(row.get('error', ''))}"
            )
        if len(failed_rows) > 20:
            lines.append(f"... {len(failed_rows) - 20} more failed row(s)")

    return lines


def render_speedup_ratios(best: dict[tuple[str, str], GroupSummary]) -> list[str]:
    ratios = []
    variants = sorted({variant for _, variant in best})
    for variant in variants:
        go = best.get(("go", variant))
        rust = best.get(("rust", variant))
        if go is None or rust is None:
            continue

        go_throughput = go.median_throughput
        rust_throughput = rust.median_throughput
        if go_throughput == 0 or rust_throughput == 0:
            continue

        if rust_throughput >= go_throughput:
            ratios.append(
                f"- {variant}: Rust median throughput is {rust_throughput / go_throughput:.2f}x Go."
            )
        else:
            ratios.append(
                f"- {variant}: Go median throughput is {go_throughput / rust_throughput:.2f}x Rust."
            )

    return ratios


def optional_values(rows: list[dict[str, str]], key: str) -> list[float]:
    values = []
    for row in rows:
        value = row.get(key, "")
        if value == "" or value == "-1":
            continue
        values.append(to_float(value))
    return values


def median_optional(values: list[float]) -> float | None:
    if not values:
        return None
    return statistics.median(values)


def to_float(value: str) -> float:
    return float(value)


def format_optional(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:.0f}"


def format_optional_int(value: int | None) -> str:
    if value is None:
        return ""
    return str(value)


def short_error(value: str) -> str:
    value = value.replace("|", "\\|")
    if len(value) > 120:
        return value[:117] + "..."
    return value


if __name__ == "__main__":
    main()
