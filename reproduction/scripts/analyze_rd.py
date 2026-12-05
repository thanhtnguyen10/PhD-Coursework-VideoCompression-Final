#!/usr/bin/env python3
"""RD data, BD-rate (PCHIP) and RD curves: DCVC-UF vs HEVC (HM-18.0) and VVC (VTM-24.0), LDB.

  python scripts/analyze_rd.py                 # tables + figures from results/ and anchors/logs/
  python scripts/analyze_rd.py --select_qps    # choose 4 DCVC-UF rate points per sequence from the sweep

Anchor curves = TA reference data (QP 22/27/32, results/ta_reference_rd_data.csv) + our QP 37 encodes.
Bitrate (kbps) = bits * fps / frames / 1000 (HM/VTM summary line; DCVC-UF: bpp * W * H * fps / 1000).
BD-rate uses the bjontegaard package with PCHIP interpolation (the tool recommended by the TAs; it
reproduces the TA's VVC-vs-HEVC numbers exactly) and is cross-checked with an independent SciPy PCHIP
implementation.
"""
import argparse
import csv
import glob
import json
import os
import re
import warnings

import bjontegaard as bjt
import matplotlib
import numpy as np
from scipy.interpolate import PchipInterpolator

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, 'results')
SEQS = ['TestSeq1', 'TestSeq2', 'TestSeq3']
SEQ_INFO = {'TestSeq1': ('Mobcal', 'complex scene', 50), 'TestSeq2': ('ParkRun', 'fast motion', 50),
            'TestSeq3': ('FourPeople', 'normal', 60)}
W, H, FRAMES = 1280, 720, 120
ANCHOR_QPS = [22, 27, 32, 37]
MODELS = {'ld': 'DCVC-UF (LD)', 'hts': 'DCVC-UF (HT-S)', 'htl': 'DCVC-UF (HT-L)'}
SWEEP_QPS = list(range(0, 64, 3))  # 0, 3, ..., 63
SUMMARY = re.compile(r'^\s*(\d+)\s+a\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)')


def parse_codec_log(path):
    """Summary line 'a' of an HM/VTM log -> dict (kbps, Y/U/V/YUV-PSNR, encoder time)."""
    out = None
    with open(path, errors='replace') as f:
        for line in f:
            m = SUMMARY.match(line)
            if m and out is None:
                out = dict(frames=int(m[1]), kbps=float(m[2]), psnr_y=float(m[3]), psnr_u=float(m[4]),
                           psnr_v=float(m[5]), psnr_yuv=float(m[6]))
            t = re.search(r'Total Time:\s+([\d.]+) sec', line)
            if t and out is not None:
                out['enc_time_s'] = float(t[1])
    return out


def load_anchors():
    """{(seq, 'HEVC'|'VVC'): {qp: point}} from TA data (QP 22/27/32) + our logs (QP 37)."""
    anchors, ours = {}, {}
    with open(os.path.join(RES, 'ta_reference_rd_data.csv')) as f:
        for r in csv.DictReader(f):
            anchors.setdefault((r['sequence'], r['codec']), {})[int(r['qp'])] = dict(
                kbps=float(r['bitrate_kbps']), psnr_y=float(r['y_psnr_db']), source='TA')
    for p in sorted(glob.glob(os.path.join(ROOT, 'anchors', 'logs', '*.log'))):
        m = re.match(r'(TestSeq\d)_(HM|VTM)_LDB_QP(\d+)\.log', os.path.basename(p))
        pt = parse_codec_log(p) if m else None
        if not pt or pt['frames'] != FRAMES:
            continue
        codec = 'HEVC' if m[2] == 'HM' else 'VVC'
        ours[(m[1], codec, int(m[3]))] = pt
        if int(m[3]) == 37:
            anchors.setdefault((m[1], codec), {})[37] = dict(pt, source='ours')
    return anchors, ours


def load_dcvc(mode='selected'):
    """{(model, seq): [point, ...]} from test_video.py JSON outputs (qp from the run's qp list)."""
    res = {}
    if mode == 'sweep':
        files = {m: os.path.join(RES, 'dcvc_uf', 'sweep', f'{m}.json') for m in MODELS}
        qps_of = {(m, s): SWEEP_QPS for m in MODELS for s in SEQS}
    else:
        sel_path = os.path.join(ROOT, 'configs', 'DCVC-UF', 'selected_qps.json')
        if not os.path.isfile(sel_path):
            return res
        with open(sel_path) as f:
            sel = json.load(f)
        files = {(m, s): os.path.join(RES, 'dcvc_uf', 'selected', f'{m}_{s}.json')
                 for m in MODELS for s in SEQS}
        qps_of = {(m, s): sel[m][s] for m in MODELS for s in SEQS}
    for key, path in files.items():
        if not os.path.isfile(path):
            continue
        with open(path) as f:
            data = json.load(f)['TA_TestSeq']
        for seq_file, rates in data.items():
            s = seq_file.replace('.yuv', '')
            m = key if mode == 'sweep' else key[0]
            fps = SEQ_INFO[s][2]
            for idx, r in rates.items():
                bpp = r['ave_all_frame_bpp']
                res.setdefault((m, s), []).append(dict(
                    qp=qps_of[(m, s)][int(idx)], bpp=bpp, kbps=bpp * W * H * fps / 1000,
                    psnr_y=r['ave_all_frame_psnr_y'], psnr_u=r['ave_all_frame_psnr_u'],
                    psnr_v=r['ave_all_frame_psnr_v'], psnr_yuv=r['ave_all_frame_psnr'],
                    enc_ms=1000 * r.get('avg_frame_encoding_time', float('nan')),
                    dec_ms=1000 * r.get('avg_frame_decoding_time', float('nan')),
                    frames=r['i_frame_num'] + r['p_frame_num']))
    for v in res.values():
        v.sort(key=lambda p: p['kbps'])
    return res


def bd_rate_scipy(r_a, d_a, r_t, d_t):
    """Independent BD-rate: PCHIP of log10(rate) over PSNR, integrated on the PSNR overlap."""
    lo, hi = max(min(d_a), min(d_t)), min(max(d_a), max(d_t))
    ia, it = np.argsort(d_a), np.argsort(d_t)
    fa = PchipInterpolator(np.asarray(d_a)[ia], np.log10(np.asarray(r_a)[ia]))
    ft = PchipInterpolator(np.asarray(d_t)[it], np.log10(np.asarray(r_t)[it]))
    x = np.linspace(lo, hi, 2001)
    avg = np.trapezoid(ft(x) - fa(x), x) / (hi - lo)
    return (10 ** avg - 1) * 100


def overlap(d_a, d_t):
    """Common PSNR interval [lo, hi] of anchor and test, and the share of the ANCHOR's PSNR range it covers
    (the BD-rate is only computed on [lo, hi])."""
    lo, hi = max(min(d_a), min(d_t)), min(max(d_a), max(d_t))
    return max(0.0, hi - lo) / (max(d_a) - min(d_a)), lo, hi


def bd_pair(anchor_pts, test_pts):
    r_a, d_a = [p['kbps'] for p in anchor_pts], [p['psnr_y'] for p in anchor_pts]
    r_t, d_t = [p['kbps'] for p in test_pts], [p['psnr_y'] for p in test_pts]
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        v = bjt.bd_rate(r_a, d_a, r_t, d_t, method='pchip', require_matching_points=False)
    ov, lo, hi = overlap(d_a, d_t)
    return v, bd_rate_scipy(r_a, d_a, r_t, d_t), ov, lo, hi


def select_qps(anchors):
    """Per model and sequence, 4 sweep qps that cover the anchors' PSNR range as far as possible:
    lowest = best sweep point at or below the lowest anchor PSNR (QP 37), highest = first sweep point at or
    above the highest anchor PSNR (QP 22), or qp 63 if DCVC-UF cannot reach it; the two middle points are
    evenly spaced in PSNR between them."""
    sweep = load_dcvc('sweep')
    sel = {}
    for m in MODELS:
        sel[m] = {}
        for s in SEQS:
            pts = sorted(sweep[(m, s)], key=lambda p: p['psnr_y'])
            a_lo = min(anchors[(s, c)][37]['psnr_y'] for c in ('HEVC', 'VVC'))
            a_hi = max(anchors[(s, c)][22]['psnr_y'] for c in ('HEVC', 'VVC'))
            below = [p for p in pts if p['psnr_y'] <= a_lo]
            above = [p for p in pts if p['psnr_y'] >= a_hi]
            lo = below[-1] if below else pts[0]
            hi = above[0] if above else pts[-1]
            chosen = [lo['qp'], hi['qp']]
            for k in (1, 2):
                target = lo['psnr_y'] + (hi['psnr_y'] - lo['psnr_y']) * k / 3
                cand = sorted((abs(p['psnr_y'] - target), p['qp']) for p in pts if p['qp'] not in chosen)
                chosen.append(cand[0][1])
            sel[m][s] = sorted(chosen)
    path = os.path.join(ROOT, 'configs', 'DCVC-UF', 'selected_qps.json')
    with open(path, 'w') as f:
        json.dump(sel, f, indent=2)
    print('wrote', path, json.dumps(sel))


def pchip_curve(pts):
    """Smooth monotone curve through the RD points (PCHIP of PSNR over log-rate), for plotting."""
    r = np.log10([p['kbps'] for p in pts])
    d = np.array([p['psnr_y'] for p in pts])
    x = np.linspace(r.min(), r.max(), 200)
    return 10 ** x, PchipInterpolator(r, d)(x)


def plot_seq(s, anchors, dcvc, bdtab, models, path, logx=False):
    fig, ax = plt.subplots(figsize=(6.4, 4.8), dpi=150)
    styles = {'HEVC': ('blue', 's', '--', 'HEVC (HM-18.0)'), 'VVC': ('green', '^', '-.', 'VVC (VTM-24.0)')}
    for c, (col, mk, ls, lab) in styles.items():
        pts = [dict(anchors[(s, c)][q], qp=q) for q in ANCHOR_QPS]
        pts.sort(key=lambda p: p['kbps'])
        cx, cy = pchip_curve(pts)
        ax.plot(cx, cy, ls, color=col, lw=1.8)
        ax.plot([p['kbps'] for p in pts], [p['psnr_y'] for p in pts], mk, color=col, ms=7, label=lab)
    mstyle = {'ld': ('red', 'o', '-'), 'hts': ('darkorange', 'D', ':'), 'htl': ('purple', 'v', ':')}
    for m in models:
        if (m, s) not in dcvc:
            continue
        col, mk, ls = mstyle[m]
        pts = dcvc[(m, s)]
        cx, cy = pchip_curve(pts)
        ax.plot(cx, cy, ls, color=col, lw=2.0 if m == 'ld' else 1.4)
        ax.plot([p['kbps'] for p in pts], [p['psnr_y'] for p in pts], mk, color=col, ms=7,
                label=MODELS[m] + ('' if m == 'ld' else ', delay-relaxed'))
    if logx:
        ax.set_xscale('log')
    lines = [f'{MODELS[m]} vs HEVC: {bdtab[(m, s, "HEVC")][0]:+.1f}%,  vs VVC: {bdtab[(m, s, "VVC")][0]:+.1f}%'
             for m in models if (m, s, 'HEVC') in bdtab]
    if lines:
        ax.text(0.02, 0.98, 'BD-rate (PCHIP)\n' + '\n'.join(lines), transform=ax.transAxes, va='top',
                fontsize=7.5, bbox=dict(boxstyle='round', fc='white', alpha=0.9))
    name, kind, fps = SEQ_INFO[s]
    ax.set_title(f'{s} ({name}, {kind}, {fps} fps) - LDB anchors')
    ax.set_xlabel('Bitrate (kbps)')
    ax.set_ylabel('Y-PSNR (dB)')
    ax.grid(alpha=0.35)
    ax.legend(loc='lower right', fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_seq_slide(s, anchors, dcvc, path, logx=False):
    """Slide version: large fonts, QP labels as in the TA plots, deck colours, no BD box."""
    plt.rcParams.update({'font.size': 13})
    fig, ax = plt.subplots(figsize=(6.6, 4.2), dpi=200)
    styles = [('HEVC', '#2D5BD7', 's', '--', 'HEVC (HM-18.0, LDB)'),
              ('VVC', '#2E7D4F', '^', '-.', 'VVC (VTM-24.0, LDB)')]
    for c, col, mk, ls, lab in styles:
        pts = sorted([dict(anchors[(s, c)][q], qp=q) for q in ANCHOR_QPS], key=lambda p: p['kbps'])
        cx, cy = pchip_curve(pts)
        ax.plot(cx, cy, ls, color=col, lw=2.0)
        ax.plot([p['kbps'] for p in pts], [p['psnr_y'] for p in pts], mk, color=col, ms=7, label=lab)
        for p in pts:
            ax.annotate(f'QP{p["qp"]}', (p['kbps'], p['psnr_y']), textcoords='offset points',
                        xytext=(6, -14) if c == 'HEVC' else (-34, 6), fontsize=9, color=col)
    mstyle = {'ld': ('#C8263D', 'o', '-', 2.4), 'hts': ('#E08A1E', 'D', ':', 1.6),
              'htl': ('#7B3FA0', 'v', ':', 1.6)}
    for m in ('hts', 'htl', 'ld'):
        if (m, s) not in dcvc:
            continue
        col, mk, ls, lw = mstyle[m]
        pts = dcvc[(m, s)]
        cx, cy = pchip_curve(pts)
        ax.plot(cx, cy, ls, color=col, lw=lw)
        ax.plot([p['kbps'] for p in pts], [p['psnr_y'] for p in pts], mk, color=col, ms=7,
                label=MODELS[m] + ('' if m == 'ld' else ' (delay-relaxed)'))
    if logx:
        ax.set_xscale('log')
    ax.set_xlabel('Bitrate (kbps)', fontsize=14)
    ax.set_ylabel('Y-PSNR (dB)', fontsize=14)
    ax.tick_params(labelsize=12)
    ax.grid(alpha=0.35)
    handles, labels = ax.get_legend_handles_labels()
    order = [labels.index(x) for x in sorted(labels, key=lambda t: (not t.startswith('DCVC-UF (LD)'),
                                                                      not t.startswith('HEVC'),
                                                                      not t.startswith('VVC'), t))]
    ax.legend([handles[i] for i in order], [labels[i] for i in order], loc='lower right', fontsize=10.5)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    plt.rcParams.update(plt.rcParamsDefault)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--select_qps', action='store_true')
    a = ap.parse_args()
    anchors, ours = load_anchors()
    if a.select_qps:
        select_qps(anchors)
        return

    os.makedirs(os.path.join(RES, 'figs'), exist_ok=True)
    # 1) our re-encodes vs TA reference points (same build / config check)
    with open(os.path.join(RES, 'anchor_validation.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['sequence', 'codec', 'qp', 'TA_kbps', 'ours_kbps', 'TA_y_psnr', 'ours_y_psnr', 'identical'])
        for (s, c, qp), pt in sorted(ours.items()):
            ta = anchors.get((s, c), {}).get(qp)
            if ta and ta['source'] == 'TA':
                same = abs(ta['kbps'] - pt['kbps']) < 5e-4 and abs(ta['psnr_y'] - pt['psnr_y']) < 5e-5
                w.writerow([s, c, qp, ta['kbps'], pt['kbps'], ta['psnr_y'], pt['psnr_y'], same])
                print(f'validate {s} {c} QP{qp}: TA {ta["kbps"]:.4f} kbps {ta["psnr_y"]:.4f} dB | '
                      f'ours {pt["kbps"]:.4f} kbps {pt["psnr_y"]:.4f} dB -> {"IDENTICAL" if same else "DIFF"}')

    dcvc = load_dcvc('selected')
    # 2) raw RD data (Part III of the slides)
    with open(os.path.join(RES, 'rd_points.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['sequence', 'method', 'qp', 'bitrate_kbps', 'y_psnr_db', 'u_psnr_db', 'v_psnr_db',
                    'yuv_psnr_db', 'bpp', 'source', 'encode_time'])
        for s in SEQS:
            for c, enc in (('HEVC', 'HM-18.0 LDB'), ('VVC', 'VTM-24.0 LDB')):
                for qp in ANCHOR_QPS:
                    p = anchors[(s, c)].get(qp)
                    if p is None:
                        continue
                    bpp = p['kbps'] * 1000 / (W * H * SEQ_INFO[s][2])
                    t = f'{p["enc_time_s"]:.0f} s (CPU, 1 thread)' if 'enc_time_s' in p else ''
                    w.writerow([s, f'{c} ({enc})', qp, f'{p["kbps"]:.4f}', f'{p["psnr_y"]:.4f}',
                                f'{p.get("psnr_u", float("nan")):.4f}', f'{p.get("psnr_v", float("nan")):.4f}',
                                f'{p.get("psnr_yuv", float("nan")):.4f}', f'{bpp:.6f}',
                                'TA reference' if p['source'] == 'TA' else 'ours', t])
            for m in MODELS:
                for p in dcvc.get((m, s), []):
                    w.writerow([s, MODELS[m], p['qp'], f'{p["kbps"]:.4f}', f'{p["psnr_y"]:.4f}',
                                f'{p["psnr_u"]:.4f}', f'{p["psnr_v"]:.4f}', f'{p["psnr_yuv"]:.4f}',
                                f'{p["bpp"]:.6f}', 'ours',
                                f'enc {p["enc_ms"]:.2f} / dec {p["dec_ms"]:.2f} ms per call (GPU)'])

    # 3) BD-rate tables
    bdtab = {}
    with open(os.path.join(RES, 'bd_rate.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['sequence', 'test', 'anchor', 'bd_rate_pct_bjontegaard_pchip', 'bd_rate_pct_scipy_check',
                    'anchor_psnr_range_covered', 'overlap_lo_db', 'overlap_hi_db'])
        for s in SEQS:
            pts = {c: sorted([dict(anchors[(s, c)][q], qp=q) for q in ANCHOR_QPS if q in anchors[(s, c)]],
                             key=lambda p: p['kbps']) for c in ('HEVC', 'VVC')}
            if all(len(v) == 4 for v in pts.values()):
                v = bd_pair(pts['HEVC'], pts['VVC'])
                bdtab[('VVC', s, 'HEVC')] = v
                w.writerow([s, 'VVC (VTM-24.0)', 'HEVC (HM-18.0)', f'{v[0]:.2f}', f'{v[1]:.2f}', f'{v[2]:.2f}',
                            f'{v[3]:.2f}', f'{v[4]:.2f}'])
            for m in MODELS:
                if (m, s) not in dcvc or len(pts['HEVC']) < 4 or len(pts['VVC']) < 4:
                    continue
                for c in ('HEVC', 'VVC'):
                    v = bd_pair(pts[c], dcvc[(m, s)])
                    bdtab[(m, s, c)] = v
                    w.writerow([s, MODELS[m], c, f'{v[0]:.2f}', f'{v[1]:.2f}', f'{v[2]:.2f}', f'{v[3]:.2f}',
                                f'{v[4]:.2f}'])
    for k, v in sorted(bdtab.items()):
        print(f'BD-rate {k}: {v[0]:+.2f}% (scipy check {v[1]:+.2f}%), covers {v[2]:.0%} of anchor PSNR range [{v[3]:.2f}, {v[4]:.2f}] dB')

    # 4) RD curves (one per sequence): main = LD (fair low-delay comparison), plus all variants
    for s in SEQS:
        if any(len(anchors.get((s, c), {})) < 4 for c in ('HEVC', 'VVC')):
            continue
        plot_seq(s, anchors, dcvc, bdtab, ['ld'], os.path.join(RES, 'figs', f'RD_{s}_LD.png'))
        plot_seq(s, anchors, dcvc, bdtab, ['ld', 'hts', 'htl'], os.path.join(RES, 'figs', f'RD_{s}_all.png'))
        plot_seq_slide(s, anchors, dcvc, os.path.join(RES, 'figs', f'slide_RD_{s}.png'))
    print('wrote results/rd_points.csv, results/bd_rate.csv, results/anchor_validation.csv, results/figs/')


if __name__ == '__main__':
    main()
