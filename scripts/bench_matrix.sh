#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 3 ]]; then
  echo "usage: $0 <file> [repetitions] [warm|cold]" >&2
  exit 2
fi

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
input_file="$1"
repetitions="${2:-3}"
cache_mode="${3:-${CACHE_MODE:-warm}}"
timestamp="$(date -u +%Y_%m_%d_%H%M%S)_${RANDOM}_${RANDOM}"
output_csv="$repo_root/results/bench_${cache_mode}_${timestamp}.csv"
metadata_file="${output_csv%.csv}.metadata.txt"

languages="${LANGUAGES:-rust go}"
variants="${VARIANTS:-local-hashset}"
workers="${WORKERS:-1 2 4 8 16 24 32}"
warm_preload="${WARM_PRELOAD:-1}"
ipv4_bitmap_bytes=$((512 * 1024 * 1024))
allow_unsafe_memory="${ALLOW_UNSAFE_MEMORY:-0}"
min_results_disk_kib=16384

die() {
  echo "error: $*" >&2
  exit 1
}

case "$cache_mode" in
  warm|cold) ;;
  *)
    echo "cache mode must be warm or cold: $cache_mode" >&2
    exit 2
    ;;
esac

mkdir -p "$repo_root/results"

if [[ ! -f "$input_file" ]]; then
  die "input file not found: $input_file"
fi

if ! [[ "$repetitions" =~ ^[0-9]+$ ]]; then
  echo "repetitions must be a non-negative integer: $repetitions" >&2
  exit 2
fi

for language in $languages; do
  case "$language" in
    rust|go) ;;
    *)
      echo "unsupported language: $language (expected rust or go)" >&2
      exit 2
      ;;
  esac
done

for variant in $variants; do
  case "$variant" in
    atomic-bitmap|local-bitmap|local-hashset|streaming-hashset) ;;
    *)
      echo "unsupported variant: $variant (expected atomic-bitmap, local-bitmap, local-hashset, or streaming-hashset)" >&2
      exit 2
      ;;
  esac
done

for worker in $workers; do
  if ! [[ "$worker" =~ ^[1-9][0-9]*$ ]]; then
    echo "workers must be positive integers: $worker" >&2
    exit 2
  fi
done

if [[ "$cache_mode" == "cold" && "$(uname -s)" != "Linux" ]]; then
  die "cold-cache mode requires Linux because it writes /proc/sys/vm/drop_caches"
fi

if [[ ! -x "$repo_root/bin/ipdedup-rust" || ! -x "$repo_root/bin/ipdedup-go" ]]; then
  "$repo_root/scripts/build.sh"
fi

preflight_results_disk() {
  local available_kib

  if ! command -v df >/dev/null 2>&1; then
    echo "warning: df is not available; skipping results disk-space preflight." >&2
    return
  fi

  available_kib="$(df -Pk "$repo_root/results" | awk 'NR == 2 { print $4 }')"
  if [[ -z "$available_kib" || ! "$available_kib" =~ ^[0-9]+$ ]]; then
    echo "warning: could not determine free disk space for $repo_root/results." >&2
    return
  fi

  if (( available_kib < min_results_disk_kib )); then
    die "low disk space in $repo_root/results: need at least ${min_results_disk_kib} KiB free for CSV/metadata output, found ${available_kib} KiB"
  fi
}

has_variant() {
  local wanted="$1"
  local variant
  for variant in $variants; do
    if [[ "$variant" == "$wanted" ]]; then
      return 0
    fi
  done
  return 1
}

max_worker_count() {
  local max=0
  local worker
  for worker in $workers; do
    if [[ "$worker" =~ ^[0-9]+$ ]] && (( worker > max )); then
      max="$worker"
    fi
  done
  printf '%s\n' "$max"
}

estimate_bitmap_peak_bytes() {
  local max_workers
  local estimate
  local peak=0
  max_workers="$(max_worker_count)"

  if has_variant atomic-bitmap; then
    peak="$ipv4_bitmap_bytes"
  fi
  if has_variant local-bitmap; then
    estimate=$(((max_workers + 1) * ipv4_bitmap_bytes))
    if (( estimate > peak )); then
      peak="$estimate"
    fi
  fi

  printf '%s\n' "$peak"
}

estimate_variant_worker_peak_bytes() {
  local variant="$1"
  local worker_count="$2"

  case "$variant" in
    atomic-bitmap)
      printf '%s\n' "$ipv4_bitmap_bytes"
      ;;
    local-bitmap)
      printf '%s\n' "$(((worker_count + 1) * ipv4_bitmap_bytes))"
      ;;
    *)
      printf '0\n'
      ;;
  esac
}

mem_available_bytes() {
  if [[ -r /proc/meminfo ]]; then
    awk '/MemAvailable/ { printf "%d\n", $2 * 1024; exit }' /proc/meminfo
  else
    printf '0\n'
  fi
}

format_gib() {
  awk -v bytes="$1" 'BEGIN { printf "%.1f GiB", bytes / 1024 / 1024 / 1024 }'
}

compact_error() {
  local value="$1"
  value="${value//$'\r'/ }"
  value="${value//$'\n'/ | }"
  if (( ${#value} > 240 )); then
    value="${value:0:240}..."
  fi
  printf '%s' "$value"
}

count_words_in_string() {
  local count=0
  local value
  for value in $1; do
    count=$((count + 1))
  done
  printf '%s\n' "$count"
}

clear_live_line() {
  if [[ -t 2 ]]; then
    printf '\r%*s\r' 120 "" >&2
  fi
}

progress_header() {
  echo "" >&2
  echo "Benchmark progress" >&2
  printf '%-6s %-18s %-36s %-10s %s\n' "Lang" "Approach" "Workers" "Status" "Details" >&2
  printf '%-6s %-18s %-36s %-10s %s\n' "------" "------------------" "------------------------------------" "----------" "------------------------" >&2
}

progress_live() {
  local index="$1"
  local total="$2"
  local language="$3"
  local variant="$4"
  local worker_count="$5"
  local run="$6"
  local frame
  local frames=("-" "\\" "|" "/")

  if [[ -t 2 ]]; then
    frame="${frames[$((index % 4))]}"
    printf '\r%-120s' "${frame} running ${index}/${total}: ${language} ${variant} workers=${worker_count} run=${run}" >&2
  fi
}

progress_table_row() {
  local language="$1"
  local variant="$2"
  local worker_summary="$3"
  local status="$4"
  local details="$5"

  clear_live_line
  printf '%-6s %-18s %-36s %-10s %s\n' "$language" "$variant" "$worker_summary" "$status" "$details" >&2
}

add_worker_to_var() {
  local var_name="$1"
  local worker_count="$2"
  local current="${!var_name:-}"

  if [[ -z "$current" ]]; then
    printf -v "$var_name" '%s' "$worker_count"
  else
    printf -v "$var_name" '%s,%s' "$current" "$worker_count"
  fi
}

worker_summary() {
  local ok_workers="$1"
  local skipped_workers="$2"
  local failed_workers="$3"

  if [[ -z "$skipped_workers" && -z "$failed_workers" ]]; then
    printf '%s' "${ok_workers:-none}"
    return
  fi

  printf 'ok:%s' "${ok_workers:-none}"
  if [[ -n "$skipped_workers" ]]; then
    printf ' skip:%s' "$skipped_workers"
  fi
  if [[ -n "$failed_workers" ]]; then
    printf ' fail:%s' "$failed_workers"
  fi
}

run_capture() {
  local label="$1"
  shift
  local tmp
  local status_tmp
  local pid
  local frame_index=0
  local frame
  local frames=("-" "\\" "|" "/")

  tmp="$(mktemp)"
  status_tmp="$(mktemp)"
  if [[ -t 2 ]]; then
    (
      set +e
      "$@" >"$tmp" 2>&1
      printf '%s' "$?" >"$status_tmp"
    ) &
    pid=$!
    while [[ ! -s "$status_tmp" ]]; do
      frame="${frames[$((frame_index % 4))]}"
      printf '\r%-120s' "${frame} ${label}" >&2
      frame_index=$((frame_index + 1))
      sleep 0.2
    done
    set +e
    wait "$pid"
    capture_exit="$(cat "$status_tmp")"
    set -e
    clear_live_line
    capture_output="$(cat "$tmp")"
  else
    set +e
    capture_output="$("$@" 2>&1)"
    capture_exit=$?
    set -e
  fi
  rm -f "$tmp" "$status_tmp"
}

csv_escape() {
  local value="$1"
  value="${value//$'\r'/ }"
  value="${value//$'\n'/ }"
  value="${value//\"/\"\"}"
  printf '"%s"' "$value"
}

append_csv_row() {
  local language="$1"
  local variant="$2"
  local worker_count="$3"
  local run="$4"
  local status="$5"
  local exit_code="$6"
  local file_bytes="$7"
  local unique="$8"
  local duration_ms="$9"
  local parse_collect_ms="${10}"
  local merge_count_ms="${11}"
  local throughput_gb_s="${12}"
  local peak_rss_kib="${13}"
  local minor_page_faults="${14}"
  local major_page_faults="${15}"
  local error="${16}"
  local timestamp
  timestamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

  {
    csv_escape "$timestamp"; printf ','
    csv_escape "$cache_mode"; printf ','
    csv_escape "$language"; printf ','
    csv_escape "$variant"; printf ','
    csv_escape "$worker_count"; printf ','
    csv_escape "$run"; printf ','
    csv_escape "$status"; printf ','
    csv_escape "$exit_code"; printf ','
    csv_escape "$file_bytes"; printf ','
    csv_escape "$unique"; printf ','
    csv_escape "$duration_ms"; printf ','
    csv_escape "$parse_collect_ms"; printf ','
    csv_escape "$merge_count_ms"; printf ','
    csv_escape "$throughput_gb_s"; printf ','
    csv_escape "$peak_rss_kib"; printf ','
    csv_escape "$minor_page_faults"; printf ','
    csv_escape "$major_page_faults"; printf ','
    csv_escape "$error"; printf '\n'
  } >> "$output_csv"
}

preflight_bitmap_memory() {
  local peak
  local available
  peak="$(estimate_bitmap_peak_bytes)"

  if (( peak == 0 )); then
    return
  fi

  available="$(mem_available_bytes)"
  if (( available > 0 && peak > available && repetitions > 0 && allow_unsafe_memory == 1 )); then
    echo "warning: estimated bitmap peak $(format_gib "$peak") exceeds current MemAvailable $(format_gib "$available"); continuing because ALLOW_UNSAFE_MEMORY=1." >&2
  fi
}

write_metadata() {
  local input_bytes
  input_bytes="$(stat -c%s "$input_file" 2>/dev/null || wc -c < "$input_file")"

  {
    printf 'created_at_utc=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf 'git_commit=%s\n' "$(git -C "$repo_root" rev-parse HEAD 2>/dev/null || printf 'unknown')"
    if [[ -n "$(git -C "$repo_root" status --short 2>/dev/null)" ]]; then
      printf 'git_dirty=true\n'
    else
      printf 'git_dirty=false\n'
    fi
    printf 'go_version=%s\n' "$(go version 2>/dev/null || printf 'unknown')"
    printf 'rustc_version=%s\n' "$(rustc --version 2>/dev/null || printf 'unknown')"
    printf 'cargo_version=%s\n' "$(cargo --version 2>/dev/null || printf 'unknown')"
    printf 'rustflags=%s\n' "${RUSTFLAGS:--C target-cpu=native}"
    printf 'uname=%s\n' "$(uname -a 2>/dev/null || printf 'unknown')"
    if [[ -r /etc/os-release ]]; then
      printf 'os_release=%s\n' "$(awk -F= '$1 == "PRETTY_NAME" { gsub(/^"|"$/, "", $2); print $2 }' /etc/os-release)"
    else
      printf 'os_release=unknown\n'
    fi
    if [[ -r /proc/cpuinfo ]]; then
      printf 'cpu_model=%s\n' "$(awk -F': ' '/model name/ { print $2; exit }' /proc/cpuinfo)"
    else
      printf 'cpu_model=unknown\n'
    fi
    printf 'logical_cpus=%s\n' "$(getconf _NPROCESSORS_ONLN 2>/dev/null || printf 'unknown')"
    if [[ -r /proc/meminfo ]]; then
      printf 'mem_total_kib=%s\n' "$(awk '/MemTotal/ { print $2; exit }' /proc/meminfo)"
    else
      printf 'mem_total_kib=unknown\n'
    fi
    printf 'input_file=%s\n' "$input_file"
    printf 'input_bytes=%s\n' "$input_bytes"
    printf 'dataset_size_gb=%s\n' "${DATA_SIZE_GB:-unknown}"
    printf 'dataset_unique=%s\n' "${DATA_UNIQUE:-unknown}"
    printf 'dataset_seed=%s\n' "${DATA_SEED:-unknown}"
    printf 'dataset_distribution=%s\n' "${DATA_DISTRIBUTION:-unknown}"
    printf 'cache_mode=%s\n' "$cache_mode"
    printf 'warm_preload=%s\n' "$warm_preload"
    printf 'languages=%s\n' "$languages"
    printf 'variants=%s\n' "$variants"
    printf 'workers=%s\n' "$workers"
    printf 'repetitions=%s\n' "$repetitions"
    printf 'estimated_bitmap_peak_bytes=%s\n' "$(estimate_bitmap_peak_bytes)"
  } > "$metadata_file"
}

preflight_results_disk
preflight_bitmap_memory

progress_header

if [[ "$cache_mode" == "warm" && "$warm_preload" != "0" ]]; then
  run_capture "preloading input through the OS page cache" dd if="$input_file" of=/dev/null bs=64M status=none
  if (( capture_exit == 0 )); then
    progress_table_row "-" "preload" "-" "ok" "input read once"
  else
    progress_table_row "-" "preload" "-" "failed" "$(compact_error "$capture_output")"
    exit "$capture_exit"
  fi
fi

write_metadata

echo "timestamp,cache_mode,language,variant,workers,run,status,exit_code,file_bytes,unique,duration_ms,parse_collect_ms,merge_count_ms,throughput_gb_s,peak_rss_kib,minor_page_faults,major_page_faults,error" > "$output_csv"

total_rows=$(( $(count_words_in_string "$languages") * $(count_words_in_string "$variants") * $(count_words_in_string "$workers") * repetitions ))
row_index=0

for language in $languages; do
  binary="$repo_root/bin/ipdedup-$language"
  for variant in $variants; do
    ok_workers=""
    skipped_workers=""
    failed_workers=""
    variant_status="ok"
    variant_details=""

    for worker_count in $workers; do
      worker_status="ok"
      for run in $(seq 1 "$repetitions"); do
        row_index=$((row_index + 1))
        variant_peak="$(estimate_variant_worker_peak_bytes "$variant" "$worker_count")"
        available="$(mem_available_bytes)"
        if (( repetitions > 0 && variant_peak > 0 && available > 0 && variant_peak > available && allow_unsafe_memory != 1 )); then
          progress_live "$row_index" "$total_rows" "$language" "$variant" "$worker_count" "$run/$repetitions"
          worker_status="skipped"
          variant_details="unsafe bitmap workers skipped"
          append_csv_row \
            "$language" \
            "$variant" \
            "$worker_count" \
            "$run" \
            "skipped" \
            "0" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "estimated peak $(format_gib "$variant_peak") exceeds current MemAvailable $(format_gib "$available")"
          continue
        fi

        progress_live "$row_index" "$total_rows" "$language" "$variant" "$worker_count" "$run/$repetitions"
        if [[ "$cache_mode" == "cold" ]]; then
          run_capture "dropping page cache for ${language} ${variant} workers=${worker_count}" "$repo_root/scripts/drop_cache.sh"
          output="$capture_output"
          exit_code="$capture_exit"

          if (( exit_code != 0 )); then
            worker_status="failed"
            variant_status="failed"
            variant_details="drop_cache failed"
            append_csv_row \
              "$language" \
              "$variant" \
              "$worker_count" \
              "$run" \
              "failed" \
              "$exit_code" \
              "" \
              "" \
              "" \
              "" \
              "" \
              "" \
              "" \
              "" \
              "" \
              "drop_cache failed: $(compact_error "$output")"
            continue
          fi
        fi

        run_capture "running ${language} ${variant} workers=${worker_count} run=${run}/${repetitions}" "$binary" --variant "$variant" --workers "$worker_count" --file "$input_file"
        output="$capture_output"
        exit_code="$capture_exit"

        if (( exit_code != 0 )); then
          worker_status="failed"
          variant_status="failed"
          variant_details="benchmark command failed"
          append_csv_row \
            "$language" \
            "$variant" \
            "$worker_count" \
            "$run" \
            "failed" \
            "$exit_code" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "" \
            "$(compact_error "$output")"
          continue
        fi

        file_bytes="$(printf '%s\n' "$output" | awk -F= '$1 == "file_bytes" { print $2 }')"
        unique="$(printf '%s\n' "$output" | awk -F= '$1 == "unique" { print $2 }')"
        duration_ms="$(printf '%s\n' "$output" | awk -F= '$1 == "duration_ms" { print $2 }')"
        parse_collect_ms="$(printf '%s\n' "$output" | awk -F= '$1 == "parse_collect_ms" { print $2 }')"
        merge_count_ms="$(printf '%s\n' "$output" | awk -F= '$1 == "merge_count_ms" { print $2 }')"
        throughput_gb_s="$(printf '%s\n' "$output" | awk -F= '$1 == "throughput_gb_s" { print $2 }')"
        peak_rss_kib="$(printf '%s\n' "$output" | awk -F= '$1 == "peak_rss_kib" { print $2 }')"
        minor_page_faults="$(printf '%s\n' "$output" | awk -F= '$1 == "minor_page_faults" { print $2 }')"
        major_page_faults="$(printf '%s\n' "$output" | awk -F= '$1 == "major_page_faults" { print $2 }')"

        if [[ -z "$file_bytes" || -z "$unique" || -z "$duration_ms" || -z "$throughput_gb_s" ]]; then
          worker_status="failed"
          variant_status="failed"
          variant_details="missing output fields"
          append_csv_row \
            "$language" \
            "$variant" \
            "$worker_count" \
            "$run" \
            "failed" \
            "0" \
            "$file_bytes" \
            "$unique" \
            "$duration_ms" \
            "$parse_collect_ms" \
            "$merge_count_ms" \
            "$throughput_gb_s" \
            "$peak_rss_kib" \
            "$minor_page_faults" \
            "$major_page_faults" \
            "missing expected output fields: $(compact_error "$output")"
          continue
        fi

        append_csv_row \
          "$language" \
          "$variant" \
          "$worker_count" \
          "$run" \
          "ok" \
          "0" \
          "$file_bytes" \
          "$unique" \
          "$duration_ms" \
          "$parse_collect_ms" \
          "$merge_count_ms" \
          "$throughput_gb_s" \
          "$peak_rss_kib" \
          "$minor_page_faults" \
          "$major_page_faults" \
          ""
      done

      case "$worker_status" in
        ok)
          add_worker_to_var ok_workers "$worker_count"
          ;;
        skipped)
          add_worker_to_var skipped_workers "$worker_count"
          ;;
        failed)
          add_worker_to_var failed_workers "$worker_count"
          ;;
      esac
    done
    if [[ -n "$failed_workers" ]]; then
      variant_status="failed"
    fi
    progress_table_row "$language" "$variant" "$(worker_summary "$ok_workers" "$skipped_workers" "$failed_workers")" "$variant_status" "$variant_details"
  done
done

echo >&2
echo "$output_csv"
echo "$metadata_file"
