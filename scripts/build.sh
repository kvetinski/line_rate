#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export GOCACHE="${GOCACHE:-$repo_root/.cache/go-build}"

mkdir -p "$repo_root/bin"

(
  cd "$repo_root/implementations/rust/benchmark"
  RUSTFLAGS="-C target-cpu=native" cargo build --release
)
cp "$repo_root/implementations/rust/benchmark/target/release/ipdedup-rust" "$repo_root/bin/ipdedup-rust"

(
  cd "$repo_root/implementations/go/benchmark"
  go build -o "$repo_root/bin/ipdedup-go" .
)

echo "built $repo_root/bin/ipdedup-rust"
echo "built $repo_root/bin/ipdedup-go"
