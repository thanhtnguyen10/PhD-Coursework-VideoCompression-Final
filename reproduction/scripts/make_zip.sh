#!/usr/bin/env bash
# Build the group submission zip with no extra folder layer:
#   bash scripts/make_zip.sh <groupID>        -> ../<groupID>_final.zip
# Includes README, scripts, configs, results (without the DCVC-UF sweep/ablation bit-streams) and the
# anchor logs/bit-streams. Built codecs, the DCVC clone and the conda env are not included.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
GID=${1:?usage: bash scripts/make_zip.sh <groupID>}
OUT=${OUT:-$(dirname "$ROOT")/${GID}_final.zip}
cd "$ROOT"
rm -f -- "$OUT"
zip -r -X -q "$OUT" README.md scripts configs results anchors/logs anchors/bitstreams \
    -x '*/__pycache__/*' '*.pyc' 'results/dcvc_uf/sweep/bitstreams/*' 'results/dcvc_uf/ablation_*/bitstreams/*' 'scripts/bd_extended.py'
unzip -l "$OUT" | tail -n 1
echo "wrote $OUT"
