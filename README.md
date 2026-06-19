# LineRate

[![CI](https://github.com/kvetinski/line_rate/actions/workflows/ci.yml/badge.svg)](https://github.com/kvetinski/line_rate/actions/workflows/ci.yml)
![Go](https://img.shields.io/badge/Go-1.23%2B-00ADD8?logo=go&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-stable-000000?logo=rust&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

LineRate is a tutorial-first systems performance lab for one simple problem:

> Given a huge file with one IPv4 address per line, count the unique addresses as fast as possible.

Linux-first: benchmark automation uses `mmap`, `/proc` resource counters, `perf`, and optional page-cache controls.

The project walks from naive line reading to mmap, zero-allocation parsing, atomics, thread-local state, and low-cardinality data structures in both Go and Rust. Each step shows how memory layout, synchronization, parsing, and data shape change throughput.

## Main Finding

For huge files with low uniqueness, the fastest design is not the biggest bitmap. It is a small thread-local hash set.

In the tracked 100 GiB preloaded run with 1100 unique IPs, `local-hashset` reached 1.6561 GiB/s in Rust and 1.4483 GiB/s in Go on this machine. The important lesson is the shape of the data: when almost every line repeats one of a small set of IPs, cache-resident worker-local sets avoid the cost of allocating, zeroing, merging, and scanning full IPv4 bitmaps.

The high-cardinality chart shows the other side of the tradeoff: when uniqueness rises, bitmap variants become competitive because their fixed address-space representation starts to pay for itself.

LineRate is not a universal Go versus Rust contest. A gap between the two implementations is an investigation lead: allocator behavior, bounds-check elimination, hash map layout, goroutine versus thread scheduling, atomic codegen, mmap wrapper overhead, and parser details can all move a result.

## Current Results

These charts are generated from tracked historical curated CSVs in `results/curated/`, so they can be regenerated from a fresh clone with `make charts`. They are upper-bound snapshots from this machine, dataset shape, and original benchmark pass. Fresh local measurements come from `make run`, and repeated local runs use median throughput as the headline.

![Best local-hashset throughput](results/charts/local_hashset_best_throughput.svg)

![Local-hashset worker scaling](results/charts/local_hashset_worker_scaling.svg)

![High-cardinality variant comparison](results/charts/highcard_variant_best_throughput.svg)

See [results/README.md](results/README.md) for datasets, constraints, caveats, and CSV provenance.

## Lessons

The lessons follow one pipeline and change it one stage at a time:

```text
read lines -> buffer -> mmap -> byte parser -> worker chunks -> local state -> merge -> count
```

See the [Lessons pipeline map](lessons/README.md#pipeline-map) for how each stage maps to the tutorial.

1. [Naive Line Reading](lessons/01-naive-readline.md)
2. [Buffered Reading](lessons/02-buffered-reading.md)
3. [Memory-Mapped I/O](lessons/03-mmap.md)
4. [Zero-Allocation Byte Parsing](lessons/04-byte-parser.md)
5. [Atomic Bitmap](lessons/05-atomic-bitmap.md)
6. [Thread-Local Bitmap](lessons/06-thread-local-bitmap.md)
7. [Low-Cardinality Hash Sets](lessons/07-low-cardinality-hashset.md)
8. [Worker Scaling](lessons/08-worker-scaling.md)
9. [Benchmark Methodology](lessons/09-benchmark-methodology.md)
10. [Choosing the Design](lessons/10-choosing-the-design.md)

Each step has runnable source in both languages:

```text
implementations/
├── go/
│   ├── step01-naive/
│   ├── step02-buffered/
│   ├── step03-mmap/
│   ├── step04-byte-parser/
│   ├── step05-atomic-bitmap/
│   ├── step06-local-bitmap/
│   ├── step07-local-hashset/
│   └── benchmark/
└── rust/
    ├── step01-naive/
    ├── step02-buffered/
    ├── step03-mmap/
    ├── step04-byte-parser/
    ├── step05-atomic-bitmap/
    ├── step06-local-bitmap/
    ├── step07-local-hashset/
    └── benchmark/
```

## Quick Start

LineRate is Linux-first. The benchmark path uses `mmap`, `/proc` resource counters, `perf`, and optional page-cache controls that are Linux-specific. The tutorial source can still be useful elsewhere, but the published measurements and automation assume Linux.

Choose a dataset size in GiB, choose an approach by lesson name, run:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset
```

The runner checks the machine first. If disk, tools, OS, or memory checks fail, it prints the failed checks as a table and stops. If checks pass, it prints a run plan, runs the test suite quietly, generates missing data, validates the dataset, builds binaries, runs the benchmark, prints a compact summary, and links to a chart for that run.

`APPROACH` selects the lesson implementation or benchmark method. Dataset cardinality is chosen automatically from the selected approach and dataset size; `DATASET_UNIQUE=...` is available for deliberate workload-shape experiments.

Dataset inputs:

| Input | Meaning |
|---|---|
| `DATASET_GB=0.000001` | smoke dataset |
| `DATASET_GB=1` | 1 GiB dataset |
| `DATASET_GB=10` | 10 GiB dataset |
| `DATASET_UNIQUE=10000000` | optional explicit cardinality override |

Approaches:

| APPROACH | Runs |
|---|---|
| `step-01-naive` | lesson 01 implementation |
| `step-02-buffered` | lesson 02 implementation |
| `step-03-mmap` | lesson 03 implementation |
| `step-04-byte-parser` | lesson 04 implementation |
| `step-05-atomic-bitmap` | lesson 05 benchmark variant |
| `step-06-local-bitmap` | lesson 06 benchmark variant |
| `step-07-local-hashset` | lesson 07 benchmark variant |
| `step-08-worker-scaling` | lesson 08 worker matrix |
| `full` | all benchmark variants |

The runner picks repetitions and worker counts automatically from the dataset and approach. Benchmark runs sweep `1 2 4 8 16 24 32` workers when that is suitable; smoke-sized tutorial checks use one worker. Memory-heavy local-bitmap rows that are unsafe for the current machine are recorded as skipped rows instead of stopping safe variants. `RUN_REPS=...` and `WORKERS="1 2 4"` are available for custom experiments.

Run the first lesson on a smoke-sized dataset:

```bash
make run DATASET_GB=0.000001 APPROACH=step-01-naive
```

Run the optimized hash-set method on a 1 GiB dataset:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset
```

Run the worker-scaling experiment:

```bash
make run DATASET_GB=1 APPROACH=step-08-worker-scaling
```

Build the final benchmark binaries:

```bash
make build
```

Run all benchmark variants for a visual full-matrix demo, including memory-heavy bitmap variants:

```bash
make run DATASET_GB=0.01 APPROACH=full
```

`full` includes every benchmark variant, so it is wider and slower than a single-approach run. At `DATASET_GB=0.01`, the runner keeps the full worker sweep for a useful visual chart but automatically uses one repetition to keep the demo quick. It also includes `local-bitmap`, which can allocate roughly `(workers + 1) * 512 MiB` per process. The runner auto-limits unsafe local-bitmap worker rows and reports them as skipped. `DATASET_GB=1` or larger is better reserved for a more serious full matrix.

## Test And Reproduce

Run the full verification path:

```bash
make verify
```

That target checks the local machine, runs the benchmark/tool/lesson tests, and verifies that SVG chart generation is deterministic from the current working tree. Passing commands print a compact status table; detailed command output is shown only when something fails.

The same checks can be run manually:

```bash
make test
make charts
git diff --exit-code -- results/charts
```

The explicit `git diff` check verifies that committed chart files are up to date.

Check the machine before larger dataset tiers:

```bash
make check-machine CHECK_TIER=development
make check-machine CHECK_TIER=stable
make check-machine CHECK_TIER=published
```

`check-machine` verifies the Linux environment, required tools, free disk for the selected tier, available memory, and tracked chart CSV inputs. The bitmap line is an estimate by default; normal `make run` skips unsafe local-bitmap worker rows automatically. Strict bitmap memory enforcement is available explicitly:

```bash
make check-machine CHECK_TIER=stable CHECK_BITMAP=1 CHECK_BITMAP_WORKERS=32
```

## Reproduction Tiers

| Tier | Command | Purpose |
|---|---|---|
| Smoke | `make check-machine CHECK_TIER=smoke && make test-steps` | verifies every lesson returns the right shape of result |
| Development | `make run DATASET_GB=1 APPROACH=step-07-local-hashset` | quick local throughput iteration |
| Stable comparison | `make run DATASET_GB=10 APPROACH=step-07-local-hashset` | less noise from smoke-sized inputs |
| Published-style | `make run DATASET_GB=100 APPROACH=step-07-local-hashset` | requires controlled disk, RAM, cache, and thermal conditions |

## Requirements

Recommended baseline:

- Linux with GNU Make, Bash, and Python 3.
- Go 1.23 or newer.
- Rust stable with edition 2021 support.
- At least 2 GiB free disk for smoke-sized and 1 GiB tutorial runs.
- At least 15 GiB free disk for the default 10 GiB development dataset.
- At least 120 GiB free disk for the tracked 100 GiB-style benchmark pass.
- More RAM for bitmap-heavy matrices: `local-bitmap` needs roughly `(workers + 1) * 512 MiB` per process.

Optional Linux-only tools:

- `perf` for low-level hardware-counter runs through `scripts/perf_stat.sh`.
- `sudo` or root for cold-cache runs that drop `/proc/sys/vm/drop_caches`.
- `/proc` for peak RSS and page-fault metrics in benchmark output. When unavailable, those fields report `-1`.

Containers are fine for build and smoke-test convenience. Container benchmark results are performance-authoritative only when CPU, memory, filesystem, and cache behavior are carefully controlled.

## Benchmark Methods

Use `make run` to choose a dataset size and method:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset WORKERS=16
```

Variants:

- `atomic-bitmap`: one shared bitmap updated with atomics.
- `local-bitmap`: one full IPv4 bitmap per worker, merged at the end.
- `local-hashset`: one small set per worker, best for low-cardinality files.
- `streaming-hashset`: buffered non-mmap hash set for mmap vs streaming comparisons.

## Choosing a Variant

| Workload Shape | Start With | Reason |
|---|---|---|
| Huge file, low uniqueness | `local-hashset` | small worker-local state and tiny merge |
| High uniqueness | `atomic-bitmap` or `local-bitmap` | fixed bitmap representation can pay off |
| Memory-constrained machine | `local-hashset` or `streaming-hashset` | avoids per-worker full IPv4 bitmaps |
| Cold disk-bound run | conservative worker counts | storage and page faults may dominate |
| Repeated hot IPs | avoid shared atomic bitmap | repeated writes can contend on hot bitmap words |

See [Choosing the Design](lessons/10-choosing-the-design.md) for the longer version.

## Production Caveats

LineRate is a benchmark and tutorial, not a production IP-processing library:

- IPv6 is out of scope.
- Invalid input behavior is intentionally strict.
- mmap does not apply to sockets, pipes, or every deployment environment.
- bitmap variants can exceed memory limits in small containers.
- results depend on input distribution, disk, RAM, CPU, kernel, filesystem, and cache state.

## Repo Map

- `implementations/`: [runnable Go and Rust code](implementations/README.md) for every lesson plus the final benchmark binaries.
- `lessons/`: the tutorial narrative.
- `tools/generator/`: deterministic dataset generator.
- `tools/validator/`: reference validator.
- `scripts/`: build, benchmark, plotting, perf, and tutorial-runner scripts.
- `results/`: sample CSV-derived summaries and SVG charts.
- `docs/`: design notes, benchmark methodology, memory notes, and concurrency notes.

## Why This Exists

Large-file processing is rarely about one clever trick. The fastest version depends on the input distribution, the parser, the memory footprint, the synchronization strategy, and where the hardware bottleneck actually is. LineRate keeps those tradeoffs visible by making each step runnable.
