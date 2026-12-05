# Video Compression Final Project (Group 5): DCVC-UF vs. HEVC/VVC

Category B (fully learned video coding). Paper: *Ultra-Fast Neural Video Compression* (DCVC-UF, CVPR 2026,
[microsoft/DCVC](https://github.com/microsoft/DCVC)), evaluated against HM-18.0 and VTM-24.0 Low-Delay B on the
three TA test sequences.

| Path | What it is |
|---|---|
| [`5_slides.pdf`](5_slides.pdf) | Presentation slides (22 pages). Slides 1-17 are the talk; 18-22 are Part III raw data, reproducibility notes and references (not presented). |
| [`slides/speaker_notes.md`](slides/speaker_notes.md) | Presenter script with per-slide timing (planned 8:10; the limit is 9 min). |
| `slides/figures/` | Images used in the slides: paper Figs. 2-4 and our RD curves. |
| `slides/deck_source/`, `slides/deck_to_pdf.py` | Source of the slides and the script that rebuilds the PDF (see `slides/slides_link.txt`). |
| [`reproduction/`](reproduction/) | The same content as the submitted `5_final.zip`: scripts, codec configs, anchor logs and bitstreams, DCVC-UF results, BD-rate tables and figures. Start with [`reproduction/README.md`](reproduction/README.md). |

Key result tables are in `reproduction/results/` (`bd_rate.csv`, `rd_points.csv`) and the RD plots are in `reproduction/results/figs/`.

The online version of the slides is a private claude.ai deck. Ask the owner to share it if you want to edit it there.
