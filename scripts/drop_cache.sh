#!/usr/bin/env bash
set -euo pipefail

die() {
  echo "error: $*" >&2
  exit 1
}

if [[ "$(uname -s)" != "Linux" ]]; then
  die "drop_cache.sh requires Linux /proc/sys/vm/drop_caches; current OS is $(uname -s)"
fi

drop_caches_path="/proc/sys/vm/drop_caches"

if [[ ! -e "$drop_caches_path" ]]; then
  die "$drop_caches_path is missing; cold-cache runs require a Linux host with procfs mounted"
fi

if [[ "$(id -u)" -ne 0 && ! -w "$drop_caches_path" ]]; then
  if ! command -v sudo >/dev/null 2>&1; then
    die "dropping Linux page cache requires root or sudo, but sudo is not available on PATH"
  fi

  if [[ ! -t 0 ]] && ! sudo -n true >/dev/null 2>&1; then
    die "dropping Linux page cache requires sudo, but this non-interactive shell has no cached sudo credential; run sudo -v first or run as root"
  fi
fi

sync
if [[ "$(id -u)" -eq 0 ]]; then
  echo 3 > "$drop_caches_path"
elif [[ -w "$drop_caches_path" ]]; then
  echo 3 > "$drop_caches_path"
else
  echo 3 | sudo tee "$drop_caches_path" > /dev/null
fi
