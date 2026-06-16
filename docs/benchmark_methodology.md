# Benchmark Methodology

LineRate benchmark results should be reproducible, machine-readable, and honest about cache state. Do not mix warm-cache and cold-cache results in the same interpretation.

## Datasets

Generate deterministic datasets through the Makefile:

```bash
make gen-tiny
make gen-small
make gen-medium
```

For a custom dataset:

```bash
make gen \
  DATA_FILE=./data/ips_custom.txt \
  DATA_SIZE_GB=5 \
  DATA_UNIQUE=1100 \
  DATA_SEED=42 \
  DATA_DISTRIBUTION=uniform
```

Validate a dataset before benchmarking:

```bash
make validate-data DATA_FILE=./data/ips_custom.txt
```

Recommended benchmark data shapes:

- tiny: smoke tests only
- 1 GB with 1100 unique IPs: quick local sanity checks
- 10 GB with 1100 unique IPs: development benchmark
- 70 GB to 200 GB with 1100 unique IPs: final low-cardinality result
- 10 GB with many unique IPs: comparison case for bitmap variants

## Build Mode

Always benchmark release binaries:

```bash
make build
```

The Rust build uses `RUSTFLAGS="-C target-cpu=native"` through the build script and Makefile target. Run benchmarks on the same machine where the binaries were built.

## Warm Cache

Warm-cache mode preloads the input file into the OS page cache before the matrix starts:

```bash
make bench-warm BENCH_FILE=./data/ips_1gb.txt BENCH_REPS=3
```

This mode emphasizes CPU parsing cost, memory bandwidth, cache locality, atomics, and merge behavior.

## Cold Cache

Cold-cache mode drops Linux page cache before each run:

```bash
make bench-cold BENCH_FILE=./data/ips_1gb.txt BENCH_REPS=3
```

This requires `sudo` or root because it writes to `/proc/sys/vm/drop_caches`. Use it only when you intentionally want disk and page-fault behavior in the measurement.

## Matrix Controls

The default benchmark matrix is intentionally safe: both languages, `local-hashset`, and workers `1 2 4 8 16`.

```bash
make bench-warm BENCH_FILE=./data/ips_1gb.txt BENCH_REPS=3
```

The benchmark script can still be configured with environment variables:

```bash
LANGUAGES="rust go" \
VARIANTS="atomic-bitmap local-bitmap local-hashset" \
WORKERS="1 2 4 8 16 24 32" \
./scripts/bench_matrix.sh ./data/ips_1gb.txt 3 warm
```

The full matrix is also available through Make:

```bash
make bench-full BENCH_FILE=./data/ips_1gb.txt BENCH_REPS=3
```

The full matrix is memory-heavy because `local-bitmap` allocates one full IPv4 bitmap per worker plus merge memory.

When bitmap variants are requested, `bench_matrix.sh` prints a memory preflight estimate before running. `atomic-bitmap` uses about 512 MiB. `local-bitmap` uses about `(workers + 1) * 512 MiB` at peak because worker-local bitmaps and the merged bitmap coexist. If the estimate exceeds Linux `MemAvailable`, the script exits before starting the matrix; set `ALLOW_UNSAFE_MEMORY=1` only when you intentionally want to risk swapping or OOM.

The scripts also fail early for common setup mistakes: missing chart CSVs, unsupported cold-cache/perf platforms, missing `perf`, missing `sudo` for cache dropping, and very low output disk space. The dataset generator checks free space before writing large files.

CSV output includes:

```text
timestamp,cache_mode,language,variant,workers,run,status,exit_code,file_bytes,unique,duration_ms,throughput_gb_s,error
```

Successful rows use `status=ok`. If one benchmark process fails, the matrix continues and records `status=failed`, the process exit code, and a compact error message. Chart generation and summaries ignore failed rows for throughput calculations; `summarize.py` also reports failed rows in a separate section.

The `cache_mode` column exists so warm and cold runs cannot be mistaken for the same benchmark condition.

Each benchmark run also writes a `*.metadata.txt` sidecar next to the generated CSV. The sidecar records git commit, dirty state, Go/Rust versions, build flags, OS/kernel, CPU model, logical CPU count, memory, input bytes, dataset environment variables when provided, cache mode, variants, workers, repetitions, and estimated bitmap peak memory.

## Summaries

Summarize a single benchmark CSV:

```bash
scripts/summarize.py results/bench_warm_<timestamp>.csv --markdown results/sample_summary.md
```

Avoid summarizing warm and cold results together unless the comparison is explicitly about cache state.

## Perf Counters

Use `perf_stat.sh` for one focused run:

```bash
make perf-stat \
  PERF_LANGUAGE=rust \
  PERF_VARIANT=local-hashset \
  PERF_WORKERS=2 \
  BENCH_FILE=./data/ips_1gb.txt
```

The script collects cycles, instructions, cache misses, branch misses, page faults, and context switches.

## Result Interpretation

Do not present the project as a universal Go vs Rust contest. Prefer statements like:

- this variant wins on this dataset
- throughput stops scaling after this worker count
- cold-cache runs are disk/page-fault limited
- warm-cache runs appear memory-bandwidth limited
- low-cardinality data favors small thread-local sets

The benchmark is strongest when the explanation connects numbers back to memory layout and concurrency strategy.
