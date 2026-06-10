# Visual Results

Benchmark CSVs are generated under this directory and ignored by git. Curated SVG charts and Markdown summaries are tracked.

## Throughput Snapshot

![Best local-hashset throughput](charts/local_hashset_best_throughput.svg)

## Worker Scaling

![Local-hashset worker scaling](charts/local_hashset_worker_scaling.svg)

## High-Cardinality Variant Comparison

![High-cardinality variant comparison](charts/highcard_variant_best_throughput.svg)

## Current Result Set

Collected on 2026-06-10.

Environment snapshot before these runs:

```text
CPU threads: 16
Memory: 15 GiB total, about 5.9 GiB available before benchmark work
Disk: about 133 GiB free before the 100 GiB run, about 33 GiB free after
```

## Validated Datasets

| Dataset | Size | Distribution | Expected unique | Status |
|---|---:|---|---:|---|
| `data/ips_1gb.txt` | 1 GiB | uniform low-cardinality | 1100 | validated |
| `data/ips_10gb.txt` | 10 GiB | uniform low-cardinality | 1100 | validated |
| `data/ips_100gb.txt` | 100 GiB | uniform low-cardinality | 1100 | validated |
| `data/ips_1gb_highcard.txt` | 1 GiB | uniform high-cardinality | 1000000 | validated |

## Tracked Result Summaries

The low-cardinality summaries focus on `local-hashset`, because it is the safe and relevant variant for those datasets on this machine. The high-cardinality summary adds variant comparison across hash set and bitmap strategies.

| Dataset | CSV | Summary |
|---|---|---|
| 1 GiB, 1100 unique | `results/bench_2026_06_10_072116.csv` | [summary_1gb_local_hashset.md](summary_1gb_local_hashset.md) |
| 10 GiB, 1100 unique | `results/bench_warm_2026_06_10_073757.csv` | [summary_10gb_local_hashset.md](summary_10gb_local_hashset.md) |
| 100 GiB, 1100 unique | `results/bench_warm_2026_06_10_082425.csv` | [summary_100gb_local_hashset.md](summary_100gb_local_hashset.md) |
| 1 GiB, 1,000,000 unique | `results/bench_warm_2026_06_10_075720.csv` and `results/bench_warm_2026_06_10_075853.csv` | [summary_1gb_highcard.md](summary_1gb_highcard.md) |

Best observed warm-cache results:

| Dataset | Language | Variant | Workers | Time | Throughput |
|---|---|---|---:|---:|---:|
| 1 GiB | Rust | local-hashset | 16 | 373 ms | 2.6794 GiB/s |
| 1 GiB | Go | local-hashset | 16 | 509 ms | 1.9640 GiB/s |
| 10 GiB | Rust | local-hashset | 16 | 5233 ms | 1.9106 GiB/s |
| 10 GiB | Go | local-hashset | 16 | 5970 ms | 1.6749 GiB/s |
| 100 GiB | Rust | local-hashset | 16 | 60383 ms | 1.6561 GiB/s |
| 100 GiB | Go | local-hashset | 16 | 69044 ms | 1.4483 GiB/s |
| 1 GiB high-card | Rust | atomic-bitmap | 16 | 1007 ms | 0.9925 GiB/s |
| 1 GiB high-card | Go | atomic-bitmap | 16 | 1124 ms | 0.8895 GiB/s |

## High-Cardinality Finding

At 1,000,000 unique IPs in a 1 GiB file, the atomic bitmap becomes the best observed variant in this constrained run. That is the intended contrast with the low-cardinality case: once uniqueness rises, bitmap-style state can beat hash-set-heavy deduplication despite the fixed bitmap scan cost.

## Remaining Larger Runs

The roadmap originally called out 70 GiB to 200 GiB. This machine now has a completed 100 GiB low-cardinality run, which is enough to represent the huge-file case here. A 200 GiB run remains a future larger-machine pass.

Reasons to defer 200 GiB on this workspace:

- this workspace has about 33 GiB free after the 100 GiB dataset
- this machine has 15 GiB RAM, while full `local-bitmap` matrices can allocate `workers * 512 MiB`
- the high-cardinality pass was run at 1 GiB, not 10 GiB, to avoid mixing a large hash-set memory profile with the current machine's tight swap situation

Recommended next benchmark pass:

```bash
make gen DATA_FILE=./data/ips_10gb_highcard.txt DATA_SIZE_GB=10 DATA_UNIQUE=10000000 DATA_SEED=42 DATA_DISTRIBUTION=uniform
make validate-data DATA_FILE=./data/ips_10gb_highcard.txt
LANGUAGES="rust go" VARIANTS="atomic-bitmap local-hashset" WORKERS="1 2 4 8 16" ./scripts/bench_matrix.sh ./data/ips_10gb_highcard.txt 1 warm
```
