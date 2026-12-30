# Worker Scaling

## Concept

More workers are not automatically faster. Worker count is an input to the experiment, not a constant to maximize.

LineRate can hit several ceilings:

- disk throughput in cold-cache runs
- page fault overhead with mmap
- memory bandwidth in preloaded runs, without assuming full residency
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
make run DATASET_GB=1 APPROACH=step-08-worker-scaling
```

To choose worker counts explicitly:

```bash
make run DATASET_GB=1 APPROACH=step-08-worker-scaling WORKERS="1 2 4 8 16 24 32"
```

## Expected Output

The runner prints a versioned run directory, manifest, raw measurements,
robust summary and charts. The summary lists every configuration and reports
variability, process CPU and peak RSS. This excerpt illustrates one worker
count for each language.

```text
Language Variant        Workers n Median GiB/s MAD     IQR     Unique
go       local-hashset  varies  5 varies       varies  varies  1100
rust     local-hashset  varies  5 varies       varies  varies  1100
```

The CSV keeps every warm-up, measurement, skipped, failed, and incorrect row.
Only measured, successful, correctness-passing rows enter summaries.

## Bottleneck

If throughput stops improving, the program may be bottlenecked outside normal CPU instruction throughput. If throughput gets worse, extra workers may be adding contention, cache pressure, scheduling overhead, or merge cost.

## Verified example

On the [1,100-address workload](../results/published/scaling-20261230T060212Z-9714292-1100u/summary.md),
the Rust median increased from 4.108 GiB/s at eight workers to 4.149 GiB/s
at sixteen. At the same time the IQR widened from 0.207 to 0.601 GiB/s and
median process CPU increased from 644% to 1,081%. Eight workers make a
reasonable starting point on this host when CPU budget matters.

## Historical Observation

> **Historical exploratory evidence with incomplete environment provenance.**

The retained 1 GiB low-cardinality local-hashset data has three observations
per worker/language configuration. Its medians show an initial rise followed
by a flatter or regressing region:

| Language | 1 worker median | 16 workers median | 32 workers median | n |
|---|---:|---:|---:|---:|
| Rust | 0.3960 GiB/s | 2.6533 GiB/s | 2.4262 GiB/s | 3 |
| Go | 0.2694 GiB/s | 1.9114 GiB/s | 1.7725 GiB/s | 3 |

The incomplete machine provenance prevents attributing the shape to one
specific subsystem. It is evidence to investigate a shared ceiling, not proof
that 16 workers is generally optimal. See the [historical exploratory
chart](../results/charts/local_hashset_worker_scaling.svg).

## How To Confirm The Bottleneck

Useful evidence for this step:

- throughput flattening while CPU count still increases
- phase timing showing merge/count growth
- page faults dominating cold-cache runs
- cache misses, context switches, or stalled cycles rising with worker count

## Common Wrong Conclusion

"More workers means more throughput" fails once the shared bottleneck moves to memory bandwidth, cache coherence, merge work, disk, or scheduling.

## Result Caveat

The selected worker count is machine-specific. A count copied from one laptop
or server is only a starting point for a new measurement.

## Why This Matters

Systems performance is a measurement discipline. Scaling curves show whether an optimization actually exposes more hardware parallelism or just moves the bottleneck.

## Takeaway

Plot worker scaling before declaring a parallel design successful.

Final benchmark implementations:

- [Go benchmark](../implementations/go/benchmark)
- [Rust benchmark](../implementations/rust/benchmark)

Next: [Benchmark Methodology](09-benchmark-methodology.md)
