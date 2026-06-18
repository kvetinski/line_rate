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
| 09 | Methodology | Make claims reproducible | Cache mode, metadata, and failed rows matter |
| 10 | Choosing the design | Match workload shape to representation | No variant wins every workload |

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

The `DATASET_GB=0.000001` commands in lessons are smoke tests. They prove the step runs and returns the right unique count, but their throughput is not meaningful.

Performance claims come from the tracked curated CSVs and charts under [results/](../results/). When a lesson cites an observed result, treat it as evidence for that machine, dataset, cache mode, and worker matrix, not as a universal ranking.

## Reasoning Pattern

Most lessons use the same structure:

- `What Changes`: the specific implementation move introduced by the step.
- `What Did Not Change`: the costs and correctness constraints still present after the change.
- `How To Confirm The Bottleneck`: measurements that would support or disprove the claimed bottleneck.
- `Common Wrong Conclusion`: a tempting but incomplete takeaway.
- `Takeaway`: the durable engineering lesson.

## Code Copy Policy

Tutorial step code is intentionally duplicated under `implementations/go/stepXX-*` and `implementations/rust/stepXX-*`. Each folder is a frozen snapshot of one idea so readers can open a step and run it without checking out old commits or mentally undoing later optimizations.

The benchmark implementations under `implementations/go/benchmark` and `implementations/rust/benchmark` are the maintained final variants. Drift is guarded by `make test`, shared parser golden cases, and the all-step smoke test. When a correctness bug is fixed in shared behavior, update the affected tutorial copy deliberately rather than hiding it behind an abstraction that makes the lesson harder to read.

Local step READMEs are intentionally omitted for now. The lesson files are the canonical guide; add per-step READMEs only if readers start navigating directly into step folders without the lesson context.
