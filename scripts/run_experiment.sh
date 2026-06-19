#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

dataset="${DATASET:-}"
dataset_gb="${DATASET_GB:-}"
approach="${APPROACH:-step-07-local-hashset}"
mode="${BENCH_MODE:-warm}"
languages="${LANGUAGES:-rust go}"
force_generate="${FORCE_GENERATE:-0}"
skip_tests="${SKIP_TESTS:-0}"
reps_override="${RUN_REPS:-${BENCH_REPS:-}}"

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
    print_row "$label" "ok" "${dir#$repo_root/}"
  else
    print_row "$label" "failed" "${dir#$repo_root/}"
    echo
    echo "$output"
    exit "$exit_code"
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
    if [[ "$dataset_gb" == "0.000001" && "$dataset_unique" == "5" && "$dataset_seed" == "42" ]]; then
      dataset_file="$repo_root/data/ips_tiny.txt"
    elif [[ "$dataset_gb" == "1" && "$dataset_unique" == "1100" && "$dataset_seed" == "42" ]]; then
      dataset_file="$repo_root/data/ips_1gb.txt"
    elif [[ "$dataset_gb" == "10" && "$dataset_unique" == "1100" && "$dataset_seed" == "42" ]]; then
      dataset_file="$repo_root/data/ips_10gb.txt"
    else
      dataset_file="$repo_root/data/ips_$(slug_value "$dataset_gb")gb_$(slug_value "$dataset_unique")u_s$(slug_value "$dataset_seed").txt"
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
elif (( step_mode == 1 )); then
  repetitions="1"
elif [[ "$dataset_gb" != "unknown" ]] && number_le "$dataset_gb" "0.001"; then
  repetitions="1"
elif [[ "$canonical_approach" == "full" && "$dataset_gb" != "unknown" ]] && number_le "$dataset_gb" "0.01"; then
  repetitions="1"
else
  repetitions="3"
fi

required_disk_gib="${CHECK_DISK_GIB:-$(ceil_gib_with_margin "$dataset_gb")}"
run_id="$(date -u +%Y_%m_%d_%H%M%S)_$(slug_value "$canonical_approach")_$(slug_value "$dataset_gb")gb"
run_dir="$repo_root/results/runs/$run_id"
mkdir -p "$run_dir"

section "Run plan"
print_row "Field" "Value" "Details"
print_row "----------------------" "------------------------------" "------------------------------"
print_row "dataset_gb" "$dataset_gb" "${dataset_file#$repo_root/}"
print_row "unique" "$dataset_unique" "$dataset_unique_source"
print_row "approach" "$canonical_approach" "${variants:-$step_name}"
print_row "workers" "$workers" "chosen automatically unless WORKERS is set"
print_row "repetitions" "$repetitions" "chosen automatically unless RUN_REPS is set"
print_row "mode" "$mode" "benchmark cache mode"
if (( check_bitmap == 1 )); then
  print_row "bitmap workers" "auto-limited" "unsafe local-bitmap rows are skipped per worker"
fi

CHECK_DISK_GIB="$required_disk_gib" \
CHECK_BITMAP="0" \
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
    print_row "dataset" "exists" "${dataset_file#$repo_root/}"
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

run_quiet_in_dir "validate dataset" "$repo_root/tools/validator" go run . --file "$dataset_file"

if (( step_mode == 1 )); then
  result_csv="$run_dir/results.csv"
  set +e
  step_output="$(
    RUN_BITMAP_STEPS=1 \
    RUN_STEPS_FORMAT=csv \
    "$repo_root/scripts/run_all_steps.sh" "$dataset_file" "$(max_worker_count)" ${step_name:+"$step_name"} 2>&1
  )"
  step_exit=$?
  set -e
  if (( step_exit != 0 )); then
    print_row "run step" "failed" "$approach"
    echo
    echo "$step_output"
    exit "$step_exit"
  fi
  printf '%s\n' "$step_output" > "$result_csv"
  print_row "run step" "ok" "${result_csv#$repo_root/}"
else
  run_quiet "build binaries" "$repo_root/scripts/build.sh"
  bench_log="$run_dir/benchmark.log"
  bench_paths="$run_dir/benchmark.paths"
  set +e
  LANGUAGES="$languages" \
  VARIANTS="$variants" \
  WORKERS="$workers" \
  DATA_SIZE_GB="$dataset_gb" \
  DATA_UNIQUE="$dataset_unique" \
  DATA_SEED="$dataset_seed" \
  DATA_DISTRIBUTION="$dataset_distribution" \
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
  result_csv="$(awk '/\.csv$/ { print; exit }' "$bench_paths")"
  metadata_file="$(awk '/\.metadata\.txt$/ { print; exit }' "$bench_paths")"
  [[ -n "$result_csv" && -f "$result_csv" ]] || {
    print_row "benchmark" "failed" "CSV path not found"
    cat "$bench_paths"
    cat "$bench_log"
    exit 1
  }
  print_row "benchmark" "ok" "${result_csv#$repo_root/}"
  if [[ -n "${metadata_file:-}" ]]; then
    print_row "metadata" "ok" "${metadata_file#$repo_root/}"
  fi
fi

chart_path="$("$repo_root/scripts/plot_run.py" "$result_csv" --out-dir "$run_dir")"
print_row "chart" "ok" "${chart_path#$repo_root/}"

section "Results"
"$repo_root/scripts/summarize.py" --plain "$result_csv"

section "Artifacts"
print_row "Artifact" "Ready" "Path"
print_row "----------------------" "------------------------------" "------------------------------"
print_row "csv" "yes" "${result_csv#$repo_root/}"
print_row "chart" "yes" "${chart_path#$repo_root/}"
