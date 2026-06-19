# Buffered Reading

## Concept

Buffered reading improves on naive line reading by reducing read syscall overhead. Instead of asking the OS for tiny pieces repeatedly, the program reads larger blocks and then splits them into lines.

## Mental Model

The algorithm is still line-oriented, but the boundary between the program and the OS is crossed less often. The buffer is a staging area: the OS fills it in larger chunks, and user code consumes records from it.

This step asks whether read-boundary overhead matters before changing the parser or data structure.

## What Changed

Compared with lesson 01, the program keeps the same line-oriented algorithm but gives the runtime a larger buffer. This is the first optimization: fewer crossings between user code and the OS.

## What Did Not Change

The code still treats the input as lines that become parsed IP values. It still pays for per-line parsing and any string/allocation costs in that path.

## Run It

```bash
make run DATASET_GB=0.000001 APPROACH=step-02-buffered
```

## Expected Output

Look for the final `Results` table. The timings vary by machine and are noisy on a smoke-sized file:

```text
Lang   Approach                     Workers Runs Median ms  Median GiB/s Best GiB/s   Unique
------ ---------------------------- ------- ---- --------- ------------- ---------- --------
go     step02-buffered                    1    1         0        varies     varies        5
rust   step02-buffered                    1    1         0        varies     varies        5
```

## Bottleneck

Large buffers can reduce syscall overhead, but this step still keeps much of the expensive path:

- string conversion
- per-line allocation
- general-purpose parser overhead
- buffer-boundary bookkeeping

When a line crosses a buffer boundary, the program still needs careful logic to join partial records.

## How To Confirm The Bottleneck

Useful evidence for this step:

- fewer read syscalls than lesson 01
- similar allocation behavior to lesson 01
- little improvement when parser cost dominates syscall cost
- stronger improvement on storage where syscall overhead is visible

## Common Wrong Conclusion

"Bigger buffers fix file processing" is incomplete. Buffering reduces one boundary cost, but it does not remove expensive work done for every record.

## Result Caveat

Buffered reading can be plenty good for ordinary tools. LineRate moves past it because this tutorial is about understanding high-throughput scanning and parallel chunking, not because `BufReader` is bad.

## Why This Matters

This step shows a common performance pattern: first reduce the number of expensive boundary crossings, then look at the work being done inside each boundary.

## Takeaway

Buffering helps, but it does not remove parsing and allocation costs.

Code:

- [Go step02](../implementations/go/step02-buffered/main.go)
- [Rust step02](../implementations/rust/step02-buffered/src/main.rs)

Next: [Memory-Mapped I/O](03-mmap.md)
