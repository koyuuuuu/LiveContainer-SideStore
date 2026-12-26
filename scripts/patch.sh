#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
source "$root/versions.env"
sign=$1
test "$(git -C "$sign" rev-parse HEAD)" = "$SIGN_SHA"
test -z "$(git -C "$sign" status --porcelain)"
for file in "$root"/patches/*.patch; do
  git -C "$sign" apply --index --check "$file"
  git -C "$sign" apply --index "$file"
done
git -C "$sign" diff --cached --check
test "$(git -C "$sign" write-tree)" = "$PATCHED_TREE"
