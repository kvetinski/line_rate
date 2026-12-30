import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


SCRIPTS = Path(__file__).resolve().parent.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import run_benchmarks  # noqa: E402


class RunBenchmarksTests(unittest.TestCase):
    def test_validator_output_is_typed(self):
        value = run_benchmarks.parse_validator_output(
            "file=/tmp/input.txt\nlines=19\nunique=7\nsha256={}\nstatus=ok\n".format(
                "a" * 64
            )
        )
        self.assertEqual(
            value,
            {
                "file": "/tmp/input.txt",
                "lines": 19,
                "sha256": "a" * 64,
                "unique": 7,
            },
        )

    def test_validator_output_rejects_missing_or_invalid_counts(self):
        with self.assertRaisesRegex(ValueError, "integer lines and unique"):
            run_benchmarks.parse_validator_output("file=/tmp/input.txt\nunique=no\n")

    def test_plan_is_deterministic_balanced_and_filters_streaming_workers(self):
        arguments = (
            ["go", "rust"],
            ["local-hashset", "streaming-hashset"],
            [1, 2],
            1,
            3,
            12345,
        )
        first = run_benchmarks.build_plan(*arguments)
        second = run_benchmarks.build_plan(*arguments)
        self.assertEqual(first, second)

        self.assertTrue(
            all(
                variant != "streaming-hashset" or workers == 1
                for _, _, _, variant, workers in first
            )
        )
        counts = Counter(
            (phase, language, variant, workers)
            for phase, _, language, variant, workers in first
        )
        for key, count in counts.items():
            self.assertEqual(count, 1 if key[0] == "warmup" else 3)

        measurement_orders = [
            [
                (language, variant, workers)
                for phase, current, language, variant, workers in first
                if phase == "measurement" and current == repetition
            ]
            for repetition in (1, 2, 3)
        ]
        self.assertEqual(
            {frozenset(order) for order in measurement_orders},
            {frozenset(measurement_orders[0])},
        )
        self.assertGreater(len(set(tuple(order) for order in measurement_orders)), 1)

    def test_two_configuration_plan_alternates_first_position(self):
        plan = run_benchmarks.build_plan(
            ["go", "rust"], ["local-hashset"], [1], 1, 5, 7
        )
        orders = [
            [
                language
                for phase, current, language, _, _ in plan
                if phase == "measurement" and current == repetition
            ]
            for repetition in range(1, 6)
        ]
        self.assertEqual(len(set(tuple(order) for order in orders)), 2)
        first_positions = Counter(order[0] for order in orders)
        self.assertLessEqual(
            max(first_positions.values()) - min(first_positions.values()), 1
        )

    def test_streaming_configuration_always_uses_one_worker(self):
        configurations = run_benchmarks.benchmark_configurations(
            ["go", "rust"], ["streaming-hashset"], [8, 16]
        )
        self.assertEqual(
            configurations,
            [
                ("go", "streaming-hashset", 1),
                ("rust", "streaming-hashset", 1),
            ],
        )

    def test_run_id_rejects_path_traversal_before_path_construction(self):
        for value in ("../outside", "x/../../outside", ".hidden", "white space"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    run_benchmarks.validate_run_id(value)
        run_benchmarks.validate_run_id("20260731T120000Z-local_run-01")

    def test_build_manifest_must_bind_current_binary_hash_and_size(self):
        binaries = {
            "go": {
                "path": "/tmp/ipdedup-go",
                "sha256": "a" * 64,
                "size_bytes": 123,
            }
        }
        build = {
            "status": "complete",
            "binaries": {"go": dict(binaries["go"])},
        }
        run_benchmarks.verify_build_binary_binding(build, binaries)

        build["binaries"]["go"]["sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "does not match"):
            run_benchmarks.verify_build_binary_binding(build, binaries)

    def test_build_context_must_match_git_and_compilers(self):
        git = {
            "commit_sha": "a" * 40,
            "dirty": False,
            "status_porcelain": "",
        }
        toolchains = {
            name: {"version": version}
            for name, version in (
                ("go", "go version fixture"),
                ("rustc", "rustc fixture"),
                ("cargo", "cargo fixture"),
                ("cc", "cc fixture"),
            )
        }
        build = {
            "built_at_utc": "2026-07-31T12:00:00.000000Z",
            "git": dict(git),
            "toolchains": {
                name: value["version"] for name, value in toolchains.items()
            },
        }

        run_benchmarks.verify_build_context(build, git, toolchains)
        build["git"]["commit_sha"] = "b" * 40

        with self.assertRaisesRegex(ValueError, "does not match"):
            run_benchmarks.verify_build_context(build, git, toolchains)

    def test_run_snapshots_exact_binaries_build_and_dataset_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "bin").mkdir()
            staging = root / ".run.incomplete"
            staging.mkdir()
            dataset = root / "input.txt"
            dataset.write_text("1.2.3.4\n", encoding="utf-8")
            metadata = Path(str(dataset) + ".metadata.txt")
            metadata.write_text(
                "schema_version=linerate.dataset/v1\nstatus=ok\n",
                encoding="utf-8",
            )
            build_path = root / "bin" / "build.json"
            build_path.write_text('{"status":"complete"}\n', encoding="utf-8")
            source_binary = root / "bin" / "ipdedup-go"
            source_binary.write_bytes(b"exact executable")
            source_record = {
                "path": str(source_binary),
                "sha256": run_benchmarks.sha256_file(source_binary),
                "size_bytes": source_binary.stat().st_size,
            }
            build = {
                "status": "complete",
                "binaries": {"go": dict(source_record)},
            }

            snapshotted_build, binaries, metadata_path, metadata_reference = (
                run_benchmarks.snapshot_run_inputs(
                    root,
                    staging,
                    build,
                    {"go": source_record},
                    dataset,
                )
            )

            self.assertEqual(binaries["go"]["path"], "binaries/ipdedup-go")
            self.assertEqual(
                (staging / binaries["go"]["path"]).read_bytes(),
                b"exact executable",
            )
            self.assertEqual(
                snapshotted_build["source_manifest"]["path"],
                "provenance/build.json",
            )
            self.assertEqual(metadata_path, staging / metadata_reference)
            self.assertEqual(
                metadata_path.read_text(encoding="utf-8"),
                metadata.read_text(encoding="utf-8"),
            )

    def test_git_probe_records_unavailable_instead_of_crashing(self):
        with mock.patch.object(
            run_benchmarks.subprocess, "run", side_effect=OSError("missing git")
        ):
            value = run_benchmarks.git_probe(Path("/tmp"))

        self.assertEqual(value["commit_sha"], "unavailable")
        self.assertIsNone(value["dirty"])
        self.assertEqual(value["status_porcelain"], "unavailable")

    def test_unsafe_memory_override_is_an_explicit_limitation(self):
        with tempfile.TemporaryDirectory() as temporary:
            dataset = Path(temporary) / "input.txt"
            dataset.write_bytes(b"1.2.3.4\n")
            args = SimpleNamespace(
                cache_mode="preloaded",
                dataset=dataset,
                allow_unsafe_memory=True,
            )

            values = run_benchmarks.limitations(
                args, 1024 * 1024, {"profile": "portable"}
            )

        self.assertIn(
            "unsafe-memory-override",
            {value["id"] for value in values},
        )

    def test_typed_json_observation_is_recomputed_from_nanoseconds(self):
        duration_ns = 2_000_000_000
        output = json.dumps(
            {
                "language": "go",
                "variant": "local-hashset",
                "workers": 2,
                "file_bytes": 1024 ** 3,
                "unique": 17,
                "duration_ns": duration_ns,
                "parse_collect_ns": 1_500_000_000,
                "merge_count_ns": 500_000_000,
                "throughput_gib_s": 0.5,
                "peak_rss_kib": 123,
                "minor_page_faults": 4,
                "major_page_faults": 0,
            }
        )
        value = run_benchmarks.parse_json_observation(
            output, "go", "local-hashset", 2
        )
        self.assertEqual(value["duration_ns"], duration_ns)
        self.assertEqual(value["throughput_gib_s"], 0.5)

    def test_typed_json_rejects_inconsistent_throughput(self):
        output = json.dumps(
            {
                "language": "rust",
                "variant": "local-hashset",
                "workers": 1,
                "file_bytes": 1024 ** 3,
                "unique": 1,
                "duration_ns": 1_000_000_000,
                "parse_collect_ns": 900_000_000,
                "merge_count_ns": 100_000_000,
                "throughput_gib_s": 99.0,
                "peak_rss_kib": 1,
                "minor_page_faults": 0,
                "major_page_faults": 0,
            }
        )
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            run_benchmarks.parse_json_observation(
                output, "rust", "local-hashset", 1
            )

    def test_execution_reports_only_this_process_cpu_deltas(self):
        samples = [SimpleNamespace(ru_utime=10, ru_stime=15),
                   SimpleNamespace(ru_utime=12.5, ru_stime=15.5)]
        result = SimpleNamespace(returncode=0, stdout="ok")
        with mock.patch.object(run_benchmarks.resource, "getrusage", side_effect=samples), \
                mock.patch.object(run_benchmarks.time, "monotonic_ns", side_effect=[5, 2000000005]), \
                mock.patch.object(run_benchmarks.subprocess, "run", return_value=result):
            code, text, usage = run_benchmarks.execute_one(
                Path("test"), "local-hashset", 4, Path("fixture")
            )
        self.assertEqual((code, text), (0, "ok"))
        self.assertEqual(usage, {
            "process_wall_ns": 2_000_000_000,
            "cpu_user_ns": 2_500_000_000,
            "cpu_system_ns": 500_000_000,
        })

    def test_measurement_row_uses_only_v2_column_names(self):
        row = run_benchmarks.empty_row(
            "measurement",
            1,
            7,
            "preloaded",
            "go",
            "local-hashset",
            4,
            19,
        )
        self.assertEqual(set(row), set(run_benchmarks.MEASUREMENT_COLUMNS))
        self.assertIn("throughput_gib_s", row)
        self.assertNotIn("throughput_gb_s", row)
        self.assertNotIn("duration_ms", row)


if __name__ == "__main__":
    unittest.main()
