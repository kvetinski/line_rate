# Benchmark Methodology

Performance claims need context. LineRate records enough information to keep results interpretable.

## Dataset

Use deterministic generation:

```bash
make gen-small
make validate-data DATA_FILE=./data/ips_1gb.txt
```

Document size, unique count, seed, and distribution.

## Cache State

Warm-cache runs:

```bash
make bench-warm BENCH_FILE=./data/ips_1gb.txt
```

Cold-cache runs:

```bash
make bench-cold BENCH_FILE=./data/ips_1gb.txt
```

Cold-cache mode requires permission to drop Linux page cache.

## Repetitions

Run multiple repetitions and compare variance:

```bash
make bench-warm BENCH_FILE=./data/ips_1gb.txt BENCH_REPS=5
```

## Counters

Use perf for a focused explanation:

```bash
make perf-stat PERF_LANGUAGE=rust PERF_VARIANT=local-hashset PERF_WORKERS=2 BENCH_FILE=./data/ips_1gb.txt
```

Wall-clock time tells you who won. Counters help explain why.

Back to the [lesson index](README.md).
