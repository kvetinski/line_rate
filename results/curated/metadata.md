# Historical Curated Metadata

> **Historical exploratory evidence with incomplete environment provenance.**

The curated CSVs were collected on 2026-06-10. This file records only what was
retained or can be stated without invention.

## Retained Machine Snapshot

```text
logical CPU threads: 16
memory total: 15 GiB
memory available before benchmark work: about 5.9 GiB
disk free before the 100 GiB run: about 133 GiB
disk free after the 100 GiB run: about 33 GiB
operating-system family: Linux
```

## Retained Build Information

```text
Rust flags: RUSTFLAGS="-C target-cpu=native"
Go build: default go build behavior described as release-style
```

The Go and Rust controls were not symmetric enough to support a general
language comparison.

## Missing Provenance

The historical pass did not capture:

- exact Git commit or dirty-tree state;
- CPU model, physical-core count, or allowed affinity;
- kernel or distribution version;
- Go, Rust, Cargo, Python, Bash, or compiler versions;
- complete build commands and binary hashes;
- CPU governor, frequency, thermal state, or NUMA placement;
- filesystem, storage model, mount options, VM/container state, or cgroup
  limits;
- dataset SHA-256 before and after the run;
- complete generator sidecars and validator commands/timestamps;
- balanced execution-order metadata;
- explicit run-level checksums.

Missing fields remain missing. Current v2 evidence records them or marks them
unavailable; it does not retroactively upgrade this pass.

## Reported Dataset Context

| Curated CSV | Historical dataset path | Reported cardinality | Reported seed | Reported distribution | Cache label |
|---|---|---:|---:|---|---|
| `lowcard_1gib_local_hashset.csv` | `data/ips_1gb.txt` | 1,100 | 42 | uniform | warm legacy label |
| `lowcard_10gib_local_hashset.csv` | `data/ips_10gb.txt` | 1,100 | 42 | uniform | warm legacy label |
| `lowcard_100gib_local_hashset.csv` | `data/ips_100gb.txt` | 1,100 | 42 | uniform | preloaded |
| `highcard_1gib_variants.csv` | `data/ips_1gb_highcard.txt` | 1,000,000 | 42 | uniform | warm legacy label |

No retained dataset hash binds those labels to exact bytes.

The 100 GiB input exceeded the machine's RAM by a wide margin. Reading it once
before the matrix could not make it fully resident. Its cache condition must be
described only as preloaded.

## Sample-Size Limitation

- The 1 GiB low-cardinality file has three observations per worker/language
  configuration.
- The 10 GiB, 100 GiB, and high-cardinality configurations have one
  observation each.

Variability is unavailable for `n=1`. The robust historical renderer uses
medians and IQR where possible, but statistics cannot replace missing
observations.
