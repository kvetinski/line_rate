#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tier="${1:-${CHECK_TIER:-development}}"
check_path="${CHECK_PATH:-$repo_root}"
check_bitmap="${CHECK_BITMAP:-0}"
check_bitmap_workers="${CHECK_BITMAP_WORKERS:-32}"

case "$tier" in
  smoke)
    required_disk_gib="${CHECK_DISK_GIB:-2}"
    ;;
  development)
    required_disk_gib="${CHECK_DISK_GIB:-2}"
    ;;
  stable)
    required_disk_gib="${CHECK_DISK_GIB:-15}"
    ;;
  highcard)
    required_disk_gib="${CHECK_DISK_GIB:-15}"
    ;;
  published)
    required_disk_gib="${CHECK_DISK_GIB:-120}"
    ;;
  custom)
    required_disk_gib="${CHECK_DISK_GIB:?CHECK_DISK_GIB is required for CHECK_TIER=custom}"
    ;;
  *)
    echo "error: unknown CHECK_TIER=$tier" >&2
    echo "valid tiers: smoke development stable highcard published custom" >&2
    exit 2
    ;;
esac

if ! [[ "$required_disk_gib" =~ ^[0-9]+$ ]]; then
  echo "error: CHECK_DISK_GIB must be an integer GiB value: $required_disk_gib" >&2
  exit 2
fi
if ! [[ "$check_bitmap_workers" =~ ^[1-9][0-9]*$ ]]; then
  echo "error: CHECK_BITMAP_WORKERS must be a positive integer: $check_bitmap_workers" >&2
  exit 2
fi

status=ok

mark_fail() {
  status=failed
}

version_of() {
  local name="$1"
  if command -v "$name" >/dev/null 2>&1; then
    case "$name" in
      go)
        go version 2>/dev/null | head -n 1
        ;;
      python3)
        python3 --version 2>&1 | head -n 1
        ;;
      awk)
        awk --version 2>/dev/null | head -n 1 || printf 'available'
        ;;
      df)
        df --version 2>/dev/null | head -n 1 || printf 'available'
        ;;
      *)
        "$name" --version 2>/dev/null | head -n 1 || printf 'available'
        ;;
    esac
  else
    printf 'missing'
  fi
}

available_disk_gib() {
  if command -v df >/dev/null 2>&1; then
    df -Pk "$check_path" | awk 'NR == 2 { printf "%d", $4 / 1024 / 1024 }'
  else
    printf '0'
  fi
}

mem_value_kib() {
  local key="$1"
  if [[ -r /proc/meminfo ]]; then
    awk -v key="$key" '$1 == key ":" { print $2; exit }' /proc/meminfo
  else
    printf '0'
  fi
}

format_gib_from_kib() {
  awk -v kib="$1" 'BEGIN { printf "%.1f", kib / 1024 / 1024 }'
}

format_gib_from_bytes() {
  awk -v bytes="$1" 'BEGIN { printf "%.1f", bytes / 1024 / 1024 / 1024 }'
}

print_row() {
  printf '%-24s %-10s %s\n' "$1" "$2" "$3"
}

echo "Machine preflight"
echo "tier: $tier"
if [[ "$tier" == "published" ]]; then
  echo "note: this tier is a capacity preflight only; make publish-run enforces evidence quality"
fi
echo
print_row "Check" "Status" "Details"
print_row "------------------------" "----------" "------------------------------"

os_name="$(uname -s 2>/dev/null || printf 'unknown')"
if [[ "$os_name" == "Linux" ]]; then
  print_row "os" "ok" "$(uname -a)"
else
  mark_fail
  print_row "os" "failed" "Linux required for benchmark automation; found $os_name"
fi

for tool in make bash go cargo rustc python3 awk df; do
  if command -v "$tool" >/dev/null 2>&1; then
    tool_status="ok"
  else
    tool_status="missing"
    mark_fail
  fi
  print_row "$tool" "$tool_status" "$(version_of "$tool")"
done

disk_available_gib="$(available_disk_gib)"
if (( disk_available_gib >= required_disk_gib )); then
  print_row "disk free" "ok" "${disk_available_gib} GiB available at $check_path; need ${required_disk_gib} GiB"
else
  mark_fail
  print_row "disk free" "failed" "${disk_available_gib} GiB available at $check_path; need ${required_disk_gib} GiB"
fi

mem_total_kib="$(mem_value_kib MemTotal)"
mem_available_kib="$(mem_value_kib MemAvailable)"
if (( mem_total_kib > 0 )); then
  print_row "memory total" "ok" "$(format_gib_from_kib "$mem_total_kib") GiB"
else
  print_row "memory total" "warn" "not available"
fi
if (( mem_available_kib > 0 )); then
  print_row "memory available" "ok" "$(format_gib_from_kib "$mem_available_kib") GiB"
else
  print_row "memory available" "warn" "not available"
fi

bitmap_peak_bytes=$(((check_bitmap_workers + 1) * 512 * 1024 * 1024))
bitmap_peak_kib=$((bitmap_peak_bytes / 1024))
bitmap_detail="local-bitmap at ${check_bitmap_workers} workers would need about $(format_gib_from_bytes "$bitmap_peak_bytes") GiB peak"
if [[ "$check_bitmap" == "1" ]]; then
  if (( mem_available_kib > 0 && bitmap_peak_kib > mem_available_kib )); then
    mark_fail
    print_row "bitmap estimate" "failed" "strict check: $bitmap_detail"
  else
    print_row "bitmap estimate" "ok" "strict check: $bitmap_detail"
  fi
else
  print_row "bitmap estimate" "info" "estimate only: $bitmap_detail; evidence runs reject unsafe requested rows"
fi

for chart_csv in \
  "$repo_root/results/curated/lowcard_1gib_local_hashset.csv" \
  "$repo_root/results/curated/lowcard_10gib_local_hashset.csv" \
  "$repo_root/results/curated/lowcard_100gib_local_hashset.csv" \
  "$repo_root/results/curated/highcard_1gib_variants.csv"; do
  if [[ -f "$chart_csv" ]]; then
    print_row "chart input" "ok" "${chart_csv#"$repo_root"/}"
  else
    mark_fail
    print_row "chart input" "failed" "${chart_csv#"$repo_root"/}"
  fi
done

echo
if [[ "$status" == "ok" ]]; then
  echo "status=ok"
else
  echo "status=failed"
  exit 1
fi
