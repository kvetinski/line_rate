#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 3 ]]; then
  echo "usage: $0 <file> [workers] [step]" >&2
  echo "env: RUN_BITMAP_STEPS=0 skips full-size bitmap tutorial steps" >&2
  echo "env: RUN_STEPS_FORMAT=table prints a compact summary table" >&2
  echo "env: RUN_STEPS_FORMAT=csv prints machine-readable rows" >&2
  exit 2
fi

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export GOCACHE="${GOCACHE:-$repo_root/.cache/go-build}"
input_arg="$1"
input_file="$input_arg"
workers="${2:-1}"
step_filter="${3:-}"
run_bitmap_steps="${RUN_BITMAP_STEPS:-1}"
run_steps_format="${RUN_STEPS_FORMAT:-raw}"
expected_unique="${EXPECTED_UNIQUE:-}"
display_file="$input_file"

if [[ ! -f "$input_arg" ]]; then
  echo "input file not found: $input_arg" >&2
  exit 1
fi

input_file="$(cd "$(dirname "$input_arg")" && pwd)/$(basename "$input_arg")"
display_file="$input_file"

case "$input_file" in
  "$repo_root"/*)
    display_file=".${input_file#"$repo_root"}"
    ;;
esac

case "$run_steps_format" in
  raw|table|csv) ;;
  *)
    echo "RUN_STEPS_FORMAT must be raw, table, or csv: $run_steps_format" >&2
    exit 2
    ;;
esac

if [[ -n "$expected_unique" && ! "$expected_unique" =~ ^[0-9]+$ ]]; then
  echo "EXPECTED_UNIQUE must be a non-negative integer: $expected_unique" >&2
  exit 2
fi

steps=(
  step01-naive
  step02-buffered
  step03-mmap
  step04-byte-parser
  step05-atomic-bitmap
  step06-local-bitmap
  step07-local-hashset
)

if [[ -n "$step_filter" ]]; then
  step_found=0
  for step in "${steps[@]}"; do
    if [[ "$step" == "$step_filter" ]]; then
      step_found=1
      break
    fi
  done
  if (( step_found == 0 )); then
    echo "unknown tutorial step: $step_filter" >&2
    echo "valid steps: ${steps[*]}" >&2
    exit 2
  fi
  steps=("$step_filter")
fi

field_value() {
  local output="$1"
  local key="$2"
  printf '%s\n' "$output" | awk -F= -v key="$key" '$1 == key { print $2; exit }'
}

compact_error() {
  local value="$1"
  value="${value//$'\r'/ }"
  value="${value//$'\n'/ | }"
  if (( ${#value} > 140 )); then
    value="${value:0:140}..."
  fi
  printf '%s' "$value"
}

run_step() {
  local language="$1"
  local step="$2"
  local step_dir="$3"

  case "$step" in
    step05-*|step06-*|step07-*)
      if [[ "$language" == "rust" ]]; then
        (cd "$step_dir" && cargo run --quiet --release -- --file "$input_file" --workers "$workers")
      else
        (cd "$step_dir" && go run . --file "$input_file" --workers "$workers")
      fi
      ;;
    *)
      if [[ "$language" == "rust" ]]; then
        (cd "$step_dir" && cargo run --quiet --release -- --file "$input_file")
      else
        (cd "$step_dir" && go run . --file "$input_file")
      fi
      ;;
  esac
}

print_table_row() {
  local language="$1"
  local step="$2"
  local status="$3"
  local unique="$4"
  local duration_ms="$5"
  local throughput="$6"

  printf '%-5s %-25s %-7s %7s %8s %10s\n' \
    "$language" "$step" "$status" "$unique" "$duration_ms" "$throughput"
}

csv_escape() {
  local value="$1"
  value="${value//$'\r'/ }"
  value="${value//$'\n'/ }"
  value="${value//\"/\"\"}"
  printf '"%s"' "$value"
}

print_csv_row() {
  local language="$1"
  local step="$2"
  local status="$3"
  local unique="$4"
  local duration_ms="$5"
  local throughput="$6"
  local error="$7"

  csv_escape "$(date -u +%Y-%m-%dT%H:%M:%SZ)"; printf ','
  csv_escape "step"; printf ','
  csv_escape "$language"; printf ','
  csv_escape "$step"; printf ','
  csv_escape "$workers"; printf ','
  csv_escape "1"; printf ','
  csv_escape "$status"; printf ','
  csv_escape "0"; printf ','
  csv_escape "$(stat -c%s "$input_file" 2>/dev/null || wc -c < "$input_file")"; printf ','
  csv_escape "$unique"; printf ','
  csv_escape "$duration_ms"; printf ','
  csv_escape ""; printf ','
  csv_escape ""; printf ','
  csv_escape "$throughput"; printf ','
  csv_escape ""; printf ','
  csv_escape ""; printf ','
  csv_escape ""; printf ','
  csv_escape "$error"; printf '\n'
}

passed=0
skipped=0
failed=0

if [[ "$run_steps_format" == "table" ]]; then
  echo "Tutorial step smoke test"
  echo "file: $display_file"
  echo
  print_table_row "Lang" "Step" "Status" "Unique" "ms" "GiB/s"
  print_table_row "-----" "-------------------------" "-------" "-------" "--------" "----------"
elif [[ "$run_steps_format" == "csv" ]]; then
  echo "timestamp,cache_mode,language,variant,workers,run,status,exit_code,file_bytes,unique,duration_ms,parse_collect_ms,merge_count_ms,throughput_gb_s,peak_rss_kib,minor_page_faults,major_page_faults,error"
fi

for language in rust go; do
  for step in "${steps[@]}"; do
    step_dir="$repo_root/implementations/$language/$step"
    if [[ "$run_steps_format" == "raw" ]]; then
      echo "== $language/$step =="
    fi

    if [[ "$run_bitmap_steps" == "0" && "$step" =~ ^step0[56]- ]]; then
      skipped=$((skipped + 1))
      if [[ "$run_steps_format" == "table" ]]; then
        print_table_row "$language" "$step" "skipped" "-" "-" "-"
      elif [[ "$run_steps_format" == "csv" ]]; then
        print_csv_row "$language" "$step" "skipped" "" "" "" "RUN_BITMAP_STEPS=0 avoids full-size bitmap allocations"
      else
        echo "skipped: RUN_BITMAP_STEPS=0 avoids full-size bitmap allocations"
      fi
      continue
    fi

    set +e
    output="$(run_step "$language" "$step" "$step_dir" 2>&1)"
    exit_code=$?
    set -e

    if (( exit_code != 0 )); then
      failed=$((failed + 1))
      if [[ "$run_steps_format" == "table" ]]; then
        print_table_row "$language" "$step" "failed" "-" "-" "-"
        printf '      %s\n' "$(compact_error "$output")" >&2
      elif [[ "$run_steps_format" == "csv" ]]; then
        print_csv_row "$language" "$step" "failed" "" "" "" "$(compact_error "$output")"
      else
        printf '%s\n' "$output"
      fi
      continue
    fi

    observed_unique="$(field_value "$output" unique)"
    if [[ ! "$observed_unique" =~ ^[0-9]+$ ]]; then
      failed=$((failed + 1))
      error="missing integer unique count"
      if [[ "$run_steps_format" == "table" ]]; then
        print_table_row "$language" "$step" "failed" "-" "-" "-"
        printf '      %s\n' "$error" >&2
      elif [[ "$run_steps_format" == "csv" ]]; then
        print_csv_row "$language" "$step" "failed" "" "" "" "$error"
      else
        printf '%s\n' "$output"
        printf 'error: %s\n' "$error" >&2
      fi
      continue
    fi
    if [[ -n "$expected_unique" && "$observed_unique" != "$expected_unique" ]]; then
      failed=$((failed + 1))
      error="correctness mismatch: expected $expected_unique, observed $observed_unique"
      if [[ "$run_steps_format" == "table" ]]; then
        print_table_row "$language" "$step" "failed" "$observed_unique" "-" "-"
        printf '      %s\n' "$error" >&2
      elif [[ "$run_steps_format" == "csv" ]]; then
        print_csv_row "$language" "$step" "correctness_failed" "$observed_unique" "" "" "$error"
      else
        printf '%s\n' "$output"
        printf 'error: %s\n' "$error" >&2
      fi
      continue
    fi

    passed=$((passed + 1))
    if [[ "$run_steps_format" == "table" ]]; then
      print_table_row \
        "$language" \
        "$step" \
        "ok" \
        "$observed_unique" \
        "$(field_value "$output" duration_ms)" \
        "$(field_value "$output" throughput_gb_s)"
    elif [[ "$run_steps_format" == "csv" ]]; then
      print_csv_row \
        "$language" \
        "$step" \
        "ok" \
        "$observed_unique" \
        "$(field_value "$output" duration_ms)" \
        "$(field_value "$output" throughput_gb_s)" \
        ""
    else
      printf '%s\n' "$output"
    fi
  done
done

if [[ "$run_steps_format" == "table" ]]; then
  echo
  if (( failed == 0 )); then
    echo "ok: $passed passed, $skipped skipped"
  else
    echo "failed: $passed passed, $skipped skipped, $failed failed"
  fi
fi

if (( failed > 0 )); then
  exit 1
fi
