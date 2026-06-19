# Choosing the Design

## Concept

The final lesson is about selection rather than implementation. LineRate has several exact designs, and the right starting point depends on workload shape.

## Decision Matrix

| Workload Shape | Best Candidate | Why |
|---|---|---|
| Huge file, low uniqueness | `local-hashset` | small worker-local state, tiny merge |
| High uniqueness | bitmap variants | fixed address-space representation starts to pay off |
| Memory-constrained machine | `streaming-hashset` or `local-hashset` | avoids full bitmap allocation |
| Cold disk-bound run | fewer workers may be enough | disk and page faults dominate |
| Repeated hot IPs | avoid shared atomic bitmap | repeated writes can contend on the same cache lines |
| Need fixed memory regardless of cardinality | `atomic-bitmap` | one 512 MiB bitmap, predictable footprint |

## What Changes

Earlier lessons changed code. This lesson changes the question from "which implementation is fastest?" to "which representation matches this dataset and machine?"

## What Did Not Change

All variants are exact for valid IPv4 input. A faster design preserves the same unique count.

## How To Confirm The Bottleneck

Useful evidence before choosing:

- dataset size and unique count from generator metadata
- cache mode and page-fault counts
- worker scaling curve
- `parse_collect_ms` versus `merge_count_ms`
- peak RSS compared with available memory
- perf counters for cache misses, branch misses, and stalled cycles

## Common Wrong Conclusion

"The final variant is always the best one" is the wrong framing. `local-hashset` is the central low-cardinality result, but high-cardinality data and memory constraints can point to different choices.

## Language Differences

Go and Rust results can diverge even when the high-level design is the same. Useful hypotheses include allocator behavior, bounds-check elimination, hash map implementation, goroutine versus thread scheduling, atomic operation codegen, mmap wrapper overhead, parser implementation details, and build flags.

The design choice still starts with workload shape. If both languages show the same scaling curve, the representation is probably the bigger story. If only one language diverges, the next investigation is the specific implementation path that differs.

## Production Caveats

LineRate is a benchmark and tutorial, not a production IP-processing library:

- IPv6 is out of scope.
- Input validation is intentionally narrow.
- mmap is not suitable for sockets, pipes, or every deployment environment.
- bitmap variants can be too large for small containers.
- results change with input distribution, disk, RAM, CPU, kernel, filesystem, and cache state.

## Takeaway

Choose the representation after measuring the data shape. The strongest optimization in LineRate is matching memory layout to the workload, not applying one trick everywhere.

Back to the [lesson index](README.md).
