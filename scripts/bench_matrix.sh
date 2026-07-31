#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 3 ]]; then
  echo "usage: $0 <file> [measured-repetitions] [warm|preloaded|cold]" >&2
  exit 2
fi

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
input_file="$1"
repetitions="${2:-5}"
requested_cache_mode="${3:-${CACHE_MODE:-preloaded}}"

if [[ -z "${EXPECTED_UNIQUE:-}" ]]; then
  echo "error: EXPECTED_UNIQUE is required; the runner independently validates it" >&2
  exit 2
fi

case "$requested_cache_mode" in
  warm|preloaded)
    cache_mode="preloaded"
    ;;
  cold)
    cache_mode="cold"
    ;;
  *)
    echo "error: cache mode must be warm, preloaded, or cold: $requested_cache_mode" >&2
    exit 2
    ;;
esac

if ! [[ "$repetitions" =~ ^[1-9][0-9]*$ ]]; then
  echo "error: measured repetitions must be a positive integer: $repetitions" >&2
  exit 2
fi

read -r -a language_args <<<"${LANGUAGES:-rust go}"
read -r -a variant_args <<<"${VARIANTS:-local-hashset}"
read -r -a worker_args <<<"${WORKERS:-1 2 4 8 16}"

args=(
  "$repo_root/scripts/run_benchmarks.py"
  --dataset "$input_file"
  --expected-unique "$EXPECTED_UNIQUE"
  --languages "${language_args[@]}"
  --variants "${variant_args[@]}"
  --workers "${worker_args[@]}"
  --repetitions "$repetitions"
  --warmups "${WARMUP_RUNS:-1}"
  --minimum-publish-repetitions "${MIN_PUBLISH_REPS:-5}"
  --cache-mode "$cache_mode"
  --label "${RUN_LABEL:-benchmark}"
  --output-root "${RUN_OUTPUT_ROOT:-$repo_root/results/runs}"
  --dataset-size-gib "${DATA_SIZE_GB:-unavailable}"
  --dataset-requested-unique "${DATA_UNIQUE:-unavailable}"
  --dataset-seed "${DATA_SEED:-unavailable}"
  --dataset-distribution "${DATA_DISTRIBUTION:-unavailable}"
)

if [[ -n "${RUN_ID:-}" ]]; then
  args+=(--run-id "$RUN_ID")
fi
if [[ -n "${ORDER_SEED:-}" ]]; then
  args+=(--order-seed "$ORDER_SEED")
fi
if [[ "${ALLOW_UNSAFE_MEMORY:-0}" == "1" ]]; then
  args+=(--allow-unsafe-memory)
fi

exec python3 "${args[@]}"
