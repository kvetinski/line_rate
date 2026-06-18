#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
perf_event_list="cycles,instructions,cache-misses,branch-misses,page-faults,context-switches"

die() {
  echo "error: $*" >&2
  exit 1
}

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

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if [[ "$(uname -s)" != "Linux" ]]; then
  die "perf_stat.sh requires Linux perf_events; current OS is $(uname -s)"
fi

if ! command -v perf >/dev/null 2>&1; then
  echo "error: perf is not available on PATH." >&2
  echo "Install the Linux perf package for this kernel, or skip perf counter collection on this machine." >&2
  exit 127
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

if ! perf stat -e "$perf_event_list" -- true >/dev/null 2>&1; then
  echo "error: perf is installed but cannot run a basic counter probe." >&2
  echo "Check perf_event permissions, kernel perf package compatibility, or /proc/sys/kernel/perf_event_paranoid." >&2
  exit 1
fi

exec perf stat -d -e "$perf_event_list" "${command_to_run[@]}"
