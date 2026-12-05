#!/usr/bin/env python3
"""Decode saved DCVC-UF bit-streams and measure PSNR three ways (individual report, section 4).

  python scripts/decode_check.py --seq_dir "/path/to/Test Sequences" [--models ld htl]

For every selected point, the .bin written by test_video.py is decoded in a fresh process with the official
model classes (no codec code changed) and compared with the original:
  * float      : clamp(x*255) without rounding, as test_video.py reports (must equal the JSON value)
  * 8bit       : luma and chroma rounded to 8 bit, i.e. what a user receives
  * writer     : luma rounded, chroma truncated, as test_video.py's --save_decoded_frame writer does
The official --save_decoded_frame option itself cannot be used: for .yuv inputs YUV420Writer treats the
output name as a folder that it never creates, so it crashes.
Output: results/decode_check.csv
"""
import argparse
import csv
import io
import json
import os
import sys

import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, N = 1280, 720, 120
CKPT_P = {'ld': 'cvpr2026_video_ld.pth.tar', 'hts': 'cvpr2026_video_hts.pth.tar', 'htl': 'cvpr2026_video_htl.pth.tar'}


def psnr(a, b):
    mse = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    return 10 * np.log10(255.0 ** 2 / mse)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seq_dir', required=True)
    ap.add_argument('--dcvc_dir', default=os.path.join(ROOT, 'DCVC'))
    ap.add_argument('--models', nargs='+', default=['ld', 'hts', 'htl'])
    ap.add_argument('--gpu', type=int, default=0)
    a = ap.parse_args()
    os.environ['CUDA_VISIBLE_DEVICES'] = str(a.gpu)
    sys.path.insert(0, a.dcvc_dir)
    from src.models.image_model import DMCI
    from src.utils.common import ModelStructure, get_state_dict, set_torch_env
    from src.utils.stream_helper import NalType, SPSHelper, read_header, read_ip_remaining, read_sps_remaining
    from src.utils.transforms import yuv_444_to_420
    from inference_extensions_cuda import DMCIProxy

    set_torch_env()
    dev = torch.device('cuda:0')
    torch.cuda.set_stream(torch.cuda.Stream(dev, 0))  # as test_video.py: cuda graphs avoid stream 0
    ck = os.path.join(a.dcvc_dir, 'checkpoints')

    def fin(net):
        return net.half().to(dev).to(memory_format=torch.channels_last)

    with open(os.path.join(ROOT, 'configs', 'DCVC-UF', 'selected_qps.json')) as f:
        selected = json.load(f)
    rows = []
    for m in a.models:
        i_net = DMCI().eval()
        i_net.load_state_dict(get_state_dict(os.path.join(ck, 'cvpr2026_image.pth.tar')))
        i_net.update(0.15)
        i_net = fin(i_net)
        sd = i_net.add_cdf_to_state_dict(i_net.state_dict())
        i_net.proxy = DMCIProxy()                      # decode-only: build the proxy compress() would build
        i_net.proxy.set_param(sd, i_net.gaussian_encoder.skip_thres)
        if m == 'ld':
            from src.models.video_model_ld import DMC, g_frame_delay as delay
            p_net = DMC()
        else:
            from src.models.video_model_ht import DMC, g_frame_delay as delay
            p_net = DMC(model_structure=ModelStructure(m))
        p_net = p_net.eval()
        p_net.load_state_dict(get_state_dict(os.path.join(ck, CKPT_P[m])))
        p_net.update(0.15)
        p_net = fin(p_net)
        for s, qps in selected[m].items():
            orig = np.fromfile(os.path.join(a.seq_dir, s + '.yuv'), np.uint8).reshape(N, -1)
            res_json = os.path.join(ROOT, 'results', 'dcvc_uf', 'selected', f'{m}_{s}.json')
            with open(res_json) as f:
                reported = json.load(f)['TA_TestSeq'][s + '.yuv']
            for idx, qp in enumerate(qps):
                path = os.path.join(ROOT, 'results', 'dcvc_uf', 'selected', 'bitstreams', m, 'TA_TestSeq',
                                    f'{s}.yuv_q{qp}.bin')
                with open(path, 'rb') as f:
                    buf = io.BytesIO(f.read())
                sps_helper, n, acc = SPSHelper(), 0, {k: [] for k in ('yf', 'uf', 'vf', 'y8', 'u8', 'v8', 'ut', 'vt')}
                with torch.inference_mode():
                    while n < N:
                        hdr = read_header(buf)
                        while hdr['nal_type'] == NalType.NAL_SPS:
                            sps_helper.add_sps_by_id(read_sps_remaining(buf, hdr['sps_id']))
                            hdr = read_header(buf)
                        sps = sps_helper.get_sps_by_id(hdr['sps_id'])
                        q, ec_part, reset, bits = read_ip_remaining(buf)
                        if hdr['nal_type'] == NalType.NAL_I:
                            dec = i_net.decompress(bits, sps, q, ec_part)
                            p_net.clear_dpb()
                            p_net.add_ref_feature_from_frame(dec['x_hat'], apply_feature_adaptor=False)
                            count = 1
                        else:
                            dec = p_net.decompress(bits, sps, q, ec_part, reset)
                            count = min(delay, N - n)
                        rec = dec['x_hat']
                        for i in range(count):
                            x = (rec[i] if isinstance(rec, list) else rec)[:, :, :H, :W]
                            y, uv = yuv_444_to_420(x + 0.5)
                            yf = torch.clamp(y * 255, 0, 255).float().squeeze().cpu().numpy()
                            uvf = torch.clamp(uv * 255, 0, 255).float().squeeze(0).cpu().numpy()
                            o = orig[n + i]
                            oy = o[:W * H].reshape(H, W)
                            ou = o[W * H:W * H * 5 // 4].reshape(H // 2, W // 2)
                            ov = o[W * H * 5 // 4:].reshape(H // 2, W // 2)
                            acc['yf'].append(psnr(oy, yf))
                            acc['uf'].append(psnr(ou, uvf[0]))
                            acc['vf'].append(psnr(ov, uvf[1]))
                            acc['y8'].append(psnr(oy, np.rint(yf)))
                            acc['u8'].append(psnr(ou, np.rint(uvf[0])))
                            acc['v8'].append(psnr(ov, np.rint(uvf[1])))
                            acc['ut'].append(psnr(ou, np.floor(uvf[0])))
                            acc['vt'].append(psnr(ov, np.floor(uvf[1])))
                        n += count
                r = reported[f'{idx:03d}']
                mean = {k: float(np.mean(v)) for k, v in acc.items()}
                rows.append(dict(model=m, sequence=s, qp=qp,
                                 y_reported=r['ave_all_frame_psnr_y'], y_float_decoded=mean['yf'], y_8bit=mean['y8'],
                                 u_reported=r['ave_all_frame_psnr_u'], u_8bit=mean['u8'], u_writer=mean['ut'],
                                 v_reported=r['ave_all_frame_psnr_v'], v_8bit=mean['v8'], v_writer=mean['vt']))
                x = rows[-1]
                print(f"{m} {s} q{qp}: Y reported {x['y_reported']:.4f} decoded {x['y_float_decoded']:.4f} "
                      f"8-bit {x['y_8bit']:.4f} | U {x['u_reported']:.3f} 8-bit {x['u_8bit']:.3f} writer {x['u_writer']:.3f} "
                      f"| V {x['v_reported']:.3f} 8-bit {x['v_8bit']:.3f} writer {x['v_writer']:.3f}", flush=True)
    out = os.path.join(ROOT, 'results', 'decode_check.csv')
    with open(out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f'{v:.4f}' if isinstance(v, float) else v) for k, v in r.items()})
    print('wrote', out)


if __name__ == '__main__':
    main()
