# Benchmark Summary

- Run: `scaling-20261230T060212Z-9714292-1100u`
- Schema: `linerate.benchmark_evidence/v2`
- Classification: `verified_published`
- Median with MAD and IQR.
- Warm-ups, failed rows, and correctness mismatches are excluded.

| Cache | Language | Variant | Workers | n | Median duration ms | MAD ms | IQR ms | Median GiB/s | MAD GiB/s | IQR GiB/s | Unique |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| preloaded | go | local-hashset | 1 | 10 | 3423.465 | 32.321 | 57.326 | 0.292102 | 0.002743 | 0.004879 | 1100 |
| preloaded | go | local-hashset | 2 | 10 | 1708.414 | 22.216 | 38.514 | 0.585339 | 0.007715 | 0.013120 | 1100 |
| preloaded | go | local-hashset | 4 | 10 | 883.648 | 7.395 | 26.627 | 1.131678 | 0.009474 | 0.033372 | 1100 |
| preloaded | go | local-hashset | 8 | 10 | 506.674 | 13.308 | 21.832 | 1.973659 | 0.050412 | 0.082940 | 1100 |
| preloaded | go | local-hashset | 16 | 10 | 446.630 | 31.162 | 54.201 | 2.239081 | 0.152716 | 0.265016 | 1100 |
| preloaded | rust | local-hashset | 1 | 10 | 1712.151 | 8.697 | 19.701 | 0.584062 | 0.002982 | 0.006680 | 1100 |
| preloaded | rust | local-hashset | 2 | 10 | 875.778 | 9.162 | 16.083 | 1.141848 | 0.011944 | 0.020974 | 1100 |
| preloaded | rust | local-hashset | 4 | 10 | 452.351 | 3.712 | 6.976 | 2.210676 | 0.018307 | 0.033708 | 1100 |
| preloaded | rust | local-hashset | 8 | 10 | 243.457 | 6.385 | 12.379 | 4.107524 | 0.110714 | 0.206773 | 1100 |
| preloaded | rust | local-hashset | 16 | 10 | 241.079 | 18.654 | 34.096 | 4.148855 | 0.331842 | 0.601241 | 1100 |

## Process CPU (%)

| Cache | Language | Variant | Workers | n | Median | Q1 | Q3 | IQR | MAD |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| preloaded | go | local-hashset | 1 | 10 | 100.24 | 100.23 | 100.26 | 0.03 | 0.02 |
| preloaded | go | local-hashset | 2 | 10 | 196.56 | 196.29 | 197.23 | 0.93 | 0.65 |
| preloaded | go | local-hashset | 4 | 10 | 376.47 | 375.78 | 379.78 | 4.00 | 3.23 |
| preloaded | go | local-hashset | 8 | 10 | 693.14 | 685.83 | 698.72 | 12.89 | 5.91 |
| preloaded | go | local-hashset | 16 | 10 | 1145.31 | 1107.37 | 1209.04 | 101.68 | 59.93 |
| preloaded | rust | local-hashset | 1 | 10 | 99.97 | 99.96 | 99.98 | 0.02 | 0.01 |
| preloaded | rust | local-hashset | 2 | 10 | 192.93 | 192.21 | 193.31 | 1.10 | 0.64 |
| preloaded | rust | local-hashset | 4 | 10 | 362.93 | 361.89 | 364.54 | 2.65 | 1.52 |
| preloaded | rust | local-hashset | 8 | 10 | 643.79 | 635.14 | 650.83 | 15.69 | 8.06 |
| preloaded | rust | local-hashset | 16 | 10 | 1080.82 | 1032.74 | 1204.23 | 171.49 | 87.66 |

## Peak RSS (MiB)

| Cache | Language | Variant | Workers | n | Median | Q1 | Q3 | IQR | MAD |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| preloaded | go | local-hashset | 1 | 10 | 1026.61 | 1026.59 | 1026.63 | 0.04 | 0.02 |
| preloaded | go | local-hashset | 2 | 10 | 1026.71 | 1026.70 | 1026.77 | 0.07 | 0.05 |
| preloaded | go | local-hashset | 4 | 10 | 1026.95 | 1026.94 | 1027.02 | 0.08 | 0.04 |
| preloaded | go | local-hashset | 8 | 10 | 1027.62 | 1027.56 | 1027.63 | 0.07 | 0.02 |
| preloaded | go | local-hashset | 16 | 10 | 1029.12 | 1029.10 | 1029.16 | 0.06 | 0.02 |
| preloaded | rust | local-hashset | 1 | 10 | 1026.38 | 1026.36 | 1026.42 | 0.06 | 0.02 |
| preloaded | rust | local-hashset | 2 | 10 | 1026.39 | 1026.39 | 1026.45 | 0.06 | 0.00 |
| preloaded | rust | local-hashset | 4 | 10 | 1026.46 | 1026.46 | 1026.46 | 0.00 | 0.00 |
| preloaded | rust | local-hashset | 8 | 10 | 1026.64 | 1026.58 | 1026.64 | 0.06 | 0.00 |
| preloaded | rust | local-hashset | 16 | 10 | 1026.90 | 1026.87 | 1026.90 | 0.04 | 0.00 |

## Row Accounting

- Raw rows: 110
- Eligible measured rows: 100
- Warm-ups excluded: 10
- Non-OK rows excluded: 0
- Nonzero-exit rows excluded: 0
- Correctness failures excluded: 0
- Invalid measurements excluded: 0

## Limitations

- The validator counted records and computed SHA-256 in one sequential scan, which was the final intentional preload before the execution plan. Residency was not measured or guaranteed; this is not a claim that the full dataset remained warm.
- The runner records process affinity but does not pin CPUs unless the caller constrains affinity externally.
- CPU governor is recorded when discoverable; instantaneous frequency and thermal throttling are not controlled by the runner.
- mmap variants time scanning after the mapping is created; the streaming variant includes open/read work. Page faults during scan remain inside mmap timing.
- CPU utilization covers process launch through exit, including startup. 100% means one logical CPU. Peak RSS includes resident mapped pages and runtime memory.
- Go/Rust numbers are subordinate implementation observations. Build profile and flags must be read before comparing languages.
