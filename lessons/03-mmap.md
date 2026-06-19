# mmap

## Concept

`mmap` maps a file into the process address space. The benchmark can scan the file as bytes while the OS handles page cache and page faults.

LineRate uses mmap to make the input look like one contiguous byte slice:

```text
file on disk -> OS page cache -> process address space -> byte ranges for workers
```

## Mental Model

With mmap, the file is no longer pulled through a reader API one buffer at a time. The program sees a stable byte range and the OS loads pages on demand.

That makes the input easier to split later, but it also makes page-cache state part of the experiment.

## What Changed

Compared with lesson 02, the program stops asking a buffered reader for lines. It maps the file once, scans byte ranges directly, and prepares the structure needed for later worker chunking.

Changed:

- line iteration becomes byte-range scanning
- input can be split for workers later
- OS page-cache behavior becomes visible in the benchmark

## What Did Not Change

At this step, the parser can still be the dominant cost. Cold-cache runs still wait on disk and page faults, and mmap does not make page faults disappear.

## Chunking Invariants

mmap makes worker chunking practical because every worker can receive a byte range from the same mapped slice. The split is only correct if the ranges preserve line records exactly:

- ranges are contiguous from byte `0` to `data.len()`
- split points move forward to newline boundaries
- no line is skipped or parsed twice
- worker starts and ends align to full lines
- final lines without trailing newlines are still parsed
- empty input returns zero unique values

These invariants are shared by the Go and Rust benchmark implementations. See [Concurrency Notes](../docs/concurrency_notes.md) for the full contract.

## Annotated Hot Path

The chunker starts with even byte targets, then moves each boundary forward until it reaches a full line:

```rust
let target = data.len() * worker / workers;
let end = align_chunk_boundary(data, target);

// The next worker starts exactly where this worker ends.
ranges.push((start, end));
start = end;
```

The alignment step is what prevents partial records:

```rust
while boundary < data.len() && data[boundary] != b'\n' {
    boundary += 1;
}
```

This is the mmap lesson's practical payoff: the program can reason about byte ranges directly, but still hand each worker whole lines.

## Run It

```bash
make run DATASET_GB=0.000001 APPROACH=step-03-mmap
```

## Expected Output

Look for the final `Results` table. The smoke-sized file validates behavior; larger runs are needed for stable throughput:

```text
Lang   Approach                     Workers Runs Median ms  Median GiB/s Best GiB/s   Unique
------ ---------------------------- ------- ---- --------- ------------- ---------- --------
go     step03-mmap                        1    1         0        varies     varies        5
rust   step03-mmap                        1    1         0        varies     varies        5
```

## Bottleneck

mmap does not automatically make parsing fast. At this step, the program can still spend meaningful time on line conversion and general-purpose parsing.

## How To Confirm The Bottleneck

Useful evidence for this step:

- high minor or major page-fault counts in cold-cache runs
- low CPU utilization while waiting on disk in cold-cache runs
- parser-heavy profiles in warm-cache runs
- throughput that improves more in lesson 04 than from mmap alone

## Common Wrong Conclusion

"mmap automatically makes file processing fast" is too simple. In LineRate, mmap is mainly a clean model for scanning immutable bytes and splitting work safely.

## Result Caveat

Cold-cache mmap runs include disk reads and page faults. Best-effort warm runs often behave more like memory scans, but a file larger than RAM cannot be fully warm in page cache.

## Why This Matters

mmap gives the rest of the tutorial a simple concurrency model: split byte ranges, align them to newline boundaries, and let workers scan independently.

## Takeaway

mmap is not magic speed. It is a useful model for chunking large immutable inputs.

Code:

- [Go step03](../implementations/go/step03-mmap/main.go)
- [Go mmap helper](../implementations/go/step03-mmap/mmap.go)
- [Rust step03](../implementations/rust/step03-mmap/src/main.rs)
- [Rust mmap helper](../implementations/rust/step03-mmap/src/mmap.rs)

Next: [Zero-Allocation Byte Parsing](04-byte-parser.md)
