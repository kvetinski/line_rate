# Atomic Bitmap

The atomic bitmap variant uses one shared bitmap for every IPv4 address.

```text
IPv4 address -> bit index -> atomic OR into shared bitmap
```

## Why It Is Correct

Setting a bit is idempotent. If several workers observe the same IP, setting the same bit multiple times still leaves the bitmap correct.

## Why It Can Be Slow

Every update is an atomic read-modify-write. On real machines, that can mean:

- cache-line ownership transfer
- contention when repeated IPs hit the same words
- less benefit from adding more workers

This variant is useful because it disproves the simple idea that shared memory plus more threads always means more throughput.

## In The Code

The implementation lives in:

- [Go step05](../implementations/go/step05-atomic-bitmap/main.go)
- [Go atomic bitmap](../implementations/go/step05-atomic-bitmap/atomic_bitmap.go)
- [Rust step05](../implementations/rust/step05-atomic-bitmap/src/main.rs)
- [Rust atomic bitmap](../implementations/rust/step05-atomic-bitmap/src/variants/atomic_bitmap.rs)

The production bitmap covers the full IPv4 space. Unit tests use small internal bitmap sizes so tests stay lightweight.

Next: [Thread-Local Bitmap](06-thread-local-bitmap.md)
