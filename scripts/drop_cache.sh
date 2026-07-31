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

if [[ ! -w "$drop_caches_path" ]]; then
  die "current process cannot write $drop_caches_path; invoke this script only after an administrator grants write access (no privilege escalation is attempted)"
fi

sync
printf '3\n' > "$drop_caches_path"
