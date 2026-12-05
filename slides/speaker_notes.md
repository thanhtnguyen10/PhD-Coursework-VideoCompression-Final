# DCVC-UF final project: presenter script (Group 5)

Live deck: https://claude.ai/artifact/MUPEvdWwZv9gvfEhLPNF3m

Limit: 9 min presentation + 3 min Q&A; 10-point penalty for each extra minute.
Planned slide timings add up to 8:10. The script has 1057 words: about 7.0 min at 150 words per minute, 8.1 min at 130. Rehearse with a timer.

## Slide 1 · Ultra-Fast Neural Video Compression  (~10 s)

Hello, we are Group 5. We present “Ultra-Fast Neural Video Compression”, DCVC-UF, CVPR 2026, a fully learned codec, and our experiments against HEVC and VVC.

## Slide 2 · Neural codecs compress well, but run slowly  (~35 s)

Neural codecs such as DCVC-FM already save about 21 percent over VTM, but they are slow: 3.7 frames per second at 1080p on an RTX 4090. The paper blames three things: frame-by-frame coding with motion estimation for every frame pair; a four-step entropy decoder that keeps switching between GPU and CPU; and per-frame latents, which make training on long sequences too expensive to learn long-term correlation. DCVC-UF targets the rate–distortion–complexity trade-off.

## Slide 3 · The DCVC family: from contexts to real time  (~20 s)

DCVC-UF is the newest model of Microsoft’s DCVC family. DCVC introduced conditional coding with a learned temporal context; DCVC-RT removed explicit motion and reached real time. DCVC-UF keeps the motion-free design and changes the coding unit from one frame to a chunk of frames.

## Slide 4 · Code a chunk, not a frame  (~35 s)

This is the core idea. Hierarchical-B, on top, codes eight frames one by one in a fixed order, with motion coding for every reference. DCVC-UF codes a whole chunk at once: N frames become one compact latent, and all N frames are decoded in parallel, with no motion vectors. A feature context is passed from chunk to chunk. The high-throughput models use eight frames per chunk, up to seven frames of delay; the low-delay model uses one.

## Slide 5 · DCVC-UF architecture  (~40 s)

The chunk is patchified by eight and encoded by depth-wise convolution blocks, conditioned on the temporal context C, into one latent. It is entropy coded with the streamlined entropy model. The chunk decoder rebuilds a feature F; frame-specific decoders turn it into the N frames in parallel, and F with a recurrent hidden state becomes the context of the next chunk. Rate control: the quantisation parameter selects learned scaling vectors from a bank, so one model covers 64 quality levels.

## Slide 6 · Frame-specific decoders and long-term learning  (~35 s)

Chunk coding alone is fast but loses compression, from minus 21 to minus 10 percent, because one decoder must rebuild every position in the chunk. Contribution one: each position gets its own small decoder, like experts in a mixture of experts, which brings the saving to minus 25 percent at the same speed. Contribution two: one latent per chunk keeps memory low, so the authors fine-tune on 128-frame clips, improving the saving to minus 32 percent.

## Slide 7 · Streamlined entropy model: one bit-stream pass  (~35 s)

Contribution three targets decoding overhead. Before, the latent was decoded in four partitions, each needing a GPU pass and a CPU arithmetic-decoding call. The key observation: parsing needs only the scales; the means just shift the decoded value. So DCVC-UF predicts all scales in one pass, decodes the whole bit-stream in one call, and refines the means on the GPU afterwards. Decoding goes from 343 to 453 frames per second for a small BD-rate cost.

## Slide 8 · Paper results: up to −42% vs. VTM at hundreds of fps  (~25 s)

Against VTM low-delay, the large HT-L model saves 42 percent, more than VTM’s own hierarchical-B, at only seven frames of delay. HT-S encodes 656 frames per second on an RTX 4090. The low-delay model decodes three times faster than DCVC-RT but saves only 9.5 percent. It is the fair match for our Low-Delay B anchors.

## Slide 9 · Strengths, limitations and possible improvements  (~35 s)

Strengths: by far the fastest neural codec, faster on every new GPU, simple, with long-term context and 64 quality levels in one model. Limitations: the HT models add delay, so they do not suit video calls; the low-delay model saves only about 10 percent; the chunk size is fixed; and VTM is still better at very high quality. It also needs a GPU. Improvements: adaptive chunk sizes, pipelining entropy coding with inference, and a larger model for high rates.

## Slide 10 · Same data, same anchors, official DCVC-UF  (~30 s)

We use the three TA sequences, 120 frames at 720p. Anchors: HM-18.0 and VTM-24.0 with the official Low-Delay B files, QP 22 to 32 from the TA and QP 37 from us. Our re-encodes of all six QP 32 points match the TA numbers to the last digit. DCVC-UF uses the official code and checkpoints; its low-delay model is the fair comparison.

## Slide 11 · Configuration: modified parameters only  (~15 s)

As in the TA example, only the parameters we set: resolution, bit depth, frame rate, frame count and QP. DCVC-UF’s rate is a quality index from 0 to 63, chosen per sequence to cover the anchors’ range.

## Slide 12 · TestSeq1: fine texture puts DCVC-UF far behind  (~25 s)

TestSeq1, Mobcal: fine texture in smooth motion. DCVC-UF is far behind: the low-delay model needs 129 percent more bits than HEVC and 272 percent more than VVC. At 33.4 dB VVC needs 443 kilobits per second, DCVC-UF 1.7 megabits. It also stops at 35.5 dB, while the anchors reach 38.

## Slide 13 · TestSeq2: DCVC-UF hits a quality ceiling  (~25 s)

TestSeq2, ParkRun: fast motion over trees. At low rates the low-delay model is close to HEVC, but its curve flattens and stops at 30.9 dB, below the anchors’ QP 27 point. Over the shared range it needs 11 percent more bits than HEVC and 34 percent more than VVC. The HT models stop at 27 dB, so their numbers are only indicative.

## Slide 14 · TestSeq3: DCVC-UF beats VVC by up to 46%  (~25 s)

TestSeq3, FourPeople, a video call. Here DCVC-UF wins everywhere: the low-delay model saves 34 percent over HEVC and 6 percent over VVC, and HT-L 46 percent over VVC, VVC’s quality at half the bitrate. This matches the paper’s strongest results, on video-conferencing content.

## Slide 15 · BD-rate summary and coding speed  (~30 s)

Across the three sequences VVC saves 27 percent over HEVC, as expected. DCVC-UF swings from minus 62 to plus 367 percent depending on content, so the average hides the real story. Speed is a different league: our CPU encoders needed 13 to 94 seconds per frame, while DCVC-UF encodes 720p at about 320 frames per second on our RTX 3090: a GPU against one CPU thread, but four orders of magnitude.

## Slide 16 · Experimental observations  (~50 s)

Four observations. One: content decides the winner. Mobcal’s fine texture moves smoothly, which motion compensation predicts almost for free: HEVC and VVC spend 60 to 70 percent of their bits on the intra frame. Two: the ceiling is in inter coding. DCVC-UF’s intra frame reaches 37 to 38 dB, its inter frames only 35.5 and 31; changing the test settings moves this by 0.1 dB at most. Three: inside a chunk, the last frame is up to 7 dB better than the middle ones, like a key frame. Four: the extra delay of the HT models does not help on hard content.

## Slide 17 · Ultra-fast, but its gains depend on the content  (~20 s)

To conclude: DCVC-UF is the fastest neural codec so far and clearly beats VVC on a video call, but on fine texture and fast motion it is far behind and cannot reach high quality. Test on your own content, under the same delay. Thank you, questions are welcome.

## Part III appendix (not presented orally)

- Slide 18: TestSeq1 (Mobcal, 50 fps): raw RD data
- Slide 19: TestSeq2 (ParkRun, 50 fps): raw RD data
- Slide 20: TestSeq3 (FourPeople, 60 fps): raw RD data
- Slide 21: Anchor validation and software versions
- Slide 22: References
