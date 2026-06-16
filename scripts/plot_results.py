#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape


RUST = "#1f77b4"
GO = "#d95f02"
GRID = "#d9dee7"
TEXT = "#1f2937"
MUTED = "#64748b"
REQUIRED_COLUMNS = {
    "language",
    "variant",
    "workers",
    "duration_ms",
    "throughput_gb_s",
    "unique",
}


@dataclass(frozen=True)
class DatasetInput:
    label: str
    path: Path


@dataclass
class Point:
    dataset: str
    language: str
    variant: str
    workers: int
    duration_ms: int
    throughput: float
    unique: int


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SVG charts for LineRate benchmark CSVs.")
    parser.add_argument(
        "--dataset",
        action="append",
        required=True,
        metavar="LABEL=CSV",
        help="dataset label and CSV path, for example '1 GiB=results/bench.csv'",
    )
    parser.add_argument(
        "--variant-dataset",
        action="append",
        default=[],
        metavar="LABEL=CSV",
        help="dataset label and CSV path for all-variant comparison charts",
    )
    parser.add_argument("--out-dir", default="results/charts", help="directory for generated SVG charts")
    args = parser.parse_args()

    datasets = parse_datasets(args.dataset, "--dataset")
    points = []
    for dataset in datasets:
        points.extend(read_points(dataset, variant_filter="local-hashset"))

    if not points:
        raise SystemExit("no local-hashset benchmark rows found in --dataset CSV input(s)")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    best_svg = render_best_throughput(points)
    scaling_svg = render_worker_scaling(points)

    (out_dir / "local_hashset_best_throughput.svg").write_text(best_svg, encoding="utf-8")
    (out_dir / "local_hashset_worker_scaling.svg").write_text(scaling_svg, encoding="utf-8")

    if args.variant_dataset:
        variant_points = []
        for dataset in parse_datasets(args.variant_dataset, "--variant-dataset"):
            variant_points.extend(read_points(dataset, variant_filter=None))
        if variant_points:
            variant_svg = render_variant_best_throughput(variant_points)
            (out_dir / "highcard_variant_best_throughput.svg").write_text(
                variant_svg, encoding="utf-8"
            )


def parse_datasets(values: list[str], option_name: str) -> list[DatasetInput]:
    datasets = []
    for value in values:
        if "=" not in value:
            raise SystemExit(f"{option_name} must be LABEL=CSV: {value}")
        label, path = value.split("=", 1)
        if not label or not path:
            raise SystemExit(f"{option_name} must be LABEL=CSV: {value}")
        datasets.append(DatasetInput(label=label, path=Path(path)))
    return datasets


def read_points(dataset: DatasetInput, variant_filter: str | None) -> list[Point]:
    points = []
    require_csv(dataset.path)
    with dataset.path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        validate_header(dataset.path, reader.fieldnames)
        for row_number, row in enumerate(reader, start=2):
            if row_status(row) != "ok":
                continue
            if variant_filter is not None and row.get("variant") != variant_filter:
                continue
            try:
                points.append(
                    Point(
                        dataset=dataset.label,
                        language=row["language"],
                        variant=row["variant"],
                        workers=int(row["workers"]),
                        duration_ms=int(row["duration_ms"]),
                        throughput=float(row["throughput_gb_s"]),
                        unique=int(row["unique"]),
                    )
                )
            except ValueError as exc:
                raise SystemExit(
                    f"invalid numeric value in {dataset.path} row {row_number}: {exc}"
                ) from exc
    return points


def require_csv(path: Path) -> None:
    if not path.exists():
        raise SystemExit(
            f"missing benchmark CSV: {path}\n"
            "Run make charts from the repository root or override RESULT_*_CSV to an existing file."
        )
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


def best_by_dataset_language(points: list[Point]) -> dict[tuple[str, str], Point]:
    best = {}
    for point in points:
        key = (point.dataset, point.language)
        current = best.get(key)
        if current is None or point.throughput > current.throughput:
            best[key] = point
    return best


def best_by_dataset_language_workers(points: list[Point]) -> dict[tuple[str, str, int], Point]:
    best = {}
    for point in points:
        key = (point.dataset, point.language, point.workers)
        current = best.get(key)
        if current is None or point.throughput > current.throughput:
            best[key] = point
    return best


def render_best_throughput(points: list[Point]) -> str:
    datasets = ordered_unique(point.dataset for point in points)
    best = best_by_dataset_language(points)
    max_value = max(point.throughput for point in best.values())

    width = 980
    height = 560
    margin_left = 82
    margin_right = 42
    margin_top = 92
    margin_bottom = 88
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    scale_max = nice_ceiling(max_value)

    parts = svg_header(width, height)
    parts.append(title("Best Local-Hashset Throughput", 34, 42))
    parts.append(subtitle("Best observed run per language and dataset", 34, 66))
    parts.extend(legend(width - 205, 34))
    parts.extend(y_axis(margin_left, margin_top, plot_width, plot_height, scale_max))

    group_width = plot_width / len(datasets)
    bar_width = min(72, group_width * 0.24)
    colors = {"rust": RUST, "go": GO}
    languages = ["rust", "go"]

    for dataset_index, dataset in enumerate(datasets):
        center = margin_left + group_width * dataset_index + group_width / 2
        for lang_index, language in enumerate(languages):
            point = best.get((dataset, language))
            if point is None:
                continue
            x = center + (lang_index - 0.5) * (bar_width + 18)
            bar_height = plot_height * point.throughput / scale_max
            y = margin_top + plot_height - bar_height
            parts.append(
                rect(
                    x - bar_width / 2,
                    y,
                    bar_width,
                    bar_height,
                    colors[language],
                    rx=5,
                )
            )
            parts.append(text(f"{point.throughput:.2f}", x, y - 8, 14, "middle", TEXT, bold=True))
            parts.append(text(f"{point.workers}w", x, margin_top + plot_height + 25, 13, "middle", MUTED))

        parts.append(text(dataset, center, margin_top + plot_height + 52, 17, "middle", TEXT, bold=True))

    parts.append(axis_label("Throughput, GiB/s", 20, margin_top + plot_height / 2, rotate=-90))
    parts.append(svg_footer())
    return "\n".join(parts)


def render_worker_scaling(points: list[Point]) -> str:
    datasets = ordered_unique(point.dataset for point in points)
    by_key = best_by_dataset_language_workers(points)
    workers = sorted({point.workers for point in points})
    max_value = max(point.throughput for point in by_key.values())

    width = 1080
    panel_height = 360
    height = 120 + panel_height * len(datasets)
    margin_left = 82
    margin_right = 42
    margin_top = 106
    margin_bottom = 72
    panel_gap = 32
    plot_width = width - margin_left - margin_right
    plot_height = panel_height - margin_bottom
    scale_max = nice_ceiling(max_value)

    parts = svg_header(width, height)
    parts.append(title("Worker Scaling", 34, 42))
    parts.append(subtitle("Best throughput by worker count for local-hashset", 34, 66))
    parts.extend(legend(width - 205, 34))

    colors = {"rust": RUST, "go": GO}
    languages = ["rust", "go"]

    for dataset_index, dataset in enumerate(datasets):
        top = margin_top + dataset_index * (panel_height + panel_gap)
        parts.append(text(dataset, margin_left, top - 24, 18, "start", TEXT, bold=True))
        parts.extend(y_axis(margin_left, top, plot_width, plot_height, scale_max))
        parts.extend(x_axis(margin_left, top, plot_width, plot_height, workers))

        for language in languages:
            line_points = []
            for worker in workers:
                point = by_key.get((dataset, language, worker))
                if point is None:
                    continue
                x = x_for_worker(worker, workers, margin_left, plot_width)
                y = top + plot_height - (plot_height * point.throughput / scale_max)
                line_points.append((x, y, point))

            if len(line_points) >= 2:
                parts.append(polyline([(x, y) for x, y, _ in line_points], colors[language]))
            for x, y, point in line_points:
                parts.append(circle(x, y, 4.5, colors[language]))
                parts.append(text(f"{point.throughput:.2f}", x, y - 10, 12, "middle", TEXT))

    parts.append(axis_label("Workers", width / 2, height - 20))
    parts.append(axis_label("Throughput, GiB/s", 20, margin_top + (height - margin_top) / 2, rotate=-90))
    parts.append(svg_footer())
    return "\n".join(parts)


def render_variant_best_throughput(points: list[Point]) -> str:
    datasets = ordered_unique(point.dataset for point in points)
    variants = ordered_unique(point.variant for point in points)
    best = best_by_dataset_variant_language(points)
    max_value = max(point.throughput for point in best.values())

    width = 1120
    height = 600
    margin_left = 82
    margin_right = 42
    margin_top = 96
    margin_bottom = 116
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    scale_max = nice_ceiling(max_value)

    parts = svg_header(width, height)
    parts.append(title("High-Cardinality Variant Comparison", 34, 42))
    parts.append(subtitle("Best observed throughput by variant and language", 34, 66))
    parts.extend(legend(width - 205, 34))
    parts.extend(y_axis(margin_left, margin_top, plot_width, plot_height, scale_max))

    colors = {"rust": RUST, "go": GO}
    languages = ["rust", "go"]
    dataset_width = plot_width / len(datasets)
    variant_width = dataset_width / len(variants)
    bar_width = min(46, variant_width * 0.28)

    for dataset_index, dataset in enumerate(datasets):
        dataset_left = margin_left + dataset_width * dataset_index
        for variant_index, variant in enumerate(variants):
            center = dataset_left + variant_width * variant_index + variant_width / 2
            for lang_index, language in enumerate(languages):
                point = best.get((dataset, variant, language))
                if point is None:
                    continue
                x = center + (lang_index - 0.5) * (bar_width + 10)
                bar_height = plot_height * point.throughput / scale_max
                y = margin_top + plot_height - bar_height
                parts.append(
                    rect(
                        x - bar_width / 2,
                        y,
                        bar_width,
                        bar_height,
                        colors[language],
                        rx=5,
                    )
                )
                parts.append(text(f"{point.throughput:.2f}", x, y - 8, 12, "middle", TEXT))
                parts.append(text(f"{point.workers}w", x, margin_top + plot_height + 22, 11, "middle", MUTED))
            parts.append(
                text(
                    variant.replace("-", " "),
                    center,
                    margin_top + plot_height + 48,
                    12,
                    "middle",
                    TEXT,
                    bold=True,
                )
            )
        parts.append(
            text(
                dataset,
                dataset_left + dataset_width / 2,
                margin_top + plot_height + 82,
                17,
                "middle",
                TEXT,
                bold=True,
            )
        )

    parts.append(axis_label("Throughput, GiB/s", 20, margin_top + plot_height / 2, rotate=-90))
    parts.append(svg_footer())
    return "\n".join(parts)


def best_by_dataset_variant_language(points: list[Point]) -> dict[tuple[str, str, str], Point]:
    best = {}
    for point in points:
        key = (point.dataset, point.variant, point.language)
        current = best.get(key)
        if current is None or point.throughput > current.throughput:
            best[key] = point
    return best


def ordered_unique(values) -> list[str]:
    result = []
    seen = set()
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def nice_ceiling(value: float) -> float:
    if value <= 1:
        return 1
    if value <= 2:
        return 2
    if value <= 3:
        return 3
    if value <= 5:
        return 5
    return ((int(value) // 5) + 1) * 5


def x_for_worker(worker: int, workers: list[int], left: float, width: float) -> float:
    if len(workers) == 1:
        return left + width / 2
    idx = workers.index(worker)
    return left + width * idx / (len(workers) - 1)


def svg_header(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>text{font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}</style>',
    ]


def svg_footer() -> str:
    return "</svg>"


def title(value: str, x: float, y: float) -> str:
    return text(value, x, y, 24, "start", TEXT, bold=True)


def subtitle(value: str, x: float, y: float) -> str:
    return text(value, x, y, 14, "start", MUTED)


def legend(x: float, y: float) -> list[str]:
    return [
        rect(x, y - 11, 14, 14, RUST, rx=3),
        text("Rust", x + 22, y, 14, "start", TEXT),
        rect(x + 88, y - 11, 14, 14, GO, rx=3),
        text("Go", x + 110, y, 14, "start", TEXT),
    ]


def y_axis(left: float, top: float, width: float, height: float, scale_max: float) -> list[str]:
    parts = []
    for i in range(5):
        value = scale_max * i / 4
        y = top + height - height * i / 4
        parts.append(line(left, y, left + width, y, GRID, width=1))
        parts.append(text(f"{value:.1f}", left - 12, y + 4, 12, "end", MUTED))
    parts.append(line(left, top, left, top + height, "#94a3b8", width=1.2))
    parts.append(line(left, top + height, left + width, top + height, "#94a3b8", width=1.2))
    return parts


def x_axis(left: float, top: float, width: float, height: float, workers: list[int]) -> list[str]:
    parts = []
    for worker in workers:
        x = x_for_worker(worker, workers, left, width)
        parts.append(line(x, top + height, x, top + height + 6, "#94a3b8", width=1))
        parts.append(text(str(worker), x, top + height + 24, 12, "middle", MUTED))
    return parts


def text(value: str, x: float, y: float, size: int, anchor: str, color: str, bold: bool = False) -> str:
    weight = "700" if bold else "400"
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
        f'text-anchor="{anchor}" fill="{color}">{escape(value)}</text>'
    )


def axis_label(value: str, x: float, y: float, rotate: int | None = None) -> str:
    transform = f' transform="rotate({rotate} {x:.1f} {y:.1f})"' if rotate is not None else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="13" text-anchor="middle" '
        f'fill="{MUTED}"{transform}>{escape(value)}</text>'
    )


def rect(x: float, y: float, width: float, height: float, fill: str, rx: int = 0) -> str:
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" '
        f'rx="{rx}" fill="{fill}"/>'
    )


def line(x1: float, y1: float, x2: float, y2: float, stroke: str, width: float = 1) -> str:
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{stroke}" stroke-width="{width}"/>'
    )


def polyline(points: list[tuple[float, float]], stroke: str) -> str:
    value = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return f'<polyline points="{value}" fill="none" stroke="{stroke}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'


def circle(x: float, y: float, radius: float, fill: str) -> str:
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{fill}" stroke="#ffffff" stroke-width="2"/>'


if __name__ == "__main__":
    main()
