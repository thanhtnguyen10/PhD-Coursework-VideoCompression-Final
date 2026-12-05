#!/usr/bin/env python3
"""BD-rate sensitivity (individual report): choice of DCVC-UF rate points and interpolation method.

  python scripts/bd_sensitivity.py      # -> results/bd_sensitivity.csv

Point sets: 'matched' = the 4 selected points (PSNR matched to the anchors), 'uniform' = qp 0/21/42/63
(the --rate_num 4 default of test_video.py), 'dense' = all 22 sweep points. Methods: pchip, akima, cubic.
"""
import csv
import os
import sys
import warnings

import bjontegaard as bjt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_rd as A  # noqa: E402


def bd(anchor, test, method):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return bjt.bd_rate([p['kbps'] for p in anchor], [p['psnr_y'] for p in anchor],
                           [p['kbps'] for p in test], [p['psnr_y'] for p in test],
                           method=method, require_matching_points=False)


def main():
    anchors, _ = A.load_anchors()
    sweep, sel = A.load_dcvc('sweep'), A.load_dcvc('selected')
    rows = []
    for s in A.SEQS:
        anc = {c: sorted([dict(anchors[(s, c)][q], qp=q) for q in A.ANCHOR_QPS], key=lambda p: p['kbps'])
               for c in ('HEVC', 'VVC')}
        for m in A.MODELS:
            sets = {'matched': sel.get((m, s), []),
                    'uniform': [p for p in sweep[(m, s)] if p['qp'] in (0, 21, 42, 63)],
                    'dense': sweep[(m, s)]}
            for name, pts in sets.items():
                if len(pts) < 4:
                    continue
                for c in ('HEVC', 'VVC'):
                    ov, lo, hi = A.overlap([p['psnr_y'] for p in anc[c]], [p['psnr_y'] for p in pts])
                    r = dict(sequence=s, model=A.MODELS[m], points=name, anchor=c,
                             psnr_range=f'{min(p["psnr_y"] for p in pts):.2f}-{max(p["psnr_y"] for p in pts):.2f}',
                             anchor_range_covered=f'{ov:.2f}')
                    for meth in ('pchip', 'akima', 'cubic'):
                        r[meth] = f'{bd(anc[c], pts, meth):.2f}'
                    rows.append(r)
    out = os.path.join(A.RES, 'bd_sensitivity.csv')
    with open(out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)
    print('wrote', out)


if __name__ == '__main__':
    main()
