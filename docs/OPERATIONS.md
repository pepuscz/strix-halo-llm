# Operations

## Select a setup

```bash
export STRIX_SYSTEM=strata-qwen-q4xl     # Winning single-box Qwen setup; default when unset
# export STRIX_SYSTEM=vulkan-iq3xxs     # Winning single-box DeepSeek setup
# export STRIX_SYSTEM=rocm-rocmfpx      # Single-box DeepSeek comparison baseline
# export STRIX_SYSTEM=maya-glm-dual-xtx # GLM-5.3-Flash on two RX 7900 XTX cards
# export STRIX_SYSTEM=maya-ds4-gsq-dual-xtx # DeepSeek-V4.1-Flash-1017 (GSQ-RCO IQ2_XS) on two RX 7900 XTX cards
# export STRIX_SYSTEM=maya-ds4-exl3-dual-xtx # DeepSeek-V4.1-Flash-1017 (EXL3 2.25 bpw, 1M context) on two RX 7900 XTX cards
# export STRIX_SYSTEM=maya-ds4-exl3-single-xtx # the same on one RX 7900 XTX (strix_xtx_pci picks the card on a host with more)
# export STRIX_SYSTEM=maya-ds4-exl3-268-dual-xtx # DeepSeek-V4.1-Flash-1017 (EXL3 2.68 bpw, 1M context) on two RX 7900 XTX cards
# export STRIX_SYSTEM=maya-ds4-exl3-1214-29-dual-xtx # DeepSeek-V4.1-Flash-1214 (EXL3 2.9 bpw, 1M context) on two RX 7900 XTX cards
# export STRIX_SYSTEM=maya-nemochonk-flash-exl3-dual-xtx # Mistral 5 Flash (EXL3 3.0 bpw, 1M context) on two RX 7900 XTX cards
# export STRIX_SYSTEM=maya-nemochonk-flash-exl3-single-xtx # the same on one RX 7900 XTX (strix_xtx_pci picks the card on a host with more)
# export STRIX_SYSTEM=maya-nemochonk-flash-exl3-apu # the same on the M5 alone (the Radeon 8060S, no card)
bin/strixctl validate
bin/strixctl install --allow-reboot
bin/strixctl verify
```

Keep the same `STRIX_SYSTEM` selection for later commands. Installing a different setup replaces the shared `strix-halo-inference.service` and retains the other release's immutable artifacts. The installer retires the previous model service names. The initial Qwen build and tensor conversion run on the target host; the controller observes their progress.

### Reuse the Engram file

The EXL3 2.25 and 2.68 bpw recipes download the same 203 GB Engram file (`ngram_embedding.safetensors`, one SHA-256 on
both branches) into their own model folders. With 2.25 bpw installed, hard-link it and its verified marker into the 2.68
bpw folder before installing 2.68 bpw; the installer then neither downloads nor hashes it again:

```bash
M=/opt/strix-halo/models/deepseek-v41-flash-1017-exl3
sudo install -d -m 0755 "$M/EXL3-2.68"
sudo ln "$M/EXL3-2.25/ngram_embedding.safetensors" "$M/EXL3-2.68/"
sudo cp "$M/EXL3-2.25/ngram_embedding.safetensors.verified" "$M/EXL3-2.68/"
```

The two recipes keep separate state folders (`/var/lib/strix-halo-inference-exl3` and `-exl3-268`), so saved
conversations of one quant are never restored into the other.

### Mistral 5 Flash

`maya-nemochonk-flash-exl3-dual-xtx` serves Mistral 5 Flash (NemoChonk-Flash-422B-A24B-Preview) with
[Mia-AiLab's EXL3 3.0 bpw quant](https://huggingface.co/Mia-AiLab/NemoChonk-Flash-422B-A24B-Preview-EXL3-3.0bpw) on
`maya-nemochonk`, on port 18111 as `mistral-5-flash`, with a 1M allocation. The install downloads the 166 GB quant,
[ggml-org's MTP GGUF](https://huggingface.co/ggml-org/NemoChonk-Flash-422B-A24B-Preview-GGUF) and
[TensorFold's calibrated EXL3 MTP experts](https://huggingface.co/jayleaton/NemoChonk-Flash-422B-A24B-EXL3-TensorFold)
(each checked by size and SHA-256 once), then builds on the host:

- the engine and the drafter's converter (`nc_tf_mtp_pack`) from the pinned tag, for gfx1100 and gfx1151, with the
  release's own ROCm 7.2.4 userspace; this engine links no BLAS library, so the recipe builds no rocBLAS;
- the pack (`tools/nemochonk/pack_exl3.py --dense exl3 --consume`): the shards re-ordered into the engine's 37-part
  split GGUF, every part read back against its source. Each source shard is deleted once the parts that need it are
  verified, so the model never takes twice its size on disk (about 30 GB beside the download while it runs); an
  interrupted pack continues where it stopped, and from then on the installer neither fetches nor counts the consumed
  shards. The parts are checked by name and size against the qualified pack;
- the tokenizer, extracted from the pack's first part, and the drafter: ggml-org's MTP GGUF with TensorFold's EXL3
  routed experts.

The engine's expert profile lives in the state folder (`/var/lib/strix-halo-inference-flash`), seeded once from the
qualified calibration and saved by the engine every 10 minutes of use. With a DeepSeek two-card release already
installed, point the installer at its ROCm runfile instead of downloading it again (hashed once, then hard-linked):

```bash
bin/strixctl install --allow-reboot \
  -e strix_rocm724_runfile_seed_path=/opt/strix-halo/releases/maya-ds4-exl3-dual-xtx-1m-v13/downloads/rocm-installer_1.2.9.70204-62-93~24.04.run
```

## Service controls

```bash
bin/strixctl status
bin/strixctl stop
bin/strixctl start
bin/strixctl verify
```

Stop restores the captured CPU, GPU, and package-power policy, and the kernel's
memory-compaction settings where a release sets them. The DeepSeek EXL3 release
turns background compaction off while it serves (`vm.compaction_proactiveness`
and `vm.watermark_boost_factor` at 0): kcompactd moving pages the GPUs map made
the driver stop both cards for 100–300 ms early in a request. The dual-XTX
release also sets `vm.extfrag_threshold` at 1000, so the kernel does not compact
on demand for allocations of 64 KiB and larger either: the page cache's large
folios fall back to smaller pages instead of moving pages the GPUs map, each of
which stopped all three GPUs (~85–90 % less GPU stop time, the same speed; 130K
prompts +1.8 %). Smaller allocations still compact on demand. It compacts memory
itself where no request waits: once before the engine loads, and nightly from
`strix-compact-memory.timer` (03:30–04:00 host time) once the GPUs have been
idle for a minute, so a 24/7 service does not slowly fragment its memory
(`journalctl -u strix-compact-memory` shows the free 2 MiB blocks before and
after each pass). The cooling
dependency (`strix-axb35-max-fan.service`, required by the inference service) sets
all three AXB35 fans to fixed level 5 and checks them; a fan the EC puts back on
its curve a moment later gets the setting written again, up to three times,
before the unit fails. On stop it returns all three fans to firmware-auto. Every release sets the
firmware power profile to `performance` (`strix_power_profile`): `strix-power-profile.service`, enabled at boot and
ordered before the inference service, writes the ACPI platform profile where the firmware exposes one and the AXB35
EC's APU power mode on AXB35 boards (that EC starts in quiet after every power cycle), and fails unless each reads
back; a board with neither keeps its BIOS setting. Set `strix_power_profile: ""` to leave the firmware alone. Verify checks API and
runtime identity, context allocation, model representation, cgroup events,
memory headroom, memory PSI, temperatures, cooling state, package-power
readback, kernel errors, and a bounded API request.

Every release runs `strix-fan-governor.service`. It holds fixed level 5 during GPU
work and for 300 seconds afterward, then returns the fans to firmware-auto. A
missing GPU-busy counter, fan-control fault, governor stop, or governor failure
selects fixed level 5. The controller samples sysfs once per second and never
polls the model API.

Set `strix_verify_full_model_hashes=true` for an explicit full model scrub.
Normal operation verifies immutable download markers and byte sizes to avoid
rehashing the model files (about 100–380 GB, depending on the setup) on each run.

## Optional GPU tuning

The Maya DS4 EXL3 releases carry an OverDrive profile, off by default. With
`strix_gpu_od_enabled: true` the platform role adds
`amdgpu.ppfeaturemask=0xfff7ffff` (a reboot applies it) and the host policy sets
on every RX 7900 XTX: a −100 mV voltage offset, a 350 W power cap, each card's
own stock clock ceiling, automatic GPU DPM, and CPU boost off. Stop restores the
cards' stock values. `strix_gpu_od.per_card` sets a different offset for one
card model, keyed by its PCI subsystem id. The reference host's published
results use this profile.

Optional fields, each left as the card has it when unset: `sclk_min_mhz` and
`sclk_max_mhz` (the clock floor and ceiling), `mclk_max_mhz` (the memory clock
ceiling), `power_profile_mode` (the `pp_power_profile_mode` index, 5 =
COMPUTE), and `fan_zero_rpm` / `fan_minimum_pwm` (the card's own fan curve).
Each is read back after the apply, and stop restores the values the cards had.
The NemoChonk Flash two-card release sets all of them to the reference host's
two Sapphire Nitro+ cards (−125 mV, 402 W, 500–2910 MHz, memory 1250 MHz,
COMPUTE, fans at least 100 %); its published results use that profile.

## Updates and rollback

Package updates never restart the model service: needrestart leaves every
`strix-*` unit running after a library update
(`/etc/needrestart/conf.d/strix-halo.conf`). Restart it with `bin/strixctl stop`
and `bin/strixctl start` when no request runs.

Persistent model service changes are made through release manifests and roles.
Do not edit the active systemd unit, GRUB drop-in, hardware policy, DKMS files,
or immutable release-directory content manually.

An update requires a new or reviewed immutable manifest, successful lint and
validation, installation, live verification, and benchmark evidence. Rollback
uses the same path: check out a prior repository tag and install its manifest.
Retained release-specific artifacts are reused only after identity checks.
