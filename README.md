# LineRate

[![CI](https://github.com/kvetinski/line_rate/actions/workflows/ci.yml/badge.svg)](https://github.com/kvetinski/line_rate/actions/workflows/ci.yml)
![Go](https://img.shields.io/badge/Go-1.23.x-00ADD8?logo=go&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-1.85.0-000000?logo=rust&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

LineRate counts unique IPv4 addresses in newline-delimited files on Linux.
Seven implementation stages in Go and Rust explore where time goes as the
reader, parser and data structure change. The benchmark holds the algorithm
fixed to ask a practical question. **When do more workers stop paying off?**

## Go versus Rust at 1 GiB

With 1,100 unique addresses, **eight Rust workers reached a median of 4.108 GiB/s**.
Doubling the workers increased median CPU use by 68% and throughput by
only 1%. The throughput difference was smaller than the interquartile
range at either count. Go gained 13% throughput for 65% more CPU.

Both implementations used worker-local hash sets on the same preloaded,
uniform input, with portable builds on a Ryzen 7 5800H (8 cores, 16 threads).
Each point is the median of 10 measurements after one warm-up.
Throughput shows the IQR in parentheses. Peak RSS includes mapped input.
100% CPU means one busy logical CPU.

| Workers | Go GiB/s (IQR) | Rust GiB/s (IQR) | Go RSS MiB | Rust RSS MiB | Go CPU % | Rust CPU % |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.292 (0.005) | 0.584 (0.007) | 1026.6 | 1026.4 | 100.2 | 100.0 |
| 2 | 0.585 (0.013) | 1.142 (0.021) | 1026.7 | 1026.4 | 196.6 | 192.9 |
| 4 | 1.132 (0.033) | 2.211 (0.034) | 1026.9 | 1026.5 | 376.5 | 362.9 |
| 8 | 1.974 (0.083) | 4.108 (0.207) | 1027.6 | 1026.6 | 693.1 | 643.8 |
| 16 | 2.239 (0.265) | 4.149 (0.601) | 1029.1 | 1026.9 | 1145.3 | 1080.8 |

![Matched Go and Rust throughput, peak resident memory and CPU utilization by worker count](results/published/scaling-20261230T060212Z-9714292-1100u/scaling.svg)

At 16 workers, Go reached **7.67×** its one-worker throughput and Rust
**7.10×** its own. These observations cover this host and workload. The
validator preloaded the file once. Page residency and CPU frequency were
uncontrolled.

[Verified summary](results/published/scaling-20261230T060212Z-9714292-1100u/summary.md) ·
[Raw observations](results/published/scaling-20261230T060212Z-9714292-1100u/measurements.csv) ·
[Run manifest](results/published/scaling-20261230T060212Z-9714292-1100u/manifest.json) ·
[Machine and reproduction instructions](results/README.md#reproducing-the-worker-sweeps)

Changing the input to [one million unique addresses](results/README.md#1000000-unique-addresses)
changed the scaling curve. Going from eight to sixteen workers, Go throughput
fell 9.3% as merge time more than doubled. Rust throughput rose 13.4%.

## Evidence Status

The [results index](results/README.md) separates verified comparisons from
the June 2026 historical data, which lacks complete provenance. Runs under
`results/runs/` stay local until they pass the
[publication checks](docs/evidence.md#publication).

## Quick verification

Verify the evidence offline with Python and GNU Make, then run the small
correctness demo on Linux with Go, Rust and Bash.

```bash
make check-published
make smoke
```

`make smoke` builds the portable Go and Rust benchmark binaries, generates
tiny deterministic low-cardinality, high-cardinality, uniform, and skewed
inputs, exercises empty and boundary cases, checks malformed input rejection,
runs multiple worker counts, and compares every successful result with the
independent validator.

It is a correctness demonstration only. Its tiny-file throughput is
meaningless and the command labels its output `evidence=non-authoritative`.

## Where To Look Next

| Question | Document |
|---|---|
| How is the processing pipeline structured? | [Design and measurement boundaries](docs/design.md) |
| What is the benchmark protocol? | [Benchmark methodology](docs/benchmark_methodology.md) |
| What makes a run publishable? | [Evidence and publication policy](docs/evidence.md) |
| Where is Rust `unsafe` used and why? | [Unsafe-code invariants](docs/unsafe_code.md) |
| How does the tutorial progress? | [Lesson map](lessons/README.md) |
| What can the historical data safely support? | [Historical results](results/README.md#historical-classification) |

## Architecture At A Glance

```text
dataset
  -> validate exact count
  -> map or stream bytes
  -> split on record boundaries
  -> parse IPv4 directly to uint32/u32
  -> update shared or worker-local state
  -> merge and count
  -> verify against validator
  -> retain raw observations + provenance
```

The tutorial preserves seven inspectable implementation stages in both
languages:

1. naive line reading;
2. buffered reading;
3. memory mapping;
4. byte parsing;
5. shared atomic bitmap;
6. worker-local bitmaps;
7. worker-local hash sets.

The maintained benchmark binaries add worker scaling and a buffered
`streaming-hashset` control. See [implementations/](implementations/README.md).

## Local Exploratory Run

Use a small dataset while changing code:

```bash
make run DATASET_GB=0.01 APPROACH=step-07-local-hashset
```

For publication-sized benchmark variants, the default protocol uses the
portable build profile, one warm-up, and five measured repetitions. Tiny
exploratory inputs default to one repetition. The featured comparison
requires a 1 GiB workload and ten measured rounds. Every
measurement is checked against the validator. The runner balances execution
order, retains raw rows, and writes an atomic versioned directory under
`results/runs/`.

The default `BENCH_MODE=preloaded` means the validator counts records and
computes SHA-256 in one sequential scan, which is the final intentional
preload before the matrix. Residency is neither measured nor guaranteed. Use
`BENCH_MODE=cold` only when intentionally measuring cache-drop behavior on a
Linux host where the required privilege is already available.

Maintained evidence approaches:

| `APPROACH` | Investigation |
|---|---|
| `step-05-atomic-bitmap` | shared atomic bitmap |
| `step-06-local-bitmap` | worker-local full bitmaps |
| `step-07-local-hashset` | worker-local low-cardinality sets |
| `step-08-worker-scaling` | worker-count sweep |
| `full` | all maintained benchmark variants |

Steps 01–04 remain instructional demonstrations:

```bash
make tutorial DATASET_GB=0.000001 STEP=step-04-byte-parser
```

`make tutorial` validates the tiny dataset and compares the corresponding Go
and Rust lesson implementations, but deliberately writes no result directory.
It is not a benchmark command. Every artifact-producing `make run` path uses
the versioned benchmark-evidence schema under `results/runs/`.

Bitmap variants are intentionally memory-heavy: one IPv4 bitmap is 512 MiB,
and local bitmaps need roughly `(workers + 1) * 512 MiB` while the merge bitmap
coexists. Unsafe configurations fail the evidence run rather than quietly
becoming publishable.

## Validate And Publish Evidence

After a run, substitute its printed run directory:

```bash
make validate-run RUN=results/runs/RUN_ID
make check-publishable-run RUN=results/runs/RUN_ID
make publish-run RUN=results/runs/RUN_ID
```

Internal validation checks the run bundle without requiring its external
dataset. The read-only publication check and publication itself additionally
rehash the source dataset and the snapshotted binaries and enforce provenance,
clean-tree, repetition, correctness, summary/chart, checksum, and limitation
requirements. Publication promotes the self-contained evidence bundle under
`results/published/`; the usually large dataset payload remains external and
is identified by its recorded path, size, and SHA-256.

Local run directories and generated datasets are ignored by Git. Publication
is the deliberate boundary between exploratory work and reviewable evidence.

## Build Profiles And Language Comparisons

The default profile is portable:

```bash
make build BUILD_PROFILE=portable
```

The optional machine-specific profile is explicit:

```bash
make build BUILD_PROFILE=native
```

Both profiles write `bin/build.json` with requested flags and resolved
compiler invocations. The native profile may give Rust `target-cpu=native`
while Go uses its recorded `GOAMD64` setting; that asymmetry is not a
universally fair language comparison. Go-versus-Rust observations therefore
remain subordinate to the systems investigation.

The portable profile requires `GOAMD64=v1` and rejects Rust
`target-cpu`/`target-feature` overrides. Every run binds the build record to
its Git state, compilers, exact executable hashes, and selected
performance-sensitive runtime environment.

## Complete Verification

```bash
make ci
```

The authoritative local/CI target checks Go and Rust formatting, `go vet`,
Clippy with warnings denied, ShellCheck when available locally and required in
CI, unit tests, Go race tests, Python syntax and unit tests, cross-language
correctness, evidence-schema rejection cases, documentation links/commands,
and deterministic result regeneration.

Check promoted evidence from a fresh clone with `make check-published`.
This verifies the summaries, charts, checksums and executable snapshots
without running the binaries or downloading the datasets.

Regenerate the historical summaries and charts separately.

```bash
make reproduce-results
```

The historical charts and summaries are derived from legacy CSVs through a
backward-compatible reader. Their titles and summaries retain the historical
evidence classification.

## Historical Results

The retained 2026-06-10 pass suggests the intended investigation pattern:
worker-local hash sets fit the low-cardinality inputs, while bitmap behavior
changes as cardinality rises. Most retained configurations have only one
observation, environment provenance is incomplete, and the 100 GiB input was
only preloaded on a machine with far less available memory than the dataset.

Those observations are hypotheses and teaching material, not current
throughput claims. The raw CSVs, robust summaries, sample counts, variability
where available, and charts live under [results/](results/README.md).

## Lesson Sequence

1. [Naive Line Reading](lessons/01-naive-readline.md)
2. [Buffered Reading](lessons/02-buffered-reading.md)
3. [Memory-Mapped I/O](lessons/03-mmap.md)
4. [Zero-Allocation Byte Parsing](lessons/04-byte-parser.md)
5. [Atomic Bitmap](lessons/05-atomic-bitmap.md)
6. [Thread-Local Bitmap](lessons/06-thread-local-bitmap.md)
7. [Low-Cardinality Hash Sets](lessons/07-low-cardinality-hashset.md)
8. [Worker Scaling](lessons/08-worker-scaling.md)
9. [Benchmark Methodology](lessons/09-benchmark-methodology.md)
10. [Choosing The Design](lessons/10-choosing-the-design.md)

## Requirements

- Linux for the benchmark and smoke paths.
- GNU Make and Bash.
- Go 1.23.x.
- Rust 1.85.0 with `rustfmt` and Clippy for the complete gate.
- Python 3.8 or newer for the CI-supported tooling path.
- ShellCheck for the same local lint coverage enforced by CI.

`perf` is optional for focused hardware-counter investigation. Cold-cache runs
require permission to use the Linux page-cache control; LineRate never obtains
that permission automatically.

## Limitations And Non-Goals

- IPv4 only; IPv6 is out of scope.
- One strict decimal IPv4 record per line; this is not a general address
  parser.
- Linux-first behavior is intentional.
- This is a performance lab and tutorial, not an IP-processing service or
  reusable benchmarking framework.
- `mmap` results do not generalize directly to sockets, pipes, or every
  filesystem.
- The runner records affinity, governor, NUMA, virtualization, cgroup, storage,
  and memory information when discoverable, but it does not control thermal
  state, frequency, NUMA placement, or external load.
- No benchmark result is universal across machines, datasets, distributions,
  cache conditions, build profiles, or kernels.

## Repository Map

- `implementations/`: progressive Go and Rust lessons plus maintained
  benchmark binaries.
- `tools/generator/`: deterministic workload generation.
- `tools/validator/`: independent exact-count reference.
- `scripts/`: build, evidence, smoke, benchmark, summary, and chart tooling.
- `tests/`: shared parser contract cases.
- `docs/`: architecture, methodology, evidence, memory, concurrency, and
  unsafe-code notes.
- `results/`: verified comparisons, raw observations and historical data.
