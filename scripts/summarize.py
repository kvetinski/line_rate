#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from pathlib import Path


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

    best = best_by_language_variant(rows)
    lines = render_summary(best)

    print("\n".join(lines))

    if args.markdown:
        output = Path(args.markdown)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def best_by_language_variant(rows: list[dict[str, str]]) -> dict[tuple[str, str], dict[str, str]]:
    best: dict[tuple[str, str], dict[str, str]] = {}
    for row in rows:
        key = (row["language"], row["variant"])
        current = best.get(key)
        if current is None or to_float(row["throughput_gb_s"]) > to_float(current["throughput_gb_s"]):
            best[key] = row
    return best


def render_summary(best: dict[tuple[str, str], dict[str, str]]) -> list[str]:
    lines = [
        "# Benchmark Summary",
        "",
        "| Language | Variant | Best workers | Duration ms | Throughput GiB/s | Unique |",
        "|---|---|---:|---:|---:|---:|",
    ]

    for key in sorted(best):
        row = best[key]
        lines.append(
            f"| {row['language']} | {row['variant']} | {row['workers']} | "
            f"{row['duration_ms']} | {to_float(row['throughput_gb_s']):.4f} | {row['unique']} |"
        )

    ratios = render_speedup_ratios(best)
    if ratios:
        lines.extend(["", "## Speedup Ratios", "", *ratios])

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


if __name__ == "__main__":
    main()
