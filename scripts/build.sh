#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

mkdir -p "$repo_root/bin"

(
  cd "$repo_root/rust"
  RUSTFLAGS="-C target-cpu=native" cargo build --release
)
cp "$repo_root/rust/target/release/ipdedup-rust" "$repo_root/bin/ipdedup-rust"

(
  cd "$repo_root/go"
  go build -o "$repo_root/bin/ipdedup-go" .
)

echo "built $repo_root/bin/ipdedup-rust"
echo "built $repo_root/bin/ipdedup-go"

