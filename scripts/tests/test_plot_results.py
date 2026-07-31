from __future__ import annotations

import csv
import importlib.util
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "plot_results.py"
SPEC = importlib.util.spec_from_file_location("line_rate_plot_results", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"could not load {MODULE_PATH}")
plot_results = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = plot_results
SPEC.loader.exec_module(plot_results)


class PlotResultsReaderTests(unittest.TestCase):
    def write_csv(self, fieldnames, rows):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        path = Path(temporary_directory.name) / "measurements.csv"
        with path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_reads_legacy_csv_and_normalizes_units(self):
        path = self.write_csv(
            [
                "language",
                "variant",
                "workers",
                "unique",
                "duration_ms",
                "throughput_gb_s",
            ],
            [
                {
                    "language": "go",
                    "variant": "local-hashset",
                    "workers": "2",
                    "unique": "5",
                    "duration_ms": "17",
                    "throughput_gb_s": "1.25",
                }
            ],
        )

        points = plot_results.read_points(
            plot_results.DatasetInput("legacy", path), variant_filter=None
        )

        self.assertEqual(len(points), 1)
        self.assertEqual(points[0].duration_ns, 17_000_000)
        self.assertEqual(points[0].throughput, 1.25)

    def test_v1_reader_excludes_non_measurements_and_incorrect_rows(self):
        fieldnames = [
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
        ]

        def row(**overrides):
            value = {
                "timestamp_utc": "2026-07-31T12:00:00Z",
                "phase": "measurement",
                "execution_index": "1",
                "cache_mode": "preloaded",
                "language": "rust",
                "variant": "local-hashset",
                "workers": "4",
                "repetition": "1",
                "status": "ok",
                "exit_code": "0",
                "file_bytes": "1048576",
                "expected_unique": "5",
                "observed_unique": "5",
                "correctness_passed": "true",
                "duration_ns": "1234567",
                "parse_collect_ns": "1200000",
                "merge_count_ns": "34567",
                "throughput_gib_s": "2.5",
                "peak_rss_kib": "1024",
                "minor_page_faults": "3",
                "major_page_faults": "0",
                "error": "",
            }
            value.update(overrides)
            return value

        path = self.write_csv(
            fieldnames,
            [
                row(),
                row(status="failed"),
                row(status="skipped"),
                row(status="warmup"),
                row(status="correctness_failed"),
                row(status=""),
                row(exit_code="1"),
                row(phase=""),
                row(phase="warmup"),
                row(correctness_passed=""),
                row(correctness_passed="false"),
                row(expected_unique="6"),
            ],
        )

        points = plot_results.read_points(
            plot_results.DatasetInput("v1", path), variant_filter=None
        )

        self.assertEqual(len(points), 1)
        self.assertEqual(points[0].duration_ns, 1_234_567)
        self.assertEqual(points[0].throughput, 2.5)


class PlotResultsAggregationTests(unittest.TestCase):
    @staticmethod
    def point(throughput, workers=1, language="rust", variant="local-hashset"):
        return plot_results.Point(
            dataset="dataset",
            language=language,
            variant=variant,
            workers=workers,
            duration_ns=1,
            throughput=throughput,
            unique=5,
        )

    def test_summarizes_with_median_iqr_and_sample_count(self):
        summaries = plot_results.summarize_points(
            [
                self.point(1.0),
                self.point(2.0),
                self.point(3.0),
                self.point(100.0),
            ]
        )

        self.assertEqual(len(summaries), 1)
        summary = summaries[0]
        self.assertEqual(summary.median_throughput, 2.5)
        self.assertEqual(summary.q1_throughput, 1.5)
        self.assertEqual(summary.q3_throughput, 51.5)
        self.assertEqual(summary.sample_count, 4)

    def test_overview_selects_highest_median_not_highest_raw_row(self):
        summaries = plot_results.summarize_points(
            [
                self.point(1.0, workers=1),
                self.point(100.0, workers=1),
                self.point(1.0, workers=1),
                self.point(2.0, workers=2),
                self.point(2.0, workers=2),
                self.point(2.0, workers=2),
            ]
        )

        selected = plot_results.select_highest_median(
            summaries, ("dataset", "language")
        )

        self.assertEqual(selected[("dataset", "rust")].workers, 2)
        self.assertEqual(
            selected[("dataset", "rust")].median_throughput, 2.0
        )

    def test_rendering_is_deterministic_accessible_and_provenance_labeled(self):
        points = [
            self.point(1.0),
            self.point(2.0),
            self.point(3.0),
            self.point(0.8, language="go"),
            self.point(1.0, language="go"),
            self.point(1.2, language="go"),
        ]

        renderers = [
            plot_results.render_overview_throughput,
            plot_results.render_worker_scaling,
            plot_results.render_variant_overview_throughput,
        ]
        for renderer in renderers:
            first = renderer(points)
            second = renderer(points)
            self.assertEqual(first, second)
            self.assertIn("Historical Exploratory", first)
            self.assertIn(plot_results.HISTORICAL_EVIDENCE_LABEL, first)
            self.assertIn("n=3", first)
            self.assertIn('data-stat="iqr"', first)
            self.assertNotIn("best observed", first.lower())
            ET.fromstring(first)


if __name__ == "__main__":
    unittest.main()
