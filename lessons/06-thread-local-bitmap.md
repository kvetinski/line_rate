# Thread-Local Bitmap

Thread-local state means each worker owns its mutable dedup data while scanning. The worker does not need to coordinate with other workers in the hot path.

Code:

- [Go step06](../implementations/go/step06-local-bitmap/main.go)
- [Go local bitmap](../implementations/go/step06-local-bitmap/local_bitmap.go)
- [Rust step06](../implementations/rust/step06-local-bitmap/src/main.rs)
- [Rust local bitmap](../implementations/rust/step06-local-bitmap/src/variants/local_bitmap.rs)

## Design

The local bitmap variant gives each worker a private full IPv4 bitmap. Workers set bits with normal writes. After scanning, the main thread merges all bitmaps with bitwise OR.

This removes atomic operations from parsing, but it spends memory:

```text
workers * 512 MiB
```

## Lesson

Thread-local state is a common way to make parallel code faster, but the data structure still matters. A private 512 MiB bitmap per worker can be worse than a small private set if the file only contains around 1100 unique IPs.

Next: [Low-Cardinality Hash Set](07-low-cardinality-hashset.md)
