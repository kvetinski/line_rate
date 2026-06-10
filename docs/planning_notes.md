Yes. This can become a very strong portfolio repo because it shows:

* mmap / streaming I/O
* concurrency tuning
* atomics vs thread-local state
* memory bandwidth bottlenecks
* cache locality
* benchmark methodology
* Rust vs Go tradeoffs without fanboy framing

The repo should not be presented as **“Rust is faster than Go”**. Present it as:

> **A systems benchmark exploring how concurrency strategy and memory layout affect high-throughput IPv4 deduplication in Go and Rust.**

## Current visual results

The current tracked benchmark visuals show low-cardinality `local-hashset` scaling and a high-cardinality variant comparison.

![Best local-hashset throughput](results/charts/local_hashset_best_throughput.svg)

![Local-hashset worker scaling](results/charts/local_hashset_worker_scaling.svg)

![High-cardinality variant comparison](results/charts/highcard_variant_best_throughput.svg)

See [results/README.md](results/README.md) for dataset details, benchmark constraints, and deferred runs.

---

# 1. Repo name

****line_rate - LineRate****
Use something like:

```text
ip-dedup-bench
```

or:

```text
go-rust-ip-dedup-benchmark
```

Better professional title:

```text
streaming-ip-dedup-bench
```

---

# 2. Main project goal

The benchmark problem:

> Given a large file containing one IPv4 address per line, count the number of unique IPv4 addresses as fast as possible.

Example input:

```text
192.168.1.1
10.0.0.5
8.8.8.8
192.168.1.1
```

Expected output:

```text
unique: 3
```

This is a good systems problem because it is simple to understand but exposes real low-level tradeoffs.

---

# 3. Repository structure

Build this exact structure:

```text
streaming-ip-dedup-bench/
├── README.md
├── Makefile
├── .gitignore
│
├── rust/
│   ├── Cargo.toml
│   └── src/
│       ├── main.rs
│       ├── parser.rs
│       ├── variants/
│       │   ├── mod.rs
│       │   ├── atomic_bitmap.rs
│       │   ├── local_bitmap.rs
│       │   └── local_hashset.rs
│       └── util/
│           ├── mod.rs
│           ├── chunk.rs
│           └── timing.rs
│
├── go/
│   ├── go.mod
│   ├── main.go
│   ├── parser.go
│   ├── chunk.go
│   ├── variants/
│   │   ├── atomic_bitmap.go
│   │   ├── local_bitmap.go
│   │   └── local_hashset.go
│   └── timing.go
│
├── tools/
│   ├── generator/
│   │   ├── go.mod
│   │   └── main.go
│   └── validator/
│       ├── go.mod
│       └── main.go
│
├── scripts/
│   ├── build.sh
│   ├── run_once.sh
│   ├── bench_matrix.sh
│   ├── drop_cache.sh
│   ├── perf_stat.sh
│   └── summarize.py
│
├── results/
│   ├── README.md
│   ├── sample_results.csv
│   └── sample_summary.md
│
└── docs/
    ├── design.md
    ├── benchmark_methodology.md
    ├── concurrency_notes.md
    └── memory_notes.md
```

---

# 4. Variants to implement

You should implement **three variants** in both Go and Rust.

This is the most important part of the repo.

## Variant A — Atomic bitmap

Purpose:

> Shows why naive shared-memory concurrency can be slower.

Design:

* one global bitmap
* all workers write into it
* updates use atomics

Expected result:

* correct
* simple
* often slower because of atomic RMW and cache contention

Name:

```text
atomic-bitmap
```

CLI:

```bash
./ipdedup-rust --variant atomic-bitmap --workers 8 file.txt
./ipdedup-go   --variant atomic-bitmap --workers 8 file.txt
```

What it demonstrates:

* atomic operations
* shared state contention
* cache line bouncing
* false sense of “more threads = faster”

---

## Variant B — Thread-local bitmap

Purpose:

> Shows how removing synchronization improves throughput.

Design:

* every worker owns its own bitmap
* no atomics in hot path
* after processing, merge all bitmaps

Expected result:

* faster than atomic bitmap for high-cardinality datasets
* bad for low-cardinality huge datasets because every worker allocates a huge bitmap

Name:

```text
local-bitmap
```

What it demonstrates:

* thread-local state
* synchronization elimination
* merge/reduction phase
* memory bandwidth bottleneck

---

## Variant C — Thread-local small hash set

Purpose:

> Optimized for huge files with low uniqueness.

Design:

* every worker owns a small local set of `u32` IPs
* insert parsed IPs into local set
* merge only small sets at end
* no giant bitmap

Expected result:

* best for your real case: `70GB–200GB` file, only around `1100` unique IPs
* much less memory traffic

Name:

```text
local-hashset
```

What it demonstrates:

* algorithm selection based on data shape
* cache-resident state
* memory footprint reduction
* exact dedup without 512MB bitmap scans

---

# 5. CLI contract

Both Go and Rust binaries should expose the same interface.

```bash
ipdedup --variant <variant> --workers <N> --file <path>
```

Example:

```bash
./target/release/ipdedup-rust \
  --variant local-hashset \
  --workers 2 \
  --file ./data/ips_70gb.txt
```

Go:

```bash
./go/bin/ipdedup-go \
  --variant local-hashset \
  --workers 2 \
  --file ./data/ips_70gb.txt
```

Output should be machine-readable:

```text
language=rust
variant=local-hashset
workers=2
file_bytes=75161927680
unique=1100
duration_ms=23041
throughput_gb_s=3.26
```

Avoid only printing human text. The benchmark scripts should parse this output.

---

# 6. Dataset generator

Build a deterministic generator.

Path:

```text
tools/generator/main.go
```

CLI:

```bash
go run ./tools/generator \
  --output ./data/ips_10gb.txt \
  --size-gb 10 \
  --unique 1100 \
  --seed 42
```

Generator behavior:

* creates a file with one IPv4 per line
* only `N` unique IPs
* repeats them until target file size is reached
* deterministic with seed
* optional random distribution

Support these flags:

```text
--output
--size-gb
--unique
--seed
--distribution uniform|skewed
```

Important distributions:

## Uniform

All IPs appear approximately equally.

## Skewed

A few IPs dominate.

This matters because branch prediction and hash-set behavior may change.

---

# 7. Validator tool

Path:

```text
tools/validator/main.go
```

Purpose:

> Confirm Go and Rust return the same result.

CLI:

```bash
go run ./tools/validator --file ./data/ips_10gb.txt
```

This can use a simple Go `map[uint32]struct{}` because it is only for validation, not performance.

Output:

```text
file=./data/ips_10gb.txt
unique=1100
status=ok
```

---

# 8. Benchmark script

Path:

```text
scripts/bench_matrix.sh
```

It should test:

* languages: Rust, Go
* variants: atomic-bitmap, local-bitmap, local-hashset
* workers: 1, 2, 4, 8, 16, 24, 32
* runs: 3 or 5 repetitions

Example matrix:

```bash
./scripts/bench_matrix.sh ./data/ips_70gb.txt
```

Output CSV:

```text
results/bench_2026_06_09.csv
```

CSV columns:

```text
timestamp,language,variant,workers,run,file_bytes,unique,duration_ms,throughput_gb_s
```

This makes the project look serious.

---

# 9. Cache control scripts

For large files, benchmark fairness is hard.

Add:

```text
scripts/drop_cache.sh
```

Linux:

```bash
#!/usr/bin/env bash
set -euo pipefail

sync
echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null
```

Use it only for cold-cache benchmarks.

You should benchmark two modes:

## Warm cache

The file is already in OS page cache.

This measures CPU + memory throughput.

## Cold cache

Drop cache before each run.

This measures disk + mmap page fault behavior.

README should clearly separate both.

---

# 10. Perf script

Path:

```text
scripts/perf_stat.sh
```

Example:

```bash
perf stat -d ./target/release/ipdedup-rust \
  --variant local-hashset \
  --workers 2 \
  --file ./data/ips_70gb.txt
```

Collect:

* cycles
* instructions
* cache misses
* branch misses
* page faults
* context switches

This is very important because it proves you understand performance beyond wall-clock time.

---

# 11. Makefile

Add a simple Makefile:

```makefile
.PHONY: build build-rust build-go gen-small bench clean

build: build-rust build-go

build-rust:
	cd rust && RUSTFLAGS="-C target-cpu=native" cargo build --release

build-go:
	cd go && go build -o ../bin/ipdedup-go .

gen-small:
	cd tools/generator && go run . --output ../../data/ips_1gb.txt --size-gb 1 --unique 1100 --seed 42

bench:
	./scripts/bench_matrix.sh ./data/ips_1gb.txt

clean:
	rm -rf bin rust/target data/*.txt results/*.csv
```

Also create:

```text
bin/
data/
```

and put them in `.gitignore`.

---

# 12. README structure

Your README should be polished and honest.

Use this structure:

```markdown
# Streaming IPv4 Dedup Benchmark: Go vs Rust

## Problem

Count unique IPv4 addresses in very large files.

## Why this benchmark is interesting

The task is simple, but performance depends heavily on:
- concurrency strategy
- memory layout
- atomic operations
- cache locality
- mmap/page-cache behavior
- worker count tuning

## Implemented variants

| Variant | Idea | Expected behavior |
|---|---|---|
| atomic-bitmap | shared bitmap + atomics | simple but contention-heavy |
| local-bitmap | per-worker bitmap + merge | fast but memory-heavy |
| local-hashset | per-worker small set | best for low-cardinality huge files |

## Results

Include your table here.

## Key findings

1. Atomic writes are expensive in hot loops.
2. Thread-local state improves throughput.
3. More workers can make performance worse.
4. For low-cardinality data, small sets beat full bitmaps.
5. At 70GB–200GB, memory bandwidth dominates language differences.

## How to reproduce

Commands here.

## Notes on fairness

Explain cache state, CPU pinning, worker counts, and dataset generation.
```

---

# 13. docs/design.md

This file should explain the engineering decisions.

Sections:

```markdown
# Design Notes

## Input model

One IPv4 address per line.

## Parsing

IPv4 is parsed directly from bytes.

No string conversion is used.

## mmap

Both implementations use memory-mapped files to avoid explicit read buffers.

## Chunking

The file is split into byte ranges. Chunk boundaries are advanced to newline boundaries so that workers never process partial lines.

## Variant 1: Atomic bitmap

Explain global shared bitmap.

## Variant 2: Thread-local bitmap

Explain local bitmaps and merge.

## Variant 3: Thread-local hash set

Explain why this is best for low-cardinality files.

## Correctness

All variants should return the same exact unique count.
```

---

# 14. docs/concurrency_notes.md

This is where you showcase understanding.

Write about:

## Atomic bitmap

```text
All workers share one global bitset. This minimizes memory footprint but makes every update an atomic read-modify-write operation.
```

Key concepts:

* `fetch_or`
* atomic RMW
* cache line ownership
* contention
* relaxed ordering
* correctness vs performance

## Thread-local bitmap

```text
Each worker writes to private memory. This removes synchronization from the hot path.
```

Key concepts:

* embarrassingly parallel processing
* reduction phase
* memory bandwidth
* merge cost

## Worker scaling

Explain:

```text
Increasing workers improves throughput only until memory bandwidth is saturated.
```

Mention your observed result:

```text
In some runs, reducing workers improved performance by approximately 30%, indicating memory bandwidth saturation and cache pressure.
```

---

# 15. docs/memory_notes.md

This is where the repo becomes strong.

Sections:

```markdown
# Memory Optimization Notes

## Bitmap memory size

IPv4 has 2^32 possible addresses.

A full exact bitmap requires:

2^32 bits = 512 MiB

With N thread-local bitmaps:

N * 512 MiB

## Why local bitmap can be bad

For low-cardinality input, most of this memory is unused.

## Low-cardinality case

For a 70GB file with ~1100 unique IPs, a small hash set is dramatically more memory-efficient.

## Memory bandwidth ceiling

At large file sizes, performance converges toward the hardware memory bandwidth limit.

## NUMA consideration

On multi-socket machines, thread placement and memory locality can affect results.
```

---

# 16. Exact Codex task list

You can feed Codex these tasks one by one.

## Task 1 — Create repo skeleton

Prompt:

```text
Create a repository skeleton for a project named streaming-ip-dedup-bench.

Add folders:
rust/src/variants
rust/src/util
go/variants
tools/generator
tools/validator
scripts
results
docs

Add empty README.md, Makefile, .gitignore, docs/design.md, docs/concurrency_notes.md, docs/memory_notes.md, docs/benchmark_methodology.md.
```

---

## Task 2 — Implement dataset generator

Prompt:

```text
Implement a Go dataset generator in tools/generator/main.go.

It should generate a file containing one IPv4 address per line.

CLI flags:
--output string
--size-gb float64
--unique int
--seed int64
--distribution string: uniform or skewed

The generator should deterministically create the requested number of unique IP addresses and repeat them until the file reaches the requested size.

Use buffered writing. Avoid storing the whole file in memory.
```

---

## Task 3 — Implement validator

Prompt:

```text
Implement tools/validator/main.go.

It should read a file containing one IPv4 address per line, parse each IP without net.ParseIP, store unique uint32 values in map[uint32]struct{}, and print the exact unique count.

CLI:
--file path

Output:
file=<path>
unique=<count>
status=ok
```

---

## Task 4 — Implement Rust CLI

Prompt:

```text
Implement rust/src/main.rs for an IPv4 dedup benchmark.

CLI flags:
--variant atomic-bitmap|local-bitmap|local-hashset
--workers N
--file path

Use memmap2 for mmap.

Dispatch to variant modules:
variants::atomic_bitmap::run
variants::local_bitmap::run
variants::local_hashset::run

Each run function should return unique count and duration.

Output machine-readable lines:
language=rust
variant=<variant>
workers=<workers>
file_bytes=<bytes>
unique=<count>
duration_ms=<ms>
throughput_gb_s=<value>
```

---

## Task 5 — Implement Rust parser

Prompt:

```text
Implement rust/src/parser.rs.

Function:
pub fn parse_ipv4(line: &[u8]) -> Option<u32>

Requirements:
- no string conversion
- parse directly from bytes
- accept only decimal IPv4 like 192.168.0.1
- reject invalid characters
- reject octets >255
- require exactly three dots
- optimize for performance using #[inline(always)]
```

---

## Task 6 — Implement Rust chunking utility

Prompt:

```text
Implement rust/src/util/chunk.rs.

Function:
pub fn split_chunks(data: &[u8], workers: usize) -> Vec<(usize, usize)>

It should split a byte slice into worker ranges and align boundaries to newline characters.

Rules:
- no line should be processed by two workers
- no line should be skipped
- first chunk starts at 0
- last chunk ends at data.len()
- if a boundary falls in the middle of a line, move it forward to the next newline
```

---

## Task 7 — Implement Rust atomic bitmap variant

Prompt:

```text
Implement rust/src/variants/atomic_bitmap.rs.

Use one global bitmap covering all IPv4 addresses:
2^32 bits = 67,108,864 u64 words.

Use AtomicU64.

Each worker scans its chunk, parses IPs, and uses fetch_or with Ordering::Relaxed.

Use std::thread::scope.

At the end, count bits using count_ones.

Return exact unique count.
```

---

## Task 8 — Implement Rust local bitmap variant

Prompt:

```text
Implement rust/src/variants/local_bitmap.rs.

Each worker owns Vec<u64> with 67,108,864 entries.

No atomics in the hot path.

Workers scan chunks, parse IPs, and set bits locally.

After all workers finish, merge local bitmaps into one global Vec<u64> with bitwise OR.

Count unique values using count_ones.

Return exact unique count.
```

---

## Task 9 — Implement Rust local hashset variant

Prompt:

```text
Implement rust/src/variants/local_hashset.rs.

This variant is optimized for low-cardinality huge files.

Each worker owns a small HashSet<u32> or a custom open-addressed set.

Workers scan chunks, parse IPs, insert into local set.

After workers finish, merge local sets into a global set.

Return exact unique count.

Do not allocate a 512MiB bitmap.
```

---

## Task 10 — Implement Go CLI

Prompt:

```text
Implement go/main.go for the same benchmark.

CLI flags:
--variant atomic-bitmap|local-bitmap|local-hashset
--workers N
--file path

Use github.com/edsrzf/mmap-go for mmap.

Dispatch to variant implementations.

Output machine-readable lines:
language=go
variant=<variant>
workers=<workers>
file_bytes=<bytes>
unique=<count>
duration_ms=<ms>
throughput_gb_s=<value>
```

---

## Task 11 — Implement Go parser and chunking

Prompt:

```text
Implement go/parser.go and go/chunk.go.

parseIPv4(line []byte) (uint32, bool)
- no string conversion
- parse bytes directly
- require exactly three dots
- reject octets >255

splitChunks(data []byte, workers int) [][2]int
- align boundaries to newline
- no skipped lines
- no duplicate lines
```

---

## Task 12 — Implement Go variants

Prompt:

```text
Implement Go benchmark variants:

1. atomic-bitmap:
- shared []uint64
- atomic.OrUint64 for updates

2. local-bitmap:
- per-goroutine []uint64
- merge with OR

3. local-hashset:
- per-goroutine map[uint32]struct{}
- merge maps at the end

Each variant should return exact unique count.
```

---

## Task 13 — Build scripts

Prompt:

```text
Create scripts/build.sh.

It should:
- build Rust release binary with RUSTFLAGS="-C target-cpu=native"
- build Go binary
- place binaries into ./bin/ipdedup-rust and ./bin/ipdedup-go
```

---

## Task 14 — Benchmark script

Prompt:

```text
Create scripts/bench_matrix.sh.

Arguments:
1. file path
2. optional repetitions, default 3

For each language rust/go
For each variant atomic-bitmap/local-bitmap/local-hashset
For workers 1 2 4 8 16 24 32

Run the binary and append output to results CSV.

CSV columns:
timestamp,language,variant,workers,run,file_bytes,unique,duration_ms,throughput_gb_s
```

---

## Task 15 — Summary script

Prompt:

```text
Create scripts/summarize.py.

It should read a benchmark CSV and print:
- best result per language and variant
- best worker count per language and variant
- throughput comparison
- speedup ratios

Also optionally generate a Markdown table into results/sample_summary.md.
```

---

# 17. Recommended benchmark matrix

For your real project, use three datasets.

## Small

```text
1GB, 1100 unique IPs
```

Purpose:

* quick sanity test

## Medium

```text
10GB, 1100 unique IPs
```

Purpose:

* local development benchmark

## Huge

```text
200GB, 1100 unique IPs
```

Purpose:

* final portfolio result

Also add one high-cardinality dataset:

```text
10GB, 10 million unique IPs
```

This is important because it shows why different algorithms win on different data shapes.

---

# 18. Expected results story

Your README should include a table like this:

```markdown
## Example Results

Dataset: 70GB, ~1100 unique IPs, warm cache

| Language | Variant | Workers | Time | Throughput |
|---|---:|---:|---:|---:|
| Rust | local-hashset | 23 | 23s | 3.04 GB/s |
| Go | local-hashset | 27 | 27s | 2.59 GB/s |
| Rust | local-bitmap | 2 | 56s | 1.25 GB/s |
| Go | atomic-bitmap | 2 | 30s | 2.33 GB/s |
```

Then explain:

```text
The local-hashset variant performs best for low-cardinality data because it avoids full bitmap allocation and merge passes.
```

---

# 19. What this repo shows to employers

You can explicitly say this project demonstrates:

```text
- concurrency design in Go and Rust
- memory-mapped file processing
- atomic vs thread-local architectures
- exact deduplication strategies
- cache locality and memory bandwidth analysis
- benchmark hygiene and reproducibility
- interpreting performance results without language bias
```

This is much stronger than “I wrote a fast parser.”

---

# 20. Final roadmap order

Build in this order:

```text
1. Repo skeleton
2. Dataset generator
3. Validator
4. Rust parser + chunking
5. Rust local-hashset
6. Go parser + chunking
7. Go local-hashset
8. Build script
9. Benchmark script
10. Add bitmap variants
11. Add atomic variants
12. Add perf script
13. Write docs
14. Add real benchmark results
15. Polish README
```

Do **not** start with all variants. Start with `local-hashset`, because that matches your real 70GB/200GB workload and gives the best story fastest.

The core narrative should be:

> “I started with a naive shared bitmap, found atomics and memory traffic dominated performance, then redesigned the solution around thread-local state and data cardinality. The final version shows how algorithm shape and memory layout matter more than language choice once the workload reaches hardware limits.”
Corrected: **How could I present this repo more like a tutorial on how to read big files and process memory fast? Should I do it?**

Yes, you **should** present it as a tutorial. That is much stronger than only a benchmark repo.

A benchmark says:

> “Here are numbers.”

A tutorial says:

> “Here is how I reasoned from naive I/O to memory-aware high-throughput processing.”

That better showcases your engineering judgment.

## Best framing

Do **not** present it mainly as:

```text
Go vs Rust benchmark
```

Present it as:

```text
A practical tutorial on high-throughput file processing, memory layout, and concurrency tradeoffs in Go and Rust.
```

The IP uniqueness task becomes the example problem, not the whole project.

Better README title:

```text
Datapath: Fast Large-File Processing in Go and Rust
```

Subtitle:

```text
A tutorial-style benchmark exploring mmap, streaming parsers, atomics, thread-local state, cache locality, and worker scaling.
```

## Recommended repo structure

Make the repo progressive, like a learning path:

```text
datapath/
├── README.md
├── lessons/
│   ├── 01-naive-readline.md
│   ├── 02-buffered-reading.md
│   ├── 03-mmap.md
│   ├── 04-byte-parsing.md
│   ├── 05-atomic-bitmap.md
│   ├── 06-thread-local-state.md
│   ├── 07-low-cardinality-optimization.md
│   ├── 08-worker-scaling.md
│   └── 09-benchmark-methodology.md
│
├── rust/
│   ├── naive/
│   ├── mmap_bitmap/
│   ├── local_bitmap/
│   └── local_hashset/
│
├── go/
│   ├── naive/
│   ├── mmap_bitmap/
│   ├── local_bitmap/
│   └── local_hashset/
│
├── tools/
│   ├── generator/
│   └── validator/
│
├── scripts/
│   ├── build.sh
│   ├── bench_matrix.sh
│   ├── perf_stat.sh
│   └── drop_cache.sh
│
└── results/
    ├── sample_results.csv
    └── summary.md
```

## Tutorial progression

The repo should teach this sequence:

### 1. Naive line reading

Start with the simplest version:

```text
read line -> parse string -> insert into set
```

Explain why it is easy but slow:

```text
allocation
string conversion
library parser overhead
many small reads
poor control over memory
```

### 2. Buffered reading

Show improvement with large buffers.

Concept:

```text
fewer syscalls
better sequential read throughput
```

### 3. mmap

Introduce memory-mapped files.

Explain:

```text
file appears as memory
OS page cache handles loading
less manual buffer management
good for large sequential scans
```

But be honest:

```text
mmap is not magically faster; it changes how the OS handles paging and access.
```

### 4. Byte parser

Replace string parsing with direct byte parsing.

Bad:

```go
net.ParseIP(string(line))
```

Better:

```text
parse bytes directly
no allocation
no UTF-8/string conversion
```

This is a strong tutorial moment.

### 5. Shared atomic bitmap

Introduce the first concurrent version.

Show why it is correct:

```text
all workers can safely set bits
```

Then show why it slows down:

```text
atomic read-modify-write
cache line ownership
memory contention
```

### 6. Thread-local bitmap

Introduce the next version.

Core idea:

```text
avoid synchronization in the hot path
merge results at the end
```

Then explain the tradeoff:

```text
faster writes
but huge memory footprint
bad for low-cardinality huge files
```

### 7. Thread-local small set

This is your best real-world lesson.

Explain:

```text
If a 200GB file has only ~1100 unique IPs, a 512MB bitmap per worker is wasteful.
```

Better:

```text
small local sets
tiny merge
cache-resident state
```

This shows that optimization is not just “make code faster”; it is **choose a data structure that matches data shape**.

### 8. Worker tuning

Show your actual discovery:

```text
More workers were not always faster.
Reducing workers improved performance because the workload was memory-bandwidth bound.
```

This is one of the strongest insights in the repo.

### 9. Benchmark methodology

Teach how to benchmark correctly:

```text
same dataset
same worker counts
multiple runs
warm cache vs cold cache
throughput GB/s
perf stat
CPU pinning
drop caches when needed
```

## README should be tutorial-first

Use this structure:

```markdown
# Datapath

Fast large-file processing in Go and Rust.

This repository is a tutorial-style benchmark that starts with a naive implementation and progressively optimizes it using mmap, byte-level parsing, thread-local state, and memory-aware data structures.

## What this project teaches

- How to process 70GB–200GB files efficiently
- Why mmap can help large sequential scans
- Why avoiding allocation matters
- Why atomics can hurt throughput
- Why thread-local state is often faster
- Why more workers can make performance worse
- Why data shape determines the best data structure
- How Go and Rust differ under memory-bound workloads

## Problem

Count unique IPv4 addresses from a huge file containing one IP per line.

## Implementations

| Step | Technique | Lesson |
|---|---|---|
| 01 | naive line reader | simple but allocation-heavy |
| 02 | buffered reader | fewer syscalls |
| 03 | mmap | OS-backed file mapping |
| 04 | byte parser | avoid string conversion |
| 05 | atomic bitmap | correctness with contention |
| 06 | local bitmap | no hot-path synchronization |
| 07 | local hashset | optimize for low cardinality |
```

## Should you include Go vs Rust?

Yes, but make it secondary.

Good framing:

```text
The goal is not to prove that Rust or Go is universally faster.
The goal is to show how implementation strategy, memory access patterns, and workload shape dominate performance.
```

That sounds mature and credible.

Bad framing:

```text
Rust beats Go.
```

Good framing:

```text
Rust and Go converge near memory-bandwidth limits, but their ergonomics and optimization paths differ.
```

## What this repo demonstrates professionally

This kind of repo says:

> “I understand performance as a system, not just as syntax.”

It demonstrates:

```text
concurrency
mmap
zero-copy processing
allocation control
cache locality
atomics
thread-local design
benchmarking discipline
memory-bandwidth analysis
Go/Rust implementation tradeoffs
```

That is a very strong signal for systems, backend, infra, trading, observability, databases, and performance engineering roles.

## Best final positioning

I would present it like this:

```text
Datapath is a tutorial-style performance lab for large-file processing in Go and Rust. It starts from a naive line reader and evolves toward memory-aware designs, showing how mmap, byte parsing, worker scaling, atomics, and data structure selection affect throughput on 70GB–200GB inputs.
```
