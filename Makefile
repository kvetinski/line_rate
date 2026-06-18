GOCACHE ?= $(CURDIR)/.cache/go-build
DATASET_GB ?=
DATASET_UNIQUE ?=
DATASET_SEED ?= 42
DATASET_DISTRIBUTION ?= uniform
APPROACH ?= step-07-local-hashset
WORKERS ?=
LANGUAGES ?= rust go
FORCE_GENERATE ?= 0
SKIP_TESTS ?= 0
BENCH_MODE ?= warm
RUN_REPS ?=
RESULT_1GB_CSV ?= $(CURDIR)/results/curated/lowcard_1gib_local_hashset.csv
RESULT_10GB_CSV ?= $(CURDIR)/results/curated/lowcard_10gib_local_hashset.csv
RESULT_100GB_CSV ?= $(CURDIR)/results/curated/lowcard_100gib_local_hashset.csv
RESULT_HIGHCARD_CSV ?= $(CURDIR)/results/curated/highcard_1gib_variants.csv
CHECK_TIER ?= development
CHECK_DISK_GIB ?=
CHECK_BITMAP ?= 0
CHECK_BITMAP_WORKERS ?= 32

export GOCACHE

.PHONY: help run check-machine verify reproduce-charts build build-rust build-go test test-benchmark test-tools test-go-steps test-rust-steps test-step-builds test-steps drop-cache charts clean

help:
	@echo "LineRate targets:"
	@echo "  make run           Choose DATASET_GB and APPROACH, preflight, test, run"
	@echo "  make check-machine Check tools, OS, disk, memory, chart inputs"
	@echo "  make verify        Compact preflight, tests, chart reproduction"
	@echo "  make reproduce-charts Regenerate charts and check for diff"
	@echo "  make build         Build Go and Rust release binaries"
	@echo "  make test          Run benchmark, tool, step, and smoke tests"
	@echo "  make test-tools    Run generator and validator tests"
	@echo "  make test-steps    Smoke-test every tutorial step"
	@echo "  make charts        Generate SVG result charts"
	@echo "  make drop-cache    Drop Linux page cache using sudo"
	@echo "  make clean         Remove build outputs and generated benchmark CSVs"

run:
	@DATASET_GB="$(DATASET_GB)" DATASET_UNIQUE="$(DATASET_UNIQUE)" DATASET_SEED="$(DATASET_SEED)" DATASET_DISTRIBUTION="$(DATASET_DISTRIBUTION)" APPROACH="$(APPROACH)" RUN_REPS="$(RUN_REPS)" BENCH_MODE="$(BENCH_MODE)" WORKERS="$(WORKERS)" LANGUAGES="$(LANGUAGES)" FORCE_GENERATE="$(FORCE_GENERATE)" SKIP_TESTS="$(SKIP_TESTS)" ./scripts/run_experiment.sh

check-machine:
	@CHECK_DISK_GIB="$(CHECK_DISK_GIB)" CHECK_BITMAP="$(CHECK_BITMAP)" CHECK_BITMAP_WORKERS="$(CHECK_BITMAP_WORKERS)" ./scripts/check_machine.sh "$(CHECK_TIER)"

verify:
	@./scripts/verify.sh

reproduce-charts:
	@tmp="$$(mktemp -d)"; \
	trap 'rm -rf "$$tmp"' EXIT; \
	cp -R results/charts "$$tmp/charts"; \
	$(MAKE) --no-print-directory charts >/dev/null; \
	diff -qr "$$tmp/charts" results/charts

build: build-rust build-go

build-rust:
	cd implementations/rust/benchmark && RUSTFLAGS="-C target-cpu=native" cargo build --release
	mkdir -p bin
	cp implementations/rust/benchmark/target/release/ipdedup-rust bin/ipdedup-rust

build-go:
	mkdir -p bin
	cd implementations/go/benchmark && go build -o ../../../bin/ipdedup-go .

test: test-benchmark test-tools test-step-builds test-steps

test-benchmark:
	cd implementations/go/benchmark && go test ./...
	cd implementations/rust/benchmark && cargo test

test-tools:
	cd tools/generator && go test ./...
	cd tools/validator && go test ./...

test-go-steps:
	@for dir in implementations/go/step*; do \
		echo "go test $$dir"; \
		(cd "$$dir" && go test ./...); \
	done

test-rust-steps:
	@for manifest in implementations/rust/step*/Cargo.toml; do \
		dir="$${manifest%/Cargo.toml}"; \
		echo "cargo test $$dir"; \
		cargo test --manifest-path "$$manifest"; \
	done

test-step-builds: test-go-steps test-rust-steps

test-steps:
	@echo "Generating smoke-test dataset..."
	@mkdir -p "$(CURDIR)/data"
	@cd tools/generator && go run . --output "$(CURDIR)/data/ips_tiny.txt" --size-gb 0.000001 --unique 5 --seed 42 --distribution uniform >/dev/null
	@RUN_BITMAP_STEPS=1 RUN_STEPS_FORMAT=table ./scripts/run_all_steps.sh "$(CURDIR)/data/ips_tiny.txt" 1

drop-cache:
	./scripts/drop_cache.sh

charts:
	./scripts/plot_results.py \
		--dataset "1 GiB=$(RESULT_1GB_CSV)" \
		--dataset "10 GiB=$(RESULT_10GB_CSV)" \
		--dataset "100 GiB=$(RESULT_100GB_CSV)" \
		--variant-dataset "1 GiB high-card=$(RESULT_HIGHCARD_CSV)" \
		--out-dir "$(CURDIR)/results/charts"

clean:
	rm -rf bin .cache implementations/rust/*/target results/*.csv results/*.metadata.txt
