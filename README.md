# Strix Halo LLM

![Illustration of the BOSGAME M5 with two OCuLink-connected RX 7900 XTX cards, external USB4 SSD, and a floor-mounted GPU power supply](docs/strix-halo-frankenstein.png)

Installable recipes, measured results and pinned sources for six models on a **BOSGAME M5 / Ryzen AI Max+ 395**, three of them with added RX 7900 XTX cards. Speeds are tokens per second: **decode** writes the answer, **prefill** reads the input; **quality** is how many of 10 coding and 20 maths tasks were solved.

## DeepSeek-V4.1-Flash-1214

Qualified on the M5 with both [RX 7900 XTX cards](#hardware); serves one conversation at a time. **Maya DS4 HIP EXL3 2.9 bpw (1214) dual RX 7900 XTX** runs [Mia-AiLab's EXL3 2.9 bpw quant](https://huggingface.co/Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw) of DeepSeek-V4.1-Flash-1214 with inputs up to **1M tokens** and DSpark drafting, on the same engine and settings as the 1017 EXL3 2.68 bpw release below; the Engram tables come from [the base model's](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214) last two shards. [Ansible recipe](ansible/releases/maya-ds4-exl3-1214-29-dual-xtx-1m.yml).

<!-- ds1214-table -->
| First / second run | 1214 · EXL3 2.9 bpw | 1017 · EXL3 2.68 bpw |
|---|---:|---:|
| Maya `--bench` decode | 30.7 / 47.7 | 46.3 / 72.2 |
| Maya `--bench` prefill, 2K | 110 / 140 | 158 / 212 |
| Maya `--bench` prefill, 8K | 359 / 472 | 551 / 621 |
| 128K five-phrase: decode | 24.2 / 55.0 | 44.1 / 89.9 |
| 128K five-phrase: prefill | 1,528 / 1,623 | 1,783 / 1,811 |
| 480K five-phrase: decode | 24.0 / 63.1 | 40.9 / 73.9 |
| 480K five-phrase: prefill | 1,412 / 1,404 | 1,510 / 1,516 |
| 1,040,000-token prompt, first run only: prefill / decode | 1,035 / 23.8 | 1,090 / 40.6 |
| Real code, 130,048 tokens: decode | 38.7 / 60.8 | 49.0 / 60.9 |
| Real code, 130,048 tokens: prefill | 1,066 / 1,073 | 1,251 / 1,293 |
| Expert picks served from GPU memory | 43 % / 82 % | 44 % / 84 % |
| Model shards, excluding Engram | 213 GB | 193 GB |
| Perplexity (23 × 2,048 tokens) | 7.1017 | 7.0828 |
| KL against its own teacher (Lucebox, top 256) | 0.061 | 0.098 |
| Quality | 30/30 | 30/30 |
<!-- /ds1214-table -->

Same engine, settings and prompts in both columns; each cell gives the first run and the second run, as for 1017 below. KL is measured against each model's own teacher, so it does not compare across the columns. The 2.9 bpw experts are larger, so every expert pick moves and computes more bytes: first-run decode is slower, while on real code the second run matches 2.68 bpw.

[Measurements and method](docs/BENCHMARKS.md#deepseek-v41-flash-1214)

## DeepSeek-V4.1-Flash-1017

Runs on the M5 alone, or with one or two [RX 7900 XTX cards](#hardware), and serves one conversation at a time. **Maya DS4 HIP EXL3 2.25 bpw** runs [turboderp's EXL3 quant](https://huggingface.co/turboderp/DeepSeek-V4.1-Flash-1017-exl3) with inputs up to **1M tokens**. With two cards, Maya DS4 HIP EXL3 2.68 bpw runs the larger 2.68 bpw quant of the same repository: closer to the original model, slower (compared below).

<!-- exl3-hardware-table -->
| EXL3 2.25 bpw, first / second run | M5 alone | 1 × RX 7900 XTX | **2 × RX 7900 XTX** |
|---|---:|---:|---:|
| Decode, short prompt | 22 / 27 | 54 / 71 | 86 / 113 |
| Decode, 128K input | 24 / 39 | 68 / 94 | 93 / 151 |
| Decode, real code (130K tokens) | 21 / 24 | 46 / 61 | 73 / 93 |
| Prefill, 8K input | 302 / 324 | 507 / 623 | 1,049 / 1,207 |
| Prefill, 128K input | 579 / 601 | 1,260 / 1,310 | 1,997 / 2,036 |
| Prefill, real code (130K tokens) | 524 / 551 | 901 / 920 | 1,672 / 1,741 |
| Ansible recipe | [recipe](ansible/releases/maya-ds4-exl3-apu-1m.yml) | [recipe](ansible/releases/maya-ds4-exl3-single-xtx-1m.yml) | [recipe](ansible/releases/maya-ds4-exl3-dual-xtx-1m.yml) |
<!-- /exl3-hardware-table -->

The second run is the same request again after 60 s idle, with the experts it used moved into faster memory.

![DeepSeek-V4.1-Flash-1017 EXL3 2.25 bpw reading and answer-writing speeds on each hardware option](docs/benchmark-deepseek-v41-hardware.svg)

<!-- quant-comparison-note -->
EXL3 supports 1M context and decodes faster than GSQ-RCO at long inputs; it also reads prompts fastest. Maya-XS v2 decodes fastest, with higher perplexity. EXL3 2.68 bpw stays closer to the original model (KL 0.098 against 0.166) and decodes a short prompt at 54 % of 2.25 bpw's speed.
<!-- /quant-comparison-note -->

<!-- quant-comparison-table -->
| 2 × RX 7900 XTX | **EXL3 2.25 bpw** | EXL3 2.68 bpw | GSQ-RCO IQ2_XS | Maya-S IQ2_XXS | Maya-XS v2 IQ1_S |
|---|---:|---:|---:|---:|---:|
| Longest input | 1M | 1M | 512K | 512K | 512K |
| Model size, excluding Engram | 159 GB | 193 GB | 155 GB | 178 GB | 117 GB |
| Perplexity (lower is better) | 7.19 | 7.08 | 7.37 | 7.25 | 7.94 |
| Quality checks passed | 30/30 | 30/30 | 30/30 | 30/30 | 30/30 |
| Decode, short prompt | 86 | 46 | 61 | 42 | 81 |
| Decode, 128K input | 93 | 44 | 56 | 26 | 96 |
| Prefill, 8K input | 1,049 | 551 | 537 | 478 | 661 |
| Prefill, 128K input | 1,997 | 1,783 | 1,673 | 1,669 | 1,762 |
<!-- /quant-comparison-table -->

EXL3 2.68 bpw and GSQ-RCO have their own recipes ([EXL3 2.68 bpw](ansible/releases/maya-ds4-exl3-268-dual-xtx-1m.yml), [GSQ-RCO](ansible/releases/maya-ds4-gsq-dual-xtx-512k.yml)); Maya-S and Maya-XS v2 were measured for comparison only.

![DeepSeek-V4.1-Flash-1017 reading and answer-writing speeds, five quants on two RX 7900 XTX cards](docs/benchmark-deepseek-v41-quants.svg)

[Measurements and method](docs/BENCHMARKS.md#deepseek-v41-flash-1017)

## Mistral 5 Flash

Qualified on the M5 with both [RX 7900 XTX cards](#hardware); serves one conversation at a time. With the 1M context allocated, about 29 GB of its 166 GB of weights stay on the USB4 SSD and are read as needed. Other hardware layouts are not qualified for this model. **Maya HIP EXL3 3.0 bpw dual RX 7900 XTX** runs [Mia-AiLab's EXL3 3.0 bpw quant](https://huggingface.co/Mia-AiLab/NemoChonk-Flash-422B-A24B-Preview-EXL3-3.0bpw) of NemoChonk-Flash-422B-A24B-Preview with inputs up to **1M tokens** and MTP drafting. [Ansible recipe](ansible/releases/maya-nemochonk-flash-exl3-dual-xtx-1m.yml).

<!-- flash-table -->
| First / second run | **2 × RX 7900 XTX** |
|---|---:|
| Maya `--bench` decode | 50.0 / 56.8 |
| Maya `--bench` prefill, 2K | 597 / 484 |
| Maya `--bench` prefill, 8K | 669 / 574 |
| 128K five-phrase: decode | 36.5 / 48.9 |
| 128K five-phrase: prefill | 803 / 810 |
| 480K five-phrase: decode | 27.2 / 33.9 |
| 480K five-phrase: prefill | 544 / 618 |
| 1,040,000-token prompt, first run only: prefill / decode | 451 / 29.6 |
| Real code, 125,915 tokens: decode | 37.4 / 45.6 |
| Real code, 125,915 tokens: prefill | 819 / 834 |
| Expert picks served from GPU memory | 84 % / 96 % |
| Quality | 30/30 |
<!-- /flash-table -->

Each cell gives the first run and the second run, as for DeepSeek above; the 1,040,000-token prompt runs once. The `--bench` and 1,040,000-token rows are the current recipe, with the indexer keys in 4 bits; the 128K, 480K and code rows were measured with 16-bit keys.

[Measurements and method](docs/BENCHMARKS.md#mistral-5-flash)

## GLM-5.3-Flash

Needs the M5 with two [RX 7900 XTX cards](#hardware) and serves one conversation at a time. **Maya HIP Maya-M IQ2_S dual RX 7900 XTX** uses the Maya-M quant with MTP drafting. [Ansible recipe](ansible/releases/maya-glm-dual-xtx-512k.yml).

**Quality: 28/30** (two maths misses).

| Input | Decode | Prefill |
|---|---:|---:|
| 2K (1,886 tokens) | 56.0 | 183 |
| 32K (28,517) | 56.8 | 691 |
| 128K (114,093) | 54.9 | 891 |
| Real code, 124,103 tokens: cold / prompt cached | 54.2 / 55.4 | 652 |

![GLM-5.3-Flash reading and answer-writing speeds on two RX 7900 XTX cards](docs/benchmark-glm.svg)

[Measurements and method](docs/BENCHMARKS.md#glm-53-flash)

## Qwen3.8-Flash-Next

Needs only the M5.

| Stack | Conversation limit | Quality | Recipe / measurement settings |
|---|---|---:|---|
| **Strata HIP UD-Q4_K_XL** | 4 conversations × 256K tokens | 30/30 | [strata-qwen-q4xl-4x256k.yml](ansible/releases/strata-qwen-q4xl-4x256k.yml) |
| Strix Halo llama.cpp Vulkan UD-Q4_K_XL | 1 conversation, up to 256K in speed tests | 30/30 | [Measurement settings](docs/BENCHMARKS.md#qwen-context-scaling) |

At 114,089 input tokens, the four-conversation Strata profile took **168.3 seconds**, versus **329.4 seconds** for Vulkan (1.96× faster). It was also tested with four simultaneous 228,244-token conversations.

![Qwen3.8-Flash-Next reading and answer-writing speeds on the M5 alone](docs/benchmark-qwen.svg)

[Measurements and method](docs/BENCHMARKS.md#qwen38-flash-next)

## DeepSeek-V4-Flash-0731

Needs only the M5.

| Stack | Conversation limit | Quality | Recipe |
|---|---|---:|---|
| **Strix Halo llama.cpp Vulkan IQ3_XXS** | 1 conversation × 512K tokens | 30/30 | [vulkan-iq3xxs-512k.yml](ansible/releases/vulkan-iq3xxs-512k.yml) |
| Lucebox ROCm ROCmFPX | 1 conversation × 128K tokens | 29/30 | [rocm-rocmfpx-128k.yml](ansible/releases/rocm-rocmfpx-128k.yml) |

![DeepSeek-V4-Flash-0731 reading and answer-writing speeds on the M5 alone](docs/benchmark-deepseek-v4-0731.svg)

[Measurements and method](docs/BENCHMARKS.md#deepseek-v4-flash-0731)

## Hardware

| Hardware | Quantity | Connection / role |
|---|---:|---|
| BOSGAME M5 / Sixunited AXB35-02, Ryzen AI Max+ 395, Radeon 8060S, 128 GiB RAM, 2 TB internal SSD | 1 | Host and integrated GPU |
| GIGABYTE Radeon RX 7900 XTX GAMING OC 24G | 1 | External GPU on PCIe 4.0 ×4 M.2-to-OCuLink |
| SAPPHIRE NITRO+ AMD Radeon RX 7900 XTX Vapor-X 24G | 1 | External GPU on PCIe 4.0 ×4 M.2-to-OCuLink |
| [M.2-to-OCuLink SFF-8612 riser and cable kit](https://allegro.pl/oferta/karta-adaptera-riser-oculink-sff-8612-m-2-pci-e-x16-4-0-rtx-5060-kabel-18681419859) | 2 | One kit per external GPU |
| ADATA XPG CORE REACTOR II 1000W | 1 | External GPU power supply |
| Samsung 990 PRO 1 TB M.2 NVMe SSD | 1 | External storage over USB4 |
| [AXAGON EEM2-40G USB4 40 Gbps enclosure](https://www.alza.cz/axagon-eem2-40g-m-2-nvme-ssd-enclosure-usb-c-40gbps-armored-aluminum-d13390080.htm) | 1 | Holds the Samsung SSD |
| Swissten USB 4.0 USB-C 240W 0.5 m cable | 1 | Connects the enclosure to the M5 |

**GPU tuning used for the DeepSeek EXL3 and Mistral 5 Flash measurements:** both cards at −100 mV, a 350 W power cap and their stock clock ceilings (2,920 MHz Sapphire, 2,890 MHz Gigabyte), with automatic GPU DPM and CPU boost off. The recipes leave the cards stock unless you set `strix_gpu_od_enabled: true` ([Operations](docs/OPERATIONS.md#optional-gpu-tuning)).

## Install

Install one recipe at a time; `STRIX_SYSTEM` selects it from the table below.

```bash
git clone https://github.com/pepuscz/strix-halo-llm.git
cd strix-halo-llm
cp ansible/inventory/hosts.example.yml ansible/inventory/hosts.yml
$EDITOR ansible/inventory/hosts.yml
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.lock
export STRIX_SYSTEM=maya-ds4-exl3-dual-xtx
bin/strixctl validate
bin/strixctl install --allow-reboot
bin/strixctl verify
```

| Model | Setup | `STRIX_SYSTEM` | Free disk needed |
|---|---|---|---:|
| DeepSeek-V4.1-Flash-1214 | **EXL3 2.9 bpw, two cards** | `maya-ds4-exl3-1214-29-dual-xtx` | ~478 GB |
| DeepSeek-V4.1-Flash-1017 | **EXL3 2.25 bpw, two cards** | `maya-ds4-exl3-dual-xtx` | ~423 GB |
| | EXL3 2.25 bpw, one card | `maya-ds4-exl3-single-xtx` | ~423 GB |
| | EXL3 2.25 bpw, M5 alone | `maya-ds4-exl3-apu` | ~423 GB |
| | EXL3 2.68 bpw, two cards | `maya-ds4-exl3-268-dual-xtx` | ~457 GB (~254 GB beside 2.25 bpw, [reusing its Engram file](docs/OPERATIONS.md#reuse-the-engram-file)) |
| | GSQ-RCO IQ2_XS, two cards | `maya-ds4-gsq-dual-xtx` | ~335 GB |
| Mistral 5 Flash | **EXL3 3.0 bpw, two cards** | `maya-nemochonk-flash-exl3-dual-xtx` | ~280 GB |
| GLM-5.3-Flash | **Maya-M IQ2_S, two cards** | `maya-glm-dual-xtx` | ~240 GB |
| Qwen3.8-Flash-Next | **Strata HIP UD-Q4_K_XL** (default when unset) | `strata-qwen-q4xl` | ~220 GB |
| DeepSeek-V4-Flash-0731 | **Strix Halo llama.cpp Vulkan IQ3_XXS** | `vulkan-iq3xxs` | ~120 GB |
| | Lucebox ROCm ROCmFPX | `rocm-rocmfpx` | ~120 GB |

The installer verifies the hardware and artifacts, builds the runtime, and enables `strix-halo-inference.service` on `127.0.0.1:18109` (Mistral 5 Flash: `127.0.0.1:18111`).

## Host requirements and operations

The host runs Ubuntu 26.04 LTS with swap and Secure Boot disabled and the BIOS/large-GTT settings in [HOST-PLATFORM.md](docs/HOST-PLATFORM.md). Kernels: `7.0.0-38-generic` for DeepSeek-V4.1, Mistral 5 Flash and GLM, `7.0.0-31-generic` for Qwen, `7.0.0-29-generic` for DeepSeek-V4-Flash-0731.

[OPERATIONS.md](docs/OPERATIONS.md) covers service controls and updates. [ARCHITECTURE.md](docs/ARCHITECTURE.md) describes runtime settings and limits. [SOURCES.md](docs/SOURCES.md) records upstream provenance.

## License

The orchestration, scripts, and documentation are MIT licensed. Models, runtimes, libraries, drivers, and build dependencies retain their upstream licenses and terms. See [NOTICE.md](NOTICE.md).
