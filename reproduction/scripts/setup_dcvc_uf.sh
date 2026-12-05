#!/usr/bin/env bash
# Set up DCVC-UF exactly as used for our results (Linux, NVIDIA GPU).
#
#   bash scripts/setup_dcvc_uf.sh          # clone DCVC + CUTLASS, create conda env "dcvc_uf", build both extensions
#   ENV_NAME=myenv GPU=0 bash scripts/setup_dcvc_uf.sh
#
# Official instructions (DCVC README): Python 3.12, PyTorch 2.9.1 + CUDA 13.0, CUTLASS v4.4.1,
#   cd src/cpp && pip install --no-build-isolation .
#   cd src/layers/extensions/inference && pip install --no-build-isolation .
# Our machine needed two build-only workarounds (no model / codec code is changed):
#   * recent glibc (2.43 here) declares rsqrt(); CUDA < 13.2 headers then fail ("exception specification is
#     incompatible ... rsqrt"). NVIDIA fixed this in CUDA 13.2, so the CUDA extension is compiled with the
#     conda-forge CUDA 13.2 toolkit (runtime stays PyTorch's CUDA 13.0, minor-version compatible).
#   * conda-forge Python's pyconfig.h re-defines _POSIX_C_SOURCE vs. new glibc; the rANS extension is
#     built with -Werror, so warnings are silenced with CPPFLAGS=-w.
# The checkpoints must be downloaded by hand (OneDrive link in the DCVC README) into DCVC/checkpoints/.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
DCVC_DIR=${DCVC_DIR:-$ROOT/DCVC}
DCVC_COMMIT=cbdae87a5445114cdc7f48816da63ea80bdeac40
CUTLASS_TAG=v4.4.1
ENV_NAME=${ENV_NAME:-dcvc_uf}
GPU=${GPU:-0}
CONDA=${CONDA:-conda}

# 1. code
if [ ! -d "$DCVC_DIR/.git" ]; then git clone https://github.com/microsoft/DCVC.git "$DCVC_DIR"; fi
git -C "$DCVC_DIR" checkout -q "$DCVC_COMMIT"
if [ ! -d "$DCVC_DIR/third_party/cutlass/.git" ]; then
  git -c advice.detachedHead=false clone -q --depth 1 --branch "$CUTLASS_TAG" \
      https://github.com/NVIDIA/cutlass "$DCVC_DIR/third_party/cutlass"
fi
echo "[setup] DCVC $(git -C "$DCVC_DIR" rev-parse HEAD), CUTLASS $CUTLASS_TAG"

# 2. environment: Python 3.12 + CUDA 13.2 compiler toolkit (conda-forge) + PyTorch 2.9.1/cu130 (pip)
if ! "$CONDA" env list | awk '{print $1}' | grep -qx "$ENV_NAME"; then
  "$CONDA" create -y -n "$ENV_NAME" -c conda-forge --override-channels python=3.12 "cuda-version=13.2" \
      cuda-nvcc cuda-cudart-dev cuda-libraries-dev cuda-cccl cuda-nvrtc-dev cuda-profiler-api
fi
PREFIX=$("$CONDA" run -n "$ENV_NAME" python -c 'import sys; print(sys.prefix)')
PY=$PREFIX/bin/python
"$PY" -m pip install "torch==2.9.1" --index-url https://download.pytorch.org/whl/cu130
"$PY" -m pip install -r "$DCVC_DIR/requirements.txt" bjontegaard

# CUDA_HOME with the usual bin/include/lib64 layout (conda-forge keeps headers under targets/)
mkdir -p "$PREFIX/cuda_home"
ln -sfn "$PREFIX/bin" "$PREFIX/cuda_home/bin"
ln -sfn "$PREFIX/targets/x86_64-linux/include" "$PREFIX/cuda_home/include"
ln -sfn "$PREFIX/targets/x86_64-linux/lib" "$PREFIX/cuda_home/lib64"
if command -v gcc-13 >/dev/null; then export CC=gcc-13 CXX=g++-13; fi   # a GCC that nvcc supports

# 3. extensions (the CUDA one is compiled for the GPU that is visible: -arch=native)
(cd "$DCVC_DIR/src/cpp" && CPPFLAGS=-w CXXFLAGS=-w "$PY" -m pip install --no-build-isolation .)
(cd "$DCVC_DIR/src/layers/extensions/inference" && rm -rf build && \
  CUDA_HOME="$PREFIX/cuda_home" PATH="$PREFIX/bin:$PATH" CUDA_VISIBLE_DEVICES=$GPU \
  "$PY" -m pip install --no-build-isolation .)
CUDA_VISIBLE_DEVICES=$GPU "$PY" -c "import torch, MLCodec_extensions_cpp, inference_extensions_cuda; \
print('[setup] extensions OK, torch', torch.__version__, torch.cuda.get_device_name(0))"

# 4. checkpoints
for f in cvpr2026_image cvpr2026_video_ld cvpr2026_video_hts cvpr2026_video_htl; do
  if [ -f "$DCVC_DIR/checkpoints/$f.pth.tar" ]; then sha256sum "$DCVC_DIR/checkpoints/$f.pth.tar"
  else echo "[setup] MISSING $DCVC_DIR/checkpoints/$f.pth.tar  (download from the OneDrive link in the DCVC README)"; fi
done
echo "[setup] done. Python: $PY"
