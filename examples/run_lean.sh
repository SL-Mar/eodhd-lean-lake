#!/usr/bin/env bash
# Run an example strategy on the official LEAN Docker image, offline, against data built by eodhd-lean-lake.
# Usage: examples/run_lean.sh [data folder] [algorithm file] [key=value parameters...]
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
cp "$algo" "$here/euronext.py" "$here/universe_file.py" "$work/algorithm/"
[ -d "$data/universes" ] && cp -r "$data/universes" "$work/data/"
(cd "$here/.." && python3 -m eodhd_lean_lake lean-config --market fr --lean-data "$work/data" >/dev/null)
shift $(( $# < 2 ? $# : 2 ))
params="$(python3 -c 'import json,sys; print(json.dumps(dict(a.split("=",1) for a in sys.argv[1:])))' "$@")"
tag="$(printf '%s' "$*" | tr -c 'A-Za-z0-9.-' '_')"
python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); n=sys.argv[2]; c["algorithm-type-name"]=n; c["algorithm-location"]=f"/LeanWork/algorithm/{n}.py"; c["parameters"]=json.loads(sys.argv[3]); c["object-store-root"]="/LeanWork/results/storage"; json.dump(c,open(sys.argv[4],"w"),indent=2)' \
  "$here/lean-config.json" "$name" "$params" "$work/config.json"
mkdir -p "$here/results/${name}${tag:+-$tag}"
docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -v "$work:/LeanWork" -v "$here/results/${name}${tag:+-$tag}:/LeanWork/results" "$image" \
  --config /LeanWork/config.json > "$here/results/${name}${tag:+-$tag}/run.log" 2>&1 || { echo "LEAN failed, see $here/results/${name}${tag:+-$tag}/run.log"; exit 1; }
grep -E "STATISTICS:: (Start Equity|End Equity|Net Profit|Compounding Annual Return|Drawdown|Total Fees)" "$here/results/${name}${tag:+-$tag}/run.log" | sed 's/.*STATISTICS:: /  /'
echo "Results: $here/results/${name}${tag:+-$tag}/"
