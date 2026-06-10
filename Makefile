DATA_FILE ?= $(CURDIR)/data/ips_1gb.txt
GOCACHE ?= $(CURDIR)/.cache/go-build
DATA_SIZE_GB ?= 1
DATA_UNIQUE ?= 1100
DATA_SEED ?= 42
DATA_DISTRIBUTION ?= uniform
BENCH_FILE ?= $(CURDIR)/data/ips_1gb.txt
BENCH_REPS ?= 3
BENCH_MODE ?= warm
PERF_LANGUAGE ?= rust
PERF_VARIANT ?= local-hashset
PERF_WORKERS ?= 2
RESULT_1GB_CSV ?= $(CURDIR)/results/bench_2026_06_10_072116.csv
RESULT_10GB_CSV ?= $(CURDIR)/results/bench_warm_2026_06_10_073757.csv
RESULT_100GB_CSV ?= $(CURDIR)/results/bench_warm_2026_06_10_082425.csv
RESULT_HIGHCARD_CORE_CSV ?= $(CURDIR)/results/bench_warm_2026_06_10_075720.csv
RESULT_HIGHCARD_BITMAP_CSV ?= $(CURDIR)/results/bench_warm_2026_06_10_075853.csv

export GOCACHE

.PHONY: help build build-rust build-go test test-steps run-steps gen gen-tiny gen-small gen-medium validate-data bench bench-warm bench-cold perf-stat drop-cache charts clean

help:
	@echo "LineRate targets:"
	@echo "  make build         Build Go and Rust release binaries"
	@echo "  make test          Run Go and Rust tests"
	@echo "  make test-steps    Smoke-test every tutorial step with a tiny dataset"
	@echo "  make run-steps     Run every tutorial step against DATA_FILE"
	@echo "  make gen-tiny      Generate a tiny smoke-test dataset"
	@echo "  make gen-small     Generate ./data/ips_1gb.txt"
	@echo "  make gen-medium    Generate ./data/ips_10gb.txt"
	@echo "  make gen           Generate a custom dataset using DATA_* variables"
	@echo "  make validate-data Validate DATA_FILE with the reference validator"
	@echo "  make bench         Run the benchmark matrix against BENCH_FILE"
	@echo "  make bench-warm    Run the benchmark matrix in warm-cache mode"
	@echo "  make bench-cold    Run the benchmark matrix in cold-cache mode"
	@echo "  make perf-stat     Run perf stat for one binary/variant"
	@echo "  make drop-cache    Drop Linux page cache using sudo"
	@echo "  make charts        Generate SVG result charts"
	@echo "  make clean         Remove build outputs and generated benchmark CSVs"

build: build-rust build-go

build-rust:
	cd implementations/rust/benchmark && RUSTFLAGS="-C target-cpu=native" cargo build --release
	mkdir -p bin
	cp implementations/rust/benchmark/target/release/ipdedup-rust bin/ipdedup-rust

build-go:
	mkdir -p bin
	cd implementations/go/benchmark && go build -o ../../../bin/ipdedup-go .

test:
	cd implementations/go/benchmark && go test ./...
	cd implementations/rust/benchmark && cargo test

test-steps: gen-tiny
	./scripts/run_all_steps.sh "$(CURDIR)/data/ips_tiny.txt" 1

run-steps:
	./scripts/run_all_steps.sh "$(DATA_FILE)" 1

gen:
	mkdir -p "$(dir $(DATA_FILE))"
	cd tools/generator && go run . \
		--output "$(DATA_FILE)" \
		--size-gb "$(DATA_SIZE_GB)" \
		--unique "$(DATA_UNIQUE)" \
		--seed "$(DATA_SEED)" \
		--distribution "$(DATA_DISTRIBUTION)"

gen-tiny:
	$(MAKE) gen DATA_FILE="$(CURDIR)/data/ips_tiny.txt" DATA_SIZE_GB=0.000001 DATA_UNIQUE=5 DATA_SEED=42 DATA_DISTRIBUTION=uniform

gen-small:
	$(MAKE) gen DATA_FILE="$(CURDIR)/data/ips_1gb.txt" DATA_SIZE_GB=1 DATA_UNIQUE=1100 DATA_SEED=42 DATA_DISTRIBUTION=uniform

gen-medium:
	$(MAKE) gen DATA_FILE="$(CURDIR)/data/ips_10gb.txt" DATA_SIZE_GB=10 DATA_UNIQUE=1100 DATA_SEED=42 DATA_DISTRIBUTION=uniform

validate-data:
	cd tools/validator && go run . --file "$(DATA_FILE)"

bench: build
	./scripts/bench_matrix.sh "$(BENCH_FILE)" "$(BENCH_REPS)" "$(BENCH_MODE)"

bench-warm: build
	./scripts/bench_matrix.sh "$(BENCH_FILE)" "$(BENCH_REPS)" warm

bench-cold: build
	./scripts/bench_matrix.sh "$(BENCH_FILE)" "$(BENCH_REPS)" cold

perf-stat: build
	./scripts/perf_stat.sh --language "$(PERF_LANGUAGE)" --variant "$(PERF_VARIANT)" --workers "$(PERF_WORKERS)" --file "$(BENCH_FILE)"

drop-cache:
	./scripts/drop_cache.sh

charts:
	./scripts/plot_results.py \
		--dataset "1 GiB=$(RESULT_1GB_CSV)" \
		--dataset "10 GiB=$(RESULT_10GB_CSV)" \
		--dataset "100 GiB=$(RESULT_100GB_CSV)" \
		--variant-dataset "1 GiB high-card=$(RESULT_HIGHCARD_CORE_CSV)" \
		--variant-dataset "1 GiB high-card=$(RESULT_HIGHCARD_BITMAP_CSV)" \
		--out-dir "$(CURDIR)/results/charts"

clean:
	rm -rf bin .cache implementations/rust/*/target results/*.csv
