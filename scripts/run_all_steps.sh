#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: $0 <file> [workers]" >&2
  exit 2
fi

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export GOCACHE="${GOCACHE:-$repo_root/.cache/go-build}"
input_file="$1"
workers="${2:-1}"

if [[ ! -f "$input_file" ]]; then
  echo "input file not found: $input_file" >&2
  exit 1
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

for language in rust go; do
  for step in "${steps[@]}"; do
    step_dir="$repo_root/implementations/$language/$step"
    echo "== $language/$step =="

    case "$step" in
      step05-*|step06-*|step07-*)
        if [[ "$language" == "rust" ]]; then
          (cd "$step_dir" && cargo run --release -- --file "$input_file" --workers "$workers")
        else
          (cd "$step_dir" && go run . --file "$input_file" --workers "$workers")
        fi
        ;;
      *)
        if [[ "$language" == "rust" ]]; then
          (cd "$step_dir" && cargo run --release -- --file "$input_file")
        else
          (cd "$step_dir" && go run . --file "$input_file")
        fi
        ;;
    esac
  done
done
