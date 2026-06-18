# Naive Line Reading

## Concept

The simplest solution is easy to describe:

```text
open file
read one line
parse IP
insert IP into set
repeat
print set size
```

This is a good first version because it is obviously correct. It is also the baseline that makes later improvements meaningful.

## What Changes

Nothing is optimized yet. This lesson defines the behavior every later implementation must preserve: read one IPv4 address per line and return the exact unique count.

## What Did Not Change

There is no special memory layout, no custom parser, and no parallelism. The result is a correctness baseline, not a performance target.

## Run It

```bash
make run DATASET_GB=0.000001 APPROACH=step-01-naive
```

## Expected Output

The exact throughput is not meaningful on the tiny file. This example was captured on this machine:

| Lang | Step | Status | Unique | ms | GiB/s |
|---|---|---|---:|---:|---:|
| rust | step01-naive | ok | 5 | 0 | 0.0378 |
| go | step01-naive | ok | 5 | 0 | 0.0708 |

## Bottleneck

Naive line reading often pays for:

- many small reads
- allocation per line
- string conversion
- general-purpose IP parsing
- hash table growth without sizing

For small files, that cost may not matter. For 70 GiB to 200 GiB files, repeated allocation and string parsing become part of the benchmark rather than just implementation details.

## How To Confirm The Bottleneck

Useful evidence for this step:

- high allocation count or GC activity
- many small reads or syscall overhead
- parser CPU time dominated by general IP parsing
- throughput improving when later lessons remove strings and allocations

## Common Wrong Conclusion

"Simple code is always too slow" is the wrong lesson. The naive version is valuable because it is easy to trust; it becomes a problem only when the input size makes repeated overhead dominate.

## Result Caveat

Tiny-file throughput is for correctness and smoke testing, not performance comparison. Use 1 GiB or larger inputs before treating timing as evidence.

## Why This Matters

The naive version teaches the input contract and correctness target. Every later step keeps the same observable behavior while removing one source of avoidable overhead.

## Takeaway

Start with code that is easy to trust, then optimize against a stable result.

Code:

- [Go step01](../implementations/go/step01-naive/main.go)
- [Rust step01](../implementations/rust/step01-naive/src/main.rs)

Next: [Buffered Reading](02-buffered-reading.md)
