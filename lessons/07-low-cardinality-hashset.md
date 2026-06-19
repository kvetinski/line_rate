# Low-Cardinality Hash Set

## Concept

LineRate's most important workload is a huge file with a small number of unique IPs:

```text
70 GiB to 200 GiB input
around 1100 unique IPs
```

For that shape, a full IPv4 bitmap is exact but wasteful. Most bits remain zero.

## Mental Model

Make state proportional to what the file actually contains, not to every IPv4 address that could exist. For low-cardinality input, each worker's set stays small and the final merge is tiny.

This is the point where input distribution, not just implementation technique, chooses the winning data structure.

## What Changed

Compared with lesson 06, each worker keeps only the IPs it actually sees instead of reserving space for the entire IPv4 universe. The merge step combines small sets rather than scanning hundreds of MiB per worker.

## What Did Not Change

The result is still exact. Workers still parse the same bytes and the final merge still deduplicates across workers. The difference is that state size now follows observed cardinality instead of address-space size.

## Annotated Hot Path

Each worker owns a small set and inserts parsed IPs locally:

```rust
let mut set = HashSet::new();

let ip = parse_ipv4(line).ok_or(LocalHashSetError::InvalidIpv4 { byte_offset })?;

// Private set: state grows with observed cardinality, not IPv4 address space.
set.insert(ip);
```

For a file with only around 1100 unique IPs, the set can remain small enough to stay cache-friendly.

## Run It

```bash
make run DATASET_GB=0.000001 APPROACH=step-07-local-hashset
```

## Expected Output

Look for the final `Results` table:

```text
Lang   Approach                     Workers Runs Median ms  Median GiB/s Best GiB/s   Unique
------ ---------------------------- ------- ---- --------- ------------- ---------- --------
go     local-hashset                      1    1         0        varies     varies        5
rust   local-hashset                      1    1         0        varies     varies        5
```

## Bottleneck

For low-cardinality data, a small thread-local set keeps worker state cache-resident and makes merge cost tiny. The remaining bottleneck is usually scanning/parsing the bytes and feeding memory fast enough.

## Observed Result

On the tracked low-cardinality runs with 1100 unique IPs, `local-hashset` is the main winner:

| Dataset | Rust | Go |
|---|---:|---:|
| 1 GiB | 2.6794 GiB/s | 1.9640 GiB/s |
| 10 GiB | 1.9106 GiB/s | 1.6749 GiB/s |
| 100 GiB, preloaded | 1.6561 GiB/s | 1.4483 GiB/s |

The 100 GiB result is labeled preloaded, not fully warm-cache, because the file is larger than RAM on the benchmark machine. See [results/README.md](../results/README.md).

## How To Confirm The Bottleneck

Useful evidence for this step:

- tiny merge/count time compared with parse/collect time
- peak RSS far below local-bitmap runs
- throughput mostly tracking scan/parsing speed
- high-cardinality data reducing the advantage of hash sets

## Common Wrong Conclusion

"Hash sets are always faster than bitmaps" is wrong. Hash sets win here because the input has low uniqueness; when cardinality rises, bitmap variants can become competitive.

## Result Caveat

This is not universally best. With very high cardinality, bitmap variants can become competitive because the fixed address-space representation starts to pay for itself.

## Why This Matters

This is the central LineRate lesson: optimization is not just making code lower-level. It is choosing a representation that matches the input distribution.

## Takeaway

For huge low-cardinality files, small local sets beat large universal representations.

Code:

- [Go local hashset](../implementations/go/step07-local-hashset/local_hashset.go)
- [Rust local hashset](../implementations/rust/step07-local-hashset/src/variants/local_hashset.rs)

Next: [Worker Scaling](08-worker-scaling.md)
