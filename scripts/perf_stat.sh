#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

usage() {
  cat >&2 <<'USAGE'
usage:
  perf_stat.sh --language rust|go --variant <variant> --workers <N> --file <path>
  perf_stat.sh -- <command> [args...]

examples:
  scripts/perf_stat.sh --language rust --variant local-hashset --workers 2 --file ./data/ips_1gb.txt
  scripts/perf_stat.sh -- ./bin/ipdedup-go --variant local-hashset --workers 2 --file ./data/ips_1gb.txt
USAGE
}

if ! command -v perf >/dev/null 2>&1; then
  perf_available=0
else
  perf_available=1
fi

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if [[ "$perf_available" == "0" ]]; then
  echo "perf is not available on PATH" >&2
  exit 1
fi

if [[ $# -gt 0 && "$1" == "--" ]]; then
  shift
  if [[ $# -eq 0 ]]; then
    usage
    exit 2
  fi
  command_to_run=("$@")
else
  language=""
  variant=""
  workers=""
  input_file=""

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --language)
        language="${2:-}"
        shift 2
        ;;
      --variant)
        variant="${2:-}"
        shift 2
        ;;
      --workers)
        workers="${2:-}"
        shift 2
        ;;
      --file)
        input_file="${2:-}"
        shift 2
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        echo "unknown argument: $1" >&2
        usage
        exit 2
        ;;
    esac
  done

  if [[ -z "$language" || -z "$variant" || -z "$workers" || -z "$input_file" ]]; then
    usage
    exit 2
  fi
  if [[ "$language" != "rust" && "$language" != "go" ]]; then
    echo "--language must be rust or go" >&2
    exit 2
  fi
  if [[ ! -f "$input_file" ]]; then
    echo "input file not found: $input_file" >&2
    exit 1
  fi

  binary="$repo_root/bin/ipdedup-$language"
  if [[ ! -x "$binary" ]]; then
    "$repo_root/scripts/build.sh"
  fi

  command_to_run=("$binary" --variant "$variant" --workers "$workers" --file "$input_file")
fi

exec perf stat -d \
  -e cycles,instructions,cache-misses,branch-misses,page-faults,context-switches \
  "${command_to_run[@]}"
