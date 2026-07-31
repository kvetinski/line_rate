import csv
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import summarize  # noqa: E402


V1_FIELDS = [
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


class SummarizeTests(unittest.TestCase):
    def write_v1(self, rows):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "measurements.csv"
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=V1_FIELDS)
            writer.writeheader()
            for index, overrides in enumerate(rows, start=1):
                row = {
                    "timestamp_utc": "2026-01-01T00:00:00Z",
                    "phase": "measurement",
                    "execution_index": index,
                    "cache_mode": "preloaded",
                    "language": "go",
                    "variant": "local-hashset",
                    "workers": 2,
                    "repetition": index,
                    "status": "ok",
                    "exit_code": 0,
                    "file_bytes": 1024 ** 3,
                    "expected_unique": 7,
                    "observed_unique": 7,
                    "correctness_passed": "true",
                    "duration_ns": 1_000_000_000,
                    "parse_collect_ns": 900_000_000,
                    "merge_count_ns": 100_000_000,
                    "throughput_gib_s": 1.0,
                    "peak_rss_kib": 10,
                    "minor_page_faults": 1,
                    "major_page_faults": 0,
                    "error": "",
                }
                row.update(overrides)
                writer.writerow(row)
        return path

    def test_failed_incorrect_and_warmup_fast_rows_cannot_influence_summary(self):
        path = self.write_v1(
            [
                {"duration_ns": 2_000_000_000},
                {"duration_ns": 1_000_000_000},
                {
                    "duration_ns": 1,
                    "status": "failed",
                    "correctness_passed": "false",
                },
                {
                    "duration_ns": 1,
                    "status": "correctness_failed",
                    "observed_unique": 999,
                    "correctness_passed": "false",
                },
                {"duration_ns": 1, "phase": "warmup"},
            ]
        )
        observations, excluded = summarize.read_observations(path)
        self.assertEqual(len(observations), 2)
        self.assertEqual(len(excluded), 3)
        group = summarize.summarize(observations)[0]
        self.assertEqual(group.samples, 2)
        self.assertAlmostEqual(group.median_throughput_gib_s, 0.75)
        self.assertAlmostEqual(group.mad_throughput_gib_s, 0.25)
        self.assertAlmostEqual(group.iqr_throughput_gib_s, 0.5)

    def test_legacy_reader_treats_misnamed_throughput_as_gib_and_ms_as_lossy(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "legacy.csv"
        path.write_text(
            "language,variant,workers,run,file_bytes,unique,duration_ms,throughput_gb_s\n"
            "rust,local-hashset,1,1,1073741824,5,2000,0.49\n",
            encoding="utf-8",
        )
        observations, excluded = summarize.read_observations(path)
        self.assertFalse(excluded)
        self.assertEqual(observations[0].duration_ns, 2_000_000_000)
        # Legacy ms are truncated, so retain the recorded value but interpret
        # its historically misnamed unit as GiB/s.
        self.assertEqual(observations[0].throughput_gib_s, 0.49)

    def test_legacy_zero_milliseconds_is_retained_as_truncated_precision(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "tutorial.csv"
        path.write_text(
            "language,variant,workers,run,file_bytes,unique,duration_ms,throughput_gb_s\n"
            "go,step01-naive,1,1,1024,5,0,0.01\n",
            encoding="utf-8",
        )

        observations, excluded = summarize.read_observations(path)

        self.assertFalse(excluded)
        self.assertEqual(observations[0].duration_ns, 0)

    def test_mixed_cache_modes_are_rejected(self):
        path = self.write_v1(
            [
                {"cache_mode": "preloaded"},
                {"cache_mode": "cold_dropped"},
            ]
        )
        observations, _ = summarize.read_observations(path)
        with self.assertRaisesRegex(SystemExit, "cache modes"):
            summarize.ensure_compatible_inputs(observations)


if __name__ == "__main__":
    unittest.main()
