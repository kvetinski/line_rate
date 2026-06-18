#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

print_row() {
  printf '%-22s %-10s %s\n' "$1" "$2" "$3"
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

echo "Verification"
echo
"$repo_root/scripts/check_machine.sh" "${CHECK_TIER:-development}"

echo
print_row "Step" "Status" "Details"
print_row "----------------------" "----------" "------------------------------"
run_quiet "tests" make --no-print-directory -C "$repo_root" test
run_quiet "charts" make --no-print-directory -C "$repo_root" reproduce-charts

echo
echo "status=ok"
