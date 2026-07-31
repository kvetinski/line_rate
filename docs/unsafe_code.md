# Rust Unsafe-Code Invariants

LineRate is Linux-first and maps regular files through the `mmap(2)` and
`munmap(2)` C interfaces. Rust cannot prove the validity or lifetime of a
kernel mapping, so a small boundary is necessarily `unsafe`.

The maintained implementation keeps that boundary in
`implementations/rust/benchmark/src/util/mmap.rs`. Parsing, chunking,
deduplication, worker coordination, and result reporting remain safe Rust.

## Why The Final Wrapper Is Manual

The project intentionally teaches the mechanics and risks of mapping a file.
The maintained wrapper is small enough to audit directly and keeps the
measurement path aligned with the tutorial stages. It is not evidence that
handwritten FFI is generally preferable to a mature mapping crate.

The educational mmap stages preserve a similar low-level wrapper so the
lesson-to-lesson change stays visible. They are tutorial snapshots, not
separate mapping designs.

## Caller Invariant

Opening the maintained Rust mapping is unsafe because the kernel can invalidate
an otherwise valid immutable slice if another process truncates or modifies
the backing file.

For the complete lifetime of `MmapFile`:

- the opened backing file may be renamed or unlinked, but its contents and
  length must remain stable;
- no process may truncate the backing file;
- no process may modify bytes covered by the mapping;
- consumers must treat the mapped bytes as immutable.

The benchmark runner generates or reuses a validated dataset and does not
mutate it while a process is scanning. Dataset SHA-256 is checked before and
after a versioned evidence run. That catches drift for evidence purposes, but
the caller contract is still required while each mapping is live.

## Mapping Invariants

Immediately before the `mmap` call, the wrapper establishes:

- `File::open` succeeded;
- metadata describes a regular file;
- the file handle remains owned by `MmapFile`;
- length is nonzero for the syscall path;
- length fits in `usize` and does not exceed `isize::MAX`, so Rust can
  represent the eventual slice;
- offset zero is page-aligned;
- protection is read-only;
- the mapping is private;
- the caller has accepted the backing-file stability contract.

The return value is checked against `MAP_FAILED`. A successful null address
cannot be represented by `NonNull`; that unusual result is unmapped before an
error is returned.

## Slice Invariants

`slice::from_raw_parts` is called only when:

- the mapping length is nonzero;
- the pointer came from a successful mapping;
- the pointer is non-null and correctly aligned for `u8`;
- the full range is readable and initialized by the mapped file;
- the checked length is legal for a Rust slice;
- the returned borrow is tied to `&self`, so safe code cannot outlive the
  owner;
- the external file-stability invariant still holds.

The wrapper exposes `&[u8]`, never `&mut [u8]`.

## Zero-Length Files

POSIX does not define a useful zero-length file mapping. LineRate handles an
empty regular file without calling `mmap`:

- length is zero;
- the wrapper stores `NonNull::dangling()`;
- `as_bytes` returns the static empty slice without dereferencing the pointer;
- `Drop` does not call `munmap`.

This makes empty input a normal exact-count case rather than an unsafe edge
path.

## Drop And Lifetime

For a nonempty mapping, `Drop` calls `munmap` with the exact pointer and length
returned by `mmap`.

`Drop` receives `&mut self`. Safe Rust therefore cannot retain an active slice
borrow from `as_bytes` while the mapping is being released. The owned file
handle is dropped only with the wrapper, after mapped access has ended.

An unmap error cannot be recovered meaningfully during `Drop`; the return value
is deliberately ignored. It does not permit further safe access because the
owner is being destroyed.

## Error Paths

- Missing files return the original open error.
- Directories and other non-regular inputs are rejected before mapping.
- Lengths that cannot form a Rust slice are rejected.
- `MAP_FAILED` becomes the current OS error.
- A successful null mapping is released before an explicit error is returned.
- No slice is constructed on any error path.

## Test Coverage

The maintained wrapper tests:

- byte-for-byte access to a nonempty mapping;
- the zero-length path;
- missing-file errors;
- rejection of non-regular files;
- rejection of lengths larger than a Rust slice.

The broader Go/Rust smoke and chunk suites cover empty input, very small input,
missing final newline, CRLF, boundary-aligned and boundary-crossing records,
and worker counts larger than the record count.

## Go Mapping Contract

Go's `syscall.Mmap` wrapper does not use Rust's `unsafe` keyword, but the same
external invariants apply. The maintained Go wrapper holds the file open,
rejects non-regular and unrepresentable inputs, handles zero length without a
mapping, treats returned bytes as read-only, and unmaps before closing.

## Audit Rule

Any future change to the mmap wrapper must keep a `SAFETY` explanation adjacent
to each unsafe block and update this document when it changes:

- pointer origin;
- valid length;
- backing-file stability;
- borrow lifetime;
- zero-length behavior;
- cleanup behavior.

See [Design Notes](design.md#measurement-boundaries) for what the timed region
includes and [Benchmark Methodology](benchmark_methodology.md) for cache
semantics.
