# Curated Benchmark CSVs

These CSVs are the tracked inputs for the SVG charts in `results/charts/`.

Raw benchmark CSVs are still ignored because they are machine-local run artifacts. The curated files keep only the rows needed to reproduce the public charts from a fresh clone.

See [metadata.md](metadata.md) for the machine snapshot, dataset provenance, and historical metadata limitations for these curated runs.

## Files

| File | Purpose | Source run |
|---|---|---|
| `lowcard_1gib_local_hashset.csv` | 1 GiB low-cardinality local-hashset scaling | `results/bench_2026_06_10_072116.csv` |
| `lowcard_10gib_local_hashset.csv` | 10 GiB low-cardinality local-hashset scaling | `results/bench_warm_2026_06_10_073757.csv` |
| `lowcard_100gib_local_hashset.csv` | 100 GiB low-cardinality local-hashset scaling | `results/bench_warm_2026_06_10_082425.csv` |
| `highcard_1gib_variants.csv` | 1 GiB high-cardinality variant comparison | `results/bench_warm_2026_06_10_075720.csv` and `results/bench_warm_2026_06_10_075853.csv` |

The 100 GiB rows are labeled `preloaded`, not fully warm-cache, because the dataset is much larger than the RAM on the machine that produced the run.
