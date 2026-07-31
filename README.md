# LineRate

[![CI](https://github.com/kvetinski/line_rate/actions/workflows/ci.yml/badge.svg)](https://github.com/kvetinski/line_rate/actions/workflows/ci.yml)
![Go](https://img.shields.io/badge/Go-1.23.x-00ADD8?logo=go&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-1.85.0-000000?logo=rust&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

LineRate is a Linux-first Go/Rust systems-performance lab for one focused
question:

> How should a program count unique IPv4 addresses in a very large
> newline-delimited file?

The answer depends on more than parser speed. LineRate isolates how I/O
boundaries, `mmap`, page faults, byte parsing, cache traffic, synchronization,
worker-local memory, merge work, and input cardinality move the bottleneck.

## What The Investigation Revealed

- Workload shape can dominate algorithm choice. State proportional to observed
  cardinality can beat a representation sized for the entire IPv4 space.
- Removing allocation from parsing helps, but synchronization and memory
  traffic can become the next ceiling.
- Worker-local state trades memory and merge work for less hot-path
  contention.
- `mmap` changes the measurement boundary; it does not make storage or page
  faults disappear.
- More workers stop helping when the shared limit becomes memory bandwidth,
  cache coherence, storage, or merge work.
- A throughput number is not trustworthy without the dataset, build, machine,
  cache semantics, execution order, correctness result, and raw observations.

These are systems findings, not a universal Go-versus-Rust ranking.

## Evidence Status

There are currently no verified published benchmark runs checked into this
repository.

| Evidence class | Meaning | Headline eligible |
|---|---|---|
| Historical | **Historical exploratory evidence with incomplete environment provenance.** The retained 2026-06-10 CSVs lack important machine, toolchain, commit, and dataset-hash fields. | No |
| Local exploratory | A versioned run under `results/runs/`, correctness-checked and rich in provenance, but ignored by Git until deliberately promoted. | No |
| Verified published | A run that passes `make publish-run`, including schema, repetition, correctness, summary, chart, checksum, and limitation checks. | Yes |

The tracked historical charts remain useful for studying shapes and forming
hypotheses. They are not authoritative performance evidence. See the
[evidence policy](docs/evidence.md) and [historical result
limitations](results/README.md).

## 60-Second Reviewer Path

On Linux with Go, Rust, Python, Bash, and GNU Make available:

```bash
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
| What can the historical data safely support? | [Historical results](results/README.md) |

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
exploratory inputs default to one measured repetition and are therefore
publication-ineligible unless `RUN_REPS` is raised to at least five. Every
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

Regenerate only tracked summaries and charts:

```bash
make reproduce-results
```

The tracked charts and summaries are derived from legacy CSVs through a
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
- `results/`: historical exploratory inputs and generated presentation
  artifacts.
