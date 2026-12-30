# Benchmark Evidence And Publication Policy

LineRate separates measurement from publication. A run is not trustworthy
because it produced a fast row; it is trustworthy only to the extent that its
correctness, provenance, raw observations, statistics, and limitations can be
inspected together.

## Evidence Classes

### Historical

**Historical exploratory evidence with incomplete environment provenance.**

The retained CSVs under `results/curated/` come from 2026-06-10. They preserve
useful workload and scaling observations, but they do not contain the exact
commit, CPU model, kernel, Go version, Rust version, dataset SHA-256, or
complete generator metadata. Most configurations have one observation.

Historical evidence is never eligible for a headline claim.

### Local Exploratory

Maintained benchmark approaches 05–08 and `full` write versioned evidence
under `results/runs/`. A local evidence run is correctness-checked and
self-describing, but it remains exploratory. The directory is ignored by Git
so experiments cannot be published accidentally.

Tutorial steps 01–04 are reached through `make tutorial STEP=...`. That
correctness-oriented demonstration writes no result directory and is not a
benchmark run. Every artifact-producing `make run` path is reserved for
maintained versioned benchmark evidence under `results/runs/`.

A local run can be incomplete, dirty-tree, virtualized, thermally uncontrolled,
or intentionally under-repeated. Those facts are retained rather than hidden.

### Verified Published

Only a run accepted by:

```bash
make publish-run RUN=results/runs/RUN_ID
```

is classified as verified published evidence. Publication revalidates and
copies the complete evidence directory to `results/published/`. Promotion is
deliberate; generating a run does not publish it.

The [results index](../results/README.md) links the verified worker sweeps,
their workload definitions and the matching machine and build records.

## Versioned Run Layout

New runs use the following schema.

```text
linerate.benchmark_evidence/v2
```

A completed run is a self-contained evidence and executable-provenance bundle:

```text
results/runs/RUN_ID/
├── binaries/
│   ├── ipdedup-go
│   └── ipdedup-rust
├── provenance/
│   ├── build.json
│   └── dataset.metadata.txt
├── manifest.json
├── measurements.csv
├── summary.json
├── summary.md
├── throughput.svg
├── scaling.svg
└── checksums.sha256
```

Only selected languages are present, and dataset metadata is present when the
generator sidecar exists. The input payload itself is deliberately not copied:
publication-sized datasets can be very large. Its absolute source path, byte
size, SHA-256, generator metadata, and independent validator result are
recorded, and the strict publication gate rehashes the live payload.

`manifest.json` is the authoritative description of the run. It includes:

- schema version, run ID, classification, status, UTC start,
  measurement-complete, finalization-complete times, and a UTC publication
  time when promoted;
- exact argument vector, shell rendering, and working directory;
- Git commit, dirty state, and porcelain status;
- Go, Rust, Cargo, Python, Bash, and C compiler probes;
- build timestamp, build-time Git/toolchain binding, profile, commands,
  effective flags/environment, hashed resolved Go and Rust compiler
  invocations, and binary SHA-256 values;
- a safe allowlist of performance-sensitive runtime variables such as
  `GOMAXPROCS`, `GOGC`, `GOMEMLIMIT`, allocator controls, and `LD_PRELOAD`,
  with unset values recorded as `<unset>`;
- OS, kernel, architecture, CPU model, physical cores, logical threads, RAM,
  affinity, governor, NUMA, virtualization, cgroup limits, filesystem, and
  storage probes;
- cache mode and its exact semantics;
- dataset path, byte size, SHA-256 before and after execution, generator
  settings, expected count, and validator record;
- languages, variants, workers, warm-ups, repetitions, seeded execution order,
  and minimum publication repetitions;
- explicit limitations and unavailable probes;
- names of the evidence artifacts.

Unavailable information is represented as unavailable. The runner does not
invent machine or dataset details.

## Raw Measurement Schema

`measurements.csv` retains warm-up, successful, failed, skipped, and
correctness-failed observations. The v2 CSV contains the following columns.

```text
timestamp_utc
phase
execution_index
cache_mode
language
variant
workers
repetition
status
exit_code
file_bytes
expected_unique
observed_unique
correctness_passed
duration_ns
parse_collect_ns
merge_count_ns
throughput_gib_s
peak_rss_kib
minor_page_faults
major_page_faults
process_wall_ns
cpu_user_ns
cpu_system_ns
error
```

Durations use integer nanoseconds. Throughput is named `throughput_gib_s`
because the divisor is `1024^3`, not `10^9`.

Successful v2 rows require positive peak RSS and process elapsed time,
nonnegative CPU times with a positive sum, and process elapsed time at
least as long as the algorithm timer. See the [measurement boundaries](benchmark_methodology.md#measurement-boundary)
for the exact conversions and how to interpret mapped memory.

Only rows satisfying all of these conditions enter performance summaries:

- `phase=measurement`;
- `status=ok`;
- `exit_code=0`;
- `correctness_passed=true`;
- observed unique count equals the validator's expected count;
- observed file size equals the dataset size.

Warm-ups remain inspectable but do not affect statistics. Failed, skipped, or
incorrect rows remain visible and cannot improve a summary or chart.

## Robust Summaries

For each dataset, cache mode, language, variant, and worker count, LineRate
reports:

- measured sample count `n`;
- median duration;
- median throughput, process CPU percentage and peak RSS in MiB;
- median absolute deviation (MAD);
- interquartile range (IQR).

The median is the primary statistic. Overview charts may select the worker
configuration with the highest median, but never the highest raw observation.
Worker-scaling charts retain every worker configuration. IQR whiskers appear
where more than one retained observation exists, and accessible SVG labels
include `n`.

MAD and IQR describe observed run-to-run variability; they do not make a small
sample large. The publication default is one warm-up plus at least five
measured repetitions per required configuration. Percentiles are deliberately
not emphasized at that sample size. Quartiles use linear interpolation at
positions `(n - 1) * 0.25` and `(n - 1) * 0.75`, making regeneration
independent of a statistics package's default quantile convention.

Both SVGs and both summaries are derived from the raw CSV. Publication
regenerates them and rejects disagreement.

## Execution Order

A fixed language-first or variant-first loop can confound results with thermal
state, background activity, and cache history. The v2 runner uses the following sequence.

1. creates the configuration set;
2. applies a recorded seeded shuffle;
3. cyclically rotates the order across warm-up and measured rounds;
4. records every resulting `execution_index` in both the manifest and CSV.

This balances ordering effects; it does not control external load or thermal
behavior.

## Cache Modes

`preloaded` means the validator counted records and computed SHA-256 in one
sequential scan, which was the final intentional preload before the execution
plan. It does not mean every page remained resident. Residency is not measured
or guaranteed.

If dataset size exceeded `MemAvailable` at run start, the manifest records that
a fully memory-resident condition was impossible.

`cold_dropped` means the runner requested a Linux page-cache drop immediately
before each warm-up and measured execution. This includes storage and
page-fault behavior and requires pre-existing permission to use the kernel
control. The runner never obtains that permission automatically.

Cache modes must not be combined into one performance summary.

## Build Profiles

Portable is the default:

```bash
make build BUILD_PROFILE=portable
```

Portable requires `GOAMD64=v1` and rejects Rust `target-cpu` or
`target-feature` overrides, including controls injected through Cargo
configuration and observed only in the resolved compiler invocation. Use the
native profile when deliberately selecting machine-specific code generation;
the actual controls remain recorded.

The optional native profile is:

```bash
make build BUILD_PROFILE=native
```

`bin/build.json` records the commands, Go flags and `GOAMD64`, Cargo release
profile, Rust flags and relevant environment, the resolved compiler
invocations captured from `go build -x` and verbose Cargo output, build
timestamp, build-time Git state and compiler versions, and built binary
hashes. Rust is compiled in a fresh temporary target directory so the verbose
log cannot collapse to a cache-only `Fresh` record. Before measurement, the
runner verifies that Git/toolchain/binary binding and snapshots the exact
executables and build record inside the hidden run transaction. It executes
those snapshots, and all copied files are covered by `checksums.sha256`.

Native optimization controls differ between Go and Rust. In particular,
`target-cpu=native` and Go's recorded `GOAMD64` setting are not a universally
fair language comparison. A native run records that limitation, and language
comparisons remain secondary.

## Validation

Validate a completed local run without publishing it:

```bash
make validate-run RUN=results/runs/RUN_ID
```

Internal validation rejects a run when any bundle-integrity condition fails,
including:

- unknown or incomplete schema;
- non-complete manifest state;
- missing required configurations;
- failed, skipped, or correctness-failed required rows;
- count or file-size disagreement;
- summaries or chart that do not match raw measurements;
- missing, extra, or invalid checksums.

Validation does not turn local evidence into published evidence.

## Publication

Inspect the strict publication gate without changing state:

```bash
make check-publishable-run RUN=results/runs/RUN_ID
```

Publication applies that gate, then promotes a self-contained evidence copy:

```bash
make publish-run RUN=results/runs/RUN_ID
```

The stricter gate additionally requires complete machine, build, toolchain,
generator, and limitation records; a clean Git tree; at least five measured
repetitions per required configuration; and current hashes for the external
dataset and snapshotted binaries. It also requires in-bundle executable,
build-manifest, and generator-metadata snapshots, verifies their contents
against the typed manifest, rejects hidden/symlink/temporary extras, and
checks timestamp chronology.

The source remains local exploratory evidence. In a staging copy, publication
sets `classification=verified_published` and a UTC publication timestamp,
regenerates derived artifacts and checksums, revalidates the copy, and only
then exposes it through an atomic rename.

README headline claims must link directly to a verified published run
and state its dataset shape, cache semantics, build profile, median,
variability, sample count, and relevant limitations.

## Featured comparisons

The featured comparison adds a narrower check to the general evidence
policy. It requires a v2 portable, preloaded local-hashset sweep for both
languages, workers 1, 2, 4, 8 and 16, one warm-up, ten measured rounds and
order seed 42. Each configuration must occupy every measured order position
once. The uniform seed-42 input has a 1 GiB target and either 1,100 or
1,000,000 unique addresses. Finishing the final record can add up to 15 bytes.

On the measurement host, run the stricter check before promotion.

```bash
make check-publishable-run RUN=results/runs/RUN_ID FEATURED=1
make publish-run RUN=results/runs/RUN_ID
```

From a fresh clone, the published bundle can be checked offline.

```bash
make check-featured-run RUN=results/published/RUN_ID
make check-published
```

The offline check requires a published classification, verifies bundled
binaries and provenance, and regenerates summaries and charts for comparison.
Only the live gate rehashes the external dataset. CI checks the published
directories and the run IDs listed in `FEATURED_RUNS` in the Makefile.

## Failure And Interruption Safety

Runs begin in a hidden staging directory named like:

```text
results/runs/.RUN_ID.incomplete/
```

The manifest begins with `status=running`. Failures and signals change that
state to failed or interrupted. Final artifacts and checksums are written
before an atomic directory rename exposes the completed run path.

An incomplete staging directory cannot be mistaken for a publishable run, and
the publication gate rejects every non-complete state.

## Backward Compatibility

Existing v1 bundles retain their original columns, summaries, throughput
chart and validation rules. They lack the CPU observations needed for a
featured comparison. The historical reader still understands legacy columns such as
`duration_ms` and `throughput_gb_s`. The latter is interpreted as GiB/s because
that is what the old calculation represented.

Backward compatibility preserves the historical record; it does not upgrade
its provenance or sample size. Historical outputs keep the exact
classification:

> Historical exploratory evidence with incomplete environment provenance.
