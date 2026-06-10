# Buffered Reading

Buffered reading improves on naive line reading by reducing read syscall overhead. Instead of asking the OS for tiny pieces repeatedly, the program reads larger blocks and then splits them into lines.

Code:

- [Go step02](../implementations/go/step02-buffered/main.go)
- [Rust step02](../implementations/rust/step02-buffered/src/main.rs)

## Benefit

Large buffers can improve sequential scan throughput because:

- fewer syscalls are needed
- the program has better control over buffer size
- line scanning can happen in memory

## Remaining Costs

Buffered reading does not automatically remove:

- string conversion
- per-line allocation
- general-purpose parser overhead
- boundary handling between buffers

When a line crosses a buffer boundary, the program still needs careful logic to join partial records.

## Why LineRate Moves Past It

LineRate uses mmap so the input can be treated as one byte slice. That makes worker chunking and line-boundary handling easier to reason about for this benchmark.

Next: [Memory-Mapped I/O](03-mmap.md)
