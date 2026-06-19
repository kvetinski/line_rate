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

## Environment Checklist

Benchmark results need the machine context that shaped them:

```text
Machine:
- CPU model:
- physical cores / logical threads:
- RAM:
- disk model:
- filesystem:
- OS and kernel:
- CPU governor:
- bare metal / VM / container:
- thermal constraints:
- NUMA topology, if relevant:
```

LineRate writes a `*.metadata.txt` sidecar for each benchmark CSV with git state, Go/Rust versions, build flags, OS/kernel, CPU model, logical CPU count, memory, input bytes, dataset settings, cache mode, variants, workers, repetitions, and estimated bitmap peak memory.

Some details still require manual notes: disk model, filesystem, CPU governor, thermal behavior, and whether the run happened on bare metal, in a VM, or in a container. The longer checklist lives in [docs/benchmark_methodology.md](../docs/benchmark_methodology.md).

## Expected Output

Benchmark runs print a compact plan, machine preflight table, run progress table, final `Results` table, and artifact paths. The CSV contains the full matrix behind that summary:

```text
timestamp,cache_mode,language,variant,workers,run,status,exit_code,file_bytes,unique,duration_ms,parse_collect_ms,merge_count_ms,throughput_gb_s,peak_rss_kib,minor_page_faults,major_page_faults,error
2026-06-17T04:08:52Z,warm,rust,local-hashset,1,1,ok,0,1080,5,0,0,0,0.0061,12345,10,0,
```

Rows can also have `status=skipped` or `status=failed`. Those rows stay in the CSV with an error message so unsuitable worker counts and broken configurations are visible instead of silently disappearing.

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

Go/Rust differences are measurement questions, not final explanations. A language gap can come from allocator behavior, bounds checks, hash map implementation, goroutine versus thread scheduling, atomics and generated code, mmap wrapper overhead, parser details, or different optimization opportunities in the surrounding code.

## Why This Matters

The goal is not a one-off leaderboard. The goal is a repeatable lab with inspectable data, rerunnable scripts, and enough context to explain why one design wins for one workload.

## Takeaway

Benchmark results are only as useful as the metadata and caveats attached to them.

Useful commands:

```bash
scripts/summarize.py results/bench_warm_<timestamp>.csv --markdown results/sample_summary.md
make run DATASET_GB=1 APPROACH=step-07-local-hashset WORKERS=2 RUN_REPS=3
```

Next: [Choosing the Design](10-choosing-the-design.md)
