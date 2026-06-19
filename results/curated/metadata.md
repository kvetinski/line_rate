# Curated Result Metadata

The curated CSVs in this directory were extracted from benchmark runs collected on 2026-06-10. They are intentionally kept as historical evidence for the public charts.

They are useful for studying trends and tradeoffs from that benchmark pass. Fresh `make run` output is the reproducible measurement source for the local machine.

## Machine Snapshot

```text
CPU threads: 16
Memory: 15 GiB total, about 5.9 GiB available before benchmark work
Disk: about 133 GiB free before the 100 GiB run, about 33 GiB free after
```

## Build And Tooling

```text
Rust build flags: RUSTFLAGS="-C target-cpu=native"
Go build mode: go build release-style default binary
Operating system: Linux
```

The exact git commit, Go version, Rust version, kernel version, CPU model, and full dataset metadata were not captured in the original historical CSVs. New benchmark runs now write a `*.metadata.txt` sidecar next to each generated CSV with those fields.

New benchmark runs also include `estimated_bitmap_peak_bytes` in the metadata sidecar. This is zero for hash-set-only matrices and nonzero when `atomic-bitmap` or `local-bitmap` is requested.

## Dataset Provenance

| Curated CSV | Dataset | Unique target | Seed | Distribution | Cache label |
|---|---|---:|---:|---|---|
| `lowcard_1gib_local_hashset.csv` | `data/ips_1gb.txt` | 1100 | 42 | uniform | warm |
| `lowcard_10gib_local_hashset.csv` | `data/ips_10gb.txt` | 1100 | 42 | uniform | warm |
| `lowcard_100gib_local_hashset.csv` | `data/ips_100gb.txt` | 1100 | 42 | uniform | preloaded |
| `highcard_1gib_variants.csv` | `data/ips_1gb_highcard.txt` | 1000000 | 42 | uniform | warm |

The 100 GiB dataset is marked `preloaded` because it was larger than available RAM and was not fully resident in page cache.
