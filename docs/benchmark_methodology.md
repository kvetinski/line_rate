# Benchmark Methodology

LineRate benchmark results are designed to be reproducible, machine-readable, and explicit about cache state. Warm-cache and cold-cache runs describe different operating conditions and are reported separately.

## Datasets

The simplest benchmark path is:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset
```

This performs machine preflight, dataset generation when needed, validation, release build, benchmark execution, and summary output. `APPROACH` selects the lesson implementation or benchmark method; dataset cardinality is selected automatically for that approach and size unless `DATASET_UNIQUE=...` is set.

Common size-based runs:

```bash
make run DATASET_GB=0.000001 APPROACH=step-01-naive
make run DATASET_GB=1 APPROACH=step-07-local-hashset
make run DATASET_GB=10 APPROACH=step-08-worker-scaling
```

Override cardinality when the workload shape is the experiment:

```bash
make run DATASET_GB=10 DATASET_UNIQUE=10000000 APPROACH=step-05-atomic-bitmap
```

The runner validates generated data before benchmarking. To force regeneration for the same size and seed:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset FORCE_GENERATE=1
```

The generator writes a metadata sidecar next to the dataset as `<dataset>.metadata.txt`. It records the requested size, actual bytes written, requested/actual unique count, seed, and distribution. Generation fails before writing if the requested size is too small to include every requested unique IP at least once.

Recommended benchmark data shapes:

- 0.000001 GiB: smoke tests only
- 1 GB with 1100 unique IPs: quick local sanity checks
- 10 GB with 1100 unique IPs: development benchmark
- 70 GB to 200 GB with 1100 unique IPs: final low-cardinality result
- 10 GB with many unique IPs: comparison case for bitmap variants

For a larger high-cardinality comparison, use:

```bash
make run DATASET_GB=10 DATASET_UNIQUE=10000000 APPROACH=full RUN_REPS=3
```

The generator checks available disk space and rejects configurations too small to contain every requested unique IP at least once.

## Build Mode

Always benchmark release binaries:

```bash
make build
```

The Rust build uses `RUSTFLAGS="-C target-cpu=native"` through the build script and Makefile target. Run benchmarks on the same machine where the binaries were built.

## Benchmark Environment

A complete benchmark environment block includes:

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

The benchmark metadata sidecar captures much of this automatically. Disk model, filesystem, CPU governor, thermal state, and container/VM details may still need manual notes.

Before running larger dataset tiers, run the machine preflight:

```bash
make check-machine CHECK_TIER=stable
```

Available tiers:

| Tier | Disk threshold | Intended use |
|---|---:|---|
| `smoke` | 2 GiB | smoke-sized correctness runs |
| `development` | 2 GiB | 1 GiB local iteration |
| `stable` | 15 GiB | 10 GiB comparison runs |
| `highcard` | 15 GiB | default high-cardinality comparison |
| `published` | 120 GiB | 100 GiB-style result runs |

The preflight checks Linux, required command-line tools, free disk, available memory, and tracked chart CSV inputs. Bitmap memory is informational by default; enforce it with:

```bash
make check-machine CHECK_TIER=stable CHECK_BITMAP=1 CHECK_BITMAP_WORKERS=32
```

The generator and benchmark matrix still perform their own hard safety checks before writing data or running memory-heavy variants.

## Platform Requirements

The benchmark workflow is Linux-first:

- `mmap` is used by the optimized benchmark variants and tutorial steps.
- RSS and page-fault metrics come from Linux `/proc`; unavailable values are reported as `-1`.
- Cold-cache mode writes to `/proc/sys/vm/drop_caches` and requires `sudo` or root.
- `perf_stat.sh` requires Linux `perf`.

Use Go 1.23 or newer, Rust stable with edition 2021 support, GNU Make, Bash, and Python 3. Small tutorial runs need only a few GiB of disk. The 10 GiB development dataset needs about 15 GiB of headroom, and 100 GiB-style result runs need at least 120 GiB free before generation and benchmarking. Bitmap-heavy matrices need substantial RAM because `local-bitmap` allocates roughly `(workers + 1) * 512 MiB` per benchmark process.

Containers are acceptable for build/test smoke checks. Container benchmark results are comparable to host results only when CPU pinning, memory limits, filesystem behavior, and page cache behavior are documented.

## Warm Cache

Warm-cache mode preloads the input file into the OS page cache before the matrix starts:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset RUN_REPS=3
```

This mode emphasizes CPU parsing cost, memory bandwidth, cache locality, atomics, and merge behavior.

## Cold Cache

Cold-cache mode drops Linux page cache before each run:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset BENCH_MODE=cold RUN_REPS=3
```

This requires `sudo` or root because it writes to `/proc/sys/vm/drop_caches`. Use it only when you intentionally want disk and page-fault behavior in the measurement.

## Matrix Controls

The default benchmark matrix runs both languages with `local-hashset` and workers `2 4 8 16 24 32`. Smoke-sized tutorial checks still use one worker because their throughput is not meaningful.

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset RUN_REPS=3
```

Worker counts can be configured without naming a dataset file:

```bash
make run DATASET_GB=1 APPROACH=step-08-worker-scaling WORKERS="2 4 8 16 24 32" RUN_REPS=3
```

The full matrix is also available through Make:

```bash
make run DATASET_GB=1 APPROACH=full RUN_REPS=3
```

The full matrix is memory-heavy because `local-bitmap` allocates one full IPv4 bitmap per worker plus merge memory. It also includes `streaming-hashset`, a buffered non-mmap comparison variant for cold-cache and page-fault interpretation.

When bitmap variants are requested, `bench_matrix.sh` prints a memory preflight estimate before running. `atomic-bitmap` uses about 512 MiB. `local-bitmap` uses about `(workers + 1) * 512 MiB` at peak because worker-local bitmaps and the merged bitmap coexist. If the estimate exceeds Linux `MemAvailable`, the script exits before starting the matrix; set `ALLOW_UNSAFE_MEMORY=1` only when you intentionally want to risk swapping or OOM.

The scripts also fail early for common setup mistakes: missing chart CSVs, unsupported cold-cache/perf platforms, missing `perf`, missing `sudo` for cache dropping, and very low output disk space. The dataset generator checks free space before writing large files.

CSV output includes:

```text
timestamp,cache_mode,language,variant,workers,run,status,exit_code,file_bytes,unique,duration_ms,parse_collect_ms,merge_count_ms,throughput_gb_s,peak_rss_kib,minor_page_faults,major_page_faults,error
```

Successful rows use `status=ok`. If one benchmark process fails, the matrix continues and records `status=failed`, the process exit code, and a compact error message. Chart generation and summaries ignore failed rows for throughput calculations; `summarize.py` also reports failed rows in a separate section.

The `cache_mode` column exists so warm and cold runs cannot be mistaken for the same benchmark condition.

`parse_collect_ms` measures the scan/parse/local-collection phase. `merge_count_ms` measures final merge and count work. For `streaming-hashset`, all work is reported as parse/collect because there is no parallel merge phase.

`peak_rss_kib`, `minor_page_faults`, and `major_page_faults` come from Linux `/proc` when available. A value of `-1` means the metric was not available on the current platform.

Each benchmark run also writes a `*.metadata.txt` sidecar next to the generated CSV. The sidecar records git commit, dirty state, Go/Rust versions, build flags, OS/kernel, CPU model, logical CPU count, memory, input bytes, dataset environment variables when provided, cache mode, variants, workers, repetitions, and estimated bitmap peak memory.

## Summaries

Summarize a single benchmark CSV:

```bash
scripts/summarize.py results/bench_warm_<timestamp>.csv --markdown results/sample_summary.md
```

Summaries use median throughput as the headline for each language/variant and preserve best observed throughput as an upper-bound column. Raw repetition rows remain in the CSV.

Avoid summarizing warm and cold results together unless the comparison is explicitly about cache state.

For larger repetition counts, include p95 or p99 latency/throughput only when the sample size is large enough to make those percentiles meaningful. With three to five repetitions, median plus raw rows is usually more honest.

## Perf Counters

Use a focused size-based run first, then profile the generated dataset when needed:

```bash
make run DATASET_GB=1 APPROACH=step-07-local-hashset WORKERS=2 RUN_REPS=3
```

The lower-level `perf_stat.sh` script collects cycles, instructions, cache misses, branch misses, page faults, and context switches for one binary invocation.

## Verification

The fresh-clone verification path is:

```bash
make verify
```

This runs the machine preflight, all tests, regenerates public charts from tracked curated CSVs, and verifies that `results/charts/` is unchanged.

## Reading Results

The most useful comparisons keep the dataset, cache mode, variant, and worker count visible. A throughput number is meaningful only together with those inputs.

Important patterns to look for:

- whether throughput continues rising as worker count increases
- whether phase timing is dominated by parsing/collection or final merge/count work
- whether page faults change substantially between cache modes
- whether a fixed-size bitmap is justified by the dataset cardinality
- whether a smaller thread-local structure keeps enough state in cache to beat universal representations

## Runtime Differences

Go and Rust results can differ for several reasons beyond the language name:

- allocator behavior
- bounds-check elimination
- hash map implementation
- goroutine versus thread scheduling
- atomics API and generated code
- mmap wrapper overhead
- parser implementation details

Use those differences as investigation leads when numbers diverge.
