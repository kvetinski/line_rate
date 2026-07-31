# Curated Historical CSVs

> **Historical exploratory evidence with incomplete environment provenance.**

These CSVs are the retained inputs for the historical summaries and charts.
They were extracted from runs performed on 2026-06-10.

| File | Retained purpose | Source run |
|---|---|---|
| `lowcard_1gib_local_hashset.csv` | low-cardinality worker scaling, `n=3` per configuration | `results/bench_2026_06_10_072116.csv` |
| `lowcard_10gib_local_hashset.csv` | low-cardinality worker scaling, `n=1` | `results/bench_warm_2026_06_10_073757.csv` |
| `lowcard_100gib_local_hashset.csv` | preloaded low-cardinality scaling, `n=1` | `results/bench_warm_2026_06_10_082425.csv` |
| `highcard_1gib_variants.csv` | high-cardinality variant comparison, `n=1` | `results/bench_warm_2026_06_10_075720.csv` and `results/bench_warm_2026_06_10_075853.csv` |

The legacy field `throughput_gb_s` was calculated using GiB and is interpreted
as GiB/s by the backward-compatible reader.

The 100 GiB rows are labeled `preloaded`, not fully warm. The dataset was much
larger than total and available RAM, so full residency was impossible.

Raw machine-local CSVs remain ignored. New runs use self-contained versioned
directories under `results/runs/`; they are not mixed with these legacy files.

See [Historical Metadata](metadata.md), [Results And
Evidence](../README.md), and the [Evidence Policy](../../docs/evidence.md).
