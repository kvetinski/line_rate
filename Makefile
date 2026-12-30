GOCACHE ?= $(CURDIR)/.cache/go-build
BUILD_PROFILE ?= portable
DATASET_GB ?=
DATASET_UNIQUE ?=
DATASET_SEED ?= 42
DATASET_DISTRIBUTION ?= uniform
APPROACH ?= step-07-local-hashset
STEP ?= step-01-naive
WORKERS ?=
LANGUAGES ?= rust go
FORCE_GENERATE ?= 0
SKIP_TESTS ?= 0
BENCH_MODE ?= preloaded
RUN_REPS ?=
WARMUP_RUNS ?= 1
MIN_PUBLISH_REPS ?= 5
RESULT_1GB_CSV ?= $(CURDIR)/results/curated/lowcard_1gib_local_hashset.csv
RESULT_10GB_CSV ?= $(CURDIR)/results/curated/lowcard_10gib_local_hashset.csv
RESULT_100GB_CSV ?= $(CURDIR)/results/curated/lowcard_100gib_local_hashset.csv
RESULT_HIGHCARD_CSV ?= $(CURDIR)/results/curated/highcard_1gib_variants.csv
CHECK_TIER ?= development
CHECK_DISK_GIB ?=
CHECK_BITMAP ?= 0
CHECK_BITMAP_WORKERS ?= 32

export GOCACHE

.PHONY: help run tutorial smoke ci format gofmt-check rustfmt-check lint go-vet \
	rust-clippy shellcheck python-lint python-check docs-check race test-cross-language \
	test-runner check-published check-evidence publish-run validate-run check-featured-run check-publishable-run check-machine verify \
	reproduce-results reproduce-charts build build-rust build-go test \
	test-benchmark test-tools test-go-steps test-rust-steps test-step-builds \
	test-steps drop-cache results charts clean

help:
	@echo "LineRate targets:"
	@echo "  make smoke         Fast, tiny, correctness-only Go/Rust comparison"
	@echo "  make ci            Authoritative local/CI quality and correctness gate"
	@echo "  make run           Run a maintained variant into versioned evidence"
	@echo "  make tutorial      Demonstrate STEP without writing benchmark evidence"
	@echo "  make publish-run RUN=...  Validate and promote a complete evidence run"
	@echo "  make test-runner   Exercise the public runner and validate a tiny run"
	@echo "  make check-published  Validate tracked evidence and featured comparisons offline"
	@echo "  make validate-run RUN=... Validate internal evidence integrity"
	@echo "  make check-publishable-run RUN=... Apply the strict publication gate"
	@echo "  make check-featured-run RUN=... Verify a published comparison offline"
	@echo "  make check-machine Check tools, OS, disk, memory, chart inputs"
	@echo "  make verify        Alias for the complete local CI gate"
	@echo "  make reproduce-results Regenerate summaries/charts in a temporary directory and compare"
	@echo "  make build         Build Go and Rust release binaries"
	@echo "  make test          Run benchmark, tool, step, and smoke tests"
	@echo "  make test-tools    Run generator and validator tests"
	@echo "  make test-steps    Smoke-test every tutorial step"
	@echo "  make charts        Generate SVG result charts"
	@echo "  make drop-cache    Drop Linux page cache when already permitted"
	@echo "  make clean         Remove build outputs and ignored local benchmark CSVs"

run:
	@EXECUTION_KIND=evidence DATASET_GB="$(DATASET_GB)" DATASET_UNIQUE="$(DATASET_UNIQUE)" DATASET_SEED="$(DATASET_SEED)" DATASET_DISTRIBUTION="$(DATASET_DISTRIBUTION)" APPROACH="$(APPROACH)" RUN_REPS="$(RUN_REPS)" WARMUP_RUNS="$(WARMUP_RUNS)" MIN_PUBLISH_REPS="$(MIN_PUBLISH_REPS)" BENCH_MODE="$(BENCH_MODE)" WORKERS="$(WORKERS)" LANGUAGES="$(LANGUAGES)" FORCE_GENERATE="$(FORCE_GENERATE)" SKIP_TESTS="$(SKIP_TESTS)" BUILD_PROFILE="$(BUILD_PROFILE)" ./scripts/run_experiment.sh

tutorial:
	@EXECUTION_KIND=tutorial DATASET_GB="$(if $(DATASET_GB),$(DATASET_GB),0.000001)" DATASET_UNIQUE="$(DATASET_UNIQUE)" DATASET_SEED="$(DATASET_SEED)" DATASET_DISTRIBUTION="$(DATASET_DISTRIBUTION)" APPROACH="$(STEP)" WORKERS="$(WORKERS)" FORCE_GENERATE="$(FORCE_GENERATE)" SKIP_TESTS="$(SKIP_TESTS)" ./scripts/run_experiment.sh

smoke:
	@BUILD_PROFILE=portable ./scripts/cross_language_smoke.py

ci: format lint test race python-check test-cross-language test-runner check-evidence docs-check reproduce-results check-published

format: gofmt-check rustfmt-check

gofmt-check:
	@files="$$(gofmt -l implementations/go tools)"; \
	if [ -n "$$files" ]; then \
		echo "gofmt required:"; echo "$$files"; exit 1; \
	fi

rustfmt-check:
	@set -e; for manifest in implementations/rust/*/Cargo.toml; do \
		cargo fmt --manifest-path "$$manifest" -- --check; \
	done

lint: go-vet rust-clippy shellcheck

go-vet:
	@set -e; for module in implementations/go/*/go.mod tools/*/go.mod; do \
		dir="$${module%/go.mod}"; \
		echo "go vet $$dir"; \
		(cd "$$dir" && go vet ./...); \
	done

rust-clippy:
	@set -e; for manifest in implementations/rust/*/Cargo.toml; do \
		echo "cargo clippy $$manifest"; \
		cargo clippy --manifest-path "$$manifest" --all-targets -- -D warnings; \
	done

shellcheck:
	@if command -v shellcheck >/dev/null 2>&1; then \
		shellcheck scripts/*.sh; \
	elif [ "$(REQUIRE_SHELLCHECK)" = "1" ]; then \
		echo "shellcheck is required but unavailable" >&2; exit 1; \
	else \
		echo "shellcheck unavailable; skipped locally (CI requires it)"; \
	fi

python-lint:
	@python3 scripts/check_python_style.py
	@python3 -m tabnanny scripts

python-check: python-lint
	@python3 -m py_compile scripts/*.py scripts/tests/*.py
	@python3 -m unittest discover -s scripts/tests -p 'test_*.py'

docs-check:
	@python3 scripts/check_docs.py

race:
	cd implementations/go/benchmark && go test -race ./...
	cd tools/generator && go test -race ./...
	cd tools/validator && go test -race ./...

test-cross-language:
	@BUILD_PROFILE=portable ./scripts/cross_language_smoke.py

test-runner:
	@set -e; tmp="$$(mktemp -d)"; \
	trap 'rm -rf "$$tmp"' EXIT; \
	root="$$tmp/results/runs"; \
	$(MAKE) --no-print-directory run RUN_OUTPUT_ROOT="$$root" RUN_ID=smoke \
		DATASET_GB=0.000001 APPROACH=step-08-worker-scaling WORKERS="1 2" \
		LANGUAGES="go rust" RUN_REPS=1 SKIP_TESTS=1; \
	$(MAKE) --no-print-directory validate-run RUN="$$root/smoke"

# Validate every comparison linked in the README, including missing directories.
FEATURED_RUNS := scaling-20261230T060212Z-9714292-1100u \
	scaling-20261230T060445Z-9714292-1000000u

check-published:
	@set -e; for run in results/published/*; do \
		[ -d "$$run" ] || continue; \
		$(MAKE) --no-print-directory validate-run RUN="$$run"; \
	done; \
	for id in $(FEATURED_RUNS); do \
		$(MAKE) --no-print-directory check-featured-run RUN="results/published/$$id"; \
	done

check-evidence:
	@python3 -m unittest discover -s scripts/tests -p 'test_benchmark_evidence.py'

validate-run:
	@test -n "$(RUN)" || { echo "usage: make validate-run RUN=results/runs/<run-id>" >&2; exit 2; }
	@python3 scripts/evidence.py validate "$(RUN)"

check-publishable-run:
	@test -n "$(RUN)" || { echo "usage: make check-publishable-run RUN=results/runs/<run-id>" >&2; exit 2; }
	@python3 scripts/evidence.py validate "$(RUN)" --publication $(if $(filter 1,$(FEATURED)),--featured)

check-featured-run:
	@test -n "$(RUN)" || { echo "usage: make check-featured-run RUN=results/published/<run-id>" >&2; exit 2; }
	@python3 scripts/evidence.py validate "$(RUN)" --featured

publish-run:
	@test -n "$(RUN)" || { echo "usage: make publish-run RUN=results/runs/<run-id>" >&2; exit 2; }
	@python3 scripts/evidence.py publish "$(RUN)" --destination results/published

check-machine:
	@CHECK_DISK_GIB="$(CHECK_DISK_GIB)" CHECK_BITMAP="$(CHECK_BITMAP)" CHECK_BITMAP_WORKERS="$(CHECK_BITMAP_WORKERS)" ./scripts/check_machine.sh "$(CHECK_TIER)"

verify:
	@$(MAKE) --no-print-directory ci

reproduce-results:
	@set -e; tmp="$$(mktemp -d)"; \
	trap 'rm -rf "$$tmp"' EXIT; \
	mkdir -p "$$tmp/charts"; \
	./scripts/plot_results.py \
		--dataset "1 GiB=$(RESULT_1GB_CSV)" \
		--dataset "10 GiB=$(RESULT_10GB_CSV)" \
		--dataset "100 GiB=$(RESULT_100GB_CSV)" \
		--variant-dataset "1 GiB high-card=$(RESULT_HIGHCARD_CSV)" \
		--out-dir "$$tmp/charts"; \
	./scripts/summarize.py "$(RESULT_1GB_CSV)" --markdown "$$tmp/summary_1gb_local_hashset.md" --historical >/dev/null; \
	./scripts/summarize.py "$(RESULT_10GB_CSV)" --markdown "$$tmp/summary_10gb_local_hashset.md" --historical >/dev/null; \
	./scripts/summarize.py "$(RESULT_100GB_CSV)" --markdown "$$tmp/summary_100gb_local_hashset.md" --historical >/dev/null; \
	./scripts/summarize.py "$(RESULT_HIGHCARD_CSV)" --markdown "$$tmp/summary_1gb_highcard.md" --historical >/dev/null; \
	diff -ru results/charts "$$tmp/charts"; \
	for summary in results/summary_*.md; do \
		diff -u "$$tmp/$${summary##*/}" "$$summary"; \
	done

reproduce-charts:
	@$(MAKE) --no-print-directory reproduce-results

build:
	@BUILD_PROFILE="$(BUILD_PROFILE)" ./scripts/build.sh

build-rust: build

build-go: build

test: test-benchmark test-tools test-step-builds test-steps

test-benchmark:
	cd implementations/go/benchmark && go test ./...
	cd implementations/rust/benchmark && cargo test

test-tools:
	cd tools/generator && go test ./...
	cd tools/validator && go test ./...

test-go-steps:
	@set -e; for dir in implementations/go/step*; do \
		echo "go test $$dir"; \
		(cd "$$dir" && go test ./...); \
	done

test-rust-steps:
	@set -e; for manifest in implementations/rust/step*/Cargo.toml; do \
		dir="$${manifest%/Cargo.toml}"; \
		echo "cargo test $$dir"; \
		cargo test --manifest-path "$$manifest"; \
	done

test-step-builds: test-go-steps test-rust-steps

test-steps:
	@echo "Generating smoke-test dataset..."
	@mkdir -p "$(CURDIR)/data"
	@cd tools/generator && go run . --output "$(CURDIR)/data/ips_tiny.txt" --size-gb 0.000001 --unique 5 --seed 42 --distribution uniform >/dev/null
	@EXPECTED_UNIQUE=5 RUN_BITMAP_STEPS=1 RUN_STEPS_FORMAT=table ./scripts/run_all_steps.sh "$(CURDIR)/data/ips_tiny.txt" 1

drop-cache:
	./scripts/drop_cache.sh

charts:
	./scripts/plot_results.py \
		--dataset "1 GiB=$(RESULT_1GB_CSV)" \
		--dataset "10 GiB=$(RESULT_10GB_CSV)" \
		--dataset "100 GiB=$(RESULT_100GB_CSV)" \
		--variant-dataset "1 GiB high-card=$(RESULT_HIGHCARD_CSV)" \
		--out-dir "$(CURDIR)/results/charts"

results: charts
	@./scripts/summarize.py "$(RESULT_1GB_CSV)" --markdown results/summary_1gb_local_hashset.md --historical
	@./scripts/summarize.py "$(RESULT_10GB_CSV)" --markdown results/summary_10gb_local_hashset.md --historical
	@./scripts/summarize.py "$(RESULT_100GB_CSV)" --markdown results/summary_100gb_local_hashset.md --historical
	@./scripts/summarize.py "$(RESULT_HIGHCARD_CSV)" --markdown results/summary_1gb_highcard.md --historical

clean:
	rm -rf bin .cache implementations/rust/*/target
	@for artifact in results/*.csv results/*.metadata.txt; do \
		[ -e "$$artifact" ] || continue; \
		if git ls-files --error-unmatch -- "$$artifact" >/dev/null 2>&1; then \
			echo "preserving tracked result: $$artifact"; \
		elif git check-ignore -q -- "$$artifact"; then \
			rm -f -- "$$artifact"; \
		else \
			echo "preserving unclassified result: $$artifact"; \
		fi; \
	done
