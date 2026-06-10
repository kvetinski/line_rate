# LineRate To-Do Roadmap

## Summary

Build LineRate as a tutorial-first performance lab for large-file IPv4 deduplication in Go and Rust. The repo should teach the progression from simple line reading to mmap, byte parsing, thread-local state, worker tuning, and benchmark methodology. Go vs Rust should be secondary to the main lesson: memory layout and workload shape dominate performance.

## Roadmap

- [x] Create the repo skeleton: `rust/`, `go/`, `tools/generator`, `tools/validator`, `scripts/`, `results/`, `docs/`, `lessons/`, `Makefile`, `.gitignore`.
- [x] Implement correctness tooling first: deterministic dataset generator and validator.
- [x] Implement shared parser/chunking behavior in Rust and Go: direct byte IPv4 parsing, mmap input, newline-aligned chunks.
- [x] Build the first useful variant in both languages: `local-hashset`, optimized for huge low-cardinality files.
- [x] Add build and benchmark automation: release builds, matrix runner, CSV output, summary script.
- [x] Add comparison variants: `local-bitmap`, then `atomic-bitmap`.
- [x] Add performance tooling: `perf_stat.sh`, optional `drop_cache.sh`, warm-cache and cold-cache benchmark modes.
- [x] Write tutorial docs: naive reading, buffered reading, mmap, byte parsing, atomics, thread-local state, low-cardinality optimization, worker scaling, methodology.
- [x] Run real benchmark sets: small 1GB, medium 10GB, huge 100GB low-cardinality, plus one high-cardinality dataset.
  - [x] Validate and summarize 1GB low-cardinality local-hashset results.
  - [x] Validate and summarize 10GB low-cardinality local-hashset results.
  - [x] Validate and summarize 100GB low-cardinality local-hashset results.
  - [x] Add SVG charts for current benchmark results.
  - [x] Run 1GB high-cardinality comparison dataset.
  - [ ] Optional future pass: run 200GB low-cardinality dataset on a machine with enough disk headroom.
- [ ] Polish README around findings, reproduction commands, caveats, and professional positioning.

## Interfaces To Lock

Both binaries expose:

```bash
ipdedup --variant atomic-bitmap|local-bitmap|local-hashset --workers <N> --file <path>
```

Machine-readable output:

```text
language=<go|rust>
variant=<variant>
workers=<N>
file_bytes=<bytes>
unique=<count>
duration_ms=<ms>
throughput_gb_s=<value>
```

Generator:

```bash
go run ./tools/generator --output <path> --size-gb <N> --unique <N> --seed <N> --distribution uniform|skewed
```

Benchmark CSV columns:

```text
timestamp,language,variant,workers,run,file_bytes,unique,duration_ms,throughput_gb_s
```

## Test Plan

Validate parser behavior with valid IPs, invalid characters, too many/few dots, empty lines, and octets over 255.

Validate chunking with files where boundaries land before, after, and inside lines; no skipped or duplicated lines.

For every generated dataset, confirm all Go/Rust variants return the same `unique` count as the validator.

Run benchmark matrix over workers `1,2,4,8,16,24,32` with at least 3 repetitions.

Capture and document warm-cache vs cold-cache behavior separately.

## Assumptions

Use the tutorial-first framing from the README, with LineRate positioned as a large-file processing lab rather than a simple Go-vs-Rust contest.

Start with `local-hashset` because it matches the stated real workload: 70GB-200GB files with around 1100 unique IPs.

Keep benchmark claims honest: no "Rust is faster than Go" framing unless measured results support a specific narrow claim.
