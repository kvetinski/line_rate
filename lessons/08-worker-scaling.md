# Worker Scaling

## Concept

More workers are not automatically faster. Worker count is an input to the experiment, not a constant to maximize.

LineRate can hit several ceilings:

- disk throughput in cold-cache runs
- page fault overhead with mmap
- memory bandwidth in best-effort warm runs
- atomic contention in `atomic-bitmap`
- merge bandwidth in `local-bitmap`

## Mental Model

Worker count is a measurement variable. A scaling curve asks where the program stops turning more parallelism into more throughput.

The shape of the curve is evidence: early gains show parallel work, flat regions show a shared ceiling, and regressions show coordination or memory pressure.

## What Changed

Compared with lesson 07, the algorithm is no longer changing. The experiment changes worker count to reveal where the implementation stops scaling.

## What Did Not Change

The file, parser, variant, cache mode, and dataset cardinality must stay fixed while worker count changes. Otherwise the scaling curve is mixing multiple experiments.

The chunking contract must also stay fixed. Adding workers changes how many newline-aligned byte ranges are scanned, not which records exist. Every worker count must preserve the same unique count for the same file.

## Correctness Invariants

Before interpreting a scaling curve, verify the parallel split still has the same semantics as a single scan:

- no line is skipped
- no line is parsed twice
- chunk starts align to the first full line in the range
- chunk ends stop after a full line
- final lines without trailing newlines are handled
- empty input returns zero unique values
- invalid-line behavior is consistent across worker counts, Go, and Rust

If the unique count changes when worker count changes, the benchmark is measuring a correctness bug, not scaling. See [Concurrency Notes](../docs/concurrency_notes.md) for the full chunking contract.

## Run It

Use the safe benchmark matrix first:

```bash
make run DATASET_GB=1 APPROACH=step-08-worker-scaling RUN_REPS=3
```

To choose worker counts explicitly:

```bash
make run DATASET_GB=1 APPROACH=step-08-worker-scaling WORKERS="1 2 4 8 16 24 32" RUN_REPS=3
```

## Expected Output

The runner prints the generated CSV, metadata, chart paths, and a final `Results` table. The table reports the best worker count per language and approach by median throughput:

```text
Lang   Approach                     Workers Runs Median ms  Median GiB/s Best GiB/s   Unique
------ ---------------------------- ------- ---- --------- ------------- ---------- --------
go     local-hashset                 varies    3    varies        varies     varies     1100
rust   local-hashset                 varies    3    varies        varies     varies     1100
```

The CSV keeps every worker/run row, including skipped or failed rows, so the chart and raw data still show the full scaling matrix.

## Bottleneck

If throughput stops improving, the program may be bottlenecked outside normal CPU instruction throughput. If throughput gets worse, extra workers may be adding contention, cache pressure, scheduling overhead, or merge cost.

## Observed Result

On the tracked 1 GiB low-cardinality `local-hashset` run, scaling improves sharply at first and then flattens:

| Language | 1 worker | 16 workers | 32 workers |
|---|---:|---:|---:|
| Rust | ~0.40 GiB/s | best 2.6794 GiB/s | best 2.6451 GiB/s |
| Go | ~0.27 GiB/s | best 1.9640 GiB/s | best 1.7725 GiB/s |

The lesson is not that 16 is always best. The lesson is that the curve gives evidence: after a point, more workers mostly add overhead or compete for the same memory subsystem. See [results/charts/local_hashset_worker_scaling.svg](../results/charts/local_hashset_worker_scaling.svg).

## How To Confirm The Bottleneck

Useful evidence for this step:

- throughput flattening while CPU count still increases
- phase timing showing merge/count growth
- page faults dominating cold-cache runs
- cache misses, context switches, or stalled cycles rising with worker count

## Common Wrong Conclusion

"More workers means more throughput" fails once the shared bottleneck moves to memory bandwidth, cache coherence, merge work, disk, or scheduling.

## Result Caveat

The best worker count is machine-specific. A worker count copied from one laptop or server is only a starting point for a new measurement.

## Why This Matters

Systems performance is a measurement discipline. Scaling curves show whether an optimization actually exposes more hardware parallelism or just moves the bottleneck.

## Takeaway

Plot worker scaling before declaring a parallel design successful.

Final benchmark implementations:

- [Go benchmark](../implementations/go/benchmark)
- [Rust benchmark](../implementations/rust/benchmark)

Next: [Benchmark Methodology](09-benchmark-methodology.md)
