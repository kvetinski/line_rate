# Results and evidence

## Verified Go and Rust comparisons

Both sweeps ran on the same Ryzen 7 5800H using the same two portable
binaries at commit `9714292`. The Go and Rust implementations each split a
mapped file on line boundaries, build a hash set per worker and merge the
sets. Each row below links to the raw measurements including warm-ups.
Run `make check-published` to verify the bundles offline.

| Unique IPv4 addresses | Distribution | Bytes | Records | Evidence |
|---:|---|---:|---:|---|
| 1,100 | Uniform | 1,073,741,837 | 75,335,886 | [Summary](published/scaling-20261230T060212Z-9714292-1100u/summary.md) · [CSV](published/scaling-20261230T060212Z-9714292-1100u/measurements.csv) · [Manifest](published/scaling-20261230T060212Z-9714292-1100u/manifest.json) · [Checksums](published/scaling-20261230T060212Z-9714292-1100u/checksums.sha256) |
| 1,000,000 | Uniform | 1,073,741,831 | 75,185,455 | [Summary](published/scaling-20261230T060445Z-9714292-1000000u/summary.md) · [CSV](published/scaling-20261230T060445Z-9714292-1000000u/measurements.csv) · [Manifest](published/scaling-20261230T060445Z-9714292-1000000u/manifest.json) · [Checksums](published/scaling-20261230T060445Z-9714292-1000000u/checksums.sha256) |

| Input | SHA-256 of the generated data |
|---|---|
| 1,100 unique | `6013e637d4bfad7982723633c702920360819666ab19e406cd4887d80ea2b339` |
| 1,000,000 unique | `53d00c485d21da32cc4787c08c9dd678f9d3b004b1b030a00a28632c70897431` |

### 1,100 unique addresses

Both implementations gained more from four to eight workers than from
eight to sixteen. The last doubling increased median throughput from 1.974 to 2.239 GiB/s for Go and 4.108 to
4.149 GiB/s for Rust. Rust's throughput IQR widened from 0.207 to
0.601 GiB/s. Its middle 50% of measurements overlapped across those two
worker counts. The extra threads used substantially more CPU in both
implementations.

![Throughput, peak RSS and CPU for 1,100 unique IPv4 addresses](published/scaling-20261230T060212Z-9714292-1100u/scaling.svg)

### 1,000,000 unique addresses

On this input, the extra workers had different effects. From eight to
sixteen workers Go's median throughput **fell 9.3%** while median peak
RSS rose from 1,224 to 1,401 MiB. In Rust, throughput **rose 13.4%** and
peak RSS rose from 1,117 to 1,198 MiB.

The phase timings help explain the difference. Go saved 350 ms in
collection but spent an extra 570 ms merging sets. Rust saved 507 ms
in collection and spent an extra 280 ms merging. Both implementations
merge the worker sets serially. These medians describe the observed
trade-off without identifying why the two implementations differ.

| Language | Workers | Parse and collect (ms) | Merge and count (ms) | Algorithm (ms) | GiB/s (IQR) |
|---|---:|---:|---:|---:|---:|
| Go | 8 | 1,574 | 502 | 2,077 | 0.481 (0.020) |
| Go | 16 | 1,224 | 1,072 | 2,290 | 0.437 (0.033) |
| Rust | 8 | 1,665 | 233 | 1,893 | 0.528 (0.026) |
| Rust | 16 | 1,158 | 513 | 1,670 | 0.599 (0.028) |

Each column uses independent medians of the ten measurements in the
[raw CSV](published/scaling-20261230T060445Z-9714292-1000000u/measurements.csv).
The phase medians need not sum to the overall median.

![Throughput, peak RSS and CPU for 1,000,000 unique IPv4 addresses](published/scaling-20261230T060445Z-9714292-1000000u/scaling.svg)

### Comparing worker counts

Each cell shows median throughput in GiB/s, then speedup against the
one-worker baseline for that language and input. The [low-cardinality](published/scaling-20261230T060212Z-9714292-1100u/summary.json)
and [high-cardinality](published/scaling-20261230T060445Z-9714292-1000000u/summary.json) summaries include
quartiles, IQR, MAD, elapsed times and resource measurements.

| Workers | Go · 1,100 | Rust · 1,100 | Go · 1,000,000 | Rust · 1,000,000 |
|---:|---:|---:|---:|---:|
| 1 | 0.292 (1.00×) | 0.584 (1.00×) | 0.134 (1.00×) | 0.219 (1.00×) |
| 2 | 0.585 (2.00×) | 1.142 (1.96×) | 0.204 (1.52×) | 0.269 (1.23×) |
| 4 | 1.132 (3.87×) | 2.211 (3.79×) | 0.331 (2.47×) | 0.369 (1.68×) |
| 8 | 1.974 (6.76×) | 4.108 (7.03×) | 0.481 (3.60×) | 0.528 (2.41×) |
| 16 | 2.239 (7.67×) | 4.149 (7.10×) | 0.437 (3.27×) | 0.599 (2.73×) |

## Reproducing the worker sweeps

Run `make check-published` from the repository root to verify both committed
bundles offline. The check compares the measurements with the recorded
execution plan, regenerates each summary and SVG, and checks the hashes of
the archived binaries and provenance files. It does not execute the archived
binaries. The large input files are generated locally.

For new measurements, start with a clean Linux checkout of
`9714292fb34de2c20925621e08de71ea0cac7cc5`. Use the toolchains below,
allow the tests to finish and minimize other activity on the host. Run the
two inputs sequentially. The runner assigns a new ID to each experiment.

```bash
set -eu
make check-machine
make ci REQUIRE_SHELLCHECK=1
test -z "$(git status --porcelain --untracked-files=all)"
for count in 1100 1000000; do
  id="scaling-$(date -u +%Y%m%dT%H%M%SZ)-$(git rev-parse --short HEAD)-${count}u"
  make run RUN_ID="$id" APPROACH=step-08-worker-scaling \
    LANGUAGES="go rust" WORKERS="1 2 4 8 16" BUILD_PROFILE=portable \
    DATASET_GB=1 DATASET_UNIQUE="$count" DATASET_SEED=42 \
    DATASET_DISTRIBUTION=uniform BENCH_MODE=preloaded \
    WARMUP_RUNS=1 RUN_REPS=10 ORDER_SEED=42
  make validate-run RUN="results/runs/$id"
  make check-publishable-run RUN="results/runs/$id" FEATURED=1
done
```

The live check rehashes the source data on the machine that ran the sweep.
Compare its SHA-256 with the dataset table above. Only promote a new run
after inspecting the results and [publication requirements](../docs/evidence.md).

### Machine and software

| Setting | Observed on 2026-12-30 |
|---|---|
| Processor | AMD Ryzen 7 5800H, 8 physical cores, 16 logical CPUs, one NUMA node |
| Scheduling | Allowed CPUs 0–15, performance governor, no worker pinning |
| Memory | 15.03 GiB total, 7.67 GiB available before the first run and 8.24 GiB before the second |
| Platform | Ubuntu 24.04.5 LTS, x86-64, Linux 6.8.0-155-generic |
| Storage | ext4 on `/dev/nvme0n1p2`. The runner lacked a model reading. A separate `lsblk` check identified the parent NVMe drive as HFM512GD3JX013N. |
| Isolation | No VM or container detected by the probes. Cgroup CPU quota and memory limit were unavailable. |
| Go | 1.23.12, `GOAMD64=v1`, `go build -x -trimpath`, default scheduler and GC settings |
| Rust | rustc 1.85.0, Cargo 1.85.0, `cargo build --release --locked --verbose`, no CPU-specific flags |
| Runner | Python 3.12.3, Bash 5.2.21, order seed 42. Each manifest records the resolved compiler commands and environment. |

### Reading the measurements

The generator writes every requested address once, then samples uniformly
with seed 42 until a whole line reaches the 1 GiB target. Each language
processes identical bytes within a sweep. The validator counts unique
addresses and hashes the file in a single sequential pass before the matrix.
This is the `preloaded` condition. Residency was unmeasured.

Ten configurations rotate through ten positions after a seeded shuffle.
Each worker count in each language gets one discarded warm-up and ten
measurements. Every execution must match both byte count and unique count.
The charts show medians and Q1–Q3 whiskers. The IQR in the tables is the
width of that interval. Speedup divides the median by the same language's
one-worker median on the same file.

- **Throughput** divides actual GiB by algorithm seconds. The timer starts
  after mapping and includes scanning, faults, set construction and merging.
- **Peak RSS** is Linux `VmHWM` divided by 1,024 to give MiB. Mapped input
  contributes to RSS, so this measurement cannot isolate hash table memory.
- **Process CPU** divides user plus system CPU time by launch-to-exit elapsed
  time, multiplied by 100. A reading of 800% means eight busy logical CPUs
  on average. Startup and teardown contribute to this metric.

Go uses goroutines and maps. Rust uses scoped threads and `HashSet`.
Their schedulers, allocators and hashing differ. Thermal state, instantaneous
frequency and other host activity were uncontrolled. The two inputs ran in
sequence, so time-dependent changes could also affect comparisons across
files. See the [benchmark methodology](../docs/benchmark_methodology.md)
for the timing boundaries and limitations.

## Historical Classification

> **Historical exploratory evidence with incomplete environment provenance.**

The files under `curated/` and `charts/` and the `summary_*.md` files
below derive from the 2026-06-10 benchmark pass. The verified runs under
`published/` use different binaries and datasets. Keep the two sets separate.

The retained data is useful for studying workload shape and worker-scaling
patterns. It is not suitable for an authoritative throughput headline because
the pass did not retain:

- the exact Git commit;
- CPU model;
- kernel version;
- Go and Rust versions;
- dataset SHA-256 values;
- complete generator/validator metadata;
- full storage, filesystem, governor, affinity, NUMA, VM, or cgroup context.

The Rust binaries used `target-cpu=native`; Go used its default build behavior.
That asymmetry also prevents a general language comparison.

## Historical Charts

The chart reader treats the old `throughput_gb_s` field as GiB/s, groups raw
observations by dataset/language/variant/workers, and uses median throughput.
Overview charts select workers by highest median, never by the highest raw
row. IQR whiskers appear when `n > 1`; accessible labels include `n`.

### Local-Hashset Overview

**Historical exploratory evidence with incomplete environment provenance.**

![Historical exploratory local-hashset throughput](charts/local_hashset_median_throughput.svg)

### Worker Scaling

**Historical exploratory evidence with incomplete environment provenance.**

![Historical exploratory worker scaling](charts/local_hashset_worker_scaling.svg)

### High-Cardinality Variants

**Historical exploratory evidence with incomplete environment provenance.**

![Historical exploratory high-cardinality comparison](charts/highcard_variant_median_throughput.svg)

## Sample Sizes

The historical pass is sparse:

| Curated input | Configuration groups | Observations per group | Variability |
|---|---:|---:|---|
| 1 GiB low-cardinality local hash set | 14 | 3 | IQR/MAD can be shown, but `n=3` remains small |
| 10 GiB low-cardinality local hash set | 10 | 1 | unavailable |
| 100 GiB low-cardinality local hash set | 4 | 1 | unavailable |
| 1 GiB high-cardinality variants | 26 | 1 | unavailable |

Most historical configurations therefore have no run-to-run variability
estimate.

## Cache Limitation

The 100 GiB file was read sequentially before the benchmark and is labeled
`preloaded`. The recorded machine snapshot reported 15 GiB total RAM and about
5.9 GiB available before benchmark work.

The input could not have remained fully memory-resident. `preloaded` is not a
warm-cache claim, and storage/page-fault effects may remain in those
observations.

## Reported Dataset Information

The following values are reconstructed from retained filenames, command
context, and CSV counts. They are not complete provenance because no dataset
hashes were captured.

| Dataset label | Bytes represented | Reported observed unique | Reported distribution | Reported seed |
|---|---:|---:|---|---:|
| low-cardinality 1 GiB | about 1 GiB | 1,100 | uniform | 42 |
| low-cardinality 10 GiB | about 10 GiB | 1,100 | uniform | 42 |
| low-cardinality 100 GiB | about 100 GiB | 1,100 | uniform | 42 |
| high-cardinality 1 GiB | about 1 GiB | 1,000,000 | uniform | 42 |

These entries should be read as historical reports, not cryptographically
reproducible dataset identities.

## Curated Inputs And Summaries

| Dataset | Curated CSV | Robust historical summary |
|---|---|---|
| 1 GiB, 1,100 unique | [low-cardinality CSV](curated/lowcard_1gib_local_hashset.csv) | [summary](summary_1gb_local_hashset.md) |
| 10 GiB, 1,100 unique | [low-cardinality CSV](curated/lowcard_10gib_local_hashset.csv) | [summary](summary_10gb_local_hashset.md) |
| 100 GiB, 1,100 unique | [preloaded CSV](curated/lowcard_100gib_local_hashset.csv) | [summary](summary_100gb_local_hashset.md) |
| 1 GiB, 1,000,000 unique | [high-cardinality CSV](curated/highcard_1gib_variants.csv) | [summary](summary_1gb_highcard.md) |

See [curated/metadata.md](curated/metadata.md) for the retained machine snapshot
and missing fields.

## Regeneration

Regenerate the summaries and charts, then compare them with the tracked
artifacts:

```bash
make reproduce-results
```

Regeneration demonstrates that presentation matches the retained CSVs. It does
not repair missing historical provenance or increase sample size.

## Local experiments

New benchmark runs use the versioned v2 evidence format and are ignored under
`results/runs/`:

```bash
make run DATASET_GB=0.01 APPROACH=step-07-local-hashset
```

Inspect a run:

```bash
make validate-run RUN=results/runs/RUN_ID
```

Use the publication gate to check provenance and correctness before promotion.

```bash
make check-publishable-run RUN=results/runs/RUN_ID
make publish-run RUN=results/runs/RUN_ID
```

The distinction between historical, local exploratory, and verified published
evidence is defined in [Benchmark Evidence And Publication
Policy](../docs/evidence.md).

## Interpreting the historical data

The historical evidence supports this limited statement:

> In one incompletely documented exploratory pass, data structure and worker
> scaling behavior changed with workload cardinality.

It does not support a universal throughput number, a stable language speedup,
or a claim about other machines.
