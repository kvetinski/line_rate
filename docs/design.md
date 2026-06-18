# Design Notes

LineRate counts exact unique IPv4 addresses in very large text files. The input format is intentionally simple: one IPv4 address per line, encoded as decimal octets such as `192.168.1.1`.

The project uses that small problem to study file I/O, byte parsing, concurrency strategy, memory layout, and benchmark hygiene in Go and Rust.

## Input Model

The benchmark assumes:

- one IPv4 address per line
- newline-delimited records
- exact decimal IPv4 syntax with four octets
- no comments, headers, CIDR ranges, hostnames, or IPv6

Final lines without a trailing newline are accepted by the implementations. Invalid IP lines are treated as errors, because silently skipping records would make benchmark results impossible to trust.

## Parsing

Both languages parse IPv4 addresses directly from bytes. The parser does not convert the line into a string and does not call a library parser such as `net.ParseIP`.

The parser requires:

- exactly four decimal octets
- exactly three dots
- at least one digit per octet
- octets no larger than 255
- no extra characters after the final octet, except line endings

The parser returns a `u32`/`uint32`, which is the natural key for all dedup variants.

## mmap

The benchmark maps the whole input file read-only and lets workers scan byte ranges inside that mapping. This avoids manual read buffers in the hot path and makes the OS page cache behavior visible during warm-cache and cold-cache benchmark modes.

mmap is not assumed to be magically faster than buffered I/O. It is used here because it gives the benchmark a clear model:

- the file is addressed as a byte slice
- parsing is independent of read-buffer boundaries
- cold runs expose page fault and disk behavior
- warm runs focus more on CPU and memory bandwidth

## Chunking

The input byte slice is split into worker ranges. Candidate split points are moved forward to newline boundaries so no worker sees a partial line.

Chunking guarantees:

- the first range starts at byte `0`
- the final range ends at `data.len()`
- ranges are contiguous
- no line is skipped
- no line is processed by two workers
- worker starts align to the first full line in the range
- worker ends stop after a full line
- final lines without trailing newlines are handled
- empty files return zero unique values
- invalid line behavior is consistent across Go and Rust

This lets each variant share the same parsing and chunking semantics.

Boundary bugs are the highest-risk correctness class in mmap parallel scanning. The chunk tests cover empty input, many workers, boundary movement, and no skipped or duplicated bytes.

## Variants

`local-hashset` is optimized for huge low-cardinality files. Each worker owns a private set of parsed IP values, then the main thread merges those sets. This avoids large bitmap allocation and keeps the hot state small.

`local-bitmap` gives each worker a private exact IPv4 bitmap. It removes synchronization from the hot path, but each worker allocates a full `2^32` bit address space bitmap. This is fast for some high-cardinality cases but expensive for low-cardinality data.

`atomic-bitmap` uses one shared exact IPv4 bitmap. Every worker sets bits using atomic read-modify-write operations. It has lower memory footprint than local bitmaps, but the hot path pays for atomics and cache-line ownership traffic.

## Correctness

All variants are exact deduplication strategies. For the same valid input file, every variant returns the same unique count as the validator tool.

The validator is intentionally simple and separate from the benchmark binaries. It uses a Go map and exists as the reference result, not as a performance target.

Recommended correctness loop:

```bash
make run DATASET_GB=0.000001 APPROACH=step-07-local-hashset WORKERS=2
```
