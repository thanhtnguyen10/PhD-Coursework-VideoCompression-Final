#!/usr/bin/env bash
# HEVC (HM-18.0) and VVC (VTM-24.0) Low-Delay B anchors for TestSeq1~3.
#
#   SEQ_DIR="/path/to/Test Sequences" bash scripts/encode_anchors.sh            # QP 37 (required)
#   QPS="22 27 32 37" SEQ_DIR=... bash scripts/encode_anchors.sh               # all four QPs
#   CODECS="HM" QPS=32 SEQS=TestSeq3 SEQ_DIR=... bash scripts/encode_anchors.sh  # one point
#
# Command line is the TA's (hm_commands.sh / VTM_README.md): unmodified LDB cfg + per-sequence
# cfg, QP set with -q, no reconstruction written (-o ""; the bitstream is identical either way).
# Encodes run in parallel (PARALLEL, default = number of jobs). Results:
#   anchors/bitstreams/<Seq>_<HM|VTM>_LDB_QP<qp>.bin
#   anchors/logs/<Seq>_<HM|VTM>_LDB_QP<qp>.log   (summary line "a": kbps, Y/U/V/YUV-PSNR)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BIN=${BIN:-$ROOT/codecs/bin}
SEQ_DIR=${SEQ_DIR:-$ROOT/sequences}
OUT=${OUT:-$ROOT/anchors}
QPS=${QPS:-37}
SEQS=${SEQS:-"TestSeq1 TestSeq2 TestSeq3"}
CODECS=${CODECS:-"HM VTM"}

for s in $SEQS; do [ -f "$SEQ_DIR/$s.yuv" ] || { echo "ERROR: $SEQ_DIR/$s.yuv not found (set SEQ_DIR)" >&2; exit 1; }; done
[ -x "$BIN/TAppEncoder" ] && [ -x "$BIN/EncoderApp" ] || { echo "ERROR: run scripts/build_codecs.sh first" >&2; exit 1; }
mkdir -p "$OUT/bitstreams" "$OUT/logs"

jobs_list=()
for codec in $CODECS; do for s in $SEQS; do for qp in $QPS; do jobs_list+=("$codec $s $qp"); done; done; done
PARALLEL=${PARALLEL:-${#jobs_list[@]}}

encode_one() {
  local codec=$1 s=$2 qp=$3 tag enc cfg
  tag=${s}_${codec}_LDB_QP${qp}
  if [ "$codec" = HM ]; then enc=$BIN/TAppEncoder; cfg=$ROOT/configs/HM/encoder_lowdelay_main10.cfg
  else enc=$BIN/EncoderApp; cfg=$ROOT/configs/VTM/encoder_lowdelay_vtm.cfg; fi
  "$enc" -c "$cfg" -c "$ROOT/configs/$codec/$s.cfg" -i "$SEQ_DIR/$s.yuv" -q "$qp" \
         -b "$OUT/bitstreams/$tag.bin" -o "" > "$OUT/logs/$tag.log" 2>&1 \
    || { echo "ERROR: $tag failed, see $OUT/logs/$tag.log" >&2; return 1; }
  awk -v t="$tag" '$2 == "a" && $1 ~ /^[0-9]+$/ {printf "%-26s %6s frames %12s kbps  Y-PSNR %s dB\n", t, $1, $3, $4; exit}' "$OUT/logs/$tag.log"
}
export -f encode_one
export ROOT BIN SEQ_DIR OUT

echo "[anchors] ${#jobs_list[@]} encodes, $PARALLEL in parallel -> $OUT"
printf '%s\n' "${jobs_list[@]}" | xargs -P "$PARALLEL" -L 1 bash -c 'encode_one "$0" "$1" "$2"'
