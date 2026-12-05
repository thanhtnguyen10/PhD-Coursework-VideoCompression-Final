#!/usr/bin/env python3
"""How much does the PSNR convention matter?

HM/VTM report PSNR on their 10-bit internal reconstruction; test_video.py reports PSNR on the float
(unrounded) reconstruction. Here every codec is also measured on a real 8-bit decoded file:
  * HM/VTM: our bit-streams decoded with TAppDecoder / DecoderApp -d 8
  * DCVC-UF: the 8-bit YUV written by test_video.py --save_decoded_frame 1 (run_dcvc_uf.py --save_decoded)

  python scripts/psnr_8bit_check.py --seq_dir "/path/to/Test Sequences" --dcvc_rec_dir <dir with *_kbps.yuv_q*.mp4>
"""
import argparse
import csv
import glob
import json
import os
import re
import subprocess
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, N = 1280, 720, 120
FRAME = W * H * 3 // 2


def yuv_frames(path):
    data = np.fromfile(path, dtype=np.uint8)
    assert data.size == FRAME * N, (path, data.size)
    f = data.reshape(N, FRAME)
    y = f[:, :W * H].reshape(N, H, W)
    u = f[:, W * H:W * H * 5 // 4].reshape(N, H // 2, W // 2)
    v = f[:, W * H * 5 // 4:].reshape(N, H // 2, W // 2)
    return y, u, v


def mean_psnr(a, b):
    mse = ((a.astype(np.float64) - b.astype(np.float64)) ** 2).reshape(N, -1).mean(axis=1)
    return float(np.mean(10 * np.log10(255.0 ** 2 / mse)))


def log_psnr(log):
    with open(log, errors='replace') as f:
        for line in f:
            m = re.match(r'^\s*\d+\s+a\s+[\d.]+\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)', line)
            if m:
                return [float(x) for x in m.groups()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seq_dir', required=True)
    ap.add_argument('--bin', default=os.path.join(ROOT, 'codecs', 'bin'))
    ap.add_argument('--dcvc_rec_dir', default=None)
    a = ap.parse_args()
    rows = []
    orig = {s: yuv_frames(os.path.join(a.seq_dir, f'{s}.yuv')) for s in ('TestSeq1', 'TestSeq2', 'TestSeq3')}
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'anchors')) as tmp:
        for bs in sorted(glob.glob(os.path.join(ROOT, 'anchors', 'bitstreams', '*.bin'))):
            tag = os.path.basename(bs)[:-4]
            s, codec, _, qp = tag.split('_')
            dec = os.path.join(a.bin, 'TAppDecoder' if codec == 'HM' else 'DecoderApp')
            rec = os.path.join(tmp, tag + '.yuv')
            subprocess.run([dec, '-b', bs, '-o', rec, '-d', '8'], check=True, capture_output=True)
            ry, ru, rv = yuv_frames(rec)
            oy, ou, ov = orig[s]
            p8 = [mean_psnr(oy, ry), mean_psnr(ou, ru), mean_psnr(ov, rv)]
            pl = log_psnr(os.path.join(ROOT, 'anchors', 'logs', tag + '.log'))
            rows.append(dict(sequence=s, method=codec, point=qp, y_reported=pl[0], y_8bit=p8[0],
                             u_reported=pl[1], u_8bit=p8[1], v_reported=pl[2], v_8bit=p8[2]))
            os.remove(rec)
    if a.dcvc_rec_dir:
        for rec in sorted(glob.glob(os.path.join(a.dcvc_rec_dir, '**', '*kbps.yuv_q*.mp4'), recursive=True)):
            m = re.match(r'(TestSeq\d)_\d+kbps\.yuv_q(\d+)\.mp4', os.path.basename(rec))
            s, qp = m[1], int(m[2])
            js = os.path.join(os.path.dirname(rec), f'{s}.yuv_q{qp}.json')
            with open(js) as f:
                r = json.load(f)
            ry, ru, rv = yuv_frames(rec)
            oy, ou, ov = orig[s]
            model = os.path.basename(os.path.dirname(os.path.dirname(rec)))
            rows.append(dict(sequence=s, method=f'DCVC-UF {model}', point=f'qp{qp}',
                             y_reported=r['ave_all_frame_psnr_y'], y_8bit=mean_psnr(oy, ry),
                             u_reported=r['ave_all_frame_psnr_u'], u_8bit=mean_psnr(ou, ru),
                             v_reported=r['ave_all_frame_psnr_v'], v_8bit=mean_psnr(ov, rv)))
    out = os.path.join(ROOT, 'results', 'psnr_8bit_check.csv')
    with open(out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f'{v:.4f}' if isinstance(v, float) else v) for k, v in r.items()})
    for r in rows:
        print(f"{r['sequence']} {r['method']:>14s} {r['point']:>5}: Y {r['y_reported']:.4f} -> {r['y_8bit']:.4f} "
              f"({r['y_8bit'] - r['y_reported']:+.4f})  U {r['u_reported']:.3f} -> {r['u_8bit']:.3f}  "
              f"V {r['v_reported']:.3f} -> {r['v_8bit']:.3f}")
    print('wrote', out)


if __name__ == '__main__':
    main()
