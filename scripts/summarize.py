#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from pathlib import Path


REQUIRED_COLUMNS = {
    "language",
    "variant",
    "workers",
    "duration_ms",
    "throughput_gb_s",
    "unique",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize a LineRate benchmark CSV.")
    parser.add_argument("csv_paths", nargs="+", help="benchmark CSV path(s)")
    parser.add_argument("--markdown", help="optional Markdown summary output path")
    args = parser.parse_args()

    rows = []
    for csv_path in args.csv_paths:
        rows.extend(read_rows(Path(csv_path)))
    if not rows:
        raise SystemExit("no benchmark rows found")

    successful_rows = [row for row in rows if row_status(row) == "ok"]
    failed_rows = [row for row in rows if row_status(row) != "ok"]

    best = best_by_language_variant(successful_rows)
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


def best_by_language_variant(rows: list[dict[str, str]]) -> dict[tuple[str, str], dict[str, str]]:
    best: dict[tuple[str, str], dict[str, str]] = {}
    for row in rows:
        key = (row["language"], row["variant"])
        current = best.get(key)
        if current is None or to_float(row["throughput_gb_s"]) > to_float(current["throughput_gb_s"]):
            best[key] = row
    return best


def render_summary(
    best: dict[tuple[str, str], dict[str, str]],
    failed_rows: list[dict[str, str]],
) -> list[str]:
    lines = [
        "# Benchmark Summary",
        "",
    ]

    if best:
        lines.extend(
            [
                "| Language | Variant | Best workers | Duration ms | Throughput GiB/s | Unique |",
                "|---|---|---:|---:|---:|---:|",
            ]
        )

        for key in sorted(best):
            row = best[key]
            lines.append(
                f"| {row['language']} | {row['variant']} | {row['workers']} | "
                f"{row['duration_ms']} | {to_float(row['throughput_gb_s']):.4f} | {row['unique']} |"
            )
    else:
        lines.append("No successful benchmark rows found.")

    ratios = render_speedup_ratios(best)
    if ratios:
        lines.extend(["", "## Speedup Ratios", "", *ratios])

    if failed_rows:
        lines.extend(["", "## Failed Rows", ""])
        lines.append(
            f"{len(failed_rows)} benchmark row(s) failed and were excluded from the summary table."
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
            lines.append(f"| ... | ... | ... | ... | ... | {len(failed_rows) - 20} more failed row(s) |")

    return lines


def render_speedup_ratios(best: dict[tuple[str, str], dict[str, str]]) -> list[str]:
    ratios = []
    variants = sorted({variant for _, variant in best})
    for variant in variants:
        go = best.get(("go", variant))
        rust = best.get(("rust", variant))
        if go is None or rust is None:
            continue

        go_throughput = to_float(go["throughput_gb_s"])
        rust_throughput = to_float(rust["throughput_gb_s"])
        if go_throughput == 0 or rust_throughput == 0:
            continue

        if rust_throughput >= go_throughput:
            ratios.append(f"- {variant}: Rust is {rust_throughput / go_throughput:.2f}x Go throughput.")
        else:
            ratios.append(f"- {variant}: Go is {go_throughput / rust_throughput:.2f}x Rust throughput.")

    return ratios


def to_float(value: str) -> float:
    return float(value)


def short_error(value: str) -> str:
    value = value.replace("|", "\\|")
    if len(value) > 120:
        return value[:117] + "..."
    return value


if __name__ == "__main__":
    main()
