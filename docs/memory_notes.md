# Memory Optimization Notes

Exact IPv4 deduplication has a compact direct representation, but compact
relative to the address space does not mean cheap relative to a workload.

## Bitmap Size

IPv4 has `2^32` possible addresses:

```text
2^32 bits = 536,870,912 bytes = 512 MiB
          = 67,108,864 u64 words
```

That fixed allocation represents addresses that may never appear.

## Shared Bitmap

The atomic variant uses one 512 MiB bitmap. Its address-space memory is fixed,
but every record performs an atomic update.

On low-cardinality or skewed data, many workers can revisit a small set of
words. The footprint remains fixed while cache-line ownership traffic rises.

## Worker-Local Bitmaps

The local variant allocates one full bitmap per active range and a final merge
bitmap:

```text
approximate peak = (workers + 1) * 512 MiB
```

Examples:

```text
1 worker  + merge = 1 GiB
8 workers + merge = 4.5 GiB
32 workers + merge = 16.5 GiB
```

The collect phase allocates and writes local bitmaps. The merge/count phase
allocates the final bitmap, streams the local words, ORs them, and counts set
bits. Low cardinality does not reduce those costs.

The evidence runner checks this estimate against current `MemAvailable`.
Required rows that are unsafe fail the run; they do not disappear from a
publishable matrix.

## Worker-Local Hash Sets

Hash-set state grows with observed values. When each worker sees a small
repeated key set, its active state can fit in cache and the final merge can be
small.

As cardinality rises, allocation, hashing, load factor, and irregular memory
access grow. A bitmap can then become the better starting candidate despite
its fixed cost.

This is the core investigation:

```text
universal fixed representation
versus
state proportional to observed workload
```

Neither wins independently of data shape.

## Mapped File Memory

Mapping a file does not allocate anonymous memory equal to its full size, but
pages become resident as they are faulted and accessed. The OS decides what
remains in page cache.

`preloaded` means the validator counted records and computed SHA-256 in one
sequential scan, which was the final intentional preload. It does not
guarantee residency. A dataset larger than available RAM cannot be described
as fully memory-resident without additional evidence.

For mapped variants, page faults during scanning occur inside the algorithm
duration. Mapping creation occurs before it.

## Memory-Bandwidth Ceiling

Once parsing is efficient and input pages are available, work can become a
memory-system experiment:

- scan mapped bytes;
- decode digits and delimiters;
- update dedup state;
- merge worker state;
- count final entries.

Adding workers can then increase cache pressure, scheduling, and merge work
without increasing useful bandwidth.

## NUMA

On multi-node systems, first-touch placement and cross-node access matter,
especially for multi-GiB local bitmap configurations. LineRate records
discoverable NUMA topology but does not pin threads or control memory policy.

For a serious NUMA investigation, constrain affinity and placement externally,
record the exact commands as limitations, and compare like-for-like runs.

## What To Measure

Use the evidence output before reaching for a single throughput number:

- peak RSS;
- minor and major faults;
- parse/collect versus merge/count duration;
- median, MAD, IQR, and sample count;
- worker scaling;
- dataset cardinality and distribution;
- available memory, cgroup memory limit, and NUMA topology.

`scripts/perf_stat.sh --help` describes optional hardware counters. Counter
permissions and multiplexing limitations must remain part of the
interpretation.

See [Concurrency Notes](concurrency_notes.md) and [Benchmark
Methodology](benchmark_methodology.md).
