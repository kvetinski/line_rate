# Worker Scaling

## Concept

More workers are not automatically faster. Worker count is an input to the experiment, not a constant to maximize.

LineRate can hit several ceilings:

- disk throughput in cold-cache runs
- page fault overhead with mmap
- memory bandwidth in best-effort warm runs
- atomic contention in `atomic-bitmap`
- merge bandwidth in `local-bitmap`

## What Changes

Compared with lesson 07, the algorithm is no longer changing. The experiment changes worker count to reveal where the implementation stops scaling.

## What Did Not Change

The file, parser, variant, cache mode, and dataset cardinality must stay fixed while worker count changes. Otherwise the scaling curve is mixing multiple experiments.

## Run It

Use the safe benchmark matrix first:

```bash
make run DATASET_GB=1 APPROACH=step-08-worker-scaling RUN_REPS=3
```

To choose worker counts explicitly:

```bash
make run DATASET_GB=1 APPROACH=step-08-worker-scaling WORKERS="2 4 8 16 24 32" RUN_REPS=3
```

## Expected Output

The script prints the generated CSV and metadata paths:

```text
results/bench_warm_<timestamp>.csv
results/bench_warm_<timestamp>.metadata.txt
```

Each CSV row includes language, variant, worker count, run number, status, duration, throughput, and any error text.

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
