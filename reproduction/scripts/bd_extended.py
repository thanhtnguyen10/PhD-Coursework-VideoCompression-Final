#!/usr/bin/env python3
"""Supplementary (report only): BD-rate with anchor curves extended to QP 42 and 47.

On Mobcal and ParkRun DCVC-UF cannot reach the anchors' high-quality points, so the main 4-point BD-rates
cover only part of the anchor range. Here the HM/VTM curves get two extra low-quality points
(anchors_extra/, encoded with the same encoders and configs: QPS="42 47" OUT=anchors_extra
bash scripts/encode_anchors.sh) and DCVC-UF uses all 22 sweep points, so the curves overlap over a wider
range. The main results in the slides keep the required QP 22/27/32/37.

  python scripts/bd_extended.py      # -> results/bd_extended.csv
"""
import csv
import glob
import os
import re
import sys
import warnings

import bjontegaard as bjt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_rd as A  # noqa: E402


def main():
    anchors, _ = A.load_anchors()
    for p in glob.glob(os.path.join(A.ROOT, 'anchors_extra', 'logs', '*.log')):
        m = re.match(r'(TestSeq\d)_(HM|VTM)_LDB_QP(\d+)\.log', os.path.basename(p))
        pt = A.parse_codec_log(p) if m else None
        if pt and pt['frames'] == A.FRAMES:
            anchors[(m[1], 'HEVC' if m[2] == 'HM' else 'VVC')][int(m[3])] = dict(pt, source='ours (extra)')
    sweep = A.load_dcvc('sweep')
    rows = []
    for s in A.SEQS:
        for c in ('HEVC', 'VVC'):
            qps = sorted(anchors[(s, c)])
            anc = sorted([dict(anchors[(s, c)][q], qp=q) for q in qps], key=lambda p: p['kbps'])
            for m in A.MODELS:
                pts = sweep[(m, s)]
                ra, da = [p['kbps'] for p in anc], [p['psnr_y'] for p in anc]
                rt, dt = [p['kbps'] for p in pts], [p['psnr_y'] for p in pts]
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')
                    v = bjt.bd_rate(ra, da, rt, dt, method='pchip', require_matching_points=False)
                ov, lo, hi = A.overlap(da, dt)
                rows.append(dict(sequence=s, model=A.MODELS[m], anchor=c, anchor_qps='/'.join(map(str, qps)),
                                 bd_rate_pchip=f'{v:.2f}', overlap_lo_db=f'{lo:.2f}', overlap_hi_db=f'{hi:.2f}',
                                 overlap_db=f'{hi - lo:.2f}', anchor_range_covered=f'{ov:.2f}'))
                print(f'{s} {A.MODELS[m]:15s} vs {c} (QP {rows[-1]["anchor_qps"]}): {v:+7.2f}% over '
                      f'[{lo:.2f}, {hi:.2f}] dB ({hi - lo:.1f} dB, {ov:.0%} of the anchor range)')
    out = os.path.join(A.RES, 'bd_extended.csv')
    with open(out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('wrote', out)


if __name__ == '__main__':
    main()
