from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from benchmark_evidence import (  # noqa: E402
    CHECKSUMS_NAME,
    CHART_NAME,
    LEGACY_SCHEMA_ID,
    MANIFEST_NAME,
    MEASUREMENTS_NAME,
    V1_SCHEMA_ID,
    SUMMARY_JSON_NAME,
    SUMMARY_MARKDOWN_NAME,
    V1_COLUMNS,
    EvidenceError,
    Observation,
    finalize_run,
    publish_run,
    read_measurements,
    summarize_observations,
    validate_run,
    write_checksums,
)
import benchmark_evidence as evidence_module  # noqa: E402


GIB = 1024 ** 3


class EvidenceTestCase(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.dataset = self.root / "dataset.txt"
        self.dataset.write_bytes(b"1.1.1.1\n2.2.2.2\n")
        self.go_binary = self.root / "ipdedup-go"
        self.go_binary.write_bytes(b"fixture go benchmark binary")

    def tearDown(self):
        self.temporary.cleanup()

    def make_run(
        self,
        repetitions=5,
        minimum_repetitions=5,
        warmups=1,
        statuses=None,
        mismatches=None,
        run_id="run-001",
    ):
        run_dir = self.root / run_id
        run_dir.mkdir()
        binary_path = run_dir / "binaries" / "ipdedup-go"
        binary_path.parent.mkdir()
        binary_path.write_bytes(self.go_binary.read_bytes())
        binary_path.chmod(0o755)
        binary_record = {
            "path": "binaries/ipdedup-go",
            "sha256": hashlib.sha256(binary_path.read_bytes()).hexdigest(),
            "size_bytes": binary_path.stat().st_size,
        }
        build_snapshot = {
            "status": "complete",
            "built_at_utc": "2026-07-31T11:59:00.000000Z",
            "profile": "portable",
            "commands": ["fixture compiler command"],
            "go": {
                "flags": "",
                "resolved_build_log": {
                    "status": "captured",
                    "sha256": hashlib.sha256(
                        b"go tool compile fixture\n"
                    ).hexdigest(),
                    "invocations": ["go tool compile fixture"],
                },
                "goamd64": "v1",
                "goos": "linux",
                "goarch": "amd64",
                "cgo_enabled": "1",
                "goexperiment": "<default>",
                "effective_goflags": "<default>",
                "environment_goflags": "<unset>",
                "gotoolchain": "local",
                "cc": "gcc",
                "cxx": "g++",
            },
            "rust": {
                "flags": "",
                "cargo_profile": "release",
                "resolved_build_log": {
                    "status": "captured",
                    "sha256": hashlib.sha256(
                        b"Running `rustc fixture`\n"
                    ).hexdigest(),
                    "invocations": ["Running `rustc fixture`"],
                },
                "environment": {
                    name: "<unset>"
                    for name in (
                        "CARGO_BUILD_TARGET",
                        "CARGO_ENCODED_RUSTFLAGS",
                        "CARGO_INCREMENTAL",
                        "CARGO_PROFILE_RELEASE_CODEGEN_UNITS",
                        "CARGO_PROFILE_RELEASE_DEBUG",
                        "CARGO_PROFILE_RELEASE_LTO",
                        "CARGO_PROFILE_RELEASE_OPT_LEVEL",
                        "CARGO_PROFILE_RELEASE_PANIC",
                        "CARGO_PROFILE_RELEASE_STRIP",
                        "RUSTC_WRAPPER",
                    )
                },
            },
            "git": {
                "commit_sha": "a" * 40,
                "dirty": False,
                "status_porcelain": "",
            },
            "toolchains": {
                "go": "go1.23.0",
                "rustc": "rustc 1.80.0",
                "cargo": "cargo 1.80.0",
                "cc": "gcc 13.2",
            },
            "binaries": {
                "go": {
                    "path": str(self.go_binary),
                    "sha256": binary_record["sha256"],
                    "size_bytes": binary_record["size_bytes"],
                }
            },
        }
        build_snapshot_path = run_dir / "provenance" / "build.json"
        build_snapshot_path.parent.mkdir()
        build_snapshot_path.write_text(
            json.dumps(build_snapshot, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        dataset_digest = hashlib.sha256(self.dataset.read_bytes()).hexdigest()
        metadata_path = run_dir / "provenance" / "dataset.metadata.txt"
        metadata_path.write_text(
            "schema_version=linerate.dataset/v1\n"
            "status=ok\n"
            "sha256={}\n"
            "written_bytes={}\n"
            "requested_unique=2\n"
            "actual_unique=2\n"
            "seed=42\n"
            "distribution=uniform\n".format(
                dataset_digest, self.dataset.stat().st_size
            ),
            encoding="utf-8",
        )
        configurations = [
            {"language": "go", "variant": "local-hashset", "workers": 2}
        ]
        execution_order = []
        index = 1
        for phase, count in (("warmup", warmups), ("measurement", repetitions)):
            for repetition in range(1, count + 1):
                execution_order.append(
                    {
                        "execution_index": index,
                        "phase": phase,
                        "language": "go",
                        "variant": "local-hashset",
                        "workers": 2,
                        "repetition": repetition,
                    }
                )
                index += 1

        dataset_bytes = self.dataset.read_bytes()
        manifest = {
            "schema_version": V1_SCHEMA_ID,
            "run_id": run_id,
            "status": "running",
            "classification": "local_exploratory",
            "started_at_utc": "2000-01-01T12:00:00Z",
            "measurements_completed_at_utc": "2000-01-01T12:01:00Z",
            "command": {
                "argv": ["make", "run", "DATASET_GB=0.000001"],
                "configuration": {
                    "languages": ["go"],
                    "variants": ["local-hashset"],
                    "workers": [2],
                    "resolved_configurations": [
                        {
                            "language": "go",
                            "variant": "local-hashset",
                            "workers": 2,
                        }
                    ],
                    "warmups": warmups,
                    "repetitions": repetitions,
                    "cache_mode": "preloaded",
                    "allow_unsafe_memory": False,
                },
            },
            "git": {
                "commit_sha": "a" * 40,
                "dirty": False,
                "status_porcelain": "",
            },
            "toolchains": {
                "go": {"version": "go1.23.0"},
                "rustc": {"version": "rustc 1.80.0"},
                "cargo": {"version": "cargo 1.80.0"},
                "python": {"version": "Python 3.7.17"},
                "bash": {"version": "GNU bash 5.2"},
                "cc": {"version": "gcc 13.2"},
            },
            "runtime_environment": {
                name: "<unset>"
                for name in (
                    "GOMAXPROCS",
                    "GOGC",
                    "GOMEMLIMIT",
                    "GODEBUG",
                    "LD_PRELOAD",
                    "LD_LIBRARY_PATH",
                    "MALLOC_ARENA_MAX",
                    "GLIBC_TUNABLES",
                    "RUST_MIN_STACK",
                )
            },
            "build": {
                "status": "complete",
                "built_at_utc": "2026-07-31T11:59:00.000000Z",
                "profile": "portable",
                "commands": ["fixture compiler command"],
                "go": {
                    "flags": "",
                    "resolved_build_log": {
                        "status": "captured",
                        "sha256": hashlib.sha256(
                            b"go tool compile fixture\n"
                        ).hexdigest(),
                        "invocations": ["go tool compile fixture"],
                    },
                    "goamd64": "v1",
                    "goos": "linux",
                    "goarch": "amd64",
                    "cgo_enabled": "1",
                    "goexperiment": "<default>",
                    "effective_goflags": "<default>",
                    "environment_goflags": "<unset>",
                    "gotoolchain": "local",
                    "cc": "gcc",
                    "cxx": "g++",
                },
                "rust": {
                    "flags": "",
                    "cargo_profile": "release",
                    "resolved_build_log": {
                        "status": "captured",
                        "sha256": hashlib.sha256(
                            b"Running `rustc fixture`\n"
                        ).hexdigest(),
                        "invocations": ["Running `rustc fixture`"],
                    },
                    "environment": {
                        name: "<unset>"
                        for name in (
                            "CARGO_BUILD_TARGET",
                            "CARGO_ENCODED_RUSTFLAGS",
                            "CARGO_INCREMENTAL",
                            "CARGO_PROFILE_RELEASE_CODEGEN_UNITS",
                            "CARGO_PROFILE_RELEASE_DEBUG",
                            "CARGO_PROFILE_RELEASE_LTO",
                            "CARGO_PROFILE_RELEASE_OPT_LEVEL",
                            "CARGO_PROFILE_RELEASE_PANIC",
                            "CARGO_PROFILE_RELEASE_STRIP",
                            "RUSTC_WRAPPER",
                        )
                    },
                },
                "git": {
                    "commit_sha": "a" * 40,
                    "dirty": False,
                    "status_porcelain": "",
                },
                "toolchains": {
                    "go": "go1.23.0",
                    "rustc": "rustc 1.80.0",
                    "cargo": "cargo 1.80.0",
                    "cc": "gcc 13.2",
                },
                "binaries": {"go": dict(binary_record)},
                "source_manifest": {
                    "path": "provenance/build.json",
                    "sha256": hashlib.sha256(
                        build_snapshot_path.read_bytes()
                    ).hexdigest(),
                    "size_bytes": build_snapshot_path.stat().st_size,
                },
            },
            "binaries": {"go": dict(binary_record)},
            "system": {
                "os": "Fixture Linux",
                "kernel": "6.8.0-test",
                "architecture": "x86_64",
                "cpu": {
                    "model": "Fixture CPU",
                    "physical_cores": 4,
                    "logical_threads": 8,
                    "governors": {
                        "status": "unavailable",
                        "reason": "test fixture",
                    },
                },
                "memory": {
                    "total_bytes": 16 * GIB,
                    "available_bytes": 8 * GIB,
                },
                "numa": {"status": "unavailable", "reason": "test fixture"},
                "filesystem": {"type": "tmpfs"},
                "storage": {"status": "unavailable", "reason": "test fixture"},
                "virtualization": {"kind": "test"},
                "container": {"detected": False},
                "cpu_limits": {"status": "unavailable", "reason": "test fixture"},
            },
            "cache": {
                "mode": "preloaded",
                "semantics": "input read once before the planned executions",
            },
            "dataset": {
                "path": str(self.dataset),
                "size_bytes": len(dataset_bytes),
                "sha256": hashlib.sha256(dataset_bytes).hexdigest(),
                "hash_consistent": True,
                "expected_unique": 2,
                "metadata_path": "provenance/dataset.metadata.txt",
                "generator": {
                    "seed": 42,
                    "requested_cardinality": 2,
                    "actual_cardinality": 2,
                    "distribution": "uniform",
                    "actual_size_bytes": len(dataset_bytes),
                    "metadata_schema_version": "linerate.dataset/v1",
                    "metadata_status": "ok",
                    "metadata_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
                    "metadata_consistent": True,
                },
                "validator": {
                    "status": "ok",
                    "observed_unique": 2,
                    "lines": 2,
                    "sha256": hashlib.sha256(dataset_bytes).hexdigest(),
                },
            },
            "benchmark": {
                "warmups": warmups,
                "repetitions": repetitions,
                "minimum_repetitions": minimum_repetitions,
                "configurations": configurations,
                "execution_order": execution_order,
            },
            "limitations": [
                "Synthetic unit-test evidence is not a performance result."
            ],
        }
        self.write_manifest(run_dir, manifest)

        status_overrides = statuses or {}
        mismatch_indexes = set(mismatches or [])
        rows = []
        for entry in execution_order:
            execution_index = entry["execution_index"]
            status = status_overrides.get(execution_index, "ok")
            mismatch = execution_index in mismatch_indexes
            duration_ns = 900_000_000 + execution_index * 10_000_000
            throughput = (
                float(len(dataset_bytes))
                / float(GIB)
                / (float(duration_ns) / 1_000_000_000.0)
            )
            observed_unique = 1 if mismatch else 2
            rows.append(
                {
                    "timestamp_utc": "2000-01-01T12:00:{:02d}Z".format(
                        execution_index
                    ),
                    "phase": entry["phase"],
                    "execution_index": execution_index,
                    "cache_mode": "preloaded",
                    "language": entry["language"],
                    "variant": entry["variant"],
                    "workers": entry["workers"],
                    "repetition": entry["repetition"],
                    "status": status,
                    "exit_code": 0 if status == "ok" else 1,
                    "file_bytes": len(dataset_bytes),
                    "expected_unique": 2,
                    "observed_unique": observed_unique,
                    "correctness_passed": (
                        "true" if status == "ok" and not mismatch else "false"
                    ),
                    "duration_ns": duration_ns,
                    "parse_collect_ns": duration_ns - 1_000,
                    "merge_count_ns": 1_000,
                    "throughput_gib_s": "{:.12f}".format(throughput),
                    "peak_rss_kib": 1024,
                    "minor_page_faults": 10,
                    "major_page_faults": 0,
                    "error": "" if status == "ok" else "synthetic failure",
                }
            )
        self.write_v1_rows(run_dir / MEASUREMENTS_NAME, rows)
        return run_dir

    @staticmethod
    def write_manifest(run_dir, manifest):
        (run_dir / MANIFEST_NAME).write_text(
            json.dumps(manifest, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )

    @staticmethod
    def write_v1_rows(path, rows):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=V1_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

    def make_v2_run(self):
        run_dir = self.make_run()
        manifest = evidence_module.load_manifest(run_dir)
        manifest["schema_version"] = evidence_module.SCHEMA_ID
        self.write_manifest(run_dir, manifest)
        path = run_dir / MEASUREMENTS_NAME
        with path.open() as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            row.update(process_wall_ns=2_000_000_000, cpu_user_ns=2_500_000_000,
                       cpu_system_ns=500_000_000)
        self.write_v2_rows(path, rows)
        return run_dir, rows

    @staticmethod
    def write_v2_rows(path, rows):
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=evidence_module.V2_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

    def test_resource_statistics_exclude_warmups_and_preserve_multicore_cpu(self):
        run_dir, rows = self.make_v2_run()
        rows[0].update(cpu_user_ns=0, peak_rss_kib=1)
        for index, row in enumerate(rows[1:], start=1):
            row["peak_rss_kib"] = 1024 * index
        self.write_v2_rows(run_dir / MEASUREMENTS_NAME, rows)
        finalize_run(run_dir)
        summary = json.loads((run_dir / SUMMARY_JSON_NAME).read_text())
        group = summary["groups"][0]
        self.assertEqual(group["sample_count"], 5)
        self.assertEqual(group["cpu_percent"]["median"], 150)
        self.assertEqual(group["cpu_percent"]["iqr"], 0)
        self.assertEqual(group["peak_rss_mib"], {
            "median": 3, "q1": 2, "q3": 4, "iqr": 2, "mad": 1,
        })
        self.assertIn("150.00", (run_dir / SUMMARY_MARKDOWN_NAME).read_text())
        self.assertEqual(validate_run(run_dir, publication=True), [])
        errors = validate_run(run_dir, publication=True, featured=True)
        self.assertTrue(any("1 GiB" in error for error in errors))
        self.assertTrue(any("matched Go and Rust" in error for error in errors))
        published = publish_run(run_dir, self.root / "published")
        self.dataset.unlink()
        self.assertEqual(validate_run(published), [])
        self.assertTrue(validate_run(published, publication=True))
        self.assertTrue(validate_run(published, featured=True))

    def test_featured_matrix_checks_every_execution_position(self):
        run_dir, _ = self.make_v2_run()
        manifest = evidence_module.load_manifest(run_dir)
        dataset = manifest["dataset"]
        dataset.update(size_bytes=GIB + 5, expected_unique=1100, sha256_after=dataset["sha256"])
        dataset["generator"].update(requested_size_gib="1", requested_cardinality=1100)
        configs = [
            dict(language=lang, variant="local-hashset", workers=w)
            for lang in ("go", "rust") for w in (1, 2, 4, 8, 16)
        ]
        order = [
            dict(configs[(i + i // 10) % 10], phase="measurement", execution_index=i + 1)
            for i in range(100)
        ]
        manifest["benchmark"].update(configurations=configs, execution_order=order,
                                     ordering_seed=42, repetitions=10)
        self.assertEqual(evidence_module._featured_errors(manifest), [])
        order[1]["workers"], order[2]["workers"] = 4, 2
        self.assertIn("unbalanced", str(evidence_module._featured_errors(manifest)))
        configs.pop()
        self.assertIn("matched", str(evidence_module._featured_errors(manifest)))

    def test_scaling_svg_is_derived_and_checked(self):
        run_dir, _ = self.make_v2_run()
        manifest = finalize_run(run_dir)
        path = run_dir / manifest["artifacts"]["scaling"]
        self.assertEqual(path.name, "scaling.svg")
        labels = " ".join(ET.parse(path).getroot().itertext())
        for text in ("n=5", "Q1–Q3", "Process CPU 150.0 %", "Peak RSS 1.00 MiB"):
            self.assertIn(text, labels)
        self.assertIn(path.name, (run_dir / CHECKSUMS_NAME).read_text())
        path.write_text("<svg/>")
        write_checksums(run_dir)
        self.assertIn("scaling.svg does not deterministically match", str(validate_run(run_dir)))

    def test_resource_provenance_is_required_for_v2(self):
        run_dir, rows = self.make_v2_run()
        path = run_dir / MEASUREMENTS_NAME
        for changes in (
            {"process_wall_ns": 0}, {"process_wall_ns": 5},
            {"cpu_user_ns": -1}, {"cpu_system_ns": ""},
            {"cpu_user_ns": 0, "cpu_system_ns": 0},
            {"peak_rss_kib": -1}, {"peak_rss_kib": ""},
        ):
            with self.subTest(changes=changes):
                self.write_v2_rows(path, [dict(rows[1], **changes)])
                with self.assertRaises(EvidenceError):
                    read_measurements(path)

    def test_v1_cannot_be_relabelled_as_v2(self):
        run_dir = self.make_run()
        manifest = evidence_module.load_manifest(run_dir)
        manifest["schema_version"] = evidence_module.SCHEMA_ID
        self.write_manifest(run_dir, manifest)
        with self.assertRaisesRegex(EvidenceError, "match manifest schema"):
            finalize_run(run_dir)

    def test_legacy_reader_preserves_semantics_and_precision_loss(self):
        path = self.root / "legacy.csv"
        path.write_text(
            "timestamp,cache_mode,language,variant,workers,run,file_bytes,"
            "unique,duration_ms,throughput_gb_s\n"
            "2026-06-10T00:00:00Z,warm,rust,local-hashset,4,1,"
            "1073741824,1100,1250,0.8000\n",
            encoding="utf-8",
        )

        rows = read_measurements(path)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].source_schema, LEGACY_SCHEMA_ID)
        self.assertEqual(rows[0].duration_ns, 1_250_000_000)
        self.assertEqual(rows[0].throughput_gib_s, 0.8)
        self.assertTrue(rows[0].precision_lost)

    def test_summary_reports_median_mad_iqr_and_n(self):
        values = [1, 2, 3, 4, 100]
        rows = []
        for index, value in enumerate(values, start=1):
            rows.append(
                Observation(
                    source_schema=V1_SCHEMA_ID,
                    timestamp_utc="2026-07-31T12:00:00Z",
                    phase="measurement",
                    execution_index=index,
                    cache_mode="preloaded",
                    language="go",
                    variant="local-hashset",
                    workers=1,
                    repetition=index,
                    status="ok",
                    exit_code=0,
                    file_bytes=value * GIB,
                    expected_unique=2,
                    observed_unique=2,
                    correctness_passed=True,
                    duration_ns=1_000_000_000,
                    parse_collect_ns=None,
                    merge_count_ns=None,
                    throughput_gib_s=float(value),
                    peak_rss_kib=None,
                    minor_page_faults=None,
                    major_page_faults=None,
                    error="",
                    precision_lost=False,
                    source_line=index + 1,
                )
            )

        summary = summarize_observations(rows)[0]

        self.assertEqual(summary.sample_count, 5)
        self.assertEqual(summary.median_throughput_gib_s, 3.0)
        self.assertEqual(summary.mad_throughput_gib_s, 1.0)
        self.assertEqual(summary.q1_throughput_gib_s, 2.0)
        self.assertEqual(summary.q3_throughput_gib_s, 4.0)
        self.assertEqual(summary.iqr_throughput_gib_s, 2.0)

    def test_failed_and_mismatched_fastest_rows_do_not_influence_summary(self):
        rows = []
        for index, (throughput, status, expected, observed, passed) in enumerate(
            [
                (1.0, "ok", 2, 2, True),
                (2.0, "ok", 2, 2, True),
                (3.0, "ok", 2, 2, True),
                (999.0, "failed", 2, 2, True),
                (1000.0, "ok", 2, 1, True),
            ],
            start=1,
        ):
            rows.append(
                Observation(
                    source_schema=V1_SCHEMA_ID,
                    timestamp_utc="2026-07-31T12:00:00Z",
                    phase="measurement",
                    execution_index=index,
                    cache_mode="preloaded",
                    language="rust",
                    variant="atomic-bitmap",
                    workers=4,
                    repetition=index,
                    status=status,
                    exit_code=0 if status == "ok" else 1,
                    file_bytes=int(throughput * GIB),
                    expected_unique=expected,
                    observed_unique=observed,
                    correctness_passed=passed,
                    duration_ns=1_000_000_000,
                    parse_collect_ns=None,
                    merge_count_ns=None,
                    throughput_gib_s=throughput,
                    peak_rss_kib=None,
                    minor_page_faults=None,
                    major_page_faults=None,
                    error="",
                    precision_lost=False,
                    source_line=index + 1,
                )
            )

        summary = summarize_observations(rows)[0]

        self.assertEqual(summary.sample_count, 3)
        self.assertEqual(summary.median_throughput_gib_s, 2.0)
        self.assertEqual(summary.q3_throughput_gib_s, 2.5)

    def test_finalize_validate_and_publish_happy_path(self):
        run_dir = self.make_run()

        manifest = finalize_run(run_dir)

        self.assertEqual(manifest["status"], "complete")
        self.assertRegex(
            manifest["completed_at_utc"],
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$",
        )
        self.assertEqual(validate_run(run_dir), [])
        self.assertEqual(validate_run(run_dir, publication=True), [])
        self.assertTrue((run_dir / SUMMARY_JSON_NAME).is_file())
        self.assertTrue((run_dir / SUMMARY_MARKDOWN_NAME).is_file())
        chart = (run_dir / CHART_NAME).read_text(encoding="utf-8")
        self.assertIn("IQR whiskers", chart)
        self.assertIn("n=5", chart)
        self.assertTrue((run_dir / CHECKSUMS_NAME).is_file())

        target = publish_run(run_dir, self.root / "published")

        self.assertEqual(target.name, "run-001")
        self.assertEqual(validate_run(target, publication=True), [])
        source_manifest = json.loads(
            (run_dir / MANIFEST_NAME).read_text(encoding="utf-8")
        )
        target_manifest = json.loads(
            (target / MANIFEST_NAME).read_text(encoding="utf-8")
        )
        self.assertEqual(source_manifest["classification"], "local_exploratory")
        self.assertNotIn("published_at_utc", source_manifest)
        self.assertEqual(target_manifest["classification"], "verified_published")
        self.assertIn("published_at_utc", target_manifest)
        target_summary = json.loads(
            (target / SUMMARY_JSON_NAME).read_text(encoding="utf-8")
        )
        self.assertEqual(target_summary["classification"], "verified_published")

    def test_incomplete_run_is_not_publishable(self):
        run_dir = self.make_run()

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(any("status must be complete" in error for error in errors))
        self.assertTrue(any("missing derived artifact" in error for error in errors))

    def test_publication_rejects_transient_path_components(self):
        source = self.make_run()
        finalize_run(source)

        for index, relative in enumerate(
            (
                Path("staging") / "run-001",
                Path(".publishing") / "run-001",
                Path("incomplete") / "run-001",
                Path("published") / "run-001.publishing",
                Path("published") / "run-001.incomplete",
                Path("published") / ".run-001",
            ),
            start=1,
        ):
            with self.subTest(relative=str(relative)):
                candidate = self.root / "transient-{}".format(index) / relative
                candidate.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(str(source), str(candidate))

                errors = validate_run(candidate, publication=True)

                self.assertTrue(
                    any("cannot be published" in error for error in errors), errors
                )

    def test_publish_interrupt_cleans_hidden_staging_directory(self):
        run_dir = self.make_run()
        finalize_run(run_dir)
        destination = self.root / "published"

        def interrupted_copy(source, staging):
            del source
            staging_path = Path(staging)
            self.assertTrue(staging_path.name.startswith("."))
            self.assertTrue(staging_path.name.endswith(".publishing"))
            staging_path.mkdir()
            # Model interruption after a complete-looking manifest has been
            # copied but before the publication transaction is complete.
            shutil.copy2(run_dir / MANIFEST_NAME, staging_path / MANIFEST_NAME)
            raise KeyboardInterrupt("synthetic publication interruption")

        with mock.patch.object(
            evidence_module.shutil, "copytree", side_effect=interrupted_copy
        ):
            with self.assertRaises(KeyboardInterrupt):
                publish_run(run_dir, destination)

        self.assertTrue(destination.is_dir())
        self.assertEqual(list(destination.iterdir()), [])

    def test_publication_rejects_destination_inside_source(self):
        run_dir = self.make_run()
        finalize_run(run_dir)
        destination = run_dir / "published"

        with self.assertRaisesRegex(EvidenceError, "cannot be the source"):
            publish_run(run_dir, destination)

        self.assertFalse(destination.exists())

    def test_missing_planned_execution_marks_manifest_failed(self):
        run_dir = self.make_run()
        with (run_dir / MEASUREMENTS_NAME).open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.write_v1_rows(run_dir / MEASUREMENTS_NAME, rows[:-1])

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "failed")
        self.assertTrue(
            any(
                "missing planned execution" in error
                for error in manifest["finalization_errors"]
            )
        )

    def test_failed_execution_cannot_finalize(self):
        run_dir = self.make_run(statuses={3: "failed"})

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "failed")
        self.assertTrue(
            any("status is failed" in error for error in manifest["finalization_errors"])
        )

    def test_correctness_mismatch_cannot_finalize(self):
        run_dir = self.make_run(mismatches={4})

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "failed")
        self.assertTrue(
            any(
                "did not pass unique-count correctness" in error
                for error in manifest["finalization_errors"]
            )
        )

    def test_failed_state_or_dataset_hash_drift_cannot_finalize(self):
        for field, value, expected in (
            ("status", "failed", "status running or finalizing"),
            ("dataset.hash_consistent", False, "dataset.hash_consistent=true"),
        ):
            with self.subTest(field=field):
                run_dir = self.make_run(run_id="run-{}".format(field.replace(".", "-")))
                manifest = json.loads(
                    (run_dir / MANIFEST_NAME).read_text(encoding="utf-8")
                )
                if field == "status":
                    manifest["status"] = value
                else:
                    manifest["dataset"]["hash_consistent"] = value
                self.write_manifest(run_dir, manifest)

                with self.assertRaises(EvidenceError):
                    finalize_run(run_dir)

                failed = json.loads(
                    (run_dir / MANIFEST_NAME).read_text(encoding="utf-8")
                )
                self.assertEqual(failed["status"], "failed")
                self.assertTrue(
                    any(
                        expected in error
                        for error in failed["finalization_errors"]
                    )
                )

    def test_cache_mode_mismatch_cannot_finalize(self):
        run_dir = self.make_run()
        with (run_dir / MEASUREMENTS_NAME).open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        rows[0]["cache_mode"] = "cold"
        self.write_v1_rows(run_dir / MEASUREMENTS_NAME, rows)

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "failed")
        self.assertTrue(
            any(
                "cache_mode mismatch" in error
                for error in manifest["finalization_errors"]
            )
        )

    def test_ambiguous_cache_mode_cannot_finalize(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["cache"]["mode"] = "warm"
        with (run_dir / MEASUREMENTS_NAME).open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            row["cache_mode"] = "warm"
        self.write_manifest(run_dir, manifest)
        self.write_v1_rows(run_dir / MEASUREMENTS_NAME, rows)

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        failed = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertTrue(
            any(
                "cache.mode must be preloaded or cold_dropped" in error
                for error in failed["finalization_errors"]
            )
        )

    def test_completion_timestamp_chronology_is_validated(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["measurements_completed_at_utc"] = "2099-01-01T00:00:00Z"
        self.write_manifest(run_dir, manifest)

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        failed = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertTrue(
            any(
                "started <= measurements_completed <= completed" in error
                for error in failed["finalization_errors"]
            )
        )

    def test_non_rfc3339_row_timestamp_cannot_finalize(self):
        run_dir = self.make_run()
        with (run_dir / MEASUREMENTS_NAME).open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        rows[0]["timestamp_utc"] = "2026-07-31 12:00:01"
        self.write_v1_rows(run_dir / MEASUREMENTS_NAME, rows)

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "failed")
        self.assertTrue(
            any(
                "timestamp_utc must be an RFC3339 UTC timestamp" in error
                for error in manifest["finalization_errors"]
            )
        )

    def test_run_id_with_trailing_newline_cannot_finalize(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["run_id"] = "run-001\n"
        self.write_manifest(run_dir, manifest)

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

    def test_publication_rejects_less_than_five_repetitions(self):
        run_dir = self.make_run(repetitions=3, minimum_repetitions=3)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any("minimum_repetitions must be at least 5" in error for error in errors)
        )

    def test_publication_rejects_missing_toolchain_provenance(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        del manifest["toolchains"]["go"]
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any("toolchains.go version" in error for error in errors)
        )

    def test_publication_requires_resolved_build_invocations(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        del manifest["build"]["rust"]["resolved_build_log"]
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any("build.rust.resolved_build_log object" in error for error in errors)
        )

    def test_portable_publication_rejects_resolved_native_rust_flags(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        invocations = ["Running `rustc -C target-cpu=native fixture`"]
        manifest["build"]["rust"]["resolved_build_log"] = {
            "status": "captured",
            "sha256": hashlib.sha256(
                ("\n".join(invocations) + "\n").encode("utf-8")
            ).hexdigest(),
            "invocations": invocations,
        }
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any(
                "portable build cannot contain Rust target-cpu/target-feature"
                in error
                for error in errors
            )
        )

    def test_publication_rejects_contradictory_command_configuration(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["command"]["configuration"]["repetitions"] = 999
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any(
                "configuration.repetitions does not match" in error
                for error in errors
            )
        )

    def test_publication_rejects_dirty_git_tree(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["git"]["dirty"] = True
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(any("git.dirty=true" in error for error in errors))

    def test_publication_rejects_commit_sha_with_trailing_newline(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["git"]["commit_sha"] = "a" * 40 + "\n"
        manifest["build"]["git"]["commit_sha"] = "a" * 40 + "\n"
        snapshot_path = run_dir / "provenance" / "build.json"
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        snapshot["git"]["commit_sha"] = "a" * 40 + "\n"
        snapshot_path.write_text(
            json.dumps(snapshot, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        manifest["build"]["source_manifest"]["sha256"] = hashlib.sha256(
            snapshot_path.read_bytes()
        ).hexdigest()
        manifest["build"]["source_manifest"]["size_bytes"] = (
            snapshot_path.stat().st_size
        )
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(any("exact git.commit_sha" in error for error in errors))

    def test_publication_rejects_inconsistent_generator_metadata(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["dataset"]["generator"]["actual_cardinality"] = 1
        manifest["dataset"]["generator"]["metadata_consistent"] = False
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any("metadata_consistent=true" in error for error in errors)
        )
        self.assertTrue(
            any("actual cardinality" in error for error in errors)
        )

    def test_validator_hash_mismatch_cannot_finalize(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["dataset"]["validator"]["sha256"] = "f" * 64
        self.write_manifest(run_dir, manifest)

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "failed")
        self.assertTrue(
            any(
                "validator SHA-256" in error
                for error in manifest["finalization_errors"]
            )
        )

    def test_measurement_tampering_breaks_summary_and_checksum(self):
        run_dir = self.make_run()
        finalize_run(run_dir)
        with (run_dir / MEASUREMENTS_NAME).open("a", encoding="utf-8") as handle:
            handle.write("\n")

        errors = validate_run(run_dir)

        self.assertTrue(any("checksum mismatch" in error for error in errors))

    def test_hidden_or_symlinked_bundle_entries_are_rejected(self):
        run_dir = self.make_run()
        finalize_run(run_dir)
        (run_dir / ".leftover.tmp").write_text("partial", encoding="utf-8")
        (run_dir / "external-link").symlink_to(self.dataset)

        errors = validate_run(run_dir)

        self.assertTrue(any("hidden entry" in error for error in errors))
        self.assertTrue(any("cannot contain symlink" in error for error in errors))

    def test_summary_drift_is_detected_even_with_fresh_checksums(self):
        run_dir = self.make_run()
        finalize_run(run_dir)
        summary_path = run_dir / SUMMARY_JSON_NAME
        document = json.loads(summary_path.read_text(encoding="utf-8"))
        document["groups"][0]["sample_count"] = 999
        summary_path.write_text(
            json.dumps(document, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        write_checksums(run_dir)

        errors = validate_run(run_dir)

        self.assertTrue(
            any("summary.json does not deterministically match" in error for error in errors)
        )
        self.assertFalse(any("checksum mismatch" in error for error in errors))

    def test_publication_recomputes_dataset_hash(self):
        run_dir = self.make_run()
        finalize_run(run_dir)
        self.dataset.write_bytes(b"9.9.9.9\n2.2.2.2\n")

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(any("dataset SHA-256" in error for error in errors))

    def test_publication_recomputes_binary_hash(self):
        run_dir = self.make_run()
        finalize_run(run_dir)
        (run_dir / "binaries" / "ipdedup-go").write_bytes(b"changed binary")

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any("binary SHA-256" in error for error in errors)
        )

    def test_publication_requires_in_bundle_binary(self):
        run_dir = self.make_run()
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["build"]["binaries"]["go"]["path"] = str(self.go_binary)
        manifest["binaries"]["go"]["path"] = str(self.go_binary)
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any("path under binaries/" in error for error in errors)
        )

    def test_publication_rejects_stale_build_snapshot_semantics(self):
        run_dir = self.make_run()
        snapshot_path = run_dir / "provenance" / "build.json"
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        snapshot["profile"] = "native"
        snapshot_path.write_text(
            json.dumps(snapshot, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["build"]["source_manifest"]["sha256"] = hashlib.sha256(
            snapshot_path.read_bytes()
        ).hexdigest()
        manifest["build"]["source_manifest"]["size_bytes"] = (
            snapshot_path.stat().st_size
        )
        self.write_manifest(run_dir, manifest)
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any("snapshot profile does not match" in error for error in errors)
        )

    def test_publication_rejects_stale_dataset_metadata_snapshot(self):
        run_dir = self.make_run()
        metadata_path = run_dir / "provenance" / "dataset.metadata.txt"
        metadata_path.write_text(
            metadata_path.read_text(encoding="utf-8").replace(
                "actual_unique=2", "actual_unique=1"
            ),
            encoding="utf-8",
        )
        finalize_run(run_dir)

        errors = validate_run(run_dir, publication=True)

        self.assertTrue(
            any(
                "metadata snapshot actual_unique does not match" in error
                for error in errors
            )
        )

    def test_legacy_measurements_cannot_finalize_or_publish(self):
        run_dir = self.make_run()
        (run_dir / MEASUREMENTS_NAME).write_text(
            "language,variant,workers,duration_ms,throughput_gb_s,unique\n"
            "go,local-hashset,2,1000,1.0,2\n",
            encoding="utf-8",
        )

        with self.assertRaises(EvidenceError):
            finalize_run(run_dir)

        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "failed")
        self.assertTrue(
            any("legacy v0" in error for error in manifest["finalization_errors"])
        )


if __name__ == "__main__":
    unittest.main()
