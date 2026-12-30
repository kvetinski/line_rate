"""Deterministic scaling panels for a v2 summary. No plotting dependencies."""

import math
from collections import defaultdict
from xml.sax.saxutils import escape

COLORS = {"go": "#007780", "rust": "#bf4819"}
METRICS = (
    ("throughput_gib_s", "Throughput", "GiB/s", 3),
    ("peak_rss_mib", "Peak RSS", "MiB", 2),
    ("cpu_percent", "Process CPU", "%", 1),
)


def _axis(groups, metric):
    high = max(g[metric]["q3"] for g in groups)
    low = min(g[metric]["q1"] for g in groups)
    # Keep zero on the rate axes. Resident input can dominate the RSS scale.
    span = max(high - low, 1.0)
    start = max(0, low - span * 0.15) if metric == "peak_rss_mib" else 0
    step = max(high - start, 0.001) / 4
    base = 10 ** math.floor(math.log10(step))
    step = next(m * base for m in (1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if m * base >= step)
    start = math.floor(start / step) * step
    return start, step, max(2, math.ceil((high - start) / step))


def _text(x, y, value, size=15, color="#425569", anchor="start", bold=False):
    weight = 700 if bold else 400
    return (
        f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" font-weight="{weight}" '
        f'fill="{color}" text-anchor="{anchor}">{escape(str(value))}</text>'
    )


def _marker(language, color, x, y):
    if language == "go":
        return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="{color}"/>'
    return f'<rect x="{x-5:.2f}" y="{y-5:.2f}" width="10" height="10" fill="{color}"/>'


def _panel(parts, groups, metric, title, unit, precision, top, width):
    workers = sorted({row["workers"] for row in groups})
    left, right = 106, width - 190
    start, step, ticks = _axis(groups, metric)
    bottom = top + 132

    def x(worker):
        if len(workers) == 1:
            return (left + right) / 2
        return left + (right - left) * workers.index(worker) / (len(workers) - 1)

    def y(value):
        return bottom - (value - start) * 132 / (ticks * step)

    suffix = "  ·  expanded scale" if start > 0 else ""
    parts.append(_text(32, top - 20, f"{title}  /  {unit}{suffix}", 17, "#152c44", bold=True))
    for tick in range(ticks + 1):
        value = start + tick * step
        yy = y(value)
        parts.append(f'<path d="M{left} {yy:.2f}H{right}" stroke="#dce4eb"/>')
        parts.append(_text(left - 16, yy + 5, f"{value:g}", anchor="end"))
    for worker in workers:
        parts.append(_text(x(worker), bottom + 23, worker, anchor="middle"))
    parts.append(_text(right + 32, top + 25, f"At {workers[-1]} worker" + ("s" if workers[-1] != 1 else "")))
    for index, (lang, color) in enumerate(COLORS.items()):
        series = sorted((g for g in groups if g["language"] == lang), key=lambda g: g["workers"])
        if not series:
            continue
        # A slight offset keeps both interquartile ranges visible at equal medians.
        offset = -4 if lang == "go" else 4
        points = [(x(g["workers"]) + offset, y(g[metric]["median"])) for g in series]
        coords = " ".join(f"{xx:.2f},{yy:.2f}" for xx, yy in points)
        parts.append(f'<polyline points="{coords}" stroke="{color}" stroke-width="2.8" fill="none"/>')
        for row, (xx, yy) in zip(series, points):
            stats = row[metric]
            a, b = y(stats["q3"]), y(stats["q1"])
            info = (
                f'{lang.title()}, {row["workers"]} workers, n={row["sample_count"]}, '
                f'{title} {stats["median"]:.{precision}f} {unit}, '
                f'Q1–Q3 {stats["q1"]:.{precision}f}–{stats["q3"]:.{precision}f}'
            )
            parts.append(f'<g><title>{info}</title>')
            if row["sample_count"] > 1:
                parts.append(
                    f'<path stroke="{color}" stroke-width="1.6" d="M{xx:.2f} {a:.2f}V{b:.2f}'
                    f'M{xx-5:.2f} {a:.2f}h10M{xx-5:.2f} {b:.2f}h10"/>'
                )
            parts.extend([_marker(lang, color, xx, yy), "</g>"])
        if series[-1]["workers"] == workers[-1]:
            mid = top + 58 + 32 * index
            value = series[-1][metric]["median"]
            parts.append(_marker(lang, color, right + 38, mid - 5))
            parts.append(_text(right + 52, mid, f"{value:.{precision}f}", 19, color, bold=True))


def render_scaling_svg(document):
    dataset = document["dataset"]
    size = dataset["size_bytes"]
    amount = f"{size / 2 ** 30:.3g} GiB" if size >= 2 ** 30 else f"{size / 2 ** 20:.3g} MiB"
    workload = f'{amount}   /   {dataset["expected_unique"]:,} unique IPs'
    panels = defaultdict(list)
    for group in document["groups"]:
        panels[group["cache_mode"], group["variant"]].append(group)
    max_workers = max((len({r["workers"] for r in rows}) for rows in panels.values()), default=0)
    width = max(960, 300 + max_workers * 60)
    height = 108 + 670 * len(panels)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc" '
        'font-family="DejaVu Sans, sans-serif">',
        '<title id="title">Worker scaling by language</title>',
        '<desc id="desc">Median throughput, peak resident memory and process CPU by worker count. '
        'Whiskers span Q1 to Q3. One logical CPU equals 100%.</desc>',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        _text(32, 40, "Worker scaling", 26, "#152c44", bold=True),
        _text(32, 69, "Medians with Q1–Q3 whiskers   ·   100% CPU = one logical CPU"),
    ]
    for i, (lang, color) in enumerate(COLORS.items()):
        if any(g["language"] == lang for g in document["groups"]):
            pos = width - 200 + 90 * i
            parts.append(_marker(lang, color, pos, 40))
            parts.append(_text(pos + 14, 46, lang.title(), 17, color, bold=True))
    for i, ((cache, variant), groups) in enumerate(sorted(panels.items())):
        top = 90 + i * 670
        counts = sorted({g["sample_count"] for g in groups})
        sample = str(counts[0]) if len(counts) == 1 else f"{counts[0]}–{counts[-1]}"
        parts.append(f'<rect width="{width}" y="{top}" height="38" fill="#f0f5f8"/>')
        parts.append(_text(32, top + 25, f"{variant}   /   {cache}   /   n = {sample} per point", bold=True))
        parts.append(_text(width - 32, top + 25, workload, anchor="end"))
        for j, metric in enumerate(METRICS):
            _panel(parts, groups, *metric, top + 90 + j * 205, width)
    label = "Verified published" if document["classification"] == "verified_published" else "Local exploratory"
    parts.append(_text(32, height - 10, label, 13))
    parts.append(_text(width - 32, height - 10, "Worker count on horizontal axis", 13, anchor="end"))
    return "\n".join(parts + ["</svg>", ""])
