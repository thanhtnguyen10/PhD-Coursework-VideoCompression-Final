# Group 5 Final Project: DCVC-UF vs. HEVC and VVC

We compare the neural video codec DCVC-UF with HEVC (HM-18.0) and VVC (VTM-24.0) Low-Delay B on the
three TA test sequences, using RD curves and BD-rate.

## Selected model

| | |
|---|---|
| Paper | *Ultra-Fast Neural Video Compression* (DCVC-UF), CVPR 2026 |
| Repository | https://github.com/microsoft/DCVC |
| Version | commit `cbdae87a5445114cdc7f48816da63ea80bdeac40` (2026-08-23). **No source file was modified.** |
| Checkpoints | the four official `cvpr2026_*.pth.tar` files, from the OneDrive link in the DCVC README (SHA-256 in `configs/DCVC-UF/checkpoints.sha256`) |

Anchors: HM-18.0 and VTM-24.0, official `encoder_lowdelay_*.cfg` files (unmodified) and the TA sequence configs.

## Files

```
scripts/   build_codecs.sh    build HM and VTM
           encode_anchors.sh  encode the HM/VTM anchors
           setup_dcvc_uf.sh   download DCVC, create the conda env "dcvc_uf", build its extensions
           run_dcvc_uf.py     run DCVC-UF with the official test_video.py
           analyze_rd.py      RD table, BD-rate and RD curves
           (other .py files)  extra checks used in our report
configs/   HM/, VTM/ (encoder configs), DCVC-UF/ (test config, chosen quality levels, environment)
anchors/   our HM/VTM logs and bitstreams
results/   RD data, BD-rate tables, figures and DCVC-UF outputs
```

## How to reproduce

Needs Linux, conda, cmake, g++ and an NVIDIA GPU with a CUDA 13 driver (we used an RTX 3090).
Run everything from this folder.

```bash
export SEQ_DIR="/path/to/Test Sequences"      # folder with TestSeq1.yuv, TestSeq2.yuv, TestSeq3.yuv

# 1. HEVC/VVC anchors (CPU; QP 37 takes about 0.5-3 h per encode)
bash scripts/build_codecs.sh
bash scripts/encode_anchors.sh                 # QP 37; QP 22/27/32 come from the TA data in results/

# 2. DCVC-UF setup (about 6 min), then put the 4 checkpoints in ./DCVC/checkpoints/
bash scripts/setup_dcvc_uf.sh
PY=$(conda run -n dcvc_uf python -c 'import sys; print(sys.executable)')

# 3. Run DCVC-UF (about 10 min on an RTX 3090)
$PY scripts/run_dcvc_uf.py --seq_dir "$SEQ_DIR" --gpu 0

# 4. Tables and figures
$PY scripts/analyze_rd.py
```

Step 3 uses the official test settings (`--skip_thres 0.15 --reset_interval 128`), 120 frames, intra
period −1, and writes real bitstreams. It runs the LD model (low delay, the fair comparison with LDB)
and the HT-S/HT-L models (8-frame chunks) at the quality levels in `configs/DCVC-UF/selected_qps.json`.
These levels were chosen from a sweep: `run_dcvc_uf.py --mode sweep`, then `analyze_rd.py --select_qps`.

Outputs: `results/rd_points.csv` (RD data), `results/bd_rate.csv` (BD-rate, PCHIP) and `results/figs/` (RD curves).
