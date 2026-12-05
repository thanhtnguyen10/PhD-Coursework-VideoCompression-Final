#!/usr/bin/env python3
"""Per-frame bits and Y-PSNR: HM/VTM (encoder logs) vs. DCVC-UF (verbose test_video.py JSON).

  python scripts/analyze_frames.py        # -> results/frame_stats.csv, results/figs/frames_TestSeq*.png

For each sequence the anchors at QP 32 are compared with the DCVC-UF LD and HT-L rate points whose
bitrate is closest to VTM QP 32. Used for the individual report (quality fluctuation, intra-frame cost).
"""
import csv
import json
import os
import re

import matplotlib
import numpy as np

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, 'results')
SEQS = {'TestSeq1': ('Mobcal', 50), 'TestSeq2': ('ParkRun', 50), 'TestSeq3': ('FourPeople', 60)}
W, H = 1280, 720
POC = re.compile(r'^POC\s+(\d+)\s.*?QP (\d+) \)\s+(\d+) bits \[Y ([\d.]+) dB')


def codec_frames(path):
    rows = []
    with open(path, errors='replace') as f:
        for line in f:
            m = POC.match(line)
            if m:
                rows.append((int(m[1]), int(m[2]), int(m[3]), float(m[4])))
    rows.sort()
    return dict(qp=np.array([r[1] for r in rows]), bits=np.array([r[2] for r in rows], float),
                psnr=np.array([r[3] for r in rows]))


def dcvc_frames(model, seq):
    with open(os.path.join(ROOT, 'configs', 'DCVC-UF', 'selected_qps.json')) as f:
        qps = json.load(f)[model][seq]
    with open(os.path.join(RES, 'dcvc_uf', 'selected', f'{model}_{seq}.json')) as f:
        data = json.load(f)['TA_TestSeq'][seq + '.yuv']
    out = []
    for idx, r in sorted(data.items()):
        bits = np.array(r['frame_bpp']) * W * H
        out.append(dict(qp=qps[int(idx)], bits=bits, psnr=np.array(r['frame_psnr_y']),
                        kbps=bits.sum() * SEQS[seq][1] / len(bits) / 1000))
    return out


def stats(name, seq, d, fps):
    b, p = d['bits'], d['psnr']
    return dict(sequence=seq, method=name, kbps=f'{b.sum() * fps / len(b) / 1000:.2f}',
                mean_y_psnr=f'{p.mean():.3f}', std_y_psnr_inter=f'{p[1:].std():.3f}',
                range_y_psnr_inter=f'{p[1:].max() - p[1:].min():.3f}',
                intra_bits_share_pct=f'{100 * b[0] / b.sum():.1f}')


def main():
    rows = []
    for seq, (name, fps) in SEQS.items():
        hm = codec_frames(os.path.join(ROOT, 'anchors', 'logs', f'{seq}_HM_LDB_QP32.log'))
        vtm = codec_frames(os.path.join(ROOT, 'anchors', 'logs', f'{seq}_VTM_LDB_QP32.log'))
        target = vtm['bits'].sum() * fps / len(vtm['bits']) / 1000
        series = [('HEVC (HM) QP 32', hm, 'blue', '--'), ('VVC (VTM) QP 32', vtm, 'green', '-.')]
        for model, label, col in (('ld', 'DCVC-UF (LD)', 'red'), ('htl', 'DCVC-UF (HT-L)', 'purple')):
            pts = dcvc_frames(model, seq)
            best = min(pts, key=lambda q: abs(np.log(q['kbps'] / target)))
            series.append((f'{label} qp {best["qp"]}', best, col, '-'))
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 6.2), dpi=150, sharex=True)
        for lab, d, col, ls in series:
            kb = d['bits'].sum() * fps / len(d['bits']) / 1000
            a1.plot(np.arange(len(d['psnr'])), d['psnr'], ls, color=col, lw=1.3, label=f'{lab} ({kb:.0f} kbps)')
            nz = d['bits'] > 0
            a2.plot(np.arange(len(d['bits']))[nz], d['bits'][nz], ls, color=col, lw=1.0, marker='.', ms=3)
            rows.append(stats(lab, seq, d, fps))
        a1.set_ylabel('Y-PSNR (dB)')
        a1.grid(alpha=0.3)
        a1.legend(fontsize=7.5, loc='lower right')
        a2.set_yscale('log')
        a2.set_ylabel('bits per frame (chunk for HT)')
        a2.set_xlabel('frame index')
        a2.grid(alpha=0.3)
        a1.set_title(f'{seq} ({name}): per-frame quality and bits at similar bitrate')
        fig.tight_layout()
        fig.savefig(os.path.join(RES, 'figs', f'frames_{seq}.png'))
        plt.close(fig)
    with open(os.path.join(RES, 'frame_stats.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == '__main__':
    main()
