# Benchmarks

Prefill means reading the input; decode means writing the answer. Input tokens are model-specific counts, while context allocation is the memory reserved for a conversation.

The cold retrieval test places five labelled phrases at different positions in an input and asks the model to find them. Every recorded speed-test request found all five. Each point measures one request with no cached input. Detailed sources, settings and result data are linked below.

## DeepSeek-V4.1-Flash-1214

**Maya DS4 HIP EXL3 2.9 bpw (1214) dual RX 7900 XTX** runs DeepSeek-V4.1-Flash-1214 from Mia-AiLab's EXL3 2.9 bpw quant (3.0 bpw experts in most layers, 2.5 bpw in layers 18-25; MTP blocks at 4 bpw) with the base model's FP8 Engram tables, on `maya-ds4-exl3-1m-20261218` with the settings of the 1017 EXL3 2.68 bpw release and an expert profile calibrated on 1214's router. Measured on 19 Dec 2026 with the configuration this recipe installs, by the same procedure as the 1017 EXL3 releases: every request a fresh cold load at a 1M allocation, thinking off, nothing read from a cache; each cell gives the first run and the second run (the same request again in the same load after 60 s idle). The 1,040,000-token prompt runs once.

<!-- ds1214-table -->
| First / second run | 2 × RX 7900 XTX |
|---|---:|
| Maya `--bench` decode | 30.7 / 47.7 |
| Maya `--bench` prefill, 2K | 110 / 140 |
| Maya `--bench` prefill, 8K | 359 / 472 |
| 128K five-phrase: decode | 24.2 / 55.0 |
| 128K five-phrase: prefill | 1,528 / 1,623 |
| 480K five-phrase: decode | 24.0 / 63.1 |
| 480K five-phrase: prefill | 1,412 / 1,404 |
| 1,040,000-token prompt, first run only: prefill / decode | 1,035 / 23.8 |
| Real code, 130,048 tokens: decode | 38.7 / 60.8 |
| Real code, 130,048 tokens: prefill | 1,066 / 1,073 |
| Expert picks served from GPU memory | 43 % / 82 % |
| Model shards, excluding Engram | 213 GB |
| Perplexity (23 × 2,048 tokens) | 7.1017 |
| KL against its own teacher (Lucebox, top 256) | 0.061 |
| Quality | 30/30 |
<!-- /ds1214-table -->

<!-- ds1214-ladder -->
| Input tokens | Prefill, first / second run | Decode, first / second run | Values |
|---:|---:|---:|---:|
| 2,040 | 178 / 232 | 25.5 / 75.7 | 5/5 |
| 7,680 | 532 / 664 | 25.8 / 54.5 | 5/5 |
| 30,720 | 1,110 / 1,303 | 24.5 / 74.7 | 5/5 |
| 122,879 | 1,528 / 1,623 | 24.2 / 55.0 | 5/5 |
| 491,520 | 1,412 / 1,404 | 24.0 / 63.1 | 5/5 |
| 1,040,000 (first run only) | 1,035 | 23.8 | 5/5 |
<!-- /ds1214-ladder -->

- [Recipe](../ansible/releases/maya-ds4-exl3-1214-29-dual-xtx-1m.yml).
- KL: Lucebox's held-out set (eight 1,024-token sequences, 8,184 predictions, the teacher's top 256 probabilities), against [Lucebox's 1214 teacher](https://huggingface.co/Lucebox/DeepSeek-V4.1-Flash-1214-ROCMFP-GGUF). Answer quality: 30/30 reviewed (raw 28: math_01's interval whitespace and math_08's corrected gold answer).

## DeepSeek-V4.1-Flash-1017

### EXL3 2.25 bpw on each hardware option

![DeepSeek-V4.1-Flash-1017 EXL3 2.25 bpw context scaling on each hardware option](benchmark-deepseek-v41-hardware.svg)

**Maya DS4 HIP EXL3 2.25 bpw** runs the same model files on the M5 alone, with one RX 7900 XTX, or with two: two cards on the newer engine (`maya-ds4-exl3-1m-20261218`: upstream v1.2.23 and our ten open upstream PRs), one card and the M5 alone on `maya-ds4-exl3-1m-20261130`. Every request is a fresh cold load at a 1M allocation, thinking off, nothing read from a cache. Each cell gives the first run and the second run: the same request again in the same load after 60 s idle. With a card, the engine moves the experts the request used from the 8060S's pool into VRAM while idle; on the M5 alone the expert cache and the page cache warm up instead.

| First / second run | M5 alone | 1 × RX 7900 XTX | **2 × RX 7900 XTX** |
|---|---:|---:|---:|
| Maya `--bench` decode | 21.9 / 27.0 | 54.1 / 71.1 | 85.7 / 112.5 |
| Maya `--bench` prefill, 2K | 121 / 138 | 186 / 227 | 656 / 646 |
| Maya `--bench` prefill, 8K | 302 / 324 | 507 / 623 | 1,049 / 1,207 |
| 128K five-phrase: decode | 24.3 / 38.6 | 67.6 / 94.0 | 93.3 / 151.1 |
| 128K five-phrase: prefill | 579 / 601 | 1,260 / 1,310 | 1,997 / 2,036 |
| 480K five-phrase: decode | 22.9 / 37.9 | 64.8 / 93.7 | 90.5 / 130.5 |
| 480K five-phrase: prefill | 475 / 479 | 1,098 / 1,110 | 1,592 / 1,596 |
| Real code, 130,048 tokens: decode | 20.8 / 23.9 | 46.1 / 61.0 | 73.2 / 93.1 |
| Real code, 130,048 tokens: prefill | 524 / 551 | 901 / 920 | 1,672 / 1,741 |
| Expert picks served from GPU memory | 85 % / 87 % | 24 % / 65 % | 48 % / 87 % |

- **M5 alone** ([recipe](../ansible/releases/maya-ds4-exl3-apu-1m.yml)): the Radeon 8060S runs the whole model, with 20 GiB of RAM kept out of its expert budget; 16K prompt chunks.
- **1 × RX 7900 XTX** ([recipe](../ansible/releases/maya-ds4-exl3-single-xtx-1m.yml)): the card runs the model and the Radeon 8060S holds a 113 GB expert pool; 8K prompt chunks.
- **2 × RX 7900 XTX** ([recipe](../ansible/releases/maya-ds4-exl3-dual-xtx-1m.yml)): the two cards run the model tensor parallel and the Radeon 8060S holds a 109 GB expert pool; 16K prompt chunks.

On two cards the **1,040,000-token** check found **5/5** values: **1,124 prefill / 85.6 decode tok/s**. Perplexity with this engine: **7.1937** (23 × 2,048 tokens). The answer-quality score (**30/30**) and the Lucebox KL below were measured with this engine; the one-card and M5-alone recipes the same model files on `maya-ds4-exl3-1m-20261130`.

#### Recorded context scaling

**M5 alone**

| Input tokens | Prefill, first / second run | Decode, first / second run | Values |
|---:|---:|---:|---:|
| 2,040 | 138.4 / 188.5 | 21.2 / 45.1 | 5/5 |
| 7,680 | 322.3 / 420.1 | 23.9 / 42.8 | 5/5 |
| 30,720 | 503.0 / 577.1 | 24.2 / 43.2 | 5/5 |
| 122,879 | 578.5 / 601.3 | 24.3 / 38.6 | 5/5 |
| 491,520 | 475.2 / 478.8 | 22.9 / 37.9 | 5/5 |

**1 × RX 7900 XTX**

| Input tokens | Prefill, first / second run | Decode, first / second run | Values |
|---:|---:|---:|---:|
| 2,040 | 224.1 / 350.4 | 74.0 / 106.2 | 5/5 |
| 7,680 | 602.1 / 842.1 | 71.2 / 105.8 | 5/5 |
| 30,720 | 1,044.9 / 1,159.5 | 67.1 / 100.9 | 5/5 |
| 122,879 | 1,260.4 / 1,310.0 | 67.6 / 94.0 | 5/5 |
| 491,520 | 1,098.1 / 1,110.4 | 64.8 / 93.7 | 5/5 |

**2 × RX 7900 XTX**

| Input tokens | Prefill, first / second run | Decode, first / second run | Values |
|---:|---:|---:|---:|
| 2,040 | 542.0 / 755.5 | 101.5 / 157.7 | 5/5 |
| 7,680 | 1,018.3 / 1,313.7 | 98.6 / 157.7 | 5/5 |
| 30,720 | 1,676.1 / 1,826.9 | 99.4 / 148.2 | 5/5 |
| 122,879 | 1,997.1 / 2,036.2 | 93.3 / 151.1 | 5/5 |
| 491,520 | 1,592.4 / 1,596.4 | 90.5 / 130.5 | 5/5 |

### Quants on two RX 7900 XTX

![DeepSeek-V4.1-Flash-1017 context scaling, five quants on two RX 7900 XTX cards](benchmark-deepseek-v41-quants.svg)

GSQ, Maya-S and Maya-XS were measured with the v1.1.48 indexer engine at 512K: eleven curve points, medians of three loads for GSQ and one load for Maya-S and Maya-XS, and the [fixed-input Maya benchmark](../benchmarks/maya_bench.py) ([token fixture](../benchmarks/maya-bench-inputs.json)). EXL3's columns are the two-card releases on the same engine: 2.25 bpw above and 2.68 bpw below (first runs, Maya's own `--bench` requests). Thinking off, zero cached input, a 256-token cap.

| 2 × RX 7900 XTX | **EXL3 2.25 bpw** | EXL3 2.68 bpw | GSQ-RCO IQ2_XS | Maya-S IQ2_XXS | Maya-XS v2 IQ1_S |
|---|---:|---:|---:|---:|---:|
| Context allocation | 1M | 1M | 512K | 512K | 512K |
| Model shards, excluding Engram | 159 GB | 193 GB | 155 GB | 178 GB | 117 GB |
| Perplexity (23 × 2,048 tokens; lower is better) | 7.1937 | 7.0828 | 7.3695 | 7.2498 | 7.9435 |
| Quality | 30/30 | 30/30 | 30/30 | 30/30 | 30/30 |
| Deepest retrieval | 5/5 at 1.04M | 5/5 at 1.04M | 5/5 at 520K | 5/5 at 520K | 5/5 at 520K |
| Maya benchmark: decode | 85.7 | 46.3 | 60.9 | 41.7 | 80.7 |
| Maya benchmark: prefill 2K / 8K | 656 / 1,049 | 158 / 551 | 210 / 537 | 169 / 478 | 286 / 661 |
| 128K five-phrase: decode / prefill | 93.3 / 1,997 | 44.1 / 1,783 | 55.8 / 1,673 | 26.3 / 1,669 | 95.9 / 1,762 |
| 480K five-phrase: decode / prefill | 90.5 / 1,592 | 40.9 / 1,510 | 54.8 / 1,436 | 33.2 / 1,423 | 90.1 / 1,447 |
| Real code, 130,048 tokens: decode / prefill | 73.2 / 1,672 | 49.0 / 1,251 | 52.5 / 1,464 | 37.3 / 1,378 | 66.2 / 1,587 |

EXL3 supports 1M context. 2.68 bpw has the lowest measured perplexity (7.0828; 2.25 bpw 7.1937), 2.25 bpw the faster decode (85.7 against 46.3 tokens/s on the Maya benchmark). 2.25 bpw also decodes faster at long context than GSQ-RCO (93.3 against 55.8 tokens/s at 128K). Maya-XS v2 has the fastest recorded decode, with higher perplexity (7.9435).

Different answer text and draft acceptance mean these decode rates do not isolate kernel speed.

#### Maya DS4 HIP EXL3 2.68 bpw dual RX 7900 XTX

([recipe](../ansible/releases/maya-ds4-exl3-268-dual-xtx-1m.yml)) The 2.25 bpw two-card recipe on turboderp's larger 2.68 bpw files (193 GB of shards against 159 GB): fewer experts fit in VRAM and the 8060S's pool, so idle re-placement also fills the pool, steered by what prompts read (`DS4_SETTLE_POOL`, `DS4_SETTLE_POOL_PROMPT=1024`), and reads under 384 tokens take the window path (`DS4_CHUNK_MIN=384`), where experts only the drive holds are not copied whole. Same procedure as the two-card 2.25 bpw release above: first run / second run after 60 s idle. The **1,040,000-token** check found **5/5** values: **1,090 prefill / 40.6 decode tok/s**.

| Input tokens | Prefill, first / second run | Decode, first / second run | Values |
|---:|---:|---:|---:|
| 2,040 | 247.4 / 325.3 | 42.8 / 104.2 | 5/5 |
| 7,680 | 662.6 / 827.1 | 42.7 / 91.7 | 5/5 |
| 30,720 | 1,283.1 / 1,461.5 | 40.5 / 92.1 | 5/5 |
| 122,879 | 1,782.5 / 1,810.9 | 44.1 / 89.9 | 5/5 |
| 491,520 | 1,510.0 / 1,515.9 | 40.9 / 73.9 | 5/5 |

Real code, 130,048 tokens: **1,251 / 1,293** prefill and **49.0 / 60.9** decode tok/s (first / second run); Maya `--bench`: decode **46.3 / 72.2**, prefill 2K / 8K **158 / 551**; expert picks served from GPU memory 44 % / 84 %.

#### Maya DS4 HIP GSQ-RCO IQ2_XS dual RX 7900 XTX

| Input tokens | Prefill (tok/s) | Decode (tok/s) | Values |
|---:|---:|---:|---:|
| 2,040 | 258.3 | 59.1 | 5/5 |
| 3,840 | 418.2 | 56.7 | 5/5 |
| 7,680 | 587.0 | 55.7 | 5/5 |
| 15,359 | 901.7 | 55.2 | 5/5 |
| 30,720 | 1,112.3 | 54.5 | 5/5 |
| 59,933 | 1,438.4 | 59.1 | 5/5 |
| 122,879 | 1,672.8 | 55.8 | 5/5 |
| 163,840 | 1,710.8 | 50.6 | 5/5 |
| 212,992 | 1,670.2 | 55.4 | 5/5 |
| 245,760 | 1,667.0 | 53.1 | 5/5 |
| 491,520 | 1,435.6 | 54.8 | 5/5 |

#### Maya DS4 HIP Maya-S IQ2_XXS dual RX 7900 XTX

| Input tokens | Prefill (tok/s) | Decode (tok/s) | Values |
|---:|---:|---:|---:|
| 2,040 | 216.6 | 41.7 | 5/5 |
| 3,840 | 367.1 | 41.0 | 5/5 |
| 7,680 | 596.4 | 40.7 | 5/5 |
| 15,359 | 896.4 | 32.3 | 5/5 |
| 30,720 | 1,182.0 | 37.9 | 5/5 |
| 59,933 | 1,478.6 | 26.2 | 5/5 |
| 122,879 | 1,669.2 | 26.3 | 5/5 |
| 163,840 | 1,692.9 | 36.8 | 5/5 |
| 212,992 | 1,665.0 | 26.0 | 5/5 |
| 245,760 | 1,654.6 | 31.5 | 5/5 |
| 491,520 | 1,423.0 | 33.2 | 5/5 |

#### Maya DS4 HIP Maya-XS v2 IQ1_S dual RX 7900 XTX

| Input tokens | Prefill (tok/s) | Decode (tok/s) | Values |
|---:|---:|---:|---:|
| 2,040 | 342.8 | 99.0 | 5/5 |
| 3,840 | 535.1 | 98.0 | 5/5 |
| 7,680 | 809.2 | 99.0 | 5/5 |
| 15,359 | 1,100.9 | 98.4 | 5/5 |
| 30,720 | 1,320.4 | 98.5 | 5/5 |
| 59,933 | 1,595.6 | 98.0 | 5/5 |
| 122,879 | 1,762.3 | 95.9 | 5/5 |
| 163,840 | 1,778.5 | 95.2 | 5/5 |
| 212,992 | 1,727.3 | 94.1 | 5/5 |
| 245,760 | 1,703.0 | 94.2 | 5/5 |
| 491,520 | 1,447.3 | 90.1 | 5/5 |

### Quality and teacher comparison

Cold coding/maths suite: EXL3 2.25 bpw 30/30 (this release), 2.68 bpw 30/30 (its release); GSQ, Maya-S and Maya-XS 30/30 (math_08 scored against its corrected gold answer). Perplexity in the tables: 23 × 2,048 tokens.

The separate Lucebox held-out set has eight 1,024-token sequences and 8,184 predictions. KL uses the teacher’s top 256 probabilities; lower is better. Top-1 is agreement with the teacher.

| Quant | KL | Top-1 agreement | Held-out PPL |
|---|---:|---:|---:|
| **EXL3 2.25** (this release) | 0.1658 | 83.28% | 9.1582 |
| EXL3 2.68 (its release) | 0.0984 | 86.56% | 8.8321 |
| GSQ-RCO IQ2_XS (v1.1.50 indexer) | 0.2272 | 80.51% | 9.6736 |

Maya-S and Maya-XS have no KL measurement. [Exact data and input hashes](../benchmarks/results.json).

## Mistral 5 Flash

**Maya HIP EXL3 3.0 bpw** runs Mistral 5 Flash (NemoChonk-Flash-422B-A24B-Preview) from Mia-AiLab's EXL3 3.0 bpw quant on `maya-nemochonk-flash-exl3-1m-20261229b` (upstream v1.2.34 with mw00/project-maya PRs #1979-#1987, #2013, #2075-#2077, #2084, #2125, #2126, #2147 and #2255-#2258 plus the fork's kept conversations on the drive, all opt-in; each setup's knobs in its recipe), on the same M5, RX 7900 XTX cards and Radeon 8060S as the DeepSeek rows above, with the same card tuning (the M5-alone rows use no card). The model has ~159 GiB of weights: with two cards about 27 GiB of experts (3,347 of 18,432) are read from the USB4 SSD through the page cache, with one card about 45 GiB (5,561). Two cards run the model tensor parallel; one card runs every layer itself. In both the 8060S serves routed experts beside the cards and the model's MTP layer drafts, with TensorFold's calibrated EXL3 experts. Same procedure as DeepSeek's EXL3 rows: every request is a fresh cold load at a 1M allocation, thinking off, nothing read from a cache, and each cell gives the first run and the second run (the same request again in the same load after 60 s idle). The 1,040,000-token prompt runs once.

<!-- flash-table -->
| First / second run | **2 × RX 7900 XTX** | 1 × RX 7900 XTX | M5 alone |
|---|---:|---:|---:|
| Maya `--bench` decode | 53.2 / 62.1 | 27.7 / 33.8 | 10.8 / 9.6 |
| Maya `--bench` prefill, 2K | 566 / 473 | 306 / 243 | 114 / 131 |
| Maya `--bench` prefill, 8K | 858 / 746 | 385 / 349 | 161 / 163 |
| 128K five-phrase: decode | 40.5 / 53.7 | 22.5 / 43.8 | 13.0 / 14.3 |
| 128K five-phrase: prefill | 1,011 / 1,024 | 594 / 726 | 163 / 165 |
| 480K five-phrase: decode | 34.3 / 44.4 | — | — |
| 480K five-phrase: prefill | 737 / 731 | — | — |
| 1,040,000-token prompt, first run only: prefill / decode | 530 / 34.5 | — | — |
| Real code, 125,915 tokens: decode | 40.8 / 50.3 | 24.1 / 33.5 | 9.9 / 10.1 |
| Real code, 125,915 tokens: prefill | 1,023 / 1,038 | 555 / 618 | 138 / 141 |
| Expert picks served from GPU memory | — | 81 % / 98 % | — / — |
| Quality | 30/30 | 30/30 | 30/30 |
<!-- /flash-table -->

- **2 × RX 7900 XTX** ([recipe](../ansible/releases/maya-nemochonk-flash-exl3-dual-xtx-1m.yml)): dense matrices kept in EXL3 form, the KV history streamed with 32K tokens resident (a ring grown to 128K, back to 32K past 160K), the expert profile saved every 10 minutes.
- **1 × RX 7900 XTX** ([recipe](../ansible/releases/maya-nemochonk-flash-exl3-single-xtx-1m.yml)): the same model files and engine; the card runs every layer, the 8060S holds the expert pool, and 24 GiB of host RAM stay free for a long prompt's KV. It reads a long prompt at about a fifth of the two cards' rate, so its ladder stops at 128K and it has no 1,040,000-token reading.
- **M5 alone** ([recipe](../ansible/releases/maya-nemochonk-flash-exl3-apu-1m.yml)): the same model files and engine on the Radeon 8060S with no card; 10,103 of the 18,432 routed experts sit in its unified-memory pool (16 GiB of RAM kept out of it) and the rest are read from the USB4 SSD, KV streaming off. The indexer's decode queries run in F32 with 16-bit keys: with the WMMA decode kernel and 4-bit keys the 8060S's own kernels landed just over the KL gate (0.00353 against 0.0035; 0.00339 as published). Answer quality cites the two-card release (same model files). Its ladder stops at 128K.

The service holds one conversation at a time. When another conversation arrives, the current one is copied off the GPUs and written to a file of its own on the NVMe drive with direct I/O, up to five of them in 32 GiB, none in RAM, which holds the expert cache. On two cards (v9, `maya-nemochonk-flash-exl3-1m-20261229b`) a 32K-token conversation takes 760 MiB and a 128K one 2.2-3.1 GiB; copying it off the cards takes 0.25-0.3 s at 32K and 0.6 s at 128K, reading it back 0.4-0.5 s and 1.2-1.3 s. Its next turn gives the first answer text after 2.2 s at 32K and 4.4 s at 128K, against 31-34 s and 121-122 s for the same conversation read cold; after a service restart (370-390 s with the model load) it comes back from its file in 2.8 s and 5.3 s. These times include the 7 reasoning tokens Flash's chat format writes with thinking off. Maya `--bench` starts a new conversation with every prompt, so each prompt first pays that copy (about 0.1 s at 2K), which on two cards costs its 2K prefill 14 % on the first run and 3 % on the second (one card 2 % and 0 %). The other rows never switch conversation; they are as measured before kept conversations were added (two cards v8, one card v4, M5 alone v5).

The five-phrase and real-code rows use the DeepSeek rows' prompt text (identical bytes, pinned by SHA-256), counted by Flash's own tokenizer. The 1,040,000-token row reads exactly 1,040,000 prompt tokens of the five-phrase filler once, in Flash's own chat format: the answer on two cards gave all five phrases (42 minutes of prefill). At 1M the indexer keys of the whole context stay in VRAM (`MAYA_NC_KV_IDX_GROW`, about 5 GiB a card, the experts that room held go to the 8060S and the SSD), the indexer runs on WMMA for decode too, and one host copy of the KV serves both cards; the prompt-step lend and flow switch themselves off at that length (no room beside the indexer ring). Decode at 1M is bound by experts read from the SSD.

## GLM-5.3-Flash

![GLM-5.3-Flash context scaling on two RX 7900 XTX cards](benchmark-glm.svg)

**Maya HIP Maya-M IQ2_S dual RX 7900 XTX**, on the same two cards and Radeon 8060S as the DeepSeek rows above, with the same five-phrase prompts (identical bytes, pinned by SHA-256). GLM's tokenizer counts about 7 % fewer tokens for the same text, so its input counts are lower at each length. The layers are split between the cards (0-24 on the first, the rest on the second). The 8060S computes each card's routed experts held in RAM, and the model's own MTP layer drafts the next token. Each point is a fresh load, with thinking off, a 256-token cap (answers used 52-61 tokens) and zero cached input. The release allocates 524,288 tokens; each point ran at the smallest of 131,072, 262,144 and 524,288 that holds it. At 128K the two smaller allocations read at 907.1 and 895.3 tok/s and both wrote at 55.8.

### Public Project Maya benchmark

[Project Maya issue #458](https://github.com/mw00/project-maya/issues/458) reports a public prompt ladder on this hardware. The Maya v1.1.25 and tuned-branch columns use the same prompt at each length. Values are decode / prefill tokens per second; all points found five of five values.

| Exact GLM input tokens | Maya v1.1.25 | Tuned branch |
|---:|---:|---:|
| 1,886 | 29.0 / 178 | 56.0 / 183 |
| 28,517 | 28.3 / 689 | 56.8 / 691 |
| 114,093 | 27.5 / 906 | 55.8 / 907 |

The issue also reports 152,129–456,403-token prompts and the 28/30 quality result. Its 114,093-token public point uses a smaller context allocation than the installed 512K service, which measured 54.9 decode / 891.2 prefill tok/s. The detailed table below preserves the context-scaling measurements from this repository.

[Pinned public issue snapshot](../benchmarks/project-maya-issue-458.json)

### Recorded context scaling

| Input tokens | Allocation | Reading the input (tok/s) | Writing the answer (tok/s) | Phrases found |
|---:|---:|---:|---:|---:|
| 1,886 | 131,072 | 183.1 | 56.0 | 5/5 |
| 3,557 | 131,072 | 294.7 | 57.7 | 5/5 |
| 7,123 | 131,072 | 464.1 | 56.1 | 5/5 |
| 14,253 | 131,072 | 644.8 | 56.5 | 5/5 |
| 28,517 | 131,072 | 691.2 | 56.8 | 5/5 |
| 55,644 | 131,072 | 728.6 | 56.7 | 5/5 |
| 114,093 | 262,144 | 895.3 | 55.8 | 5/5 |
| 152,129 | 262,144 | 972.8 | 55.1 | 5/5 |
| 197,770 | 262,144 | 1,012.8 | 54.7 | 5/5 |
| 228,197 | 262,144 | 1,032.3 | 53.4 | 5/5 |
| 456,403 | 524,288 | 1,021.3 | 50.1 | 5/5 |

The installed 512K service read the 128K prompt (114,093 tokens) at 891.2 tok/s and wrote at 54.9, slightly below the 262,144-token row. The test text routes to few experts and reads faster than real documents. The DeepSeek row's 130,048-token real-code prompt (124,103 GLM tokens) read at 651.7 tok/s on that service. It wrote 768 tokens at 54.2 tok/s, and at 55.4 tok/s with that input already cached. Quality: 28/30 with the same coding and maths questions (math_08 and math_09 missed), measured at a 131,072-token allocation.

The service holds one conversation at a time. When another conversation arrives, the current one is set aside on disk, up to four of them in 32 GB, and dropped after seven days. In the qualification run, a 114,129-token conversation set aside this way came back for its next turn in 3.0 s (114,128 tokens from disk), and that turn took 10.7 s against 128.2 s cold. Set-aside conversations also survive a service restart. After a stop and start of the installed service, a 28,554-token conversation came back from disk in 0.1 s, and its next turn took 4.9 s.

## Qwen3.8-Flash-Next

![Qwen3.8-Flash-Next context scaling on the BOSGAME M5 alone](benchmark-qwen.svg)

**Winning setup for Qwen: Strata HIP UD-Q4_K_XL.** The comparison baseline is Strix Halo llama.cpp Vulkan UD-Q4_K_XL.

| Configuration | Exact input | Input processing | Generation | Request time | Quality |
|---|---:|---:|---:|---:|---:|
| Strix Halo llama.cpp Vulkan UD-Q4_K_XL | 114,089 | 347.96 tok/s | 34.69 tok/s | 329.35 s | 30/30 |
| Strata HIP UD-Q4_K_XL · one conversation | 114,089 | 790.40 tok/s | 42.40 tok/s | 145.79 s | 30/30 |
| **Strata HIP UD-Q4_K_XL · capacity for four conversations** | **114,089** | **683.50 tok/s** | **43.60 tok/s** | **168.31 s** | **30/30** |

The recipe with capacity for four conversations reduces request time by **48.9% (1.96× faster)** versus Vulkan. The one-conversation profile is **2.26× faster** at this matched workload.

### Qwen context scaling

| Workload | Exact Qwen input | Vulkan input tok/s | Strata input tok/s | Vulkan generation tok/s | Strata generation tok/s | Vulkan seconds | Strata seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2K | 1,881 | 465.25 | 322.40 | 42.76 | 40.20 | 5.45 | 7.35 |
| 4K | 3,552 | 534.63 | 484.40 | 44.69 | 48.00 | 7.99 | 8.60 |
| 8K | 7,118 | 535.41 | 648.90 | 44.09 | 48.00 | 14.66 | 12.24 |
| 16K | 14,249 | 512.34 | 750.90 | 43.21 | 47.80 | 29.20 | 20.25 |
| 32K | 28,512 | 466.38 | 757.50 | 38.80 | 49.50 | 62.45 | 38.69 |
| 64K | 55,639 | 415.00 | 758.50 | 36.91 | 49.30 | 135.70 | 74.41 |
| 128K | 114,089 | 347.96 | 790.40 | 34.69 | 42.40 | 329.35 | 145.79 |
| 160K | 152,124 | 320.77 | 755.20 | 29.57 | 43.20 | 475.96 | 202.84 |
| 208K | 197,765 | 294.96 | 738.30 | 31.08 | 42.30 | 672.41 | 269.32 |
| 240K | 228,192 | 280.26 | 734.50 | 30.48 | 43.70 | 816.18 | 312.09 |

The curves use one session with 131,072-token allocation through the 128K workload and 262,144 thereafter. Strata uses a 16K prefill cap, native UD-Q4_K_XL expert/PLE tensors, BF16-compatible dense tensors, int8 KV, and MTP speculation. Vulkan uses q8_0 K/V, a 2,048-token batch, 256-token microbatch, and shared Q8_0 MTP draft with maximum draft length 2. The separate four-slot result uses four 262,144-token slots, an 8K prefill cap, QFUSE=0, and no prefill borrowing.

### Four simultaneous conversations

Four conversations each received a different long prompt containing 228,244 tokens. All four found their own requested phrases, kept their contents separate, and answered a follow-up correctly. All four generated answers simultaneously. At least 14,921,348 KiB (14.23 GiB) of memory remained available outside the reserved CMA pool. Four simultaneous conversations are tested; higher counts are not tested.

## DeepSeek-V4-Flash-0731

![DeepSeek-V4-Flash-0731 context scaling on the BOSGAME M5 alone](benchmark-deepseek-v4-0731.svg)

**Winning setup for DeepSeek: Strix Halo llama.cpp Vulkan IQ3_XXS.** The comparison baseline is Lucebox ROCm ROCmFPX.

| Stack | Exact input | Input processing | Generation | Quality |
|---|---:|---:|---:|---:|
| Strix Halo llama.cpp Vulkan IQ3_XXS | 122,879 | 226.82 tok/s | 35.73 tok/s | 30/30 |
| Lucebox ROCm ROCmFPX | 122,879 | 142.82 tok/s | 29.60 tok/s | 29/30 |

### DeepSeek context scaling

| Stack | Allocation | Exact input | Input processing | Generation |
|---|---:|---:|---:|---:|
| Strix Halo llama.cpp Vulkan IQ3_XXS | 131,072 | 2,040 | 245.23 tok/s | 40.04 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 131,072 | 3,840 | 260.12 tok/s | 38.98 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 131,072 | 7,680 | 254.07 tok/s | 37.70 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 131,072 | 15,359 | 254.94 tok/s | 40.09 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 131,072 | 30,720 | 250.59 tok/s | 39.48 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 131,072 | 59,933 | 244.19 tok/s | 37.90 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 131,072 | 122,879 | 226.82 tok/s | 35.73 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 262,144 | 163,840 | 218.56 tok/s | 34.12 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 262,144 | 212,992 | 206.65 tok/s | 32.77 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 262,144 | 245,760 | 200.21 tok/s | 31.77 tok/s |
| Strix Halo llama.cpp Vulkan IQ3_XXS | 524,288 | 491,520 | 163.23 tok/s | 25.02 tok/s |
| Lucebox ROCm ROCmFPX | 131,072 | 7,680 | 213.91 tok/s | 36.90 tok/s |
| Lucebox ROCm ROCmFPX | 131,072 | 30,720 | 201.68 tok/s | 32.00 tok/s |
| Lucebox ROCm ROCmFPX | 131,072 | 122,879 | 142.82 tok/s | 29.60 tok/s |

## Protocol and quality

Cold retrieval uses deterministic filler with five values near 2%, 20%, 50%, 80%, and 98% depth, temperature 0, top-k 1, top-p 1, and one cold request per point. The output cap is 80 tokens for Qwen and 256 for DeepSeek and GLM. Throughput is reported by each engine; request time is input-processing time plus generation time. Exact prompt SHA-256 values, output counts, and Qwen completion-count/time rates are in [results.json](../benchmarks/results.json). Different model tokenizers produce different token counts for the same prompt bytes.

Quality uses all ten coding, ten GSM8K-style, and ten MATH-style cases from the [pinned Lucebox harness](https://github.com/Luce-Org/lucebox/tree/90f85fa401c6a3c61d9e4d0e2da7fc48a5e8915e/harness). Coding answers execute against their tests; numeric scores use reviewed final answers. The corrected `math_08` reference is `20/3`; interval whitespace is normalized.

| Stack / model | Coding | GSM8K-style | MATH-style | Total |
|---|---:|---:|---:|---:|
| Strata HIP UD-Q4_K_XL / Qwen | 10/10 | 10/10 | 10/10 | 30/30 |
| Strix Halo llama.cpp Vulkan UD-Q4_K_XL / Qwen | 10/10 | 10/10 | 10/10 | 30/30 |
| Strix Halo llama.cpp Vulkan IQ3_XXS / DeepSeek | 10/10 | 10/10 | 10/10 | 30/30 |
| Lucebox ROCm ROCmFPX / DeepSeek | 10/10 | 10/10 | 9/10 | 29/30 |

Quality completion caps are 512 for coding, 1,024 for GSM8K-style, and 2,048 for MATH-style. Strata's `math_10` uses 4,096 tokens; it scores 29/30 with the original caps. Lucebox's `math_10` returns `998` against reference `997`.

The four-slot Strata quality checkpoint uses a 16K prefill cap and prompts of at most 141 tokens; those prompts fit wholly within the four-slot 8K cap. Its short-prompt batch test passes exact token parity. Interleave scenarios complete, while one continued-conversation case differs in strict token parity. Answer quality and four independent long conversations pass.

## Reproduction

[results.json](../benchmarks/results.json) contains source/model identities, prompt hashes, request parameters, exact token counts, all measured points, and qualification aggregates. Ansible manifests pin artifacts and build inputs. The published Strata recipe preserves the qualified serving flags and tensor hashes with portable installation paths; the reference executable hash identifies the measured build, and each portable build is sealed locally.

Qwen uses kernel `7.0.0-31-generic`; DeepSeek-V4-Flash-0731 uses `7.0.0-29-generic`. Strata and Vulkan run with CPU boost off and GPU DPM auto. Lucebox runs with CPU boost on and GPU DPM high. The demand fan controller samples once per second, returns to firmware-auto after 300 idle seconds, and uses maximum cooling on failure. Its measured activation latency is 1.520 seconds; prefill/decode/end-to-end ratios against fixed fans are 1.0000/1.0018/1.0018.
