# Final Project — DCVC-UF (Ultra-Fast Neural Video Compression) vs. HEVC and VVC

Group 5 · Category B (fully learned video coding)

This package reproduces our experimental evaluation: the selected neural codec, DCVC-UF, is run at four
bitrates on the three TA test sequences and compared with HEVC (HM-18.0) and VVC (VTM-24.0) in the
Low-Delay B (LDB) configuration, using RD curves and PCHIP BD-rate.

## 1. Selected paper and code

| Item | Value |
|---|---|
| Paper | J. Li, W. Xie, Z. Jia, B. Li, Z. Guo, X. Zhang, Y. Lu, *Ultra-Fast Neural Video Compression*, CVPR 2026, arXiv:2606.04410 |
| Repository | https://github.com/microsoft/DCVC |
| Version used | commit `cbdae87a5445114cdc7f48816da63ea80bdeac40` (2026-08-23), DCVC-UF release; **no source file modified** |
| Checkpoints | official OneDrive folder from the repository README: https://1drv.ms/f/c/2866592d5c55df8c/IgAalzb_985lQ79GkXyW2P5OASPpZHHcrcGWEVQxO-mQCVg?e=qyvMN6 |
| Checkpoint files | `cvpr2026_image.pth.tar`, `cvpr2026_video_ld.pth.tar`, `cvpr2026_video_hts.pth.tar`, `cvpr2026_video_htl.pth.tar` (SHA-256 in section 7) |
| Third-party | CUTLASS `v4.4.1` (commit `4370102f9dacab813282e1d67722fceb0b90a019`), as required by the DCVC README |
| Anchors | HM-18.0 (commit `fb4486d5ab5d0cd3b6a71659c7d5eb4509f2a4ce`), VTM-24.0 (commit `ca331de230f27e0489df9d2fa6c006e2dcd2ed89`): the versions of the TA reference data |

## 2. Contents of this zip

```
README.md
scripts/
  build_codecs.sh      build HM-18.0 and VTM-24.0 (official tags, CMake Release)
  encode_anchors.sh    HM/VTM LDB encodes (default QP 37; QPS="22 27 32 37" for all four)
  setup_dcvc_uf.sh     clone DCVC + CUTLASS, create the conda env, build both DCVC extensions
  run_dcvc_uf.py       run DCVC-UF with the official, unmodified test_video.py
  analyze_rd.py        RD data table, BD-rate (PCHIP) and RD curves
  bd_sensitivity.py    extra: BD-rate vs. choice of rate points and interpolation method
  analyze_frames.py    extra: per-frame bits and Y-PSNR (HM/VTM logs vs. DCVC-UF)
  psnr_8bit_check.py   extra: PSNR of real 8-bit decoded files vs. the reported PSNR
  decode_check.py      extra: re-decode DCVC-UF bit-streams; float / 8-bit / writer PSNR
  bd_extended.py       extra: BD-rate with anchors extended to QP 42/47 (needs anchors_extra/)
  make_zip.sh          builds this zip
configs/
  HM/                  encoder_lowdelay_main10.cfg (official, unmodified) + TestSeq1~3.cfg (TA)
  VTM/                 encoder_lowdelay_vtm.cfg (official, unmodified) + TestSeq1~3.cfg (TA)
  DCVC-UF/             testseq_yuv420.json (test config), selected_qps.json (the 4 rate points),
                       checkpoints.sha256, environment.txt (pip freeze of the dcvc_uf env)
anchors/logs/          our HM/VTM encoder logs (QP 37, plus QP 32 re-encodes used for validation)
anchors/bitstreams/    the corresponding HM/VTM bitstreams
results/
  ta_reference_rd_data.csv   TA reference data (QP 22/27/32)
  rd_points.csv              all RD points used in the slides (raw data, Part III)
  bd_rate.csv                BD-rate table (bjontegaard PCHIP + independent SciPy check, PSNR overlap)
  anchor_validation.csv      our QP 32 re-encodes vs. the TA reference data
  bd_sensitivity.csv, frame_stats.csv, psnr_8bit_check.csv, decode_check.csv   extra analyses
  dcvc_uf/ablation_*/        settings ablation (skip threshold 0, reset interval 32)
  dcvc_uf/selected/          DCVC-UF test_video.py outputs and bit-streams for the selected points
  dcvc_uf/sweep/*.json       DCVC-UF qp sweep used to choose the points
  dcvc_uf/logs/              console logs of the DCVC-UF runs (incl. per-call coding time)
  figs/                      RD curves (RD_*, slide_RD_*) and per-frame plots (frames_*)
```

## 3. Requirements

* Linux x86-64; `git`, `cmake` ≥ 3.10, a C++ compiler (we used g++ 13.4), `conda`.
* An NVIDIA GPU with a CUDA 13 driver (≥ 580) for DCVC-UF. We used an RTX 3090 (driver 580.178).
* Disk: about 15 GB (conda env, codecs); the test sequences are not included (use the TA files).

## 4. Reproduce the experiments

All commands are run from the root of this zip. Set the folder holding the TA sequences once:

```bash
export SEQ_DIR="/path/to/Test Sequences"     # TestSeq1.yuv, TestSeq2.yuv, TestSeq3.yuv (TA release)
(cd "$SEQ_DIR" && sha256sum -c SHA256SUMS)    # optional: check the files
```

### Step 1 — HEVC and VVC anchors (CPU)

```bash
bash scripts/build_codecs.sh                  # -> codecs/bin/TAppEncoder, EncoderApp (about 3 min)
bash scripts/encode_anchors.sh                # QP 37 for 3 sequences x 2 codecs, in parallel
QPS=32 bash scripts/encode_anchors.sh         # optional: re-encode QP 32 to check against the TA data
```

The QP 22/27/32 points of the RD curves are the TA reference data (`results/ta_reference_rd_data.csv`);
QP 37 is encoded with exactly the same encoders and configuration files. Encoding time (one CPU thread
per encode, all six encodes in parallel): on our Xeon E5-2650 v4, HM took 27–38 min and VTM 46 min–3.1 h
per sequence at QP 37 (VTM on TestSeq2 is the slowest); the optional QP 32 re-encodes take longer
(up to 5.4 h).

### Step 2 — DCVC-UF environment (GPU)

```bash
bash scripts/setup_dcvc_uf.sh                 # about 6 min; creates conda env "dcvc_uf" and ./DCVC
```

Then download the four checkpoints from the OneDrive link in section 1 (a browser download; OneDrive
has no anonymous command-line download) into `./DCVC/checkpoints/`. The script prints their SHA-256.

Build notes (only needed on new Linux systems; the script already handles them, no DCVC code is changed):
* Recent glibc (2.43 on our server) declares `rsqrt()`, which breaks CUDA < 13.2 headers (“exception specification is
  incompatible … rsqrt”). NVIDIA fixed this in CUDA 13.2, so the CUDA extension is compiled with the
  conda-forge CUDA 13.2 compiler; PyTorch keeps its CUDA 13.0 runtime (minor-version compatible).
* conda-forge Python headers trigger a `_POSIX_C_SOURCE` redefinition warning with new glibc; the rANS
  extension is built with `-Werror`, so the setup passes `CPPFLAGS=-w`.

### Step 3 — run DCVC-UF

```bash
DCVC_PY=$(conda run -n dcvc_uf python -c 'import sys; print(sys.executable)')
$DCVC_PY scripts/run_dcvc_uf.py --seq_dir "$SEQ_DIR" --gpu 0                 # 4 points x 3 seqs x 3 models
$DCVC_PY scripts/run_dcvc_uf.py --seq_dir "$SEQ_DIR" --gpu 0 --mode sweep    # optional: qp sweep
```

Settings are those of the official README test command (`--skip_thres 0.15 --reset_interval 128`,
`qp_p = qp_i`), intra period −1 (only the first frame is intra, as in the LDB anchors), 120 frames, with
actual bit-stream writing and decoding. Models: **LD** (1-frame chunks, low delay: the fair comparison
with LDB) and **HT-S / HT-L** (8-frame chunks, delay-relaxed, shown for reference). Run time on an RTX 3090:
about 10 min for the 36 selected points, about 25 min per model for the sweep (most of it is PSNR on the CPU).

### Step 4 — tables and figures

```bash
$DCVC_PY scripts/analyze_rd.py                # results/rd_points.csv, bd_rate.csv, anchor_validation.csv, figs/
$DCVC_PY scripts/analyze_rd.py --select_qps   # only to redo the choice of rate points from the sweep
```

### Step 5 — optional checks used in our report

```bash
$DCVC_PY scripts/decode_check.py --seq_dir "$SEQ_DIR" --gpu 0      # re-decode bit-streams; float / 8-bit PSNR
$DCVC_PY scripts/psnr_8bit_check.py --seq_dir "$SEQ_DIR"           # HM/VTM PSNR of 8-bit decoded files
$DCVC_PY scripts/bd_sensitivity.py                                 # BD-rate vs. point choice / interpolation
$DCVC_PY scripts/analyze_frames.py                                 # per-frame bits and PSNR
# settings ablation (skip threshold / reset interval) at qp 42 and 63:
$DCVC_PY scripts/run_dcvc_uf.py --seq_dir "$SEQ_DIR" --mode custom --tag ablation_skip0 \
    --models ld htl --seqs TestSeq1 TestSeq2 --qps 42 63 --skip_thres 0
$DCVC_PY scripts/run_dcvc_uf.py --seq_dir "$SEQ_DIR" --mode custom --tag ablation_reset32 \
    --models ld htl --seqs TestSeq1 TestSeq2 --qps 42 63 --reset_interval 32
# supplementary: anchors extended to QP 42/47 (VTM on TestSeq2 takes hours), BD-rate over a wider range
QPS="42 47" OUT=anchors_extra bash scripts/encode_anchors.sh
$DCVC_PY scripts/bd_extended.py
```

## 5. Definitions

* **Bitrate (kbps)** = bits × fps / frames / 1000, with fps = 50, 50, 60. For HM/VTM it is the encoder
  summary line (`a`); for DCVC-UF it is computed from the written bit-stream (`bpp × 1280 × 720 × fps`).
* **Y-PSNR** = average of the per-frame luma PSNR over the 120 frames (HM/VTM summary line; DCVC-UF
  `ave_all_frame_psnr_y`).
* **BD-rate**: `bjontegaard.bd_rate(..., method="pchip")`, the tool recommended by the TAs, over the
  overlapping PSNR range; it reproduces the TA’s VVC-vs-HEVC values exactly (−40.94%, −15.61%, −28.86% on
  the three TA points). `analyze_rd.py` also reports an independent SciPy PCHIP implementation and the
  PSNR overlap of each pair of curves.
* **Choice of DCVC-UF rate points**: from the qp sweep (0, 3, …, 63), for each model and sequence we take
  4 qp values that cover the anchors' PSNR range as far as possible: the best sweep point at or below the
  lowest anchor Y-PSNR (QP 37), the first sweep point at or above the highest anchor Y-PSNR (QP 22) — or
  qp 63 when DCVC-UF cannot reach it — and two points evenly spaced in PSNR between them
  (`configs/DCVC-UF/selected_qps.json`). `analyze_rd.py` reports the PSNR overlap of every BD-rate.

## 6. Results

BD-rate (Y-PSNR, PCHIP) of DCVC-UF against the 4-point LDB anchors; negative = bitrate saving
(`results/bd_rate.csv`). "Covered" = share of the anchor's PSNR range on which the BD-rate is computed.

| Sequence | Model | vs. HEVC (HM-18.0) | vs. VVC (VTM-24.0) | Covered (HEVC / VVC) |
|---|---|---:|---:|---:|
| TestSeq1 (Mobcal) | DCVC-UF LD | +129.18% | +272.43% | 71% / 65% |
| | DCVC-UF HT-S | +187.76% | +366.73% | 55% / 49% |
| | DCVC-UF HT-L | +100.76% | +225.63% | 59% / 53% |
| TestSeq2 (ParkRun) | DCVC-UF LD | +11.05% | +34.48% | 47% / 44% |
| | DCVC-UF HT-S | +54.99% | +93.77% | 12% / 10% |
| | DCVC-UF HT-L | +32.55% | +65.76% | 13% / 11% |
| TestSeq3 (FourPeople) | DCVC-UF LD | −34.13% | −5.91% | 100% / 99% |
| | DCVC-UF HT-S | −58.40% | −41.17% | 100% / 99% |
| | DCVC-UF HT-L | −61.69% | −45.89% | 100% / 100% |

VVC vs. HEVC on the same 4-point curves: −37.26%, −15.86%, −28.63%. LD (1-frame chunks) is the low-delay
model and the fair comparison with LDB; HT-S/HT-L (8-frame chunks) are delay-relaxed. On Mobcal and ParkRun
DCVC-UF cannot reach the anchors' high-quality points even at qp 63 (max. 35.5 dB and 30.9 dB for LD), so
the BD-rate covers only part of the anchor range; the HT values on ParkRun (10–13% coverage) are indicative only.

Checks (all reproducible with the scripts above):
* our QP 32 re-encodes equal the TA reference data in all 6 cases (`results/anchor_validation.csv`);
* a second DCVC-UF environment built from scratch with `setup_dcvc_uf.sh` reproduced all 12 LD points with
  byte-identical bit-streams (RTX 3090);
* decoding the saved DCVC-UF bit-streams in a new process gives exactly the reported Y-PSNR for all 36 points
  (`scripts/decode_check.py`, `results/decode_check.csv`).

Coding speed at 1280×720 on an RTX 3090 (from the `test_video.py` logs, CUDA-event timing after warm-up,
real bit-stream writing): LD ≈ 3.1 ms encode / 2.9–4.7 ms decode per frame; HT-S ≈ 12.2 / 17–23 ms and
HT-L ≈ 21.0 / 26–32 ms per 8-frame chunk. HM-18.0 and VTM-24.0 needed 13–19 s and 23–94 s per frame at
QP 37 (one CPU thread each, Xeon E5-2650 v4).

## 7. Checksums and environment

Checkpoints (`configs/DCVC-UF/checkpoints.sha256`):

```
b3b900de23f30e4fc437010ddffe6a5413a56d6cfd97fb6235adbcd2b6973302  cvpr2026_image.pth.tar
934bde4a12fc0b6b0c679ec6ae21d41cb7722debf8b631ee0dd750d030b1a6b3  cvpr2026_video_htl.pth.tar
565607d84943ee79072a5760d34a200d5724b4bb72c6bc24bfab41e8ae4f5f47  cvpr2026_video_hts.pth.tar
263172f25e04f3db6fd95487e1895df6f0fc2a5084e6e21d9016934fcdabc799  cvpr2026_video_ld.pth.tar
```

Environment: Python 3.12.16, PyTorch 2.9.1+cu130, CUDA 13.2 compiler for the extension (conda-forge),
g++ 13.4 host compiler, NVIDIA driver 580.178.04; the full `pip freeze` is in
`configs/DCVC-UF/environment.txt`. HM/VTM: g++ 13.4, CMake Release, Linux x86-64 (VTM uses AVX2).
