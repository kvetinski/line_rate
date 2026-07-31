# Implementations

This directory contains runnable snapshots for the LineRate lessons. The lesson files explain the idea; these folders keep the code for that idea easy to inspect and run.

For the quickest correctness review, start at the repository root:

```bash
make smoke
```

This uses tiny deterministic workloads, validates their expected cardinality, builds the maintained Go and Rust binaries, and compares representative variants. Its timings are deliberately non-authoritative.

To execute one tutorial snapshot through the repository runner:

```bash
make tutorial DATASET_GB=0.000001 STEP=step-04-byte-parser
```

This handles deterministic dataset generation, validation, machine checks, and
the selected tutorial executable. Lessons 01–04 are execution demonstrations;
their simple `results.csv` and chart are not versioned benchmark evidence and
cannot be published.

Maintained benchmark approaches 05–08 and `full` use the v1 evidence path:

```bash
make run DATASET_GB=0.01 APPROACH=step-07-local-hashset
```

That path records builds and provenance, raw observations, robust summaries,
and checksums in an atomic run directory. Direct folder runs remain useful for
source inspection, but they expect an existing input file and bypass the
runner's safety, provenance, and publication checks.

## Folder Map

| Lesson | `APPROACH` | Go | Rust | Main Idea |
|---:|---|---|---|---|
| [01](../lessons/01-naive-readline.md) | `step-01-naive` | [go/step01-naive](go/step01-naive) | [rust/step01-naive](rust/step01-naive) | line reading, library parser, set |
| [02](../lessons/02-buffered-reading.md) | `step-02-buffered` | [go/step02-buffered](go/step02-buffered) | [rust/step02-buffered](rust/step02-buffered) | larger buffered reads |
| [03](../lessons/03-mmap.md) | `step-03-mmap` | [go/step03-mmap](go/step03-mmap) | [rust/step03-mmap](rust/step03-mmap) | mmap and byte-range scanning |
| [04](../lessons/04-byte-parser.md) | `step-04-byte-parser` | [go/step04-byte-parser](go/step04-byte-parser) | [rust/step04-byte-parser](rust/step04-byte-parser) | IPv4 parsing directly from bytes |
| [05](../lessons/05-atomic-bitmap.md) | `step-05-atomic-bitmap` | [go/step05-atomic-bitmap](go/step05-atomic-bitmap) | [rust/step05-atomic-bitmap](rust/step05-atomic-bitmap) | shared exact bitmap with atomic updates |
| [06](../lessons/06-thread-local-bitmap.md) | `step-06-local-bitmap` | [go/step06-local-bitmap](go/step06-local-bitmap) | [rust/step06-local-bitmap](rust/step06-local-bitmap) | one full bitmap per worker |
| [07](../lessons/07-low-cardinality-hashset.md) | `step-07-local-hashset` | [go/step07-local-hashset](go/step07-local-hashset) | [rust/step07-local-hashset](rust/step07-local-hashset) | one small set per worker |
| [08](../lessons/08-worker-scaling.md) | `step-08-worker-scaling` | [go/benchmark](go/benchmark) | [rust/benchmark](rust/benchmark) | final variants across worker counts |

Lessons [09](../lessons/09-benchmark-methodology.md) and [10](../lessons/10-choosing-the-design.md) are about measurement and design selection, so they use the final benchmark folders and scripts rather than separate step folders.

## Snapshot Code And Benchmark Code

The `stepXX-*` folders are tutorial snapshots. Some code is duplicated across steps so each step shows exactly what changed without following a shared abstraction across the whole project.

The `benchmark` folders are the maintained final implementations. They contain the variants used by `make build`, `make smoke`, `make run`, and evidence generation. Every successful runner row must match the validator's expected unique count before it can enter a summary.

The repository deliberately keeps each lesson as a standalone Go module or
Cargo package instead of adding root Go/Cargo workspaces. A root workspace was
considered, but it would couple tutorial snapshots to one dependency and lock
file lifecycle and make individual lessons less self-contained. The root
Makefile still discovers and formats, lints, and tests every module, while
shared parser cases in `tests/parser_golden.tsv` and the maintained benchmark
contracts prevent the important behavior from drifting.

Portable builds are the default reproducible profile. The optional native-machine profile is recorded separately and should not be treated as a universally fair language ranking. See the [benchmark protocol](../docs/benchmark_methodology.md) and [evidence policy](../docs/evidence.md).

## Language Layout

- [go/](go): standalone Go modules for each step plus the maintained benchmark module.
- [rust/](rust): standalone Cargo projects for each step plus the maintained benchmark crate.
