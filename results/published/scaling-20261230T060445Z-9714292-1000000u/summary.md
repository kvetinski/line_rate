# Benchmark Summary

- Run: `scaling-20261230T060445Z-9714292-1000000u`
- Schema: `linerate.benchmark_evidence/v2`
- Classification: `verified_published`
- Median with MAD and IQR.
- Warm-ups, failed rows, and correctness mismatches are excluded.

| Cache | Language | Variant | Workers | n | Median duration ms | MAD ms | IQR ms | Median GiB/s | MAD GiB/s | IQR GiB/s | Unique |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| preloaded | go | local-hashset | 1 | 10 | 7485.089 | 370.955 | 766.802 | 0.133701 | 0.006864 | 0.013512 | 1000000 |
| preloaded | go | local-hashset | 2 | 10 | 4908.463 | 84.550 | 160.585 | 0.203744 | 0.003537 | 0.006736 | 1000000 |
| preloaded | go | local-hashset | 4 | 10 | 3023.185 | 64.076 | 110.495 | 0.330789 | 0.007036 | 0.011953 | 1000000 |
| preloaded | go | local-hashset | 8 | 10 | 2077.335 | 23.061 | 89.800 | 0.481392 | 0.005402 | 0.020205 | 1000000 |
| preloaded | go | local-hashset | 16 | 10 | 2289.502 | 88.014 | 174.519 | 0.436818 | 0.017421 | 0.033221 | 1000000 |
| preloaded | rust | local-hashset | 1 | 10 | 4570.784 | 326.227 | 737.464 | 0.219012 | 0.016530 | 0.033900 | 1000000 |
| preloaded | rust | local-hashset | 2 | 10 | 3716.141 | 98.494 | 219.712 | 0.269097 | 0.007327 | 0.015686 | 1000000 |
| preloaded | rust | local-hashset | 4 | 10 | 2710.912 | 34.841 | 69.177 | 0.368880 | 0.004729 | 0.009353 | 1000000 |
| preloaded | rust | local-hashset | 8 | 10 | 1892.885 | 39.313 | 95.831 | 0.528297 | 0.011245 | 0.025893 | 1000000 |
| preloaded | rust | local-hashset | 16 | 10 | 1669.501 | 42.385 | 78.636 | 0.598990 | 0.015353 | 0.028448 | 1000000 |

## Process CPU (%)

| Cache | Language | Variant | Workers | n | Median | Q1 | Q3 | IQR | MAD |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| preloaded | go | local-hashset | 1 | 10 | 100.29 | 100.28 | 100.30 | 0.03 | 0.01 |
| preloaded | go | local-hashset | 2 | 10 | 194.56 | 193.92 | 194.89 | 0.97 | 0.47 |
| preloaded | go | local-hashset | 4 | 10 | 358.35 | 354.36 | 363.71 | 9.35 | 5.60 |
| preloaded | go | local-hashset | 8 | 10 | 605.32 | 591.10 | 608.91 | 17.81 | 6.08 |
| preloaded | go | local-hashset | 16 | 10 | 787.39 | 760.71 | 814.94 | 54.23 | 28.79 |
| preloaded | rust | local-hashset | 1 | 10 | 99.99 | 99.97 | 99.99 | 0.02 | 0.01 |
| preloaded | rust | local-hashset | 2 | 10 | 194.22 | 190.09 | 194.57 | 4.48 | 1.23 |
| preloaded | rust | local-hashset | 4 | 10 | 371.49 | 360.53 | 374.70 | 14.17 | 6.47 |
| preloaded | rust | local-hashset | 8 | 10 | 680.70 | 669.74 | 687.78 | 18.05 | 8.69 |
| preloaded | rust | local-hashset | 16 | 10 | 1044.00 | 1019.21 | 1062.85 | 43.64 | 22.99 |

## Peak RSS (MiB)

| Cache | Language | Variant | Workers | n | Median | Q1 | Q3 | IQR | MAD |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| preloaded | go | local-hashset | 1 | 10 | 1076.04 | 1073.85 | 1076.07 | 2.22 | 0.12 |
| preloaded | go | local-hashset | 2 | 10 | 1085.36 | 1084.95 | 1085.44 | 0.49 | 0.40 |
| preloaded | go | local-hashset | 4 | 10 | 1137.32 | 1137.00 | 1138.94 | 1.94 | 0.42 |
| preloaded | go | local-hashset | 8 | 10 | 1223.65 | 1221.61 | 1227.21 | 5.59 | 3.22 |
| preloaded | go | local-hashset | 16 | 10 | 1400.61 | 1395.03 | 1404.12 | 9.09 | 5.10 |
| preloaded | rust | local-hashset | 1 | 10 | 1046.14 | 1046.04 | 1046.21 | 0.17 | 0.10 |
| preloaded | rust | local-hashset | 2 | 10 | 1056.07 | 1055.95 | 1056.24 | 0.29 | 0.17 |
| preloaded | rust | local-hashset | 4 | 10 | 1076.49 | 1076.31 | 1076.56 | 0.25 | 0.12 |
| preloaded | rust | local-hashset | 8 | 10 | 1117.02 | 1116.92 | 1117.06 | 0.14 | 0.08 |
| preloaded | rust | local-hashset | 16 | 10 | 1197.91 | 1197.73 | 1198.02 | 0.29 | 0.16 |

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
