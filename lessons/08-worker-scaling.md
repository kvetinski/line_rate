# Worker Scaling

More workers are not automatically faster.

LineRate can hit several ceilings:

- disk throughput in cold-cache runs
- page fault overhead with mmap
- memory bandwidth in warm-cache runs
- atomic contention in `atomic-bitmap`
- merge bandwidth in `local-bitmap`

## What To Measure

Run several worker counts instead of guessing:

```bash
WORKERS="1 2 4 8 16 24 32" make bench-warm BENCH_FILE=./data/ips_1gb.txt
```

The final benchmark implementations live in:

- [Go benchmark](../implementations/go/benchmark)
- [Rust benchmark](../implementations/rust/benchmark)

The best worker count is part of the result.

## Interpreting Plateaus

If throughput stops improving, the program may be bottlenecked outside normal CPU instruction throughput. If throughput gets worse, extra workers may be adding contention, cache pressure, or merge cost.

This is why the benchmark matrix records worker count in every CSV row.

Next: [Benchmark Methodology](09-benchmark-methodology.md)
