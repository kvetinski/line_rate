# Thread-Local Bitmap

## Concept

Thread-local state means each worker owns its mutable dedup data while scanning. The worker does not coordinate with other workers in the hot path.

The local bitmap variant gives each worker a private full IPv4 bitmap. Workers set bits with normal writes. After scanning, the main thread merges all bitmaps with bitwise OR.

```text
worker 1 bitmap \
worker 2 bitmap  -> merged bitmap -> count bits
worker N bitmap /
```

## Mental Model

Give each worker ownership of its writes while scanning, then combine the results after the hot path is finished. This changes synchronization from "during every record" to "after all records."

The price is memory: each worker owns a full IPv4 bitmap even if the file contains only a few unique addresses.

## What Changed

Compared with lesson 05, workers no longer coordinate while parsing. The synchronization moves out of the hot path and into a final merge phase.

## What Did Not Change

The representation still reserves one bit for every possible IPv4 address. Removing atomics does not remove bitmap allocation, zeroing, merge bandwidth, or final bit counting.

## Annotated Hot Path

Each worker allocates and writes its own bitmap:

```rust
let mut bitmap = vec![0u64; word_count];

let ip = parse_ipv4(line).ok_or(BitmapError::InvalidIpv4 { byte_offset })?;
let (word_index, mask) = bit_position(ip, bitmap.len(), byte_offset)?;

// Private bitmap: this is a normal write, not an atomic update.
bitmap[word_index] |= mask;
```

After parsing, the program ORs worker bitmaps together and counts the final bits.

## Run It

```bash
make run DATASET_GB=0.000001 APPROACH=step-06-local-bitmap
```

## Expected Output

Look for the final `Results` table. On small files, full bitmap allocation and merge work dominate:

```text
Lang   Approach                     Workers Runs Median ms  Median GiB/s Best GiB/s   Unique
------ ---------------------------- ------- ---- --------- ------------- ---------- --------
go     local-bitmap                       1    1       varies       0.0000     0.0000        5
rust   local-bitmap                       1    1       varies       0.0000     0.0000        5
```

## Bottleneck

This removes atomic operations from parsing, but it spends memory:

```text
(workers + merge bitmap) * 512 MiB
```

The merge step also scans large bitmaps even if the input contains very few unique addresses.

## Observed Result

On the tracked 1 GiB high-cardinality comparison, `local-bitmap` improved with workers but stayed behind `atomic-bitmap` in this constrained run:

| Language | Best workers tested | Throughput |
|---|---:|---:|
| Rust | 4 | 0.2301 GiB/s |
| Go | 4 | 0.2304 GiB/s |

The result is useful because it shows the tradeoff clearly: removing atomics is not enough if allocation, zeroing, and merge bandwidth dominate. See [results/summary_1gb_highcard.md](../results/summary_1gb_highcard.md).

## How To Confirm The Bottleneck

Useful evidence for this step:

- peak RSS growing roughly with worker count
- merge/count time becoming visible in benchmark output
- memory bandwidth saturation during merge
- worse behavior on low-cardinality data despite no atomics in the hot path

## Common Wrong Conclusion

"Removing atomics guarantees speedup" is incomplete. It removes one bottleneck and can reveal another one: memory footprint and merge bandwidth.

## Result Caveat

This variant can be a good fit for high-cardinality data. It is intentionally wasteful for low-cardinality files with only around 1100 unique IPs.

## Why This Matters

Thread-local state is a powerful technique, but it does not save a mismatched data structure. Local ownership removes synchronization; it does not remove memory bandwidth or merge cost.

## Takeaway

Parallel data structures need to match both concurrency shape and input cardinality.

Code:

- [Go local bitmap](../implementations/go/step06-local-bitmap/local_bitmap.go)
- [Rust local bitmap](../implementations/rust/step06-local-bitmap/src/variants/local_bitmap.rs)

Next: [Low-Cardinality Hash Set](07-low-cardinality-hashset.md)
