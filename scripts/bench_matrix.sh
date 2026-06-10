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
timestamp="$(date -u +%Y_%m_%d_%H%M%S)"
output_csv="$repo_root/results/bench_${cache_mode}_${timestamp}.csv"

languages="${LANGUAGES:-rust go}"
variants="${VARIANTS:-atomic-bitmap local-bitmap local-hashset}"
workers="${WORKERS:-1 2 4 8 16 24 32}"
warm_preload="${WARM_PRELOAD:-1}"

case "$cache_mode" in
  warm|cold) ;;
  *)
    echo "cache mode must be warm or cold: $cache_mode" >&2
    exit 2
    ;;
esac

mkdir -p "$repo_root/results"

if [[ ! -f "$input_file" ]]; then
  echo "input file not found: $input_file" >&2
  exit 1
fi

if [[ ! -x "$repo_root/bin/ipdedup-rust" || ! -x "$repo_root/bin/ipdedup-go" ]]; then
  "$repo_root/scripts/build.sh"
fi

if [[ "$cache_mode" == "warm" && "$warm_preload" != "0" ]]; then
  dd if="$input_file" of=/dev/null bs=64M status=none
fi

echo "timestamp,cache_mode,language,variant,workers,run,file_bytes,unique,duration_ms,throughput_gb_s" > "$output_csv"

for language in $languages; do
  binary="$repo_root/bin/ipdedup-$language"
  for variant in $variants; do
    for worker_count in $workers; do
      for run in $(seq 1 "$repetitions"); do
        if [[ "$cache_mode" == "cold" ]]; then
          "$repo_root/scripts/drop_cache.sh"
        fi

        output="$("$binary" --variant "$variant" --workers "$worker_count" --file "$input_file")"
        file_bytes="$(printf '%s\n' "$output" | awk -F= '$1 == "file_bytes" { print $2 }')"
        unique="$(printf '%s\n' "$output" | awk -F= '$1 == "unique" { print $2 }')"
        duration_ms="$(printf '%s\n' "$output" | awk -F= '$1 == "duration_ms" { print $2 }')"
        throughput_gb_s="$(printf '%s\n' "$output" | awk -F= '$1 == "throughput_gb_s" { print $2 }')"

        printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n' \
          "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
          "$cache_mode" \
          "$language" \
          "$variant" \
          "$worker_count" \
          "$run" \
          "$file_bytes" \
          "$unique" \
          "$duration_ms" \
          "$throughput_gb_s" >> "$output_csv"
      done
    done
  done
done

echo "$output_csv"
