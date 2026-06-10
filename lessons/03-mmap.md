# mmap

mmap maps a file into the process address space. The benchmark can scan the file as bytes while the OS handles page cache and page faults.

## Why It Helps This Tutorial

mmap gives LineRate a simple model:

- the whole input is addressable as bytes
- workers receive byte ranges
- chunk boundaries can be aligned to newlines
- warm-cache and cold-cache behavior can be measured explicitly

## What mmap Does Not Mean

mmap is not automatically faster than buffered I/O. It changes where the buffering happens and how page faults are observed.

Cold-cache mmap runs may include disk reads and page faults. Warm-cache mmap runs often behave more like memory scans.

## In The Code

The mmap helpers live in:

- [Go step03](../implementations/go/step03-mmap/main.go)
- [Go mmap helper](../implementations/go/step03-mmap/mmap.go)
- [Rust step03](../implementations/rust/step03-mmap/src/main.rs)
- [Rust mmap helper](../implementations/rust/step03-mmap/src/mmap.rs)

Both map input read-only because the benchmark never mutates the file.

Next: [Zero-Allocation Byte Parsing](04-byte-parser.md)
