# Concurrency Notes

LineRate uses the same high-level worker model for all variants: split the mapped file into newline-aligned chunks, process chunks in parallel, then combine results. The important difference is where mutable state lives.

## Atomic Bitmap

The atomic bitmap variant has one shared bitmap for the entire IPv4 address space. Workers parse IP addresses and set bits in that shared bitmap with atomic OR operations.

This is correct because setting a bit is idempotent. If two workers see the same IP, both can attempt to set the same bit and the final bitmap is still correct.

The cost is in the hot path:

- every update is an atomic read-modify-write
- heavily repeated IPs can send many workers to the same words
- cache lines move between cores when ownership changes
- adding workers can increase contention instead of throughput

Relaxed ordering is enough for the bitmap update because the benchmark only needs the final bit pattern after workers finish. It does not need cross-thread sequencing for individual IP observations.

## Thread-Local Bitmap

The local bitmap variant gives every worker a private bitmap. Workers write normal non-atomic words while scanning, then the main thread merges all bitmaps with bitwise OR.

This removes synchronization from the parsing hot path. The tradeoff is memory footprint and merge bandwidth:

- one full IPv4 bitmap is 512 MiB
- `N` workers need `N * 512 MiB` before merging
- the merge phase scans large memory regions
- low-cardinality inputs waste most of the allocated bitmap

This variant is useful because it shows a common systems tradeoff: spend memory to remove synchronization.

## Thread-Local Hash Set

The local hash set variant also avoids hot-path synchronization, but each worker owns a small set instead of a full bitmap.

For low-cardinality data, this matches the shape of the problem. A 70 GB file with roughly 1100 unique IPs does not need a 512 MiB bitmap per worker. It needs a small exact set per worker and a small final merge.

The tradeoff is that hash sets are not always the right answer. For high-cardinality data, a bitmap may have more predictable memory access and lower per-key overhead.

## Worker Scaling

More workers help only until the bottleneck moves somewhere else. For this project, the likely ceilings are:

- disk throughput during cold-cache runs
- page fault handling during mmap cold starts
- memory bandwidth during warm-cache scans
- cache-line traffic for the atomic bitmap
- merge bandwidth for local bitmaps

The benchmark matrix intentionally tries multiple worker counts. The best result may be below the number of CPU cores, especially when the workload is memory-bound.

## Practical Rule

Use worker scaling as a measurement question, not a default. The same code can prefer 2 workers, 8 workers, or 32 workers depending on file size, cache state, cardinality, and machine memory bandwidth.
