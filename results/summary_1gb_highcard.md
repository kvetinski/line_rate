# Benchmark Summary

| Language | Variant | Best workers | Duration ms | Throughput GiB/s | Unique |
|---|---|---:|---:|---:|---:|
| go | atomic-bitmap | 16 | 1124 | 0.8895 | 1000000 |
| go | local-bitmap | 4 | 4339 | 0.2304 | 1000000 |
| go | local-hashset | 8 | 2347 | 0.4260 | 1000000 |
| rust | atomic-bitmap | 16 | 1007 | 0.9925 | 1000000 |
| rust | local-bitmap | 4 | 4346 | 0.2301 | 1000000 |
| rust | local-hashset | 8 | 2075 | 0.4817 | 1000000 |

## Speedup Ratios

- atomic-bitmap: Rust is 1.12x Go throughput.
- local-bitmap: Go is 1.00x Rust throughput.
- local-hashset: Rust is 1.13x Go throughput.
