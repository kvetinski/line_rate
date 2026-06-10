# Naive Line Reading

The simplest solution is easy to describe:

```text
open file
read one line
parse IP
insert IP into set
repeat
print set size
```

This is a good first version because it is obviously correct. It is also a useful baseline for explaining why performance work is needed.

Code:

- [Go step01](../implementations/go/step01-naive/main.go)
- [Rust step01](../implementations/rust/step01-naive/src/main.rs)

## Why It Is Slow

Naive line reading often pays for:

- many small reads
- allocation per line
- string conversion
- general-purpose IP parsing
- hash table growth without sizing

For small files, that cost may not matter. For 70 GB to 200 GB files, repeated allocation and string parsing become part of the benchmark rather than just implementation details.

## What To Learn

The naive version teaches the input contract and correctness target. It should not be the final performance design.

The rest of LineRate keeps the same problem but removes avoidable overhead one layer at a time.

Next: [Buffered Reading](02-buffered-reading.md)
