#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export GOCACHE="${GOCACHE:-$repo_root/.cache/go-build}"

build_profile="${BUILD_PROFILE:-portable}"
go_build_flags="${GO_BUILD_FLAGS:--trimpath}"
goamd64="${GOAMD64:-v1}"

case "$build_profile" in
  portable)
    rustflags="${RUSTFLAGS:-}"
    if [[ "$goamd64" != "v1" ]]; then
      echo "error: portable profile requires GOAMD64=v1; use BUILD_PROFILE=native for machine-specific settings" >&2
      exit 2
    fi
    portable_rust_controls="${RUSTFLAGS:-} ${CARGO_ENCODED_RUSTFLAGS:-}"
    if [[ "$portable_rust_controls" == *target-cpu* || "$portable_rust_controls" == *target-feature* ]]; then
      echo "error: portable profile rejects Rust target-cpu/target-feature overrides; use BUILD_PROFILE=native" >&2
      exit 2
    fi
    ;;
  native)
    rustflags="${RUSTFLAGS:--C target-cpu=native}"
    ;;
  *)
    echo "error: BUILD_PROFILE must be portable or native: $build_profile" >&2
    exit 2
    ;;
esac

mkdir -p "$repo_root/bin"
rust_target_dir="$(mktemp -d)"
rust_build_log="$(mktemp)"
go_build_log="$(mktemp)"
rust_tmp="$(mktemp "$repo_root/bin/.ipdedup-rust.XXXXXX")"
go_tmp="$(mktemp "$repo_root/bin/.ipdedup-go.XXXXXX")"
manifest_tmp="$(mktemp "$repo_root/bin/.build.XXXXXX")"

cleanup() {
  rm -rf -- "$rust_target_dir"
  rm -f -- "$rust_build_log" "$go_build_log" "$rust_tmp" "$go_tmp" "$manifest_tmp"
}
trap cleanup EXIT

if ! (
  cd "$repo_root/implementations/rust/benchmark"
  CARGO_TARGET_DIR="$rust_target_dir" \
  CARGO_TERM_COLOR=never \
  RUSTFLAGS="$rustflags" \
  cargo build --release --locked --verbose
) >"$rust_build_log" 2>&1; then
  cat "$rust_build_log" >&2
  exit 1
fi
if [[ "$build_profile" == "portable" ]] && grep -Eq -- 'target-(cpu|feature)' "$rust_build_log"; then
  echo "error: portable profile resolved a Rust target-cpu/target-feature override; inspect Cargo configuration or use BUILD_PROFILE=native" >&2
  exit 2
fi
cp "$rust_target_dir/release/ipdedup-rust" "$rust_tmp"
chmod 0755 "$rust_tmp"

if ! (
  cd "$repo_root/implementations/go/benchmark"
  # shellcheck disable=SC2086 # GO_BUILD_FLAGS intentionally supports a flag list.
  GOAMD64="$goamd64" go build -x $go_build_flags -o "$go_tmp" .
) >"$go_build_log" 2>&1; then
  cat "$go_build_log" >&2
  exit 1
fi
chmod 0755 "$go_tmp"

mv "$rust_tmp" "$repo_root/bin/ipdedup-rust"
mv "$go_tmp" "$repo_root/bin/ipdedup-go"

python3 -c '
import json
import hashlib
import os
import subprocess
import sys
from datetime import datetime, timezone

(
    path,
    profile,
    go_flags,
    rust_flags,
    goamd64,
    rust_binary,
    go_binary,
    repo_root,
    rust_build_log,
    go_build_log,
) = sys.argv[1:]

def command(argv, allow_empty=False):
    try:
        completed = subprocess.run(
            argv,
            cwd=repo_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            check=False,
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    value = completed.stdout.strip()
    if value or allow_empty:
        return value
    return None

def version(argv):
    value = command(argv)
    return value.splitlines()[0] if value else "unavailable"

def go_env(name, empty_value="unavailable"):
    value = command(["go", "env", name], allow_empty=True)
    if value is None:
        return "unavailable"
    return value if value else empty_value

def binary_record(binary_path):
    digest = hashlib.sha256()
    with open(binary_path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return {
        "path": os.path.abspath(binary_path),
        "sha256": digest.hexdigest(),
        "size_bytes": os.path.getsize(binary_path),
    }

def resolved_build_log(path, tool):
    with open(path, "r", encoding="utf-8", errors="replace") as stream:
        raw_lines = stream.read().splitlines()
    if tool == "rust":
        invocations = [
            line.strip()
            for line in raw_lines
            if line.strip().startswith("Running `")
        ]
    else:
        invocations = [
            line.strip()
            for line in raw_lines
            if line.strip() and not line.strip().startswith("WORK=")
        ]
    normalized = "\n".join(invocations) + ("\n" if invocations else "")
    return {
        "status": "captured" if invocations else "unavailable",
        "sha256": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
        "invocations": invocations,
    }

git_commit = command(["git", "rev-parse", "HEAD"])
git_status = command(
    ["git", "status", "--porcelain=v1", "--untracked-files=all"],
    allow_empty=True,
)

value = {
    "status": "complete",
    "built_at_utc": datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z"),
    "profile": profile,
    "commands": [
        "RUSTFLAGS={} cargo build --release --locked --verbose".format(rust_flags),
        "GOAMD64={} go build -x {} -o <output> .".format(goamd64 or "<go default>", go_flags),
    ],
    "go": {
        "flags": go_flags,
        "resolved_build_log": resolved_build_log(go_build_log, "go"),
        "goamd64": goamd64,
        "goos": go_env("GOOS"),
        "goarch": go_env("GOARCH"),
        "cgo_enabled": go_env("CGO_ENABLED"),
        "goexperiment": go_env("GOEXPERIMENT", "<default>"),
        "effective_goflags": go_env("GOFLAGS", "<default>"),
        "environment_goflags": os.environ.get("GOFLAGS", "<unset>"),
        "gotoolchain": go_env("GOTOOLCHAIN", "<default>"),
        "cc": go_env("CC"),
        "cxx": go_env("CXX"),
    },
    "rust": {
        "cargo_profile": "release",
        "flags": rust_flags,
        "resolved_build_log": resolved_build_log(rust_build_log, "rust"),
        "environment": {
            name: os.environ.get(name) or "<unset>"
            for name in (
                "CARGO_BUILD_TARGET",
                "CARGO_ENCODED_RUSTFLAGS",
                "CARGO_INCREMENTAL",
                "CARGO_PROFILE_RELEASE_CODEGEN_UNITS",
                "CARGO_PROFILE_RELEASE_DEBUG",
                "CARGO_PROFILE_RELEASE_LTO",
                "CARGO_PROFILE_RELEASE_OPT_LEVEL",
                "CARGO_PROFILE_RELEASE_PANIC",
                "CARGO_PROFILE_RELEASE_STRIP",
                "RUSTC_WRAPPER",
            )
        },
    },
    "git": {
        "commit_sha": git_commit or "unavailable",
        "dirty": bool(git_status) if git_status is not None else None,
        "status_porcelain": git_status if git_status is not None else "unavailable",
    },
    "toolchains": {
        "go": version(["go", "version"]),
        "rustc": version(["rustc", "--version", "--verbose"]),
        "cargo": version(["cargo", "--version"]),
        "cc": version(["cc", "--version"]),
    },
    "binaries": {
        "go": binary_record(go_binary),
        "rust": binary_record(rust_binary),
    },
}
with open(path, "w", encoding="utf-8") as stream:
    json.dump(value, stream, indent=2, sort_keys=True)
    stream.write("\n")
' "$manifest_tmp" "$build_profile" "$go_build_flags" "$rustflags" "$goamd64" \
  "$repo_root/bin/ipdedup-rust" "$repo_root/bin/ipdedup-go" "$repo_root" \
  "$rust_build_log" "$go_build_log"
mv "$manifest_tmp" "$repo_root/bin/build.json"

echo "built profile=$build_profile $repo_root/bin/ipdedup-rust"
echo "built profile=$build_profile $repo_root/bin/ipdedup-go"
