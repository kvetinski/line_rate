#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape


RUST = "#1f77b4"
GO = "#d95f02"
GRID = "#d9dee7"
TEXT = "#1f2937"
MUTED = "#64748b"
WHISKER = "#111827"
HISTORICAL_EVIDENCE_LABEL = (
    "Historical exploratory evidence with incomplete environment provenance."
)
BASE_REQUIRED_COLUMNS = {
    "language",
    "variant",
    "workers",
}
THROUGHPUT_COLUMNS = ("throughput_gib_s", "throughput_gb_s")
DURATION_COLUMNS = ("duration_ns", "duration_ms")
UNIQUE_COLUMNS = ("observed_unique", "unique")


@dataclass(frozen=True)
class DatasetInput:
    label: str
    path: Path


@dataclass(frozen=True)
class Point:
    dataset: str
    language: str
    variant: str
    workers: int
    duration_ns: int
    throughput: float
    unique: int


@dataclass(frozen=True)
class SummaryPoint:
    dataset: str
    language: str
    variant: str
    workers: int
    median_throughput: float
    q1_throughput: float
    q3_throughput: float
    sample_count: int
    unique: int


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate SVG charts for LineRate benchmark CSVs."
    )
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
    parser.add_argument(
        "--out-dir",
        default="results/charts",
        help="directory for generated SVG charts",
    )
    args = parser.parse_args()

    datasets = parse_datasets(args.dataset, "--dataset")
    points = []
    for dataset in datasets:
        points.extend(read_points(dataset, variant_filter="local-hashset"))

    if not points:
        raise SystemExit(
            "no local-hashset benchmark rows found in --dataset CSV input(s)"
        )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    overview_svg = render_overview_throughput(points)
    scaling_svg = render_worker_scaling(points)

    (out_dir / "local_hashset_median_throughput.svg").write_text(
        overview_svg, encoding="utf-8"
    )
    (out_dir / "local_hashset_worker_scaling.svg").write_text(
        scaling_svg, encoding="utf-8"
    )

    if args.variant_dataset:
        variant_points = []
        for dataset in parse_datasets(args.variant_dataset, "--variant-dataset"):
            variant_points.extend(read_points(dataset, variant_filter=None))
        if variant_points:
            variant_svg = render_variant_overview_throughput(variant_points)
            (out_dir / "highcard_variant_median_throughput.svg").write_text(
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
            if not is_measured_success(row):
                continue
            if variant_filter is not None and row.get("variant") != variant_filter:
                continue
            try:
                unique = read_unique(row)
                if expected_unique_mismatch(row, unique):
                    continue
                points.append(
                    Point(
                        dataset=dataset.label,
                        language=row["language"],
                        variant=row["variant"],
                        workers=int(row["workers"]),
                        duration_ns=read_duration_ns(row),
                        throughput=read_throughput(row),
                        unique=unique,
                    )
                )
            except (KeyError, ValueError) as exc:
                raise SystemExit(
                    f"invalid numeric value in {dataset.path} row {row_number}: {exc}"
                ) from exc
    return points


def require_csv(path: Path) -> None:
    if not path.exists():
        raise SystemExit(
            f"missing benchmark CSV: {path}\n"
            "Run make charts from the repository root or override RESULT_*_CSV "
            "to an existing file."
        )
    if not path.is_file():
        raise SystemExit(f"benchmark CSV path is not a file: {path}")


def validate_header(path: Path, fieldnames: list[str] | None) -> None:
    if fieldnames is None:
        raise SystemExit(f"benchmark CSV is empty or missing a header row: {path}")
    missing = sorted(BASE_REQUIRED_COLUMNS.difference(fieldnames))
    if missing:
        raise SystemExit(
            f"benchmark CSV {path} is missing required column(s): {', '.join(missing)}"
        )
    if not any(column in fieldnames for column in THROUGHPUT_COLUMNS):
        raise SystemExit(
            f"benchmark CSV {path} must include one of: "
            f"{', '.join(THROUGHPUT_COLUMNS)}"
        )
    if not any(column in fieldnames for column in DURATION_COLUMNS):
        raise SystemExit(
            f"benchmark CSV {path} must include one of: {', '.join(DURATION_COLUMNS)}"
        )
    if not any(column in fieldnames for column in UNIQUE_COLUMNS):
        raise SystemExit(
            f"benchmark CSV {path} must include one of: {', '.join(UNIQUE_COLUMNS)}"
        )


def normalized_value(value: str | None) -> str:
    return (value or "").strip().lower().replace("_", "-")


def is_truthy(value: str | None) -> bool:
    return normalized_value(value) in {"1", "true", "yes", "y"}


def is_falsey(value: str | None) -> bool:
    return normalized_value(value) in {"0", "false", "no", "n", "failed", "mismatch"}


def is_measured_success(row: dict[str, str]) -> bool:
    # Historical CSVs have no status column; their rows are retained for the
    # backward-compatible exploratory charts. Versioned evidence must opt in
    # with a successful status and must not be a warm-up observation.
    status = normalized_value(row.get("status"))
    if "status" in row and not status:
        return False
    if status and status not in {"ok", "success", "passed", "complete", "completed"}:
        return False
    exit_code = (row.get("exit_code") or "").strip()
    if exit_code and exit_code != "0":
        return False

    if "phase" in row and normalized_value(row.get("phase")) not in {
        "measurement",
        "measured",
    }:
        return False
    for key in ("run_kind", "measurement_kind"):
        if normalized_value(row.get(key)) in {"warmup", "warm-up"}:
            return False
    for key in ("warmup", "is_warmup"):
        if is_truthy(row.get(key)):
            return False

    correctness_status = normalized_value(row.get("correctness_status"))
    if correctness_status and correctness_status not in {
        "ok",
        "pass",
        "passed",
        "match",
        "matched",
    }:
        return False
    for key in (
        "correct",
        "count_matches_expected",
        "unique_matches_expected",
    ):
        if is_falsey(row.get(key)):
            return False
    if "correctness_passed" in row and not is_truthy(
        row.get("correctness_passed")
    ):
        return False
    return True


def expected_unique_mismatch(row: dict[str, str], actual_unique: int) -> bool:
    for key in ("expected_unique", "expected_unique_count", "validator_unique"):
        value = (row.get(key) or "").strip()
        if value:
            return int(value) != actual_unique
    return False


def read_throughput(row: dict[str, str]) -> float:
    for column in THROUGHPUT_COLUMNS:
        value = (row.get(column) or "").strip()
        if value:
            return float(value)
    raise ValueError("missing throughput value")


def read_unique(row: dict[str, str]) -> int:
    for column in UNIQUE_COLUMNS:
        value = (row.get(column) or "").strip()
        if value:
            return int(value)
    raise ValueError("missing observed unique value")


def read_duration_ns(row: dict[str, str]) -> int:
    value = (row.get("duration_ns") or "").strip()
    if value:
        return int(value)
    value = (row.get("duration_ms") or "").strip()
    if value:
        return int(value) * 1_000_000
    raise ValueError("missing duration value")


def summarize_points(points: list[Point]) -> list[SummaryPoint]:
    groups: dict[tuple[str, str, str, int], list[Point]] = defaultdict(list)
    for point in points:
        groups[
            (point.dataset, point.language, point.variant, point.workers)
        ].append(point)

    summaries = []
    for (dataset, language, variant, workers), group in sorted(groups.items()):
        throughputs = sorted(point.throughput for point in group)
        unique_values = {point.unique for point in group}
        if len(unique_values) != 1:
            raise ValueError(
                "successful rows disagree on unique count for "
                f"{dataset}/{language}/{variant}/workers={workers}"
            )
        q1, q3 = quartile_hinges(throughputs)
        summaries.append(
            SummaryPoint(
                dataset=dataset,
                language=language,
                variant=variant,
                workers=workers,
                median_throughput=statistics.median(throughputs),
                q1_throughput=q1,
                q3_throughput=q3,
                sample_count=len(throughputs),
                unique=next(iter(unique_values)),
            )
        )
    return summaries


def quartile_hinges(sorted_values: list[float]) -> tuple[float, float]:
    """Return Tukey-style Q1/Q3, excluding the median when n is odd."""
    if not sorted_values:
        raise ValueError("cannot calculate quartiles for an empty sample")
    if len(sorted_values) == 1:
        return sorted_values[0], sorted_values[0]
    midpoint = len(sorted_values) // 2
    lower = sorted_values[:midpoint]
    upper = sorted_values[(len(sorted_values) + 1) // 2 :]
    return statistics.median(lower), statistics.median(upper)


def select_highest_median(
    summaries: list[SummaryPoint],
    key_fields: tuple[str, ...],
) -> dict[tuple[str, ...], SummaryPoint]:
    selected = {}
    for summary in summaries:
        key = tuple(str(getattr(summary, field)) for field in key_fields)
        current = selected.get(key)
        if current is None:
            selected[key] = summary
            continue
        if summary.median_throughput > current.median_throughput:
            selected[key] = summary
        elif (
            summary.median_throughput == current.median_throughput
            and summary.workers < current.workers
        ):
            # A deterministic, conservative tie-breaker: prefer fewer workers.
            selected[key] = summary
    return selected


def summaries_by_worker(
    summaries: list[SummaryPoint],
) -> dict[tuple[str, str, int], SummaryPoint]:
    return {
        (summary.dataset, summary.language, summary.workers): summary
        for summary in summaries
    }


def render_overview_throughput(points: list[Point]) -> str:
    summaries = summarize_points(points)
    datasets = ordered_unique(point.dataset for point in summaries)
    selected = select_highest_median(summaries, ("dataset", "language"))
    max_value = max(point.q3_throughput for point in selected.values())

    width = 980
    height = 560
    margin_left = 82
    margin_right = 42
    margin_top = 92
    margin_bottom = 88
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    scale_max = nice_ceiling(max_value)

    accessible_title = (
        HISTORICAL_EVIDENCE_LABEL + " Local-hashset throughput."
    )
    accessible_description = (
        HISTORICAL_EVIDENCE_LABEL + " Each bar is the worker configuration "
        "with the highest median throughput. Bar titles report workers, median, "
        "interquartile range, and sample count n."
    )
    parts = svg_header(
        width,
        height,
        "historical-local-hashset-overview",
        accessible_title,
        accessible_description,
    )
    parts.append(title("Historical Exploratory Local-Hashset Throughput", 34, 42))
    parts.append(
        subtitle(
            HISTORICAL_EVIDENCE_LABEL,
            34,
            66,
        )
    )
    parts.extend(legend(width - 205, 34))
    parts.extend(y_axis(margin_left, margin_top, plot_width, plot_height, scale_max))

    group_width = plot_width / len(datasets)
    bar_width = min(72, group_width * 0.24)
    colors = {"rust": RUST, "go": GO}
    languages = ["rust", "go"]

    for dataset_index, dataset in enumerate(datasets):
        center = margin_left + group_width * dataset_index + group_width / 2
        for lang_index, language in enumerate(languages):
            point = selected.get((dataset, language))
            if point is None:
                continue
            x = center + (lang_index - 0.5) * (bar_width + 18)
            bar_height = plot_height * point.median_throughput / scale_max
            y = margin_top + plot_height - bar_height
            bar_parts = [
                rect(
                    x - bar_width / 2,
                    y,
                    bar_width,
                    bar_height,
                    colors[language],
                    rx=5,
                )
            ]
            if point.sample_count > 1:
                bar_parts.extend(
                    variability_whisker(
                        point,
                        x,
                        margin_top,
                        plot_height,
                        scale_max,
                        bar_width,
                    )
                )
            bar_parts.append(
                bar_value_label(
                    f"{point.median_throughput:.2f}", x, y, bar_height
                )
            )
            parts.append(
                accessible_bar_group(point, dataset, language, bar_parts)
            )
            parts.append(
                text(
                    f"w{point.workers} · n={point.sample_count}",
                    x,
                    margin_top + plot_height + 25,
                    12,
                    "middle",
                    MUTED,
                )
            )

        parts.append(
            text(
                dataset,
                center,
                margin_top + plot_height + 52,
                17,
                "middle",
                TEXT,
                bold=True,
            )
        )

    parts.append(
        axis_label(
            "Throughput, GiB/s",
            20,
            margin_top + plot_height / 2,
            rotate=-90,
        )
    )
    parts.append(svg_footer())
    return "\n".join(parts)


def render_worker_scaling(points: list[Point]) -> str:
    summaries = summarize_points(points)
    datasets = ordered_unique(point.dataset for point in summaries)
    by_key = summaries_by_worker(summaries)
    workers = sorted({point.workers for point in summaries})
    max_value = max(point.q3_throughput for point in by_key.values())

    width = 1080
    panel_height = 390
    panel_gap = 32
    height = (
        106
        + panel_height * len(datasets)
        + panel_gap * max(0, len(datasets) - 1)
        + 40
    )
    margin_left = 82
    margin_right = 42
    margin_top = 106
    margin_bottom = 78
    plot_width = width - margin_left - margin_right
    plot_height = panel_height - margin_bottom
    scale_max = nice_ceiling(max_value)

    accessible_title = (
        HISTORICAL_EVIDENCE_LABEL + " Local-hashset worker scaling."
    )
    accessible_description = (
        HISTORICAL_EVIDENCE_LABEL + " Bars show median throughput for each "
        "worker configuration. Bar titles report median, interquartile range, "
        "and sample count n."
    )
    parts = svg_header(
        width,
        height,
        "historical-worker-scaling",
        accessible_title,
        accessible_description,
    )
    parts.append(title("Historical Exploratory Worker Scaling", 34, 42))
    parts.append(
        subtitle(
            HISTORICAL_EVIDENCE_LABEL,
            34,
            66,
        )
    )
    parts.extend(legend(width - 205, 34))

    colors = {"rust": RUST, "go": GO}
    languages = ["rust", "go"]
    group_width = plot_width / len(workers)
    bar_gap = 7
    bar_width = min(38, group_width * 0.24)

    for dataset_index, dataset in enumerate(datasets):
        top = margin_top + dataset_index * (panel_height + panel_gap)
        parts.append(text(dataset, margin_left, top - 24, 18, "start", TEXT, bold=True))
        parts.extend(y_axis(margin_left, top, plot_width, plot_height, scale_max))

        for worker_index, worker in enumerate(workers):
            center = margin_left + group_width * worker_index + group_width / 2
            parts.append(
                line(
                    center,
                    top + plot_height,
                    center,
                    top + plot_height + 6,
                    "#94a3b8",
                    width=1,
                )
            )
            parts.append(
                text(
                    str(worker),
                    center,
                    top + plot_height + 24,
                    12,
                    "middle",
                    MUTED,
                )
            )
            for lang_index, language in enumerate(languages):
                point = by_key.get((dataset, language, worker))
                if point is None:
                    continue
                x = center + (lang_index - 0.5) * (bar_width + bar_gap)
                bar_height = plot_height * point.median_throughput / scale_max
                y = top + plot_height - bar_height
                bar_parts = [
                    rect(
                        x - bar_width / 2,
                        y,
                        bar_width,
                        bar_height,
                        colors[language],
                        rx=4,
                    )
                ]
                if point.sample_count > 1:
                    bar_parts.extend(
                        variability_whisker(
                            point,
                            x,
                            top,
                            plot_height,
                            scale_max,
                            bar_width,
                        )
                    )
                bar_parts.append(
                    bar_value_label(
                        f"{point.median_throughput:.2f}",
                        x,
                        y,
                        bar_height,
                        size=10,
                    )
                )
                parts.append(
                    accessible_bar_group(point, dataset, language, bar_parts)
                )

    parts.append(axis_label("Workers", width / 2, height - 20))
    parts.append(
        axis_label(
            "Throughput, GiB/s",
            20,
            margin_top + (height - margin_top) / 2,
            rotate=-90,
        )
    )
    parts.append(svg_footer())
    return "\n".join(parts)


def render_variant_overview_throughput(points: list[Point]) -> str:
    summaries = summarize_points(points)
    datasets = ordered_unique(point.dataset for point in summaries)
    variants = ordered_unique(point.variant for point in summaries)
    selected = select_highest_median(
        summaries, ("dataset", "variant", "language")
    )
    max_value = max(point.q3_throughput for point in selected.values())

    width = 1120
    height = 600
    margin_left = 82
    margin_right = 42
    margin_top = 96
    margin_bottom = 116
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    scale_max = nice_ceiling(max_value)

    accessible_title = (
        HISTORICAL_EVIDENCE_LABEL + " High-cardinality variant comparison."
    )
    accessible_description = (
        HISTORICAL_EVIDENCE_LABEL + " Each bar is the worker configuration "
        "with the highest median throughput for a variant. Bar titles report "
        "workers, median, interquartile range, and sample count n."
    )
    parts = svg_header(
        width,
        height,
        "historical-high-cardinality-variants",
        accessible_title,
        accessible_description,
    )
    parts.append(
        title("Historical Exploratory High-Cardinality Variants", 34, 42)
    )
    parts.append(
        subtitle(
            HISTORICAL_EVIDENCE_LABEL,
            34,
            66,
        )
    )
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
                point = selected.get((dataset, variant, language))
                if point is None:
                    continue
                x = center + (lang_index - 0.5) * (bar_width + 10)
                bar_height = plot_height * point.median_throughput / scale_max
                y = margin_top + plot_height - bar_height
                bar_parts = [
                    rect(
                        x - bar_width / 2,
                        y,
                        bar_width,
                        bar_height,
                        colors[language],
                        rx=5,
                    )
                ]
                if point.sample_count > 1:
                    bar_parts.extend(
                        variability_whisker(
                            point,
                            x,
                            margin_top,
                            plot_height,
                            scale_max,
                            bar_width,
                        )
                    )
                bar_parts.append(
                    bar_value_label(
                        f"{point.median_throughput:.2f}",
                        x,
                        y,
                        bar_height,
                        size=10,
                    )
                )
                parts.append(
                    accessible_bar_group(point, dataset, language, bar_parts)
                )
                parts.append(
                    text(
                        f"w{point.workers} · n={point.sample_count}",
                        x,
                        margin_top + plot_height + 22,
                        10,
                        "middle",
                        MUTED,
                    )
                )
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

    parts.append(
        axis_label(
            "Throughput, GiB/s",
            20,
            margin_top + plot_height / 2,
            rotate=-90,
        )
    )
    parts.append(svg_footer())
    return "\n".join(parts)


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


def svg_header(
    width: int,
    height: int,
    identifier: str,
    accessible_title: str,
    accessible_description: str,
) -> list[str]:
    title_id = f"{identifier}-title"
    description_id = f"{identifier}-description"
    return [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
            f'aria-labelledby="{title_id} {description_id}">'
        ),
        f'<title id="{title_id}">{escape(accessible_title)}</title>',
        (
            f'<desc id="{description_id}">'
            f"{escape(accessible_description)}</desc>"
        ),
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        (
            "<style>text{font-family:Inter,ui-sans-serif,system-ui,-apple-system,"
            'BlinkMacSystemFont,"Segoe UI",sans-serif}</style>'
        ),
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


def accessible_bar_group(
    point: SummaryPoint,
    dataset: str,
    language: str,
    parts: list[str],
) -> str:
    description = (
        f"{dataset}, {language}, {point.variant}, workers={point.workers}: "
        f"median {point.median_throughput:.4f} GiB/s, "
        f"IQR {point.q1_throughput:.4f}–{point.q3_throughput:.4f} GiB/s, "
        f"n={point.sample_count}"
    )
    return "\n".join(
        [
            '<g role="img">',
            f"<title>{escape(description)}</title>",
            *parts,
            "</g>",
        ]
    )


def variability_whisker(
    point: SummaryPoint,
    x: float,
    plot_top: float,
    plot_height: float,
    scale_max: float,
    bar_width: float,
) -> list[str]:
    q1_y = plot_top + plot_height - (
        plot_height * point.q1_throughput / scale_max
    )
    q3_y = plot_top + plot_height - (
        plot_height * point.q3_throughput / scale_max
    )
    cap_half_width = max(4.0, bar_width * 0.34)
    return [
        line(x, q3_y, x, q1_y, WHISKER, width=1.5, data_stat="iqr"),
        line(
            x - cap_half_width,
            q3_y,
            x + cap_half_width,
            q3_y,
            WHISKER,
            width=1.5,
            data_stat="iqr-q3",
        ),
        line(
            x - cap_half_width,
            q1_y,
            x + cap_half_width,
            q1_y,
            WHISKER,
            width=1.5,
            data_stat="iqr-q1",
        ),
    ]


def y_axis(
    left: float,
    top: float,
    width: float,
    height: float,
    scale_max: float,
) -> list[str]:
    parts = []
    for i in range(5):
        value = scale_max * i / 4
        y = top + height - height * i / 4
        parts.append(line(left, y, left + width, y, GRID, width=1))
        parts.append(text(f"{value:.1f}", left - 12, y + 4, 12, "end", MUTED))
    parts.append(line(left, top, left, top + height, "#94a3b8", width=1.2))
    parts.append(
        line(
            left,
            top + height,
            left + width,
            top + height,
            "#94a3b8",
            width=1.2,
        )
    )
    return parts


def text(
    value: str,
    x: float,
    y: float,
    size: int,
    anchor: str,
    color: str,
    bold: bool = False,
) -> str:
    weight = "700" if bold else "400"
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
        f'text-anchor="{anchor}" fill="{color}">{escape(value)}</text>'
    )


def bar_value_label(
    value: str,
    x: float,
    y: float,
    bar_height: float,
    size: int = 11,
) -> str:
    label_y = y + bar_height / 2
    fitted_size = fitted_label_size(value, bar_height, preferred=size)
    return (
        f'<text x="{x:.1f}" y="{label_y:.1f}" font-size="{fitted_size}" '
        'font-weight="700" '
        f'text-anchor="middle" dominant-baseline="middle" fill="#111827" '
        f'transform="rotate(-90 {x:.1f} {label_y:.1f})">{escape(value)}</text>'
    )


def fitted_label_size(value: str, bar_height: float, preferred: int) -> int:
    if not value:
        return preferred
    estimated_width_per_px = 0.58 * len(value)
    if estimated_width_per_px <= 0:
        return preferred
    max_size = int(max(6, (bar_height - 6) / estimated_width_per_px))
    return max(6, min(preferred, max_size))


def axis_label(value: str, x: float, y: float, rotate: int | None = None) -> str:
    transform = (
        f' transform="rotate({rotate} {x:.1f} {y:.1f})"'
        if rotate is not None
        else ""
    )
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="13" text-anchor="middle" '
        f'fill="{MUTED}"{transform}>{escape(value)}</text>'
    )


def rect(
    x: float,
    y: float,
    width: float,
    height: float,
    fill: str,
    rx: int = 0,
) -> str:
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" '
        f'rx="{rx}" fill="{fill}"/>'
    )


def line(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    stroke: str,
    width: float = 1,
    data_stat: str | None = None,
) -> str:
    data_attribute = (
        f' data-stat="{escape(data_stat)}"' if data_stat is not None else ""
    )
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{stroke}" stroke-width="{width}"{data_attribute}/>'
    )


if __name__ == "__main__":
    main()
