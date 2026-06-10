# Lessons

These chapters turn LineRate into a tutorial-style performance lab. The sequence starts from simple large-file processing ideas and moves toward the final benchmark variants.

Every lesson has runnable Go and Rust source under `implementations/`.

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

The point is not to prove that one language always wins. The point is to show how file access, parsing, memory layout, and concurrency choices change throughput.
