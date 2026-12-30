# Benchmark Methodology

## Concept

A fast row is not yet evidence. A useful performance result binds the
observation to:

- correct output;
- exact dataset bytes and shape;
- exact binary and build profile;
- machine and operating environment;
- cache semantics;
- execution order;
- repeated raw measurements;
- robust statistics;
- explicit limitations.

Methodology does not make an implementation faster. It makes the result
auditable.

## Run It

Create a small local exploratory run:

```bash
make run DATASET_GB=0.01 APPROACH=step-07-local-hashset
```

Use the one-GiB worker-scaling path for a deeper reproduction:

```bash
make run DATASET_GB=1 APPROACH=step-08-worker-scaling
```

Both commands default to the portable profile, one warm-up, and five measured
repetitions for each benchmark configuration.

## What Changed

Earlier lessons changed the hot path. This lesson changes the experiment
lifecycle:

```text
validate
  -> capture provenance
  -> warm up
  -> balance order
  -> measure
  -> verify every row
  -> summarize robustly
  -> checksum
  -> validate before publication
```

## What Did Not Change

Every implementation must still return the exact IPv4 count. A methodology
layer cannot turn an incorrect fast answer into a benchmark result.

## Versioned Evidence

A completed maintained run contains:

```text
manifest.json
measurements.csv
summary.json
summary.md
throughput.svg
scaling.svg
checksums.sha256
```

The manifest records the schema, run lifecycle, command, Git state,
toolchains, build commands and binary hashes, machine/storage probes, cache
semantics, dataset SHA-256, validator result, execution plan, and limitations.
Unavailable probes are explicit.

Raw v2 observations retain nanosecond timings, `throughput_gib_s`, peak RSS
and per-process CPU deltas. The old
`duration_ms` and `throughput_gb_s` fields are accepted only by the historical
reader.

## Correctness Eligibility

Only a row with:

```text
phase=measurement
status=ok
exit_code=0
correctness_passed=true
observed_unique=expected_unique
```

can influence a summary. Warm-ups, failures, skips, and mismatches remain in
the CSV for inspection.

This rule prevents a partial matrix or a fast wrong answer from improving the
published picture.

## Statistics

Each configuration reports median duration, throughput, peak RSS and process CPU use. Each group
also reports:

- `n`;
- median absolute deviation;
- interquartile range.

Overview selection uses the highest worker median, never the highest raw row.
The worker-scaling chart retains all worker medians and shows IQR whiskers when
more than one observation exists.

Five repetitions are enough to expose gross instability, not enough to make
tail percentiles persuasive. Raw rows remain available.

## Order Bias

The runner uses a seeded shuffle and cyclically rotates configurations across
warm-up and measured rounds. Every execution receives a recorded index.

This reduces language-first, worker-first, and variant-first bias. It cannot
control background load or thermal drift, which remain limitations.

## Cache Language

`BENCH_MODE=warm` remains only as a Make-level compatibility name. The default
and the evidence schema use `preloaded`: the validator counted records and
computed SHA-256 in one sequential scan, which was the final intentional
preload before the plan. Residency was not measured or guaranteed.

A dataset larger than available memory cannot be described as fully warm.

`BENCH_MODE=cold` requests a Linux page-cache drop before every execution and
therefore measures a different boundary. Do not merge preloaded and
cold-dropped rows.

## Machine Controls

The runner records discoverable CPU model, core/thread counts, affinity,
governor, RAM, NUMA, filesystem, storage, virtualization, and cgroup limits.
It does not:

- pin worker threads;
- fix instantaneous CPU frequency;
- prevent thermal throttling;
- control NUMA allocation;
- stop unrelated host activity.

For a controlled machine study, apply those controls externally and retain
them as run limitations.

## Build Fairness

Portable is the default build profile. Native is optional and explicitly
recorded.

Go and Rust use different feature-control mechanisms, allocators, hash tables,
schedulers, and standard libraries. Even under one named profile, a language
gap is an investigation lead rather than an explanation.

## Historical Contrast

> **Historical exploratory evidence with incomplete environment provenance.**

The 2026-06-10 tracked CSVs demonstrate why this methodology was needed. Most
configurations have `n=1`; exact commit, CPU, kernel, toolchains, binary hashes,
and dataset hashes are absent; and the 100 GiB preloaded input could not remain
resident on the recorded 15 GiB machine.

The historical reader now uses medians and sample counts, but robust rendering
cannot repair missing provenance or repetitions.

## Publication Gate

Validate a completed run:

```bash
make validate-run RUN=results/runs/RUN_ID
```

Promote it only after the full gate succeeds:

```bash
make publish-run RUN=results/runs/RUN_ID
```

Publication rejects incomplete state, missing provenance, hash drift,
insufficient repetitions, missing configurations, failed or incorrect rows,
stale derived artifacts, bad checksums, and missing limitations.

## Common Wrong Conclusion

"The fastest row is the truth" confuses an observation with a conclusion.
Correctness, context, repeated behavior, and limitations determine what can be
claimed.

## Takeaway

Treat provenance and correctness as benchmark outputs, not notes added after
the interesting number appears.

Full protocol: [Benchmark Methodology](../docs/benchmark_methodology.md)

Evidence policy: [Benchmark Evidence And Publication
Policy](../docs/evidence.md)

Next: [Choosing The Design](10-choosing-the-design.md)
