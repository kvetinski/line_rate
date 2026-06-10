#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "drop_cache.sh only supports Linux /proc/sys/vm/drop_caches" >&2
  exit 1
fi

if [[ ! -w /proc/sys/vm/drop_caches && "$(id -u)" -ne 0 ]]; then
  echo "dropping Linux page cache requires sudo/root" >&2
fi

sync
if [[ "$(id -u)" -eq 0 ]]; then
  echo 3 > /proc/sys/vm/drop_caches
else
  echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null
fi
