#!/usr/bin/env python3
"""Run DCVC-UF on the TA test sequences with the official, unmodified test_video.py.

  python scripts/run_dcvc_uf.py --seq_dir "/path/to/Test Sequences"              # 4 selected rate points
  python scripts/run_dcvc_uf.py --seq_dir "/path/to/Test Sequences" --mode sweep # qp 0..63 sweep

Settings are those of the official README test command: --skip_thres 0.15, --reset_interval 128,
qp_p = qp_i, intra period -1 (only the first frame is intra, like the LDB anchors), 120 frames,
and actual bit-stream writing + decoding (bits come from the written .bin files).
Selected rate points per model/sequence are read from configs/DCVC-UF/selected_qps.json.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CKPT_I = 'cvpr2026_image.pth.tar'
CKPT_P = {'ld': 'cvpr2026_video_ld.pth.tar', 'hts': 'cvpr2026_video_hts.pth.tar',
          'htl': 'cvpr2026_video_htl.pth.tar'}
SEQS = ['TestSeq1.yuv', 'TestSeq2.yuv', 'TestSeq3.yuv']
SWEEP_QPS = list(range(0, 64, 3))  # 0, 3, ..., 63


def run_test_video(a, model, seqs, qps, out_json, stream_dir, save_decoded):
    with open(os.path.join(ROOT, 'configs', 'DCVC-UF', 'testseq_yuv420.json')) as f:
        cfg = json.load(f)
    cls = cfg['test_classes']['TA_TestSeq']
    cls['sequences'] = {s: cls['sequences'][s] for s in seqs}
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as tf:
        json.dump(cfg, tf)
        cfg_path = tf.name
    ckpt = os.path.join(a.dcvc_dir, 'checkpoints')
    cmd = [a.python, 'test_video.py',
           '--model_path_i', os.path.join(ckpt, CKPT_I),
           '--model_path_p', os.path.join(ckpt, CKPT_P[model]),
           '--model_structure', model,
           '--rate_num', str(len(qps)),
           '--qp_i', *map(str, qps), '--qp_p', *map(str, qps),
           '--test_config', cfg_path,
           '--force_root_path', os.path.abspath(a.seq_dir),
           '--output_path', os.path.abspath(out_json),
           '--stream_path', os.path.abspath(stream_dir),
           '--cuda_idx', str(a.gpu), '-w', '1', '--verbose', '1', '--verbose_json', '1',
           '--skip_thres', str(a.skip_thres), '--force_intra', '0', '--reset_interval', str(a.reset_interval),
           '--save_decoded_frame', '1' if save_decoded else '0']
    print('[dcvc-uf]', model, ', '.join(seqs), 'qp', qps, flush=True)
    try:
        subprocess.run(cmd, cwd=a.dcvc_dir, check=True)
    finally:
        os.remove(cfg_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seq_dir', required=True, help='folder with TestSeq1~3.yuv')
    ap.add_argument('--dcvc_dir', default=os.path.join(ROOT, 'DCVC'))
    ap.add_argument('--python', default=sys.executable)
    ap.add_argument('--mode', choices=['selected', 'sweep', 'custom'], default='selected')
    ap.add_argument('--models', nargs='+', default=['ld', 'hts', 'htl'])
    ap.add_argument('--gpu', type=int, default=0)
    ap.add_argument('--out_dir', default=os.path.join(ROOT, 'results', 'dcvc_uf'))
    ap.add_argument('--save_decoded', action='store_true', help='also write decoded 8-bit YUV files')
    ap.add_argument('--skip_thres', type=float, default=0.15, help='official README value')
    ap.add_argument('--reset_interval', type=int, default=128, help='official README value')
    ap.add_argument('--qps', type=int, nargs='+', help='custom mode: qp list')
    ap.add_argument('--seqs', nargs='+', default=['TestSeq1', 'TestSeq2', 'TestSeq3'], help='custom mode')
    ap.add_argument('--tag', default='custom', help='custom mode: output sub-folder')
    a = ap.parse_args()

    for m in a.models:
        for f in [CKPT_I, CKPT_P[m]]:
            if not os.path.isfile(os.path.join(a.dcvc_dir, 'checkpoints', f)):
                sys.exit(f'missing checkpoint {f} in {a.dcvc_dir}/checkpoints (see README)')

    if a.mode == 'sweep':
        out = os.path.join(a.out_dir, 'sweep')
        os.makedirs(out, exist_ok=True)
        for m in a.models:
            run_test_video(a, m, SEQS, SWEEP_QPS, os.path.join(out, f'{m}.json'),
                           os.path.join(out, 'bitstreams', m), a.save_decoded)
        return

    if a.mode == 'custom':
        out = os.path.join(a.out_dir, a.tag)
        os.makedirs(out, exist_ok=True)
        for m in a.models:
            run_test_video(a, m, [s + '.yuv' for s in a.seqs], a.qps, os.path.join(out, f'{m}.json'),
                           os.path.join(out, 'bitstreams', m), a.save_decoded)
        return

    with open(os.path.join(ROOT, 'configs', 'DCVC-UF', 'selected_qps.json')) as f:
        selected = json.load(f)
    out = os.path.join(a.out_dir, 'selected')
    os.makedirs(out, exist_ok=True)
    for m in a.models:
        for s in SEQS:
            run_test_video(a, m, [s], selected[m][s.replace('.yuv', '')],
                           os.path.join(out, f'{m}_{s.replace(".yuv", "")}.json'),
                           os.path.join(out, 'bitstreams', m), a.save_decoded)


if __name__ == '__main__':
    main()
