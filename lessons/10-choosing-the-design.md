# Choosing the Design

## Concept

The final lesson is about selection rather than implementation. LineRate has several exact designs, and the right experiment depends on workload shape, memory limits, and the part of the system being measured.

## Decision Matrix

These are starting hypotheses, not benchmark conclusions that transfer between machines:

| Workload Shape | Starting Candidate | Hypothesis To Test |
|---|---|---|
| Very large file, low uniqueness | `local-hashset` | small worker-local state and a small final merge may beat a fixed-size bitmap |
| High uniqueness | bitmap variants | direct addressing may pay for its fixed memory footprint |
| Memory-constrained machine | `streaming-hashset` or `local-hashset` | sparse state may fit where one or more full bitmaps do not |
| Storage- or page-fault-bound run | fewer workers | more parsing concurrency may not improve the actual bottleneck |
| Repeated hot addresses | worker-local state | shared atomic writes may create cache-line contention |
| Need cardinality-independent state size | `atomic-bitmap` | one 512 MiB address-space bitmap gives a predictable upper bound |

## What Changes

Earlier lessons changed code. This lesson changes the question from "which implementation is fastest?" to "which representation matches this dataset, machine, and measurement boundary?"

## What Did Not Change

All benchmark variants must return the validator's exact count for valid input. A row with the wrong count is a correctness failure, not a fast observation.

## How To Confirm The Bottleneck

Useful evidence before choosing:

- dataset size, hash, distribution, and expected cardinality
- declared cache mode, available memory, and page-fault counts
- a worker-scaling curve with repeated observations and variability
- `parse_collect_ns` versus `merge_count_ns`
- peak RSS compared with the machine or container limit
- hardware counters, when available, interpreted with their collection limitations

## Common Wrong Conclusion

The last tutorial step does not establish which representation wins.
In the [verified sweeps](../results/README.md), Go gained throughput
from eight to sixteen workers with 1,100 unique addresses, then lost
throughput over that same step with one million addresses. On the larger
set the extra merge work exceeded the collection savings. These sweeps
compare worker counts within one algorithm. Testing the bitmap hypothesis
requires separate matched measurements.

## Language Differences

Go and Rust can diverge even when the high-level design is the same. Useful hypotheses include allocator behavior, bounds-check elimination, hash-map implementation, goroutine versus thread scheduling, atomic-operation code generation, parser details, and build flags.

The design choice still starts with workload shape. Similar curves in both languages are evidence that the representation or machine is important; a divergence motivates investigation of the language-specific path. Neither observation proves a cause by itself.

Keep language rankings subordinate to the systems investigation. The portable profile is the default comparison point; native-machine builds are useful local experiments, but their compiler and CPU-target differences must stay attached to the evidence.

## Limitations And Non-Goals

LineRate is a Linux-first performance lab and tutorial, not a general IP-processing library:

- IPv6 is out of scope.
- The accepted input grammar is intentionally narrow.
- `mmap` is not suitable for sockets, pipes, or every deployment environment.
- Worker-local bitmaps require 512 MiB per worker before overhead.
- Results change with input distribution, disk, RAM, CPU, kernel, filesystem, and cache state.
- The verified comparisons cover two 1 GiB uniform inputs and a single host.

Use `make smoke` to check cross-language correctness quickly. Use the versioned runner and publication gate before treating a performance result as evidence; see [Benchmark Methodology](09-benchmark-methodology.md) and the [Evidence Policy](../docs/evidence.md).

## Takeaway

Choose the representation after measuring data shape and system constraints. LineRate's durable lesson is that memory layout, synchronization, and workload shape interact; no single optimization wins everywhere.

Back to the [lesson index](README.md).
