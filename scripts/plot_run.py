#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


WIDTH = 980
HEIGHT = 520
MARGIN_LEFT = 82
MARGIN_RIGHT = 36
MARGIN_TOP = 78
MARGIN_BOTTOM = 110
TEXT = "#1f2937"
MUTED = "#64748b"
GRID = "#e5e7eb"
COLORS = {
    "rust": "#1f77b4",
    "go": "#d95f02",
}


@dataclass(frozen=True)
class Point:
    language: str
    variant: str
    workers: int
    throughput: float


@dataclass(frozen=True)
class ChartPoint:
    language: str
    variant: str
    workers: int
    throughput: float


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a chart for one LineRate run CSV.")
    parser.add_argument("csv_path")
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    csv_path = Path(args.csv_path)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    points = read_points(csv_path)
    if not points:
        raise SystemExit(f"no successful rows found in {csv_path}")

    out_path = out_dir / "throughput.svg"
    out_path.write_text(render_chart(points), encoding="utf-8")
    print(out_path)


def read_points(path: Path) -> list[Point]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        points = []
        for row in reader:
            if (row.get("status") or "ok") != "ok":
                continue
            points.append(
                Point(
                    language=row["language"],
                    variant=row["variant"],
                    workers=int(row["workers"]),
                    throughput=float(row["throughput_gb_s"]),
                )
            )
        return points


def render_chart(points: list[Point]) -> str:
    chart_points = aggregate_points(points)
    max_y = max(point.throughput for point in chart_points)
    if max_y <= 0:
        max_y = 1.0
    max_y *= 1.15

    plot_width = WIDTH - MARGIN_LEFT - MARGIN_RIGHT
    plot_height = HEIGHT - MARGIN_TOP - MARGIN_BOTTOM
    variants = ordered_unique(point.variant for point in chart_points)
    languages = ["rust", "go"]
    by_key = {
        (point.variant, point.workers, point.language): point
        for point in chart_points
    }
    variant_width = plot_width / len(variants)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        text("Run Throughput", MARGIN_LEFT, 38, 24, "start", TEXT, bold=True),
        text("Median throughput per method, worker count, and language.", MARGIN_LEFT, 62, 13, "start", MUTED),
        *legend(WIDTH - 205, 38),
    ]

    for i in range(5):
        value = max_y * i / 4
        y = MARGIN_TOP + plot_height - (value / max_y) * plot_height
        parts.append(line(MARGIN_LEFT, y, WIDTH - MARGIN_RIGHT, y, GRID))
        parts.append(text(f"{value:.2f}", MARGIN_LEFT - 12, y + 4, 12, "end", MUTED))

    parts.append(line(MARGIN_LEFT, MARGIN_TOP, MARGIN_LEFT, MARGIN_TOP + plot_height, "#94a3b8"))
    parts.append(line(MARGIN_LEFT, MARGIN_TOP + plot_height, WIDTH - MARGIN_RIGHT, MARGIN_TOP + plot_height, "#94a3b8"))

    for variant_index, variant in enumerate(variants):
        variant_left = MARGIN_LEFT + variant_width * variant_index
        workers = sorted({point.workers for point in chart_points if point.variant == variant})
        group_width = variant_width / len(workers)
        bar_gap = 5
        bar_width = min(34, group_width * 0.28)

        for worker_index, worker in enumerate(workers):
            center = variant_left + group_width * worker_index + group_width / 2
            parts.append(line(center, MARGIN_TOP + plot_height, center, MARGIN_TOP + plot_height + 6, "#94a3b8"))
            parts.append(text(str(worker), center, MARGIN_TOP + plot_height + 24, 11, "middle", MUTED))
            for lang_index, language in enumerate(languages):
                point = by_key.get((variant, worker, language))
                if point is None:
                    continue
                x = center + (lang_index - 0.5) * (bar_width + bar_gap)
                bar_height = (point.throughput / max_y) * plot_height
                y = MARGIN_TOP + plot_height - bar_height
                color = COLORS.get(point.language, "#6366f1")
                parts.append(
                    f'<rect x="{x - bar_width / 2:.1f}" y="{y:.1f}" width="{bar_width:.1f}" '
                    f'height="{bar_height:.1f}" rx="4" fill="{color}"/>'
                )
                parts.append(bar_value_label(format_bar_value(point.throughput), x, y, bar_height))

        parts.append(
            text(
                variant.replace("-", " "),
                variant_left + variant_width / 2,
                MARGIN_TOP + plot_height + 54,
                12,
                "middle",
                TEXT,
                bold=True,
            )
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def aggregate_points(points: list[Point]) -> list[ChartPoint]:
    grouped: dict[tuple[str, int, str], list[float]] = defaultdict(list)
    for point in points:
        grouped[(point.variant, point.workers, point.language)].append(point.throughput)

    order = {"rust": 0, "go": 1}
    result = []
    for (variant, workers, language), values in grouped.items():
        result.append(
            ChartPoint(
                language=language,
                variant=variant,
                workers=workers,
                throughput=statistics.median(values),
            )
        )

    return sorted(result, key=lambda point: (point.variant, point.workers, order.get(point.language, 99)))


def ordered_unique(values) -> list[str]:
    result = []
    seen = set()
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def legend(x: float, y: float) -> list[str]:
    return [
        f'<rect x="{x:.1f}" y="{y - 11:.1f}" width="14" height="14" rx="3" fill="{COLORS["rust"]}"/>',
        text("Rust", x + 22, y, 14, "start", TEXT),
        f'<rect x="{x + 88:.1f}" y="{y - 11:.1f}" width="14" height="14" rx="3" fill="{COLORS["go"]}"/>',
        text("Go", x + 110, y, 14, "start", TEXT),
    ]


def text(value: str, x: float, y: float, size: int, anchor: str, fill: str, bold: bool = False) -> str:
    weight = "700" if bold else "400"
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
        f'text-anchor="{anchor}" fill="{fill}" font-family="Inter, ui-sans-serif, system-ui, sans-serif">'
        f"{escape(value)}</text>"
    )


def bar_value_label(value: str, x: float, y: float, bar_height: float) -> str:
    label_y = y + bar_height / 2
    size = fitted_label_size(value, bar_height, preferred=10)
    return (
        f'<text x="{x:.1f}" y="{label_y:.1f}" font-size="{size}" font-weight="700" '
        f'text-anchor="middle" dominant-baseline="middle" fill="#111827" '
        f'transform="rotate(-90 {x:.1f} {label_y:.1f})">{escape(value)}</text>'
    )


def format_bar_value(value: float) -> str:
    if value < 0.01:
        return "0"
    if value < 10:
        return f"{value:.2f}"
    return f"{value:.1f}"


def fitted_label_size(value: str, bar_height: float, preferred: int) -> int:
    if not value:
        return preferred
    estimated_width_per_px = 0.58 * len(value)
    if estimated_width_per_px <= 0:
        return preferred
    max_size = int(max(6, (bar_height - 6) / estimated_width_per_px))
    return max(6, min(preferred, max_size))


def line(x1: float, y1: float, x2: float, y2: float, stroke: str) -> str:
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="1"/>'


def escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


if __name__ == "__main__":
    main()
