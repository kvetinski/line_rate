# Lessons

These chapters turn LineRate into a tutorial-style performance lab. The sequence starts from simple large-file processing ideas and moves toward the final benchmark variants.

Every lesson has runnable Go and Rust source under `implementations/`.

## Learning Arc

| Step | Main Idea | What Changes | What To Watch |
|---:|---|---|---|
| 01 | Naive line reading | Establish correctness with obvious code | Allocation and general parsing dominate |
| 02 | Buffered reading | Reduce read syscall overhead | Strings and per-line work remain |
| 03 | mmap | Treat the file as byte ranges | Page faults and parser cost remain |
| 04 | Byte parsing | Parse IPv4 directly from bytes | Single-threaded scan becomes the ceiling |
| 05 | Atomic bitmap | Share one exact address-space bitmap | Atomic cache-coherence traffic |
| 06 | Thread-local bitmap | Remove hot-path synchronization | Huge memory footprint and merge cost |
| 07 | Local hash set | Match state to low cardinality | Wins only when uniqueness is small |
| 08 | Worker scaling | Measure parallel ceilings | More workers can flatten or regress |
| 09 | Methodology | Make evidence reproducible | Provenance, cache semantics, order, and failed rows matter |
| 10 | Choosing the design | Match workload shape to representation | No variant wins every workload |

## Pipeline Map

The whole project changes one processing path a piece at a time:

```text
read lines -> buffer -> mmap -> byte parser -> worker chunks -> local state -> merge -> count
```

| Pipeline Stage | Lesson | What Changes |
|---|---|---|
| `read lines` | 01 | Establish the exact unique-count behavior with obvious line-oriented code |
| `buffer` | 02 | Reduce read-boundary overhead while keeping the same record model |
| `mmap` | 03 | Treat the file as one byte slice and make chunking possible |
| `byte parser` | 04 | Parse IPv4 addresses directly from bytes without strings |
| `worker chunks` | 05, 08 | Split newline-aligned byte ranges and measure scaling |
| `local state` | 05, 06, 07 | Compare shared atomics, worker-local bitmaps, and worker-local sets |
| `merge` | 06, 07 | Combine worker-local state and expose merge/memory cost |
| `count` | 05, 06, 07 | Return the exact unique count from the chosen representation |

This map is also a debugging guide. If a result looks surprising, ask which stage changed and which stages stayed fixed.

## Reading Order

1. [Naive Line Reading](01-naive-readline.md)
2. [Buffered Reading](02-buffered-reading.md)
3. [mmap](03-mmap.md)
4. [Byte Parsing](04-byte-parser.md)
5. [Atomic Bitmap](05-atomic-bitmap.md)
6. [Thread-Local Bitmap](06-thread-local-bitmap.md)
7. [Low-Cardinality Hash Set](07-low-cardinality-hashset.md)
8. [Worker Scaling](08-worker-scaling.md)
9. [Benchmark Methodology](09-benchmark-methodology.md)
10. [Choosing the Design](10-choosing-the-design.md)

The lessons use both Go and Rust to show how file access, parsing, memory layout, and concurrency choices change throughput.

## How To Read The Numbers

The `DATASET_GB=0.000001` commands in lessons are execution checks. The repository-level `make smoke` command is the stronger fast gate: it generates tiny deterministic workloads, validates them, runs representative Go and Rust variants, and compares every result with the same expected count. Throughput from either path is not meaningful.

The [verified worker sweeps](../results/README.md) use the maintained Go
and Rust binaries. Each published bundle contains raw observations, charts,
builds and a manifest. Run `make check-published` to verify them offline.
The [curated CSVs](../results/curated/) from June 2026 remain historical
exploratory evidence with incomplete provenance. See the
[evidence policy](../docs/evidence.md) for the publication requirements.

## Reasoning Pattern

Most lessons use the same structure:

- `What Changes`: the specific implementation move introduced by the step.
- `What Did Not Change`: the costs and correctness constraints still present after the change.
- `How To Confirm The Bottleneck`: measurements that would support or disprove the claimed bottleneck.
- `Common Wrong Conclusion`: a tempting but incomplete takeaway.
- `Takeaway`: the durable engineering lesson.

## Code Copy Policy

Tutorial step code is intentionally duplicated under `implementations/go/stepXX-*` and `implementations/rust/stepXX-*`. Each folder is a frozen snapshot of one idea, runnable without checking out old commits or mentally undoing later optimizations.

The benchmark implementations under `implementations/go/benchmark` and `implementations/rust/benchmark` are the maintained final variants. Drift is guarded by `make ci`, shared golden cases, deterministic randomized tests, race and lint checks, and the cross-language smoke gate. Correctness fixes in shared behavior are applied deliberately to affected tutorial copies rather than hidden behind abstractions that make the lesson harder to read.

The lesson files are the canonical guide for each step. Step folders stay focused on runnable source.

For a folder-by-folder source map, see the [implementation guide](../implementations/README.md). The final Rust mmap boundary and its invariants are documented in the [unsafe-code audit](../docs/unsafe_code.md).
