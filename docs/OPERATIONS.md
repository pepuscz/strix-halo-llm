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
before the unit fails. On stop it returns all three fans to firmware-auto. Verify checks API and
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
A file whose marker still matches its device, inode, size and modification time
skips the fetch step and its wait; only missing files and files without a current
marker are downloaded, adopted from a seed or hashed.

## Optional GPU tuning

The Maya DS4 EXL3 releases carry an OverDrive profile, off by default. With
`strix_gpu_od_enabled: true` the platform role adds
`amdgpu.ppfeaturemask=0xfff7ffff` (a reboot applies it) and the host policy sets
on every RX 7900 XTX: a −100 mV voltage offset, a 350 W power cap, each card's
own stock clock ceiling, automatic GPU DPM, and CPU boost off. Stop restores the
cards' stock values. `strix_gpu_od.per_card` sets a different offset for one
card model, keyed by its PCI subsystem id. The reference host's published
results use this profile.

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
