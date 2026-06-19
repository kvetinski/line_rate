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

## Mental Model

Treat the file as a stream of independent records. Each line becomes one parsed IP, and one set owns the exact answer.

The important property is trust: if later versions disagree with this one on valid input, the optimized version is suspicious until proven otherwise.

## What Changed

Nothing is optimized yet. This lesson defines the behavior every later implementation must preserve: read one IPv4 address per line and return the exact unique count.

## What Did Not Change

There is no special memory layout, no custom parser, and no parallelism. The result is a correctness baseline, not a performance target.

## Run It

```bash
make run DATASET_GB=0.000001 APPROACH=step-01-naive
```

## Expected Output

The exact throughput is not meaningful on the smoke-sized file. Look for the final `Results` table:

```text
Lang   Approach                     Workers Runs Median ms  Median GiB/s Best GiB/s   Unique
------ ---------------------------- ------- ---- --------- ------------- ---------- --------
go     step01-naive                       1    1         0        varies     varies        5
rust   step01-naive                       1    1         0        varies     varies        5
```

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
