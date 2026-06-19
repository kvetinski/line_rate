# Implementations

This directory contains runnable snapshots for the LineRate lessons. The lesson files explain the idea; these folders keep the code for that idea easy to inspect and run.

Normal tutorial runs start from the repository root with `make run`:

```bash
make run DATASET_GB=0.000001 APPROACH=step-04-byte-parser
```

That path handles dataset generation, validation, machine checks, builds, summaries, and charts. Direct folder runs are useful for source inspection, but they expect an existing input file and bypass the runner's safety checks.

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

The `benchmark` folders are the maintained final benchmark implementations. They contain the variants used by `make build`, `make run`, chart generation, and the larger result matrix.

## Language Layout

- [go/](go): standalone Go modules for each step plus the maintained benchmark module.
- [rust/](rust): standalone Cargo projects for each step plus the maintained benchmark crate.
