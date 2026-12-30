#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

dataset="${DATASET:-}"
dataset_gb="${DATASET_GB:-}"
approach="${APPROACH:-step-07-local-hashset}"
execution_kind="${EXECUTION_KIND:-evidence}"
mode="${BENCH_MODE:-preloaded}"
languages="${LANGUAGES:-rust go}"
force_generate="${FORCE_GENERATE:-0}"
skip_tests="${SKIP_TESTS:-0}"
reps_override="${RUN_REPS:-${BENCH_REPS:-}}"
warmups="${WARMUP_RUNS:-1}"

dataset_distribution="${DATASET_DISTRIBUTION:-uniform}"
dataset_seed="${DATASET_SEED:-42}"
dataset_unique="${DATASET_UNIQUE:-}"
dataset_unique_source="DATASET_UNIQUE"
dataset_file=""
generate_dataset=1

canonical_approach=""
step_mode=0
step_name=""
variants=""
check_bitmap=0

section() {
  echo
  echo "$1"
}

print_row() {
  printf '%-22s %-30s %s\n' "$1" "$2" "$3"
}

fail() {
  echo "error: $*" >&2
  exit 2
}

run_quiet() {
  local label="$1"
  shift
  local output

  set +e
  output="$("$@" 2>&1)"
  local exit_code=$?
  set -e

  if (( exit_code == 0 )); then
    print_row "$label" "ok" "${1##*/}"
  else
    print_row "$label" "failed" "${1##*/}"
    echo
    echo "$output"
    exit "$exit_code"
  fi
}

run_quiet_in_dir() {
  local label="$1"
  local dir="$2"
  shift 2
  local output

  set +e
  output="$(cd "$dir" && "$@" 2>&1)"
  local exit_code=$?
  set -e

  if (( exit_code == 0 )); then
    print_row "$label" "ok" "${dir#"$repo_root"/}"
  else
    print_row "$label" "failed" "${dir#"$repo_root"/}"
    echo
    echo "$output"
    exit "$exit_code"
  fi
}

capture_quiet_in_dir() {
  local label="$1"
  local dir="$2"
  shift 2

  set +e
  captured_output="$(cd "$dir" && "$@" 2>&1)"
  local exit_code=$?
  set -e

  if (( exit_code == 0 )); then
    print_row "$label" "ok" "${dir#"$repo_root"/}"
  else
    print_row "$label" "failed" "${dir#"$repo_root"/}"
    echo
    echo "$captured_output"
    exit "$exit_code"
  fi
}

metadata_value() {
  local path="$1"
  local key="$2"
  awk -F= -v wanted="$key" '$1 == wanted { sub(/^[^=]*=/, ""); print; exit }' "$path"
}

verify_reusable_dataset_metadata() {
  local metadata_file="${dataset_file}.metadata.txt"
  local metadata_unique
  local metadata_seed
  local metadata_distribution
  local metadata_status
  local metadata_bytes
  local metadata_sha
  local actual_bytes
  local actual_sha

  [[ -f "$metadata_file" ]] || fail \
    "existing generated dataset has no metadata: $metadata_file; use FORCE_GENERATE=1"

  metadata_unique="$(metadata_value "$metadata_file" requested_unique)"
  metadata_seed="$(metadata_value "$metadata_file" seed)"
  metadata_distribution="$(metadata_value "$metadata_file" distribution)"
  metadata_status="$(metadata_value "$metadata_file" status)"
  metadata_bytes="$(metadata_value "$metadata_file" written_bytes)"
  metadata_sha="$(metadata_value "$metadata_file" sha256)"

  [[ "$metadata_status" == "ok" ]] || fail \
    "existing dataset metadata is not complete: $metadata_file"
  [[ "$metadata_unique" == "$dataset_unique" ]] || fail \
    "existing dataset cardinality metadata is $metadata_unique, requested $dataset_unique; use FORCE_GENERATE=1"
  [[ "$metadata_seed" == "$dataset_seed" ]] || fail \
    "existing dataset seed metadata is $metadata_seed, requested $dataset_seed; use FORCE_GENERATE=1"
  [[ "$metadata_distribution" == "$dataset_distribution" ]] || fail \
    "existing dataset distribution metadata is $metadata_distribution, requested $dataset_distribution; use FORCE_GENERATE=1"
  actual_bytes="$(stat -c%s "$dataset_file")"
  [[ "$metadata_bytes" == "$actual_bytes" ]] || fail \
    "existing dataset size does not match metadata; use FORCE_GENERATE=1"
  if [[ -n "$metadata_sha" ]]; then
    actual_sha="$(sha256sum "$dataset_file" | awk '{ print $1 }')"
    [[ "$metadata_sha" == "$actual_sha" ]] || fail \
      "existing dataset hash does not match metadata; use FORCE_GENERATE=1"
  else
    print_row "dataset provenance" "legacy" "metadata has no SHA-256; run cannot be published"
  fi
}

number_le() {
  awk -v left="$1" -v right="$2" 'BEGIN { exit !(left <= right) }'
}

unique_capacity_for_size() {
  awk -v gb="$1" 'BEGIN {
    cap = int((gb * 1024 * 1024 * 1024) / 16)
    if (cap < 1) cap = 1
    print cap
  }'
}

default_unique_for_approach() {
  local target
  local cap

  if [[ "$dataset_gb" == "unknown" ]]; then
    printf 'unknown\n'
    return
  fi

  if number_le "$dataset_gb" "0.001"; then
    printf '5\n'
    return
  fi

  case "$canonical_approach" in
    step-05-atomic-bitmap|step-06-local-bitmap)
      target="${HIGHCARD_UNIQUE:-10000000}"
      ;;
    full)
      target="1000000"
      ;;
    *)
      target="1100"
      ;;
  esac

  cap="$(unique_capacity_for_size "$dataset_gb")"
  if (( target > cap )); then
    printf '%s\n' "$cap"
  else
    printf '%s\n' "$target"
  fi
}

ceil_gib_with_margin() {
  awk -v gb="$1" 'BEGIN {
    margin = gb >= 50 ? 20 : (gb >= 2 ? 5 : 1)
    need = int(gb)
    if (need < gb) need++
    need += margin
    if (need < 2) need = 2
    print need
  }'
}

slug_value() {
  printf '%s' "$1" | sed 's/[^0-9A-Za-z]/_/g'
}

max_worker_count() {
  local max=0
  local worker
  # shellcheck disable=SC2086 # WORKERS is intentionally a whitespace list.
  for worker in $workers; do
    if ! [[ "$worker" =~ ^[1-9][0-9]*$ ]]; then
      fail "WORKERS must contain positive integers: $worker"
    fi
    if (( worker > max )); then
      max="$worker"
    fi
  done
  printf '%s\n' "$max"
}

normalize_dataset() {
  if [[ -n "$dataset_gb" ]]; then
    dataset="custom-size"
  elif [[ -z "$dataset" ]]; then
    dataset_gb="1"
    dataset="custom-size"
  else
    fail "DATASET named modes are not supported by make run; use DATASET_GB=<size>"
  fi

  [[ "$dataset_gb" =~ ^[0-9]+([.][0-9]+)?$ ]] || fail "DATASET_GB must be a positive number: $dataset_gb"

  if [[ -z "$dataset_unique" ]]; then
    dataset_unique="$(default_unique_for_approach)"
    dataset_unique_source="auto for $canonical_approach"
  fi

  if [[ -z "$dataset_file" && "$generate_dataset" == "1" ]]; then
    if [[ "$dataset_gb" == "0.000001" && "$dataset_unique" == "5" && "$dataset_seed" == "42" && "$dataset_distribution" == "uniform" ]]; then
      dataset_file="$repo_root/data/ips_tiny.txt"
    elif [[ "$dataset_gb" == "1" && "$dataset_unique" == "1100" && "$dataset_seed" == "42" && "$dataset_distribution" == "uniform" ]]; then
      dataset_file="$repo_root/data/ips_1gb.txt"
    elif [[ "$dataset_gb" == "10" && "$dataset_unique" == "1100" && "$dataset_seed" == "42" && "$dataset_distribution" == "uniform" ]]; then
      dataset_file="$repo_root/data/ips_10gb.txt"
    else
      dataset_file="$repo_root/data/ips_$(slug_value "$dataset_gb")gb_$(slug_value "$dataset_unique")u_s$(slug_value "$dataset_seed")_$(slug_value "$dataset_distribution").txt"
    fi
  fi
}

normalize_approach() {
  case "$approach" in
    step-01-naive|step01-naive)
      canonical_approach="step-01-naive"
      step_mode=1
      step_name="step01-naive"
      ;;
    step-02-buffered|step02-buffered)
      canonical_approach="step-02-buffered"
      step_mode=1
      step_name="step02-buffered"
      ;;
    step-03-mmap|step03-mmap)
      canonical_approach="step-03-mmap"
      step_mode=1
      step_name="step03-mmap"
      ;;
    step-04-byte-parser|step04-byte-parser)
      canonical_approach="step-04-byte-parser"
      step_mode=1
      step_name="step04-byte-parser"
      ;;
    step-05-atomic-bitmap|step05-atomic-bitmap)
      canonical_approach="step-05-atomic-bitmap"
      variants="atomic-bitmap"
      ;;
    step-06-local-bitmap|step06-local-bitmap)
      canonical_approach="step-06-local-bitmap"
      variants="local-bitmap"
      check_bitmap=1
      ;;
    step-07-local-hashset|step07-local-hashset)
      canonical_approach="step-07-local-hashset"
      variants="local-hashset"
      ;;
    step-08-worker-scaling|step08-worker-scaling)
      canonical_approach="step-08-worker-scaling"
      variants="local-hashset"
      ;;
    all-lessons)
      canonical_approach="all-lessons"
      step_mode=1
      step_name=""
      ;;
    full)
      canonical_approach="full"
      variants="atomic-bitmap local-bitmap local-hashset streaming-hashset"
      check_bitmap=1
      ;;
    *)
      fail "unknown APPROACH=$approach; use step-01-naive, step-02-buffered, step-03-mmap, step-04-byte-parser, step-05-atomic-bitmap, step-06-local-bitmap, step-07-local-hashset, or step-08-worker-scaling"
      ;;
  esac
}

normalize_approach
normalize_dataset

case "$execution_kind" in
  evidence)
    if (( step_mode == 1 )); then
      fail "make run accepts maintained approaches 05-08 and full; use make tutorial STEP=$canonical_approach for an instructional demonstration"
    fi
    ;;
  tutorial)
    if (( step_mode == 0 )); then
      fail "make tutorial accepts instructional steps 01-04 or all-lessons; use make run APPROACH=$canonical_approach for versioned evidence"
    fi
    ;;
  *)
    fail "EXECUTION_KIND must be evidence or tutorial: $execution_kind"
    ;;
esac

if [[ -n "${WORKERS:-}" ]]; then
  workers="$WORKERS"
elif (( step_mode == 1 )); then
  workers="1"
elif [[ "$dataset_gb" != "unknown" ]] && number_le "$dataset_gb" "0.001"; then
  workers="1"
else
  workers="1 2 4 8 16 24 32"
fi

if [[ -n "$reps_override" ]]; then
  repetitions="$reps_override"
  repetition_details="explicit RUN_REPS override"
elif (( step_mode == 1 )); then
  repetitions="1"
  repetition_details="single tutorial demonstration"
elif [[ "$dataset_gb" != "unknown" ]] && number_le "$dataset_gb" "0.001"; then
  repetitions="1"
  repetition_details="smoke-sized exploratory default; publication still requires 5"
elif [[ "$canonical_approach" == "full" && "$dataset_gb" != "unknown" ]] && number_le "$dataset_gb" "0.01"; then
  repetitions="1"
  repetition_details="tiny full-matrix default; publication still requires 5"
else
  repetitions="5"
  repetition_details="publication-quality default"
fi

required_disk_gib="${CHECK_DISK_GIB:-$(ceil_gib_with_margin "$dataset_gb")}"

section "Run plan"
print_row "Field" "Value" "Details"
print_row "----------------------" "------------------------------" "------------------------------"
print_row "dataset_gb" "$dataset_gb" "${dataset_file#"$repo_root"/}"
print_row "unique" "$dataset_unique" "$dataset_unique_source"
print_row "approach" "$canonical_approach" "${variants:-$step_name}"
print_row "workers" "$workers" "chosen automatically unless WORKERS is set"
if (( step_mode == 0 )); then
  print_row "repetitions" "$repetitions" "$repetition_details"
  print_row "warmups" "$warmups" "excluded from performance summaries"
  print_row "mode" "$mode" "benchmark cache mode"
else
  print_row "execution" "$repetitions" "$repetition_details"
  print_row "classification" "tutorial" "correctness demonstration; no artifacts"
fi
if (( check_bitmap == 1 )); then
  print_row "bitmap workers" "memory checked" "unsafe requested rows fail the evidence run"
fi

CHECK_DISK_GIB="$required_disk_gib" \
CHECK_BITMAP="$check_bitmap" \
CHECK_BITMAP_WORKERS="$(max_worker_count)" \
"$repo_root/scripts/check_machine.sh" custom

section "Run progress"
print_row "Step" "Status" "Details"
print_row "----------------------" "------------------------------" "------------------------------"

if [[ "$skip_tests" == "1" ]]; then
  print_row "tests" "skipped" "SKIP_TESTS=1"
else
  run_quiet "tests" make --no-print-directory -C "$repo_root" test
fi

if (( generate_dataset == 1 )); then
  if [[ -f "$dataset_file" && "$force_generate" != "1" ]]; then
    verify_reusable_dataset_metadata
    print_row "dataset" "exists" "${dataset_file#"$repo_root"/}"
  else
    run_quiet_in_dir \
      "generate dataset" \
      "$repo_root/tools/generator" \
      go run . \
      --output "$dataset_file" \
      --size-gb "$dataset_gb" \
      --unique "$dataset_unique" \
      --seed "$dataset_seed" \
      --distribution "$dataset_distribution"
  fi
else
  print_row "dataset" "custom" "$dataset_file"
fi

if (( step_mode == 1 )); then
  capture_quiet_in_dir "validate dataset" "$repo_root/tools/validator" go run . --file "$dataset_file"
  expected_unique="$(printf '%s\n' "$captured_output" | awk -F= '$1 == "unique" { print $2; exit }')"
  [[ "$expected_unique" =~ ^[0-9]+$ ]] || fail \
    "validator did not return an integer unique count: $captured_output"
  if (( generate_dataset == 1 )) && [[ "$expected_unique" != "$dataset_unique" ]]; then
    fail "validator found $expected_unique unique addresses; generator metadata requested $dataset_unique"
  fi
  section "Tutorial output"
  echo "classification: instructional demonstration; no benchmark evidence or throughput claim"
  echo
  set +e
  EXPECTED_UNIQUE="$expected_unique" \
  RUN_BITMAP_STEPS=1 \
  RUN_STEPS_FORMAT=table \
  "$repo_root/scripts/run_all_steps.sh" "$dataset_file" "$(max_worker_count)" ${step_name:+"$step_name"}
  step_exit=$?
  set -e
  if (( step_exit != 0 )); then
    print_row "run step" "failed" "$approach"
    exit "$step_exit"
  fi
  echo
  echo "No result directory was written. Use make run with a maintained approach for versioned evidence."
  exit 0
fi

run_quiet "build binaries" "$repo_root/scripts/build.sh"
expected_unique="$dataset_unique"
print_row "validate dataset" "runner" "independent result retained in manifest"
bench_log="$(mktemp)"
bench_paths="$(mktemp)"
trap 'rm -f "$bench_log" "$bench_paths"' EXIT
set +e
LANGUAGES="$languages" \
VARIANTS="$variants" \
WORKERS="$workers" \
WARMUP_RUNS="$warmups" \
EXPECTED_UNIQUE="$expected_unique" \
DATA_SIZE_GB="$dataset_gb" \
DATA_UNIQUE="$dataset_unique" \
DATA_SEED="$dataset_seed" \
DATA_DISTRIBUTION="$dataset_distribution" \
RUN_LABEL="$canonical_approach" \
"$repo_root/scripts/bench_matrix.sh" "$dataset_file" "$repetitions" "$mode" > "$bench_paths" 2> >(tee "$bench_log" >&2)
bench_exit=$?
set -e
if (( bench_exit != 0 )); then
  print_row "benchmark" "failed" "$approach"
  echo
  cat "$bench_paths"
  cat "$bench_log"
  exit "$bench_exit"
fi
run_dir="$(awk '!/[.](csv|json)$/ && index($0, "results/runs/") { print; exit }' "$bench_paths")"
result_csv="$(awk '/measurements[.]csv$/ { print; exit }' "$bench_paths")"
metadata_file="$(awk '/manifest[.]json$/ { print; exit }' "$bench_paths")"
[[ -n "$result_csv" && -f "$result_csv" ]] || {
  print_row "benchmark" "failed" "CSV path not found"
  cat "$bench_paths"
  cat "$bench_log"
  exit 1
}
print_row "benchmark" "ok" "${result_csv#"$repo_root"/}"
if [[ -n "${metadata_file:-}" ]]; then
  print_row "manifest" "ok" "${metadata_file#"$repo_root"/}"
fi

chart_path="$run_dir/throughput.svg"
print_row "chart" "ok" "${chart_path#"$repo_root"/}"
section "Results"
cat "$run_dir/summary.md"

section "Artifacts"
print_row "Artifact" "Ready" "Path"
print_row "----------------------" "------------------------------" "------------------------------"
print_row "csv" "yes" "${result_csv#"$repo_root"/}"
print_row "chart" "yes" "${chart_path#"$repo_root"/}"
print_row "scaling" "yes" "${run_dir#"$repo_root"/}/scaling.svg"
print_row "manifest" "yes" "${metadata_file#"$repo_root"/}"
print_row "checksums" "yes" "${run_dir#"$repo_root"/}/checksums.sha256"
