# LineRate

LineRate is a tutorial-first systems performance lab for one simple problem:

> Given a huge file with one IPv4 address per line, count the unique addresses as fast as possible.

The project walks from naive line reading to mmap, zero-allocation parsing, atomics, thread-local state, and low-cardinality data structures in both Go and Rust. The point is not "Rust vs Go." The point is learning how memory layout, synchronization, parsing, and data shape change throughput.

## Main Finding

For huge files with low uniqueness, the fastest design is not the biggest bitmap. It is a small thread-local hash set.

In the tracked 100 GiB preloaded run with 1100 unique IPs, `local-hashset` reached 1.6561 GiB/s in Rust and 1.4483 GiB/s in Go on this machine. The important lesson is the shape of the data: when almost every line repeats one of a small set of IPs, cache-resident worker-local sets avoid the cost of allocating, zeroing, merging, and scanning full IPv4 bitmaps.

The high-cardinality chart shows the other side of the tradeoff: when uniqueness rises, bitmap variants become competitive because their fixed address-space representation starts to pay for itself.

## Current Results

These charts are generated from tracked curated CSVs in `results/curated/`, so they can be regenerated from a fresh clone with `make charts`.

![Best local-hashset throughput](results/charts/local_hashset_best_throughput.svg)

![Local-hashset worker scaling](results/charts/local_hashset_worker_scaling.svg)

![High-cardinality variant comparison](results/charts/highcard_variant_best_throughput.svg)

See [results/README.md](results/README.md) for datasets, constraints, caveats, and CSV provenance.

## Lessons

1. [Naive Line Reading](lessons/01-naive-readline.md)
2. [Buffered Reading](lessons/02-buffered-reading.md)
3. [Memory-Mapped I/O](lessons/03-mmap.md)
4. [Zero-Allocation Byte Parsing](lessons/04-byte-parser.md)
5. [Atomic Bitmap](lessons/05-atomic-bitmap.md)
6. [Thread-Local Bitmap](lessons/06-thread-local-bitmap.md)
7. [Low-Cardinality Hash Sets](lessons/07-low-cardinality-hashset.md)
8. [Worker Scaling](lessons/08-worker-scaling.md)
9. [Benchmark Methodology](lessons/09-benchmark-methodology.md)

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

Generate a tiny dataset and smoke-test every lesson implementation:

```bash
make test-steps
```

Generate a 1 GiB dataset:

```bash
make gen-small
```

Run all tutorial steps on that dataset, including the memory-heavy bitmap steps:

```bash
make run-steps DATA_FILE=./data/ips_1gb.txt
```

Build the final benchmark binaries:

```bash
make build
```

Run the safe optimized benchmark matrix:

```bash
make bench-warm BENCH_FILE=./data/ips_1gb.txt BENCH_REPS=3
```

The default benchmark matrix uses `local-hashset` and conservative worker counts. Use `make bench-full` only when you intentionally want the memory-heavy bitmap variants too.

## Final Benchmark CLI

The benchmark binaries expose the same interface:

```bash
./bin/ipdedup-rust --variant local-hashset --workers 16 --file ./data/ips_1gb.txt
./bin/ipdedup-go   --variant local-hashset --workers 16 --file ./data/ips_1gb.txt
```

Variants:

- `atomic-bitmap`: one shared bitmap updated with atomics.
- `local-bitmap`: one full IPv4 bitmap per worker, merged at the end.
- `local-hashset`: one small set per worker, best for low-cardinality files.

## Repo Map

- `implementations/`: runnable Go and Rust code for every lesson plus the final benchmark binaries.
- `lessons/`: the tutorial narrative.
- `tools/generator/`: deterministic dataset generator.
- `tools/validator/`: reference validator.
- `scripts/`: build, benchmark, plotting, perf, and tutorial-runner scripts.
- `results/`: sample CSV-derived summaries and SVG charts.
- `docs/`: design notes, benchmark notes, memory notes, concurrency notes, and the preserved planning notes.

## Why This Exists

Large-file processing is rarely about one clever trick. The fastest version depends on the input distribution, the parser, the memory footprint, the synchronization strategy, and where the hardware bottleneck actually is. LineRate keeps those tradeoffs visible by making each step runnable.
