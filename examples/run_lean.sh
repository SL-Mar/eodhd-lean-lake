#!/usr/bin/env bash
# Run an example strategy on the official LEAN Docker image, offline, against data built by eodhd-lean-lake.
# Usage: examples/run_lean.sh [data folder] [algorithm file]
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
data="$(cd "${1:-$here/../data}" && pwd)"
algo="$(cd "$(dirname "${2:-$here/ParisBuyAndHold.py}")" && pwd)/$(basename "${2:-$here/ParisBuyAndHold.py}")"
name="$(basename "$algo" .py)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/data" "$work/algorithm" "$here/results"
image=quantconnect/lean:latest
cid="$(docker create "$image")"
docker cp "$cid:/Lean/Data/market-hours" "$work/data/" >/dev/null
docker cp "$cid:/Lean/Data/symbol-properties" "$work/data/" >/dev/null
docker rm "$cid" >/dev/null
cp -r "$data/equity" "$work/data/"
mkdir -p "$work/data/equity/usa/map_files"  # LEAN always opens the US map folder
cp "$algo" "$work/algorithm/"
(cd "$here/.." && python3 -m eodhd_lean_lake lean-config --market fr --lean-data "$work/data" >/dev/null)
sed -e "s/__NAME__/$name/g" "$here/lean-config.json" > "$work/config.json"
docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -v "$work:/LeanWork" -v "$here/results:/LeanWork/results" "$image" \
  --config /LeanWork/config.json > "$here/results/$name.log" 2>&1 || { echo "LEAN failed, see $here/results/$name.log"; exit 1; }
grep -E "STATISTICS:: (Start Equity|End Equity|Net Profit|Compounding Annual Return|Drawdown|Total Fees)" "$here/results/$name.log" | sed 's/.*STATISTICS:: /  /'
echo "Full log and results: $here/results/"
