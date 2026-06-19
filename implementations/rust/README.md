# Rust Implementations

These folders are standalone Cargo projects for the LineRate lesson snapshots and the maintained benchmark binary.

The repository-level runner is the normal entry point:

```bash
make run DATASET_GB=0.000001 APPROACH=step-01-naive
```

The full folder map lives in [implementations/README.md](../README.md).

## Folders

| Folder | Lesson |
|---|---|
| [step01-naive](step01-naive) | [01: Naive Line Reading](../../lessons/01-naive-readline.md) |
| [step02-buffered](step02-buffered) | [02: Buffered Reading](../../lessons/02-buffered-reading.md) |
| [step03-mmap](step03-mmap) | [03: Memory-Mapped I/O](../../lessons/03-mmap.md) |
| [step04-byte-parser](step04-byte-parser) | [04: Zero-Allocation Byte Parsing](../../lessons/04-byte-parser.md) |
| [step05-atomic-bitmap](step05-atomic-bitmap) | [05: Atomic Bitmap](../../lessons/05-atomic-bitmap.md) |
| [step06-local-bitmap](step06-local-bitmap) | [06: Thread-Local Bitmap](../../lessons/06-thread-local-bitmap.md) |
| [step07-local-hashset](step07-local-hashset) | [07: Low-Cardinality Hash Sets](../../lessons/07-low-cardinality-hashset.md) |
| [benchmark](benchmark) | [08: Worker Scaling](../../lessons/08-worker-scaling.md) and final benchmark variants |
