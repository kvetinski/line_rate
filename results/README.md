# Results And Evidence

## Historical Classification

> **Historical exploratory evidence with incomplete environment provenance.**

Every tracked CSV, summary, and chart in this directory derives from the
2026-06-10 benchmark pass. None is verified published evidence.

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

## New Evidence

New benchmark runs use the versioned v1 evidence format and are ignored under
`results/runs/`:

```bash
make run DATASET_GB=0.01 APPROACH=step-07-local-hashset
```

Inspect a run:

```bash
make validate-run RUN=results/runs/RUN_ID
```

Only a run accepted by the publication gate is eligible for a future
performance claim:

```bash
make check-publishable-run RUN=results/runs/RUN_ID
make publish-run RUN=results/runs/RUN_ID
```

The distinction between historical, local exploratory, and verified published
evidence is defined in [Benchmark Evidence And Publication
Policy](../docs/evidence.md).

## Safe Interpretation

The historical evidence supports this limited statement:

> In one incompletely documented exploratory pass, data structure and worker
> scaling behavior changed with workload cardinality.

It does not support a universal throughput number, a stable language speedup,
or a claim about other machines.
