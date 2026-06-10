# Memory Optimization Notes

The central memory fact in LineRate is that exact IPv4 deduplication has a compact bitmap representation, but compact does not always mean cheap.

## Bitmap Size

IPv4 has `2^32` possible addresses.

An exact bitmap needs one bit per address:

```text
2^32 bits = 536,870,912 bytes = 512 MiB
```

In the implementation, that is:

```text
67,108,864 u64 words
```

This is reasonable for one shared bitmap, but it becomes expensive for one bitmap per worker.

## Atomic Bitmap Memory

The atomic bitmap variant uses one 512 MiB bitmap shared by all workers. Its memory footprint is predictable, but the hot path uses atomic updates.

This is a memory-footprint win compared to local bitmaps, but a concurrency loss when many workers contend for the same cache lines.

## Local Bitmap Memory

The local bitmap variant allocates one full bitmap per worker:

```text
workers * 512 MiB
```

Examples:

```text
2 workers  = 1 GiB
8 workers  = 4 GiB
32 workers = 16 GiB
```

That can be useful for high-cardinality data, but it is intentionally poor for huge low-cardinality files. Most bits remain zero and still must be allocated and merged.

## Local Hash Set Memory

The local hash set variant stores only IPs observed by each worker. For a huge file with around 1100 unique addresses, the live dedup state can remain tiny compared to any bitmap.

This is the main lesson of the project: the fastest data structure is often the one that matches the data shape, not the one that looks lowest-level.

## Memory Bandwidth Ceiling

For warm-cache runs, the file is already in the OS page cache. At that point, the benchmark often behaves like a memory bandwidth test:

- scan bytes from mapped memory
- parse digits
- write dedup state
- merge worker-local state

Once the machine saturates memory bandwidth, adding workers can make results worse by adding scheduling overhead, cache pressure, and merge work.

## NUMA Considerations

On multi-socket machines, memory placement can matter. A local bitmap allocated on one NUMA node and written from another can be slower than expected. If benchmark results are surprising, rerun with CPU pinning and NUMA-aware tools before making language-level claims.

## What To Watch

Use `perf_stat.sh` to look beyond wall-clock time:

```bash
make perf-stat PERF_LANGUAGE=rust PERF_VARIANT=local-hashset PERF_WORKERS=2 BENCH_FILE=./data/ips_1gb.txt
```

Useful signals include cache misses, branch misses, page faults, context switches, cycles, and instructions.
