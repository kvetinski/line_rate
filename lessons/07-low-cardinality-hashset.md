# Low-Cardinality Hash Set

LineRate's most important workload is a huge file with a small number of unique IPs.

Example:

```text
70 GB to 200 GB input
around 1100 unique IPs
```

For that shape, a full IPv4 bitmap is exact but wasteful. Most bits remain zero.

Code:

- [Go step07](../implementations/go/step07-local-hashset/main.go)
- [Go local hashset](../implementations/go/step07-local-hashset/local_hashset.go)
- [Rust step07](../implementations/rust/step07-local-hashset/src/main.rs)
- [Rust local hashset](../implementations/rust/step07-local-hashset/src/variants/local_hashset.rs)

## Better Match

A small thread-local set matches the data:

- only stores observed IPs
- keeps worker state small
- merge cost is tiny
- avoids scanning or merging large zero-filled bitmaps

## Lesson

Optimization is not just making code lower-level. It is choosing a representation that matches the input distribution.

For low-cardinality data, `local-hashset` should be the first variant to study.

Next: [Worker Scaling](08-worker-scaling.md)
