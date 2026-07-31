# Concurrency Notes

LineRate uses the same high-level model in Go and Rust:

```text
immutable input
  -> newline-aligned ranges
  -> one worker per nonempty range
  -> shared or worker-owned state
  -> join
  -> merge/count
```

The variants differ primarily in where mutable state lives.

## Chunking Contract

Parallel scanning is correct only if splitting preserves exactly the same
records as a single scan. The chunker guarantees:

- byte ranges cover the input from zero to length;
- ranges are contiguous and do not overlap;
- candidate boundaries advance to a newline;
- no worker starts in the middle of a line;
- no record is skipped or parsed twice;
- the final record works without a newline;
- CRLF remains part of the parser contract;
- empty input returns zero;
- more requested workers than records does not change the answer.

The chunker may return fewer ranges than requested workers. Preserving record
boundaries is more important than creating idle work.

Go and Rust tests cover zero workers, empty input, tiny records, uneven
boundaries, missing final newline, and worker counts greater than record count.
`make smoke` adds whole-program comparison with the validator.

## Shared Atomic Bitmap

One bitmap holds one bit for each IPv4 value. Workers update it with atomic OR.
The operation is idempotent, so duplicate observations remain correct.

Relaxed ordering is sufficient for individual bit updates: no record depends
on the ordering of another record, and joining workers establishes the point at
which the final bit pattern is read.

The performance cost can include:

- an atomic read-modify-write per record;
- cache-line ownership transfer;
- many workers revisiting the same words for repeated addresses;
- diminishing or negative worker scaling.

Logical independence does not imply hardware independence.

## Worker-Local Bitmap

Each worker writes normal words in a private 512 MiB bitmap. Joining workers
removes hot-path synchronization, then the main thread ORs every bitmap into a
final bitmap.

The trade is explicit:

```text
less cache-coherence traffic
for
workers * 512 MiB + merge allocation and bandwidth
```

Worker ownership removes data races. It does not remove allocation, zeroing,
NUMA placement, memory bandwidth, or merge costs.

## Worker-Local Hash Set

Each worker inserts parsed values into a private set. After joining, one thread
merges the sets.

For low-cardinality input, worker state can remain small and cache-friendly.
For high-cardinality input, hash-table allocation and pointer-heavy access can
dominate. The design is workload-sensitive rather than universally faster.

## Join And Error Propagation

Workers return an error containing the byte offset of malformed input. The
caller joins every worker before reading or merging final state. An invalid
record fails the observation; partial state never becomes a successful count.

The evidence runner separately compares the successful count with the
validator. A concurrency bug that silently changes the answer becomes
`correctness_failed`, not a fast row.

## Race Detection

Go's maintained benchmark and tools run under the race detector in:

```bash
make race
```

Rust's ownership rules prevent ordinary data races in local-state variants.
The atomic variant uses explicit atomic updates, while scoped threads ensure
input and shared-state borrows cannot outlive the join.

## Scaling Interpretation

More workers can stop helping because of:

- disk bandwidth in cold-dropped runs;
- page faults during mapped scanning;
- memory bandwidth in preloaded runs;
- cache coherence for shared atomics;
- allocation and merge bandwidth for local bitmaps;
- scheduling overhead and limited CPU affinity;
- NUMA placement or cgroup limits.

A worker curve is descriptive of one machine, dataset, build profile, and cache
mode. The v1 evidence runner records a balanced execution order so worker count
is not confounded with one fixed time-of-run position.

## Practical Rule

Treat worker count as an experimental variable. If the unique count changes,
stop: that is a correctness failure. If throughput flattens, investigate the
new shared bottleneck before adding more parallelism.

See [Design And Measurement Boundaries](design.md) and [Memory Optimization
Notes](memory_notes.md).
