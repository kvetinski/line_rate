# Atomic Bitmap

## Concept

The atomic bitmap variant uses one shared bitmap for every IPv4 address:

```text
IPv4 address -> bit index -> atomic OR into shared bitmap
```

Setting a bit is idempotent. If several workers observe the same IP, setting the same bit multiple times still leaves the bitmap correct.

The memory math is fixed by the IPv4 address space:

```text
2^32 addresses / 8 bits per byte = 512 MiB
```

That cost exists before the file has been scanned.

## What Changes

Compared with lesson 04, the parser can now run in multiple workers and write into one shared exact set representation. Correctness is simple because duplicate writes set the same bit.

## What Did Not Change

Every worker still parses the same input format and produces the same exact unique count. The change is where dedup state lives: one shared bitmap instead of one local set.

## Hot Path Shape

The core operation is small but synchronized:

```text
word_index = ip / 64
bit_mask   = 1 << (ip % 64)
atomic_or(bitmap[word_index], bit_mask)
```

The write is idempotent, but the cache line still needs ownership on the writing core.

## Run It

```bash
make run DATASET_GB=0.000001 APPROACH=step-05-atomic-bitmap
```

## Expected Output

Example captured on this machine:

| Lang | Step | Status | Unique | ms | GiB/s |
|---|---|---|---:|---:|---:|
| rust | step05-atomic-bitmap | ok | 5 | 175 | 0.0000 |
| go | step05-atomic-bitmap | ok | 5 | 113 | 0.0000 |

## Bottleneck

Every update is an atomic read-modify-write. On real machines, that can mean:

- cache-line ownership transfer
- contention when repeated IPs hit the same words
- less benefit from adding more workers

On low-cardinality files, many repeated IPs revisit the same small region of the bitmap. The operation is logically harmless, but the cache-coherence traffic can still be expensive.

## Observed Result

On the tracked 1 GiB high-cardinality run with 1,000,000 unique IPs, `atomic-bitmap` was the best observed variant:

| Language | Workers | Throughput |
|---|---:|---:|
| Rust | 16 | 0.9925 GiB/s |
| Go | 16 | 0.8895 GiB/s |

That result is intentionally contrasted with the low-cardinality case in lesson 07. See [results/summary_1gb_highcard.md](../results/summary_1gb_highcard.md).

## How To Confirm The Bottleneck

Useful evidence for this step:

- throughput flattening or regressing as workers increase
- high cache-miss or stalled-cycle counts
- repeated hot IPs mapping to the same bitmap words
- `local-bitmap` or `local-hashset` improving by removing shared hot-path writes

## Common Wrong Conclusion

"Atomics are cheap because the operation is small" misses the hardware cost. The expensive part can be cache-line ownership and coordination between cores, not the bitwise OR itself.

## Result Caveat

The production bitmap covers the full IPv4 space and uses about 512 MiB. That fixed cost is visible even on tiny inputs, so tiny-file throughput for this step is not meaningful.

## Why This Matters

This variant disproves a tempting idea: shared memory plus more threads does not automatically mean more throughput. Synchronization can be the bottleneck.

## Takeaway

Atomics can preserve correctness while quietly moving the hot path into cache-coherence traffic.

Code:

- [Go atomic bitmap](../implementations/go/step05-atomic-bitmap/atomic_bitmap.go)
- [Rust atomic bitmap](../implementations/rust/step05-atomic-bitmap/src/variants/atomic_bitmap.rs)

Next: [Thread-Local Bitmap](06-thread-local-bitmap.md)
