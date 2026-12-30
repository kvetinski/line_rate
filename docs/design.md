# Design And Measurement Boundaries

LineRate counts exact unique IPv4 addresses in newline-delimited files. The
problem is intentionally narrow so the repository can isolate systems effects
without hiding them behind a larger application.

## Input Contract

Accepted input has:

- one decimal IPv4 address per record;
- exactly four octets and three dots;
- octets in `0..=255`;
- `LF` or `CRLF` line endings;
- an optional final record without a newline.

Empty input returns zero. Blank lines, whitespace, comments, headers, CIDR,
hostnames, IPv6, excess octets, partial records, and overlong lines are errors.
The maintained benchmark binaries, the validator, and the direct-byte parser
stages enforce this shared contract.

Tutorial stages 01--03 intentionally demonstrate standard-library parsing
before the canonical byte parser is introduced. Their library-specific edge
semantics differ—for example, leading-zero octets are not accepted
consistently—so their timing artifacts are instructional only and never enter
versioned evidence. Stage 04 establishes the canonical cross-language parser
contract used by the maintained implementations.

## Pipeline

```text
file
  -> map or buffered read
  -> newline-aligned byte ranges
  -> direct IPv4 byte parser
  -> exact dedup state
  -> merge/count
  -> typed observation
  -> validator comparison
  -> evidence summary
```

The maintained Go and Rust benchmark binaries share this architecture, but
their code is not forced through a cross-language abstraction. Differential
tests check behavior instead.

## Parser Representation

The parser consumes bytes without converting a line to a string or calling a
general address parser. It returns a `uint32`/`u32`:

```text
a.b.c.d -> (a << 24) | (b << 16) | (c << 8) | d
```

This key works directly in a hash set and maps directly to a bitmap bit. The
narrow parser is justified only because its narrow contract is shared and
tested.

## Mapped Input

The final parallel variants map the whole regular file read-only. Workers
borrow ranges of one immutable byte slice. Mapping removes the buffered-reader
boundary from the parsing loop, but it does not remove:

- storage reads;
- minor or major page faults;
- OS page-cache policy;
- memory bandwidth;
- filesystem behavior.

See [Unsafe-Code Invariants](unsafe_code.md) for the Rust FFI boundary and the
external file-stability contract.

## Chunking

Candidate splits begin near equal byte offsets and move forward to newline
boundaries. The chunker guarantees:

- the first range begins at byte zero;
- the last range ends at the slice length;
- ranges are contiguous and non-overlapping;
- no record is skipped or processed twice;
- no worker starts inside a record;
- a final record without newline remains visible;
- empty input produces no work;
- requesting more workers than records preserves the same answer.

Worker count may therefore change the number and size of ranges, but never the
record set. Boundary tests and the cross-language smoke enforce this contract.

## Exact Dedup Variants

### Atomic Bitmap

One 512 MiB bitmap represents all `2^32` IPv4 values. Workers use atomic OR on
shared words. The representation has fixed memory, but repeated addresses can
concentrate writes on a small set of cache lines.

### Worker-Local Bitmap

Each worker owns a 512 MiB bitmap. Parsing uses ordinary writes, then a final
bitmap is allocated and all local bitmaps are ORed into it.

The approximate peak is:

```text
(workers + 1) * 512 MiB
```

This trades synchronization for allocation, zeroing, memory bandwidth, and
merge work.

### Worker-Local Hash Set

Each worker inserts observed `u32` values into a private set, then the sets are
merged. State grows with observed cardinality rather than the IPv4 universe.
This is the central low-cardinality investigation, not a universally superior
algorithm.

### Streaming Hash Set

The control variant uses a large buffered reader and one hash set. It avoids a
mapping and provides a measurement-boundary comparison. It intentionally uses
one worker.

## Measurement Boundaries

The benchmark executable reports an algorithm duration and two sub-phases.

For mapped variants:

```text
outside duration: process startup, argument parsing, file open, metadata, mmap
inside duration:  variant setup + parse/collect + merge/count
after duration:   result serialization and process teardown
```

Page faults triggered while the mapped bytes are scanned remain inside the
duration. Mapping creation itself is outside.

The overall mapped duration includes variant setup not assigned to a sub-phase.
For example, allocating the shared atomic bitmap occurs before its
`parse_collect_ns` timer but remains inside `duration_ns`. Worker-local bitmap
allocation occurs in the collect phase, and final bitmap allocation and OR are
in the merge/count phase.

For `streaming-hashset`:

```text
inside duration: file open + buffered reads + parse + set updates + final count
```

It reports the full duration as parse/collect and zero merge/count time.

The outer evidence runner does not substitute subprocess wall time for the
typed duration. Dataset generation, validation, preloading, cache dropping,
builds, execution-order planning, and evidence serialization are outside each
algorithm observation.

Peak RSS and page-fault counters are sampled after the algorithm and are
process-level cumulative observations, not phase-local counters.

## Correctness Boundary

The generator's requested cardinality is not accepted on trust. Before
benchmarking, the separate validator scans the actual dataset and returns the
expected count.

Every benchmark observation carries expected and observed values. A count or
file-size mismatch becomes `correctness_failed`; it cannot enter a performance
summary.

The smoke path adds whole-program differential checks:

```bash
make smoke
```

It uses empty, edge, uniform, skewed, malformed, missing-newline, CRLF, and
high-worker-count cases. Smoke throughput is explicitly non-authoritative.

## Evidence Boundary

Benchmark binaries emit one typed JSON observation. The evidence runner owns:

- warm-ups and measured repetitions;
- balanced execution order;
- correctness classification;
- environment and build provenance;
- raw CSV retention;
- robust summaries and charts;
- checksums and atomic completion.

This keeps tutorial code focused while making the final measurement protocol
inspectable. See [Evidence And Publication Policy](evidence.md).

## Linux-First Scope

The maintained benchmark relies on Linux mappings, `/proc` resource data,
sysfs probes, cgroup information, filesystem probes, and optional page-cache
controls. Some tutorial concepts apply elsewhere, but LineRate does not claim a
portable benchmark protocol.

## Design Non-Goals

- no distributed execution;
- no service or API layer;
- no persistent database;
- no approximate cardinality algorithm;
- no generic benchmark-framework abstraction;
- no attempt to hide tutorial progression behind shared code.

The repository stays focused on one exact problem so changes in memory layout,
synchronization, and workload shape remain visible.
