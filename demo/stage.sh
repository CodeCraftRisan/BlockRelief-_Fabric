#!/bin/sh
# Run from the repository root. Stage only the contract, demo and map.
set -eu
out=${1:?Specify a new build directory}
test ! -e "$out" || { echo "Use a new directory" >&2; exit 1; }
mkdir -p "$out/web"
cp chaincode/blockrelief/go.mod chaincode/blockrelief/go.sum "$out/"
# Leave the original Fabric deployment entry point intact in the thesis tree.
sed 's/^func main() {/func peerMain() {/' chaincode/blockrelief/blockrelief_v2.go > "$out/contract.go"
cp demo/*.go "$out/"
cp demo/web/* "$out/web/"
cp frontend/bangladesh-boundary.geojson "$out/web/bangladesh.json"
