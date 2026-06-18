# Benchmark Methodology

## Concept

Performance claims need context. LineRate records enough information to keep results interpretable: dataset shape, cache mode, repetitions, worker count, build mode, machine metadata, and failure rows.

## Run It

Run the standard benchmark flow:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset RUN_REPS=3
```

Run a larger worker-scaling pass:

```bash
make run DATASET_GB=10 APPROACH=step-08-worker-scaling RUN_REPS=3
```

Regenerate charts from tracked curated CSVs:

```bash
make charts
```

## What Changes

Compared with lesson 08, the focus moves from implementation design to measurement design. The benchmark now treats environment, cache mode, repetitions, failures, and metadata as part of the result.

## What Did Not Change

The benchmark still measures exact IPv4 deduplication. Methodology does not make a variant faster; it makes the result easier to reproduce and interpret.

## Expected Output

Dataset generation prints key/value fields and writes a metadata sidecar:

```text
output=...
metadata=...
target_bytes=...
written_bytes=...
requested_unique=...
actual_unique=...
status=ok
```

Benchmark runs print:

```text
results/bench_warm_<timestamp>.csv
results/bench_warm_<timestamp>.metadata.txt
```

An abbreviated successful CSV row looks like:

```text
timestamp,cache_mode,language,variant,workers,run,status,file_bytes,unique,duration_ms,throughput_gb_s
2026-06-17T04:08:52Z,warm,rust,local-hashset,1,1,ok,1080,5,0,0.0061
```

Newer rows also include phase timing, peak RSS, minor page faults, major page faults, exit code, and error text. Failed runs stay in the CSV with `status=failed` so the matrix does not silently hide broken configurations.

## Bottleneck

Bad methodology becomes its own bottleneck. If cache state, dataset cardinality, build flags, or failed rows are unclear, the numbers are hard to trust even if the code is fast.

## How To Confirm The Bottleneck

Useful evidence for benchmark-quality issues:

- high variance across repetitions
- missing metadata for machine, dataset, or build flags
- warm and cold rows mixed in one headline
- failed runs silently absent from a chart or summary
- charts that cannot be regenerated from tracked CSVs

## Common Wrong Conclusion

"The fastest row is the truth" is not enough. A single best run is an upper bound; repeated runs, medians, cache mode, and metadata make the number useful.

## Result Caveat

Avoid summarizing warm and cold results together unless the comparison is explicitly about cache state. A 100 GiB input on a 15 GiB machine is best-effort preloaded, not fully warm in page cache.

Use median throughput as the headline for repeated runs. Best observed throughput is useful as an upper bound, but it is not sufficient on its own.

## Why This Matters

The goal is not a one-off leaderboard. The goal is a repeatable lab where someone can inspect the data, rerun the scripts, and understand why one design wins for one workload.

## Takeaway

Benchmark results are only as useful as the metadata and caveats attached to them.

Useful commands:

```bash
scripts/summarize.py results/bench_warm_<timestamp>.csv --markdown results/sample_summary.md
make run DATASET_GB=1 APPROACH=step-07-local-hashset WORKERS=2 RUN_REPS=3
```

Next: [Choosing the Design](10-choosing-the-design.md)
