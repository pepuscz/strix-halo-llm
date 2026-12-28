#!/usr/bin/env python3
"""Validate immutable release pins and the public-data boundary."""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import yaml


HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ALLOWED_ARTIFACT_HOSTS = {"github.com", "huggingface.co", "archive.ubuntu.com", "repo.amd.com", "repo.radeon.com", "launchpadlibrarian.net"}
TEXT_SUFFIXES = {"", ".cfg", ".in", ".j2", ".json", ".md", ".patch", ".py", ".sh", ".txt", ".yml", ".yaml"}
SYSTEMS = {
    "strata-qwen-q4xl": ("Strata HIP UD-Q4_K_XL", "strata"),
    "vulkan-iq3xxs": ("Strix Halo llama.cpp Vulkan IQ3_XXS", "vulkan"),
    "rocm-rocmfpx": ("Lucebox ROCm ROCmFPX", "rocm"),
    "maya-ds4-gsq-dual-xtx": ("Maya DS4 HIP GSQ-RCO IQ2_XS dual RX 7900 XTX", "maya"),
    "maya-ds4-exl3-dual-xtx": ("Maya DS4 HIP EXL3 2.25 bpw dual RX 7900 XTX", "maya"),
    "maya-ds4-exl3-apu": ("Maya DS4 HIP EXL3 2.25 bpw Radeon 8060S", "maya"),
    "maya-ds4-exl3-single-xtx": ("Maya DS4 HIP EXL3 2.25 bpw single RX 7900 XTX", "maya"),
    "maya-ds4-exl3-268-dual-xtx": ("Maya DS4 HIP EXL3 2.68 bpw dual RX 7900 XTX", "maya"),
    "maya-ds4-exl3-1214-29-dual-xtx": ("Maya DS4 HIP EXL3 2.9 bpw (1214) dual RX 7900 XTX", "maya"),
    "maya-glm-dual-xtx": ("Maya HIP Maya-M IQ2_S dual RX 7900 XTX", "maya"),
    "maya-nemochonk-flash-exl3-dual-xtx": ("Maya HIP EXL3 3.0 bpw dual RX 7900 XTX", "maya"),
    "maya-nemochonk-flash-exl3-single-xtx": ("Maya HIP EXL3 3.0 bpw single RX 7900 XTX", "maya"),
    "maya-nemochonk-flash-exl3-apu": ("Maya HIP EXL3 3.0 bpw Radeon 8060S", "maya"),
}
# A pin or result the qualified host has yet to supply. A manifest holding one, alone or in a sentence, is a draft:
# it fails validation (preflight refuses a draft whose install pins are PENDING).
PENDING = "PENDING"
PENDING_WORD = re.compile(r"\bPENDING\b")
# The model family each Maya system builds; the DeepSeek release predates strix_maya.family, so absent means deepseek.
MAYA_FAMILIES = {"maya-ds4-gsq-dual-xtx": "deepseek", "maya-ds4-exl3-dual-xtx": "deepseek",
                 "maya-ds4-exl3-single-xtx": "deepseek", "maya-ds4-exl3-apu": "deepseek",
                 "maya-ds4-exl3-268-dual-xtx": "deepseek", "maya-ds4-exl3-1214-29-dual-xtx": "deepseek",
                 "maya-glm-dual-xtx": "glm",
                 "maya-nemochonk-flash-exl3-dual-xtx": "nemochonk", "maya-nemochonk-flash-exl3-single-xtx": "nemochonk",
                 "maya-nemochonk-flash-exl3-apu": "nemochonk"}
# turboderp's EXL3 on two cards (tensor parallel) and on one (for a host without a second card), and their manifests
EXL3_SYSTEMS = {"maya-ds4-exl3-apu": "maya-ds4-exl3-apu-1m.yml","maya-ds4-exl3-dual-xtx": "maya-ds4-exl3-dual-xtx-1m.yml",
                "maya-ds4-exl3-single-xtx": "maya-ds4-exl3-single-xtx-1m.yml",
                "maya-ds4-exl3-268-dual-xtx": "maya-ds4-exl3-268-dual-xtx-1m.yml",
                "maya-ds4-exl3-1214-29-dual-xtx": "maya-ds4-exl3-1214-29-dual-xtx-1m.yml"}
# turboderp's EXL3 2.68 bpw on two cards: 41 shards (the same Engram file), production's pool fill
# (DS4_SETTLE_POOL, DS4_SETTLE_POOL_PROMPT) and reads under 384 tokens through the window path (on the chunk path its
# experts that only the drive holds are copied whole); its own state folder
EXL3_268 = "maya-ds4-exl3-268-dual-xtx"
EXL3_268_ENV = {"DS4_SETTLE_POOL": "1", "DS4_SETTLE_POOL_PROMPT": "1024", "DS4_CHUNK_MIN": "384"}
# Mia-AiLab's EXL3 2.9 bpw of DeepSeek-V4.1-Flash-1214 on two cards: the 2.68 release's engine and settings; 41 shards
# without an Engram file - 1214's Engram tables are in the base model's last two shards (strix_extra_artifacts, the
# same folder); the expert profile calibrated on 1214's router
MIA29 = "maya-ds4-exl3-1214-29-dual-xtx"
MIA29_EXTRA = {"model-00047-of-00048.safetensors", "model-00048-of-00048.safetensors"}
SINGLE_SYSTEMS = {"maya-ds4-exl3-single-xtx", "maya-nemochonk-flash-exl3-single-xtx"}
# the Radeon 8060S alone, no RX 7900 XTX
APU_SYSTEMS = {"maya-ds4-exl3-apu", "maya-nemochonk-flash-exl3-apu"}
# the single-card release's prompt chunk and what its tuning changed from the dual release's settings (one card lends
# no VRAM to the prompt path, so its chunk buffers stay: 8K chunks leave ~200 more experts in VRAM; the 8060S's pool
# 113 GB; the DSpark blocks' experts all in the pool, VRAM for the trunk's) - --bench 46.8 / 45.5 against 44.5 / 42.7 /
# 43.1 tok/s, prompts 2K / 8K +3 % / +2 %
SINGLE_CHUNK = "8192"
SINGLE_ENV = {"DS4_HELPER_GB": "113", "DS4_DRAFT_VRAM": "0,0,0"}
# turboderp's EXL3 repo: 26 shards, its Engram tables (FP8) and the files the engine source's pack.py reads; the
# DSpark drafter and its markov head are inside the shards.
EXL3_SHARDS = tuple(f"model-{i:05d}-of-00026.safetensors" for i in range(1, 27))
EXL3_OTHER_FILES = {"ngram_embedding.safetensors", "model.safetensors.index.json", "config.json",
                    "quantization_config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja",
                    "LICENSE", "README.md"}
EXL3_FILES = {*EXL3_SHARDS, *EXL3_OTHER_FILES}
EXL3_268_FILES = {*(f"model-{i:05d}-of-00041.safetensors" for i in range(1, 42)), *EXL3_OTHER_FILES}
MIA29_FILES = EXL3_268_FILES - {"ngram_embedding.safetensors"}
EXL3_PACK_TOOLS = ("tools/ds4/pack.py", "tools/ds4/st.py", "tools/ds4/engram_hash.py", "tools/ds4/chat_template.jinja")
MAYA_FILES = Path("ansible/roles/maya_runtime/files")
# compat-bf16.json is not here: it names the model shard it was packed from, so it is pinned normalized.
GLM_PACK_FILES = {
    "dense.bin", "index.txt", "native_experts.txt", "tokenizer/chat_template.jinja", "tokenizer/merges.txt",
    "tokenizer/token_type.json", "tokenizer/tokenizer.json", "tokenizer/vocab.json",
}
# Mistral 5 Flash (NemoChonk-Flash-422B-A24B-Preview): Mia-AiLab's EXL3 3.0 bpw, packed on the host into maya-nemochonk's
# split GGUF (the 36 shards consumed by the pack), with the MTP drafter made from ggml-org's MTP GGUF and TensorFold's
# calibrated EXL3 experts. Its tools are the engine source's own at the pinned tag.
NEMOCHONK = "maya-nemochonk-flash-exl3-dual-xtx"
# the same release on one card (v3): the tensor-parallel layout with one lead card and the two-card prompt family (sub-batches,
# lend room, flow ring, parallel promote, 32-pair passes, helper ahead); left out are the knobs that act between cards (the
# pair all-reduce split, KV host share, room, prefill DMA, the second card's NT loads) and the late MoE partial (427: with one
# lead card it only adds a wait - --bench decode 22.1 -> 27.6/29.3, 2K 230 -> 311); added are the drafter shared with the
# trunk, F32 decode all-reduce and the 8060S helper's experts off WMMA (426 K3: KL 0.00336, gate 0.0035). The idle settle
# stays (431: follow-ups on the 126K code conversation 27.3 -> 31.1 tok/s, verify a step ~-20 % vs the same turns without it)
NEMOCHONK_SINGLE = "maya-nemochonk-flash-exl3-single-xtx"
NEMOCHONK_SINGLE_DROP = ("MAYA_NC_TP_MIXED_ROOM_MIB", "MAYA_NC_KV_HOST_SHARE", "MAYA_NC_MOE_LATE_PART",
                         "MAYA_NC_EXL3_NT1", "MAYA_NC_DENSE_EXL3_NT1", "MAYA_NC_TP_PREFILL_DMA",
                         "MAYA_NC_PROMPT_EXP_AR")
# two cards (v6): nontemporal weight loads on both RX 7900 XTX and the split dense reduce folded into its last slice
# (394: --bench decode a round -5.1 % at the release's KL)
# and the prompt's all-reduces done by the cards' kernels, not the host copy round trip (408: the round trip's
# host wait stalled ~1 load in 9; equal --bench and real-code speed without it)
NEMOCHONK_DUAL_ADD = {"MAYA_NC_EXL3_NT0": "1", "MAYA_NC_EXL3_NT1": "1", "MAYA_NC_DENSE_EXL3_NT0": "1",
                      "MAYA_NC_DENSE_EXL3_NT1": "1", "MAYA_NC_DENSE_FOLD": "1", "MAYA_NC_TP_PREFILL_DMA": "0",
                      # (v7: the prompt lend room and flow from 16K through a host ring, the parallel promote, the
                      #  32-pair expert passes and the routed experts beside the mixer all-reduce)
                      "MAYA_NC_PROMPT_FLOW_MIN": "16384", "MAYA_NC_PROMPT_FLOW_RING": "8", "MAYA_NC_LEND_ROOM": "1",
                      "MAYA_NC_LEND_STEP_MIN": "16384", "MAYA_NC_PROM_PAR": "1", "MAYA_NC_EXL3_WMMA_SYNC": "32",
                      "MAYA_NC_PROMPT_EXP_AR": "1",
                      # (v8: the helper gets the next prompt sub-batch's request before the pair all-reduce)
                      "MAYA_NC_PROMPT_HELPER_AHEAD": "1"}
NEMOCHONK_SINGLE_ADD = {"MAYA_NC_MTP_SHARE": "1", "MAYA_NC_AR_F16": "0", "MAYA_NC_EXL3_WMMA1": "0",
                        # (v4: no NVMe lookahead for a prompt step that reads its blocks whole, the decode lookahead
                        #  behind the helper's request, the router's F32 rows two to a workgroup - 454: 32K decode
                        #  after 60 s +25.7 % with drafts and tokens equal, prompts +1 %)
                        "MAYA_NC_SSD_AHEAD_WHOLE_SKIP": "1", "MAYA_NC_SSD_AHEAD_LATE": "1", "MAYA_NC_F32_ROWS_WG": "2"}
# the same release on the Radeon 8060S alone (no RX 7900 XTX): one integrated device is the engine's one-GPU tiered
# layout - the hottest experts in its unified-memory pool, the rest read from the drive - so the helper, tensor-parallel,
# KV-ring/mirror and SSD-schedule knobs are inert there and left out; KV streaming off (--kv-streaming off, no
# --kv-resident), since a host KV would come out of the same unified-memory headroom; its own settings stated in full
# (the state folder's expert profile added by the validator); the indexer at decode on the scalar kernel (F32
# queries) with 16-bit keys: the 8060S's own kernels left the WMMA/4-bit indexer just over the KL gate
NEMOCHONK_APU = "maya-nemochonk-flash-exl3-apu"
NEMOCHONK_APU_ENV = {
    "MAYA_NC_UMA_HEADROOM_GIB": "16", "MAYA_NC_UMA_DIRECT": "0", "MAYA_NC_WS_MARGIN_MIB": "3072",
    "MAYA_NC_BATCH_MAX": "4096", "MAYA_NC_HIP_WMMA_MQA_Q8": "1", "MAYA_NC_EXL3_WMMA": "16", "MAYA_NC_DENSE_EXL3": "1",
    "MAYA_Q4_SNAPSHOT_MIB": "1983", "MAYA_NC_SSD_CACHED": "1", "MAYA_NC_SSD_KEEP_GIB": "10",
    "MAYA_NC_SPARSE_ROWS": "256", "MAYA_NC_IDX_WMMA8": "1", "MAYA_NC_IDX_WMMA8_DECODE": "0",
    "MAYA_NC_ROUTE_WMMA": "2", "MAYA_NC_MTP_MIN_K": "1", "MAYA_NC_MTP_SHARE": "1", "MAYA_NC_MTP_FULL_VRAM": "1",
    "MAYA_NC_POST_PROMPT_WARM": "16",
    # (v2: the 32-pair expert passes - 426: 2K +4.4 %/+5.1 %, 8K +4.6 %/+4.8 %, 32K +6.2 %/+6.3 %, decode flat, outputs
    #  byte-identical)
    "MAYA_NC_EXL3_WMMA_SYNC": "32",
    # (v3: the next block's likely NVMe experts read into the page cache during this block - 434: --bench decode
    #  +14 %/+15 %, 32K decode +11 %/+19 %, prompts +10-18 %, answers byte-identical)
    "MAYA_NC_SSD_AHEAD": "1",
    # (v5: NVMe reads cut into 1 MiB pieces shared by the reader threads - 443: fresh 32K decode +8.6 %/+7.6 %,
    #  answers and drafts identical; and a 10 GiB page-cache keep set, KEEP_GIB above - 446/447: 6 GiB +1.6/+2.9 %, 10 GiB +2.0/+0.6 % more)
    "MAYA_NC_SSD_SPLIT_KB": "1024",
    # (v4: 4,096-row prompt steps, the one-device cap - each step streams the NVMe tier's experts once, so the bytes a
    #  prompt token reads halve; 436: --bench 8K +29 %/+30 %, 32K +16 %/+15 %, answers byte-identical; BATCH_MAX above)
}
NEMOCHONK_SHARDS = tuple(f"model-{i:05d}-of-00036.safetensors" for i in range(1, 37))
NEMOCHONK_FILES = {*NEMOCHONK_SHARDS, "LICENSE.md", "config.json", "model.safetensors.index.json", "params.json",
                   "quantization_config.json", "tekken.json", "tokenizer.json", "tokenizer_config.json"}
NEMOCHONK_PACK_TOOLS = ("tools/nemochonk/pack_exl3.py", "tools/nemochonk/exl3_format.py",
                        "tools/nemochonk_extract_tokenizer.py", "tools/gguf_reader.py", "tools/nemochonk/tf_mtp_pack.cpp",
                        "tools/nemochonk/mtp_exl3.cpp")
NEMOCHONK_TOKENIZER_FILES = {"chat_template.jinja", "merges.txt", "token_type.json", "tokenizer.json", "vocab.json"}
NEMOCHONK_MTP_BASE = ("ggml-org/NemoChonk-Flash-422B-A24B-Preview-GGUF", "mtp-ggml",
                      "mtp-NemoChonk-Flash-422B-A24B-Preview-MXFP4.gguf")
NEMOCHONK_MTP_EXPERTS = ("jayleaton/NemoChonk-Flash-422B-A24B-EXL3-TensorFold", "mtp-tensorfold", "head-mtp.safetensors")
# conversations kept on the drive, as the DeepSeek releases (dual v9, single v5, APU v6): five sessions set aside, each in
# a file of its own in the state folder's nc-slots (32 GiB together, a write leaves 8 GiB free), none in RAM - the RAM is
# the expert cache; the files are written through and dropped from the page cache, and stay across restarts
NEMOCHONK_SLOTS = {"MAYA_NC_SLOT_KEEP": "1", "MAYA_NC_SLOT_CAP": "5", "MAYA_NC_SLOT_DIR_MIB": "32768"}
# the production engine settings (the state folder's expert profile added by the validator)
NEMOCHONK_ENV = {
    "MAYA_NC_DECODE_HELPER_ALL": "0", "MAYA_NC_PROFILE_SAVE_S": "600", "MAYA_NC_TIER_STATS": "1", "MAYA_NC_KV_MIRROR": "1", "MAYA_NC_KV_MIRROR_MIB": "1000", "MAYA_NC_HIP_WMMA_MQA_Q8": "1", "MAYA_NC_UMA_HEADROOM_GIB": "16",
    "MAYA_NC_EXL3_WMMA": "16", "MAYA_NC_TP_MIXED": "1", "MAYA_NC_DENSE_EXL3": "1", "MAYA_NC_KV_IDX_HOST": "1",
    "MAYA_Q4_SNAPSHOT_MIB": "1983", "MAYA_NC_TP_MIXED_ROOM_MIB": "950,1300", "MAYA_NC_SSD_LATE": "1",
    "MAYA_NC_PROMPT_SUBBATCH": "4", "MAYA_NC_PROMPT_LEND": "16", "MAYA_NC_PROMPT_FLOW": "64",
    "MAYA_NC_KV_RING_GROW": "32768,131072", "MAYA_NC_KV_RING_STEP": "16384", "MAYA_NC_KV_RING_TAPER": "163840,32768", "MAYA_NC_KV_IDX_GROW": "1048576",
    "MAYA_NC_IDX_LEAD_FIT": "1", "MAYA_NC_KV_HOST_SHARE": "1", "MAYA_NC_KV_IDX_RESIDENT": "32768",
    "MAYA_NC_SSD_CACHED": "1", "MAYA_NC_SSD_AHEAD": "1", "MAYA_NC_MOE_LATE_PART": "1", "MAYA_NC_SETTLE_IDLE_MS": "500",
    "MAYA_NC_TP_FLAG_SYNC": "1", "MAYA_NC_SETDEV_CACHE": "1", "MAYA_NC_DECODE_NOSYNC": "1", "MAYA_NC_SSD_PREFETCH": "3",
    "MAYA_NC_KV_HOST_LAZY": "1024", "MAYA_NC_SPARSE_ROWS": "256", "MAYA_NC_IDX_WMMA8": "1", "MAYA_NC_IDX_WMMA8_DECODE": "1", "MAYA_NC_IDX_Q4": "1",
    "MAYA_NC_SSD_KEEP_GIB": "auto", "MAYA_NC_ROUTE_WMMA": "2", "MAYA_NC_GDP_WY_T32": "0", "MAYA_NC_HELPER_DRAFT": "1",
    "MAYA_NC_TP_EXP_OVERLAP": "1", "MAYA_NC_LAUNCH_FIRST": "1", "MAYA_NC_MTP_MIN_K": "1", "MAYA_NC_POST_PROMPT_WARM": "16", "MAYA_NC_MTP_PROMPT_LEAN": "1",
}
GLM_HIPBLASLT_TABLES = tuple(f"{arch}-glm-hipblaslt-{version}.txt"
                             for arch in ("gfx1100", "gfx1151") for version in ("100202", "100401", "100500"))
FORBIDDEN_PUBLIC_PATTERNS = {
    "macOS home path": re.compile(r"/Users/[^/\s]+/"),
    "private IPv4 address": re.compile(r"(?<![0-9])(?:10|192\.168)\.(?:[0-9]{1,3}\.){2}[0-9]{1,3}(?![0-9])"),
    "SSH private key": re.compile(r"BEGIN (?:OPENSSH|RSA|EC|DSA) PRIVATE KEY"),
    "Ansible inline password": re.compile(r"ansible_(?:password|become_pass|ssh_pass)\s*:", re.I),
    "casual system label": re.compile(r"\bnathan\b", re.I),
    "competition-log label": re.compile(r"\b(?:winner|challenger)\b", re.I),
}


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def require_sha(value: object, label: str, pattern: re.Pattern[str] = HEX64) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        fail(f"{label} has an invalid digest")


def require_url(value: object, label: str) -> None:
    parsed = urlparse(str(value))
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_ARTIFACT_HOSTS:
        fail(f"{label} is not an allowed HTTPS publisher URL: {value}")


def pending_fields(node: object, path: str = "") -> list[str]:
    """Every dotted path in a manifest whose value is or contains PENDING."""
    if isinstance(node, dict):
        return [found for key, value in node.items() for found in pending_fields(value, f"{path}.{key}" if path else str(key))]
    if isinstance(node, list):
        return [found for index, value in enumerate(node) for found in pending_fields(value, f"{path}[{index}]")]
    return [path] if isinstance(node, str) and PENDING_WORD.search(node) else []


def validate_manifest(path: Path, root: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data.get("strix_release_schema") != 1:
        fail("unsupported strix_release_schema")

    system = data.get("strix_system", {})
    expected = SYSTEMS.get(system.get("id"))
    if expected != (system.get("name"), system.get("engine")):
        fail("non-canonical strix_system identity")
    pending = pending_fields(data)
    if pending:
        maya = data.get("strix_maya") or {}
        inputs = [maya.get("requirements_lock"), (maya.get("expert_profile") or {}).get("file")]
        missing = "".join(f"; build input missing: {MAYA_FILES / name}" for name in inputs
                          if name and not (root / MAYA_FILES / name).is_file())
        fail(f"draft release: {len(pending)} value(s) are PENDING until the qualified host supplies them: "
             + ", ".join(pending) + missing)

    service = data["strix_service"]
    required_context = {"vulkan": 524288, "rocm": 131072, "strata": 262144, "maya": 524288}[system["engine"]]
    if system["id"] in EXL3_SYSTEMS or system["id"] in (NEMOCHONK, NEMOCHONK_SINGLE, NEMOCHONK_APU):
        required_context = 1048576   # the EXL3 releases are qualified at 1M
    if service["context"] != required_context:
        fail(f"{system['name']} release must allocate exactly {required_context} tokens")
    if service["minimum_effective_non_cma_kib"] < 2 * 1024 * 1024:
        fail("effective non-CMA memory floor is below 2 GiB")
    # The large envelope: Strata, and the GLM engine's pinned RAM tier; DeepSeek's mmap regime keeps 118G / 120G.
    large = system["engine"] == "strata" or system["id"] == "maya-glm-dual-xtx"
    envelope = ("123G", "125G") if large else ("118G", "120G")
    if (service["memory_high"], service["memory_max"]) != envelope:
        fail("cgroup memory envelope drifted")
    if service["memory_swap_max"] != 0:
        fail("swap must remain disabled")
    if system["engine"] == "vulkan" and service.get("sampling") != {
        "temperature": 1.0,
        "top_p": 0.95,
        "top_k": 0,
        "min_p": 0.0,
    }:
        fail("Vulkan server sampling defaults drifted from the qualified profile")

    target = data["strix_target"]
    files = target["files"]
    if not files or sum(item["size"] for item in files) != target["total_size"]:
        fail("target file total does not match declared total_size")
    for index, artifact in enumerate(files, start=1):
        require_sha(artifact["sha256"], f"target file {index}")
    if system["engine"] not in ("strata", "maya"):
        require_sha(data["strix_draft"]["sha256"], "draft")
    require_sha(data["strix_ryzenadj"]["tested_binary_sha256"], "RyzenAdj binary")
    require_sha(data["strix_runtime"]["source_commit"], "runtime source commit", HEX40)
    require_sha(data["strix_runtime"]["server_sha256"], "runtime server")

    if system["engine"] == "vulkan":
        if len(files) != 4:
            fail("Strix Halo llama.cpp Vulkan IQ3_XXS requires four target files")
        runtime = data["strix_runtime"]
        require_url(runtime["archive_url"], "runtime archive_url")
        require_url(runtime["manifest_url"], "runtime manifest_url")
        if runtime["manifest_name"] != "MANIFEST.txt" or runtime["manifest_size"] <= 0:
            fail("runtime manifest metadata is invalid")
        require_url(data["strix_vulkan_loader"]["url"], "Vulkan loader URL")
        for key in ("archive_sha256", "manifest_sha256", "launcher_sha256"):
            require_sha(runtime[key], f"runtime {key}")
        require_sha(runtime["vulkan_backend_sha256"], "runtime Vulkan backend")
        if "patch" in runtime or "overlay_name" in runtime:
            fail("the official v0.7.0 Vulkan runtime must not use a local overlay")
        vulkan_environment = data.get("strix_vulkan_environment", {})
        if "GGML_VK_LIGHTNING_INDEXER_SMALL_CM" in vulkan_environment:
            fail("the official v0.7.0 indexer routing must not be overridden")
        if vulkan_environment.get("GGML_VK_MMID_M128") != "1":
            fail("the qualified M128 Vulkan tuning is not enabled")
        for key in ("sha256", "library_sha256"):
            require_sha(data["strix_vulkan_loader"][key], f"Vulkan loader {key}")
        governor = data["strix_fan"].get("governor", {})
        if governor != {
            "enabled": True,
            "implementation_sha256": '3747bd714c1614c937bc10b0b8694a59f5e44674e7f73283781b1ca4e36ae4ef',
            "interval_seconds": 1,
            "idle_seconds": 300,
            "busy_threshold_pct": 5,
            "fail_safe_state": "max",
        }:
            fail("demand-based fan governor drifted from the qualified policy")
        governor_path = root / "ansible/roles/fan/files/strix-fan-governor"
        require_sha(governor["implementation_sha256"], "fan governor")
        if hashlib.sha256(governor_path.read_bytes()).hexdigest() != governor["implementation_sha256"]:
            fail("fan governor implementation hash drifted")
    elif system["engine"] == "strata":
        if len(files) != 4 or service["parallel_slots"] != 4:
            fail("Strata requires four target shards and four sessions")
        runtime, native = data["strix_runtime"], data["strix_strata"]
        require_url(runtime["repository"], "Strata repository")
        require_sha(runtime["source_tree"], "Strata source tree", HEX40)
        require_sha(runtime["tag_object"], "Strata tag object", HEX40)
        if runtime["tag_object"] != runtime["source_commit"] or runtime["tag_object_type"] != "commit":
            fail("the qualified lightweight tag must identify its exact commit")
        require_sha(runtime["ggml_commit"], "ggml source", HEX40)
        require_sha(runtime["ggml_archive_sha256"], "ggml archive")
        require_url(runtime["ggml_archive_url"], "ggml archive")
        require_url(native["sdk_url"], "Strata ROCm SDK")
        require_sha(native["sdk_sha256"], "Strata ROCm SDK")
        for key in ("requirements_sha256", "pack_dense_sha256", "mtp_experts_sha256", "mtp_dense_sha256", "draft_vocab_sha256"):
            require_sha(native[key], key)
        lock = root / "ansible/roles/strata_runtime/files/requirements.lock"
        if hashlib.sha256(lock.read_bytes()).hexdigest() != native["requirements_sha256"]:
            fail("Strata Python lock digest drifted")
        tensors = root / "ansible/roles/strata_runtime/files" / data["strix_draft"]["tensor_manifest"]
        if hashlib.sha256(tensors.read_bytes()).hexdigest() != data["strix_draft"]["tensor_manifest_sha256"]:
            fail("MTP tensor manifest drifted")
        tensor_data = json.loads(tensors.read_text())
        if len(tensor_data) != 31:
            fail("MTP requires the 31 pinned tensors")
        for tensor in tensor_data:
            require_sha(tensor["sha256"], tensor["name"])
        cfg = native["server"]
        args = cfg["args"]
        expected = {"--prefill": "8192", "--expert-cache": "24576", "--kv": "int8", "--pcie-frac": "0", "--adapt-every": "1000000", "--max-context": "262144", "--mtp-q4": "all", "--spec": "4"}
        if cfg["parallel"] != 4 or cfg["env"]["STRATA_QFUSE"] != "0" or "--batch-mtp" in args or "--no-prefill-borrow" not in args:
            fail("Strata serving configuration differs from the qualified recipe")
        for flag, value in expected.items():
            if flag not in args or args[args.index(flag) + 1] != value:
                fail("qualified Strata option drifted: " + flag)
        for digest in native["tokenizer_sha256"].values():
            require_sha(digest, "tokenizer")
        if service["minimum_effective_non_cma_kib"] != 8 * 1024 * 1024:
            fail("Strata requires the qualified 8 GiB non-CMA floor")
        quality = data["strix_qualification"]["answer_quality"]
        if quality["total"] != 30 or quality["quality_checkpoint_max_prompt_tokens"] >= 8192:
            fail("Strata short-quality cap compatibility is invalid")
    elif system["engine"] == "maya":
        validate_maya(data, root)
    else:
        if len(files) != 1:
            fail("Lucebox ROCm ROCmFPX requires one target file")
        runtime = data["strix_runtime"]
        rocm = data["strix_rocm"]
        require_url(runtime["repository"], "ROCm runtime repository")
        require_sha(runtime["submodule_commit"], "runtime submodule commit", HEX40)
        require_sha(runtime["source_diff_sha256"], "runtime source diff")
        require_sha(rocm["rocwmma_commit"], "rocWMMA commit", HEX40)
        qualified_paths = (
            rocm.get("qualified_source_path"),
            rocm.get("qualified_build_path"),
            rocm.get("qualified_rocwmma_path"),
        )
        if qualified_paths != (
            "/opt/m5/src/lucebox-050-pr667-5eb4fbe",
            "/opt/m5/src/lucebox-050-pr667-5eb4fbe/server/build-qualified",
            "/opt/m5/src/rocWMMA-rocm-7.1.1-public-v2",
        ):
            fail("ROCm absolute build paths drifted from the qualified ELF inputs")
        for patch in rocm["patches"]:
            require_sha(patch["sha256"], f"patch {patch['name']}")
            patch_path = root / "patches" / patch["name"]
            if not patch_path.is_file():
                fail(f"missing public patch: {patch['name']}")
            actual = hashlib.sha256(patch_path.read_bytes()).hexdigest()
            if actual != patch["sha256"]:
                fail(f"public patch hash drifted: {patch['name']}")

    if data.get("strix_artifact_seed_paths"):
        fail("public manifest contains machine-local artifact seeds")
    if data.get("strix_runtime_archive_seed_path"):
        fail("public manifest contains a machine-local runtime seed")
    if data.get("strix_runtime_manifest_seed_path"):
        fail("public manifest contains a machine-local runtime manifest seed")
    if data.get("strix_vulkan_loader_seed_path"):
        fail("public manifest contains a machine-local Vulkan loader seed")
    return data


def require_build_inputs(root: Path, pins: dict[str, str]) -> None:
    """Repository files the Maya runtime role installs, each pinned by digest; a missing one is an error."""
    for name, digest in pins.items():
        path = root / MAYA_FILES / name
        if not path.is_file():
            fail(f"Maya build input missing: {MAYA_FILES / name} (pinned {digest})")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            fail("Maya build input drifted: " + name)


def validate_maya(data: dict, root: Path) -> None:
    """Maya HIP on two RX 7900 XTX cards with the Radeon 8060S as the expert helper, for one model family."""
    family = data["strix_maya"].get("family", "deepseek")   # the DeepSeek release predates the family switch
    if family != MAYA_FAMILIES[data["strix_system"]["id"]]:
        fail(f"Maya family {family!r} does not match {data['strix_system']['id']}")
    service, runtime = data["strix_service"], data["strix_runtime"]
    rocm, maya = data["strix_rocm724"], data["strix_maya"]
    # The NemoChonk engine links no BLAS library and builds against the source's own ggml headers: no rocBLAS, no
    # llama.cpp archive; every other Maya engine has both.
    rocblas = data.get("strix_rocblas")
    if (family == "nemochonk") != (rocblas is None) or \
            (family == "nemochonk") != all(key not in runtime for key in ("ggml_commit", "ggml_archive_url")):
        fail("only the NemoChonk release builds without the per-architecture rocBLAS and the llama.cpp archive")
    single = data["strix_system"]["id"] in SINGLE_SYSTEMS
    apu = data["strix_system"]["id"] in APU_SYSTEMS
    # one card: a host with more installs it too and serves on one of them (preflight's at_least, the service's
    # gpu_from_topology); two cards: exactly two
    xtx = {"name": "AMD Radeon RX 7900 XTX", "pci_id": "1002:744c", "count": 1 if single else 2}
    if single:
        xtx["at_least"] = True
    if data["strix_platform"].get("discrete_gpus") != ([] if apu else [xtx]):
        fail("Maya Radeon 8060S declares no RX 7900 XTX card" if apu else
             "Maya single RX 7900 XTX requires at least one RX 7900 XTX card" if single else
             "Maya dual RX 7900 XTX requires exactly two RX 7900 XTX cards")
    if single != (maya.get("gpu_from_topology") is True) or (not single and "gpu_from_topology" in maya):
        fail("a single-card release numbers its GPUs from the host's topology (strix_maya.gpu_from_topology), "
             "a dual-card release by its fixed order")
    if apu != (maya.get("apu_from_topology") is True):
        fail("APU-only release requires topology-derived APU selection")
    require_sha(data["strix_target"]["revision"], "target revision", HEX40)
    require_url(runtime["repository"], "Maya repository")
    for key in ("tag_object", "source_tree", "upstream_commit"):
        require_sha(runtime[key], "Maya " + key, HEX40)
    if rocblas is not None:
        require_sha(runtime["ggml_commit"], "Maya ggml_commit", HEX40)
        require_url(runtime["ggml_archive_url"], "ggml archive")
        require_sha(runtime["ggml_archive_sha256"], "ggml archive")
        require_sha(runtime["ggml_tree_fingerprint"], "ggml tree")
    require_url(rocm["runfile_url"], "ROCm runfile")
    require_sha(rocm["runfile_sha256"], "ROCm runfile")
    require_sha(rocm["installer_script_sha256"], "ROCm installer")
    for deb in rocm["compat_debs"]:
        require_url(deb["url"], deb["file"])
        require_sha(deb["sha256"], deb["file"])
    for digest in rocm["file_sha256"].values():
        require_sha(digest, "ROCm runtime file")
    if rocblas is not None:
        require_url(rocblas["repository"], "rocBLAS repository")
        for key in ("tag_object", "commit", "tree", "patched_tree"):
            require_sha(rocblas[key], "rocBLAS " + key, HEX40)
        for deb in rocblas["deps"]:
            require_sha(deb["sha256"], deb["name"])
        patch = root / "patches" / rocblas["patch"]["name"]
        if hashlib.sha256(patch.read_bytes()).hexdigest() != rocblas["patch"]["sha256"]:
            fail("rocBLAS backport patch hash drifted")
    cfg = maya["server"]
    if cfg["gpu"] != ([0] if apu else [0, 1] if single else [0, 1, 2]) or cfg["port"] != service["port"] or \
            cfg["model_name"] != service["alias"]:
        fail("Maya server identity differs from the service contract")
    if rocblas is not None and cfg["lib_dirs"][0] != data["strix_paths"]["release"] + "/rocblas/install/lib":
        fail("the per-architecture rocBLAS must lead the engine's library path")
    if family == "glm":
        validate_maya_glm(data, root)
    elif family == "nemochonk":
        validate_maya_nemochonk(data, root)
    else:
        validate_maya_deepseek(data, root)


def validate_maya_deepseek(data: dict, root: Path) -> None:
    """Maya DS4 HIP Maya-S: tensor parallel over the two cards, DSpark drafting, the Radeon 8060S as the expert helper."""
    service, files = data["strix_service"], data["strix_target"]["files"]
    rocblas, maya, paths = data["strix_rocblas"], data["strix_maya"], data["strix_paths"]
    release, state = paths["release"], paths["state"]
    exl3 = data["strix_system"]["id"] in EXL3_SYSTEMS
    single = data["strix_system"]["id"] in SINGLE_SYSTEMS
    apu = data["strix_system"]["id"] in APU_SYSTEMS
    if exl3:
        sid = data["strix_system"]["id"]
        wanted = EXL3_268_FILES if sid == EXL3_268 else MIA29_FILES if sid == MIA29 else EXL3_FILES
        if {file["name"] for file in files} != wanted or len(files) != len(wanted) or \
                service["parallel_slots"] != 1:
            fail("Maya DS4 EXL3 requires the quant's pinned files and one session")
        extra = {(e["name"], e.get("local_subdirectory")) for e in data["strix_extra_artifacts"]}
        if sid == MIA29 and extra != {(name, maya.get("model_subdirectory")) for name in MIA29_EXTRA}:
            fail("Mia 2.9 needs 1214's Engram shards 47 + 48 beside its own")
    elif len(files) != 4 or service["parallel_slots"] != 1:
        fail("Maya DS4 dual RX 7900 XTX requires four target shards and one session")
    # The quant's folder under strix_paths.models (Maya-S's release predates the key), and its pack inside it.
    model_subdirectory = maya.get("model_subdirectory", "Maya-S")
    if not isinstance(model_subdirectory, str) or not model_subdirectory or \
            any(file.get("local_subdirectory") != model_subdirectory for file in files) or \
            maya["pack"] != paths["models"] + "/" + model_subdirectory + "/" + (
                "maya-ds4" if exl3 else
                "maya-ds4-dspark-hybrid" if data["strix_system"]["id"] == "maya-ds4-gsq-dual-xtx" else "maya-ds4-dspark"):
        fail("Maya DS4 target shards and pack must live in strix_maya.model_subdirectory under strix_paths.models")
    geometry = maya.get("ds4_geometry", {})
    if not isinstance(geometry, dict) or any(not isinstance(key, str) or not isinstance(value, str) or not value
                                              for key, value in geometry.items()):
        fail("strix_maya.ds4_geometry must map ds4.txt keys to their values as strings")
    # GSQ's qualified hybrid selects embedding/head from the side file and preserves522 native Q5_K entries.
    dense = maya.get("dense_q8_0")
    if dense is not None:
        if set(dense) != {"file", "converter", "converter_sha256", "size", "tensors", "from", "active_tensors"} or \
                not all(isinstance(dense[key], int) and dense[key] > 0 for key in ("size", "tensors")) or \
                dense["from"] != "Q5_K" or dense["active_tensors"] != ["embed.weight", "head.weight"] or \
                not re.fullmatch(r"[A-Za-z0-9._-]+", str(dense["file"])):
            fail("strix_maya.dense_q8_0 drifted")
        require_build_inputs(root, {dense["converter"]: dense["converter_sha256"]})
    for extra in data["strix_extra_artifacts"]:
        require_sha(extra["sha256"], extra["name"])
        require_sha(extra["revision"], extra["name"] + " revision", HEX40)
    files_dir = root / MAYA_FILES
    require_build_inputs(root, {
        "requirements.lock": maya["requirements_sha256"],
        "rocblas-stock-tensile.cmake": rocblas["initializer_sha256"],
        maya["expert_profile"]["file"]: maya["expert_profile"]["sha256"],
    })
    if (files_dir / maya["expert_profile"]["file"]).stat().st_size != maya["expert_profile"]["size"]:
        fail("expert profile size drifted")
    tool = maya["pack_tool"]
    if exl3:
        # The EXL3 pack is built by the engine source's own tools at the pinned tag (the markov head's names included).
        if set(tool) != {"files"} or set(tool["files"]) != set(EXL3_PACK_TOOLS):
            fail("the EXL3 pack is built with the engine source's tools/ds4/pack.py and its helpers")
        for digest in tool["files"].values():
            require_sha(digest, "EXL3 pack tool")
        if dense is not None:
            fail("the EXL3 release has no dense_q8_0 side file")
    else:
        require_url(tool["repository"], "pack tool repository")
        require_sha(tool["commit"], "pack tool commit", HEX40)
        require_sha(tool["pack_gguf_sha256"], "pack")
        require_sha(tool["chat_template_sha256"], "pack")
    for digest in (maya["pack_ds4_normalized_sha256"], *maya["pack_files"].values()):
        require_sha(digest, "pack")
    cfg = maya["server"]
    expected_args = ["--pack", maya["pack"], "--max-context", str(service["context"]),
                     *([] if single or apu else ["--tp", "2"]), "--vision", "off",
                     "--dspark", "on", "--threads", "on", "--mmap-experts", "on",
                     "--expert-profile", state + "/expert-profile.bin",
                     "--prefill-chunk", SINGLE_CHUNK if single else "16384" if exl3 else "32768"]
    if data["strix_system"]["id"] in ("maya-ds4-gsq-dual-xtx", *EXL3_SYSTEMS):
        expected_args += ["--suffix-draft", "0"]
    if apu:expected_args += ["--reserve-mib", "20480"]
    if cfg["args"] != expected_args:
        fail("qualified Maya DS4 arguments drifted")
    expected_env = {
        "DS4_COMMIT_CAP_GB": "145", "ROCBLAS_USE_HIPBLASLT": "0",
        "ROCBLAS_TENSILE_LIBPATH": release + "/rocm/lib/rocblas/library",
        # The Radeon 8060S as the expert helper, and the load checks the engine runs before it serves.
        "DS4_HELPER": "2", "DS4_HELPER_GB": "95", "DS4_WARM_CAP_GB": "14.9", "DS4_HELPER_CHECK": "1",
        "DS4_LANE_SPIN_US": "200", "DS4_HELPER_RECENT": "8", "DS4_Q8_BATCH": "1", "DS4_Q8_CHECK": "1",
        "DS4_TP_GGUF_UNEVEN": "1", "DS4_TP_CHECK": "1", "DS4_FLOW_TP": "1", "DS4_ATTN_WMMA": "1", "DS4_CHUNK_MIN": "512",
        "DS4_HC_FUSE": "2", "DS4_ROUTE_FUSE": "2", "DS4_DRAFT_VRAM": "96,48,32", "DS4_DRAFT_DEV": "1,0,0",
        "DS4_FLOW_HELPER": "1", "DS4_FLOW_PUMP_WAIT": "0", "DS4_YOCO_TP": "1", "DS4_TP_BORROW": "1",
        "DS4_ATTN_SLAB_MB": "64", "DS4_W16_MB": "128", "DS4_AR2": "2", "DS4_FLOW_DOWN_SHARE": "1",
        "DS4_AR2_DECODE": "1", "DS4_FLOW_DOWN_PART": "1", "DS4_DECODE_TRIM": "15",
        "DS4_LT_STORE": state + "/lt-picks.txt", "DS4_LT_VERBOSE": "1",
        # Conversations kept on disk in their own folder: each engine removes slot files that are not its model's.
        "MAYA_DS4_SLOT_KEEP": "1", "MAYA_DS4_SLOT_CAP": "16", "MAYA_DS4_SLOT_GB": "16",
        "MAYA_DS4_SLOT_DIR": state + "/ds4-slots",
    }
    if data["strix_system"]["id"] == "maya-ds4-gsq-dual-xtx":
        expected_env["MAYA_DS4_DSPARK_CUM"] = "0.35"
        expected_env["MAYA_DS4_RESTORE_TAIL"] = "0"
        expected_env["DS4_INDEX_TC"] = "1"
    if exl3:
        # turboderp's EXL3 read in place: the helper's pool, the lookahead and the lend for EXL3 (the release's PRs),
        # no GGUF-only flow / Q8 / borrow settings.  No DS4_COMMIT_CAP_GB: on Linux it made the engine charge the
        # XTX's experts to a Windows-style commit less the helper's whole pool, which kept 7.2 GB of experts off the
        # GPUs once the pool grew to 109 GB.
        for key in ("DS4_Q8_BATCH", "DS4_Q8_CHECK", "DS4_TP_GGUF_UNEVEN", "DS4_FLOW_TP", "DS4_HC_FUSE", "DS4_FLOW_HELPER",
                    "DS4_FLOW_PUMP_WAIT", "DS4_TP_BORROW", "DS4_FLOW_DOWN_SHARE", "DS4_FLOW_DOWN_PART",
                    "DS4_HELPER_RECENT", "DS4_COMMIT_CAP_GB"):
            del expected_env[key]
        expected_env.update({
            "DS4_DECODE_TRIM": "12", "DS4_INDEX_TC": "1", "MAYA_DS4_DSPARK_CUM": "0.35", "MAYA_DS4_RESTORE_TAIL": "0",
            "MAYA_DS4_HELPER_EXL3": "1", "MAYA_DS4_FLOW_HELPER": "1", "DS4_AHEAD_EXL3": "1", "DS4_EXL3_LEND": "1",
            "DS4_FLOW_STATS": "1",
            # every expert VRAM leaves over in the 8060S's pool but ~5 GB, the DSpark blocks' leftovers first (else they
            # come from the drive at a decode's first rounds), and those ~5 GB read ahead into RAM at load;
            # conversations past the first kept on disk, not in RAM
            "DS4_HELPER_GB": "109", "DS4_HELPER_DRAFT": "1", "DS4_WARM_CAP_GB": "6", "DS4_RAM_MARGIN_GB": "5",
            "MAYA_DS4_SLOT_RAM_GB": "1",
        })
    if single:
        # one card: no tensor-parallel group (its all-reduce and checks), no lend (the engine lends on a group only),
        # the 8060S second in the engine's GPU order, the DSpark blocks on the card
        for key in ("DS4_AR2", "DS4_AR2_DECODE", "DS4_YOCO_TP", "DS4_TP_CHECK", "DS4_EXL3_LEND"):
            del expected_env[key]
        expected_env.update({"DS4_HELPER": "1", "DS4_DRAFT_DEV": "0,0,0", **SINGLE_ENV})
    if exl3:
        expected_env.update({"DS4_DSPARK_SAMPLE":"1", "DS4_HC_FUSE":"2", "DS4_LIGHT_WIN":"8", "DS4_SETTLE_IDLE_MS":"500", "DS4_CHUNK_MIN":"128", "MAYA_DS4_PROMPT_LIGHT":"64"})
        # v10: a prompt chunk's read-ahead advises only the experts its copies read (each routed layer's picked file
        # experts), not every streamed expert of the layer (2.68 bpw: 513-token reads -30 %, decode after them +8 %
        # against no read-ahead)
        expected_env["DS4_READAHEAD_PICKED"] = "1"
    if apu:
        expected_env = {k:v for k,v in expected_env.items() if "HELPER" not in k and k not in ("DS4_AR2", "DS4_AR2_DECODE", "DS4_YOCO_TP", "DS4_TP_CHECK", "DS4_EXL3_LEND", "DS4_DRAFT_DEV", "DS4_DRAFT_VRAM")}
    if exl3 and not single and not apu:
        expected_env["MAYA_DS4_PROMPT_LIGHT"] = "64"
        # v6, short prompt reads: the run's devices polled every 1 ms, a chunk's mHC mixes in one kernel, each token's
        # light row sent to the helper once, the light cut 32 for chunks of up to 1,024 tokens, each Engram layer
        # waiting for its own table's rows, and reads of 64 tokens or more through the chunk path
        expected_env.update({"DS4_RUN_POLL_MS": "1", "DS4_HC_MIX_ROWS": "1", "DS4_LIGHT_X_ONCE": "1",
                             "DS4_PROMPT_LIGHT_SMALL": "32", "DS4_EG_LATE": "1", "DS4_CHUNK_MIN": "64"})
        # v8: the decode windows' two all-reduces a layer with FP16 on the wire, as a prompt chunk's (DS4_AR2=2)
        expected_env["DS4_AR2_DECODE"] = "2"
        # v9: the decode MoE's host answer added after that all-reduce (2.68 bpw since its v4: decode-path perplexity
        # equal, live turns +6.7 %)
        expected_env["DS4_MOE_LATE_PART"] = "1"
        # v11: both XTX read their EXL3 decode weight tiles as nontemporal loads (no Infinity Cache allocation, so the
        # streamed weights stop evicting what the cards read again: 2.25 bpw decode -2.1 % a round); not the 8060S
        # helper (DS4_HELPER 2: DRAM-bound, no gain)
        expected_env.update({"DS4_EXL3_NT": "3", "DS4_EXL3_NT2": "0"})
        # v12: a decode step's launches folded and overlapped, the same bits - each window's HC mix, split and norm in
        # one launch (HC_MSN); the late answer's wait reads the next layer's attention weights ahead (ATTN_PF); the
        # router pair's rows on the one-token kernel (ROUTER_ROWS 2); x's rows into the helper's request by the router
        # GEMV's launch (X_EARLY); the routing's top k by one warp (ROUTE_WARP); the KV rows' copies and finish in one
        # launch (KV_ONE) with q's rotation and the attention output's finish folded in (FIN_FOLD); the request
        # published by the routing's last block (PUB_FOLD); hc_post in the attention's all-reduce (AR_POST) and in the
        # late answer's add (LATE_POST)
        expected_env.update({"DS4_HC_MSN": "1", "DS4_ATTN_PF": "1", "DS4_ROUTER_ROWS": "2", "DS4_X_EARLY": "1",
                             "DS4_ROUTE_WARP": "1", "DS4_KV_ONE": "1", "DS4_FIN_FOLD": "1", "DS4_PUB_FOLD": "1",
                             "DS4_AR_POST": "1", "DS4_LATE_POST": "1"})
        # v13 (upstream v1.2.23): the 8060S's shared memory planned by the driver's figures - the engine's default since
        # v1.2.17 plans an APU's shared GPU memory within MemAvailable less a headroom and then refuses the fixed 109 GB
        # helper pool (DS4_HELPER_GB)
        expected_env["MAYA_DS4_UMA_CAP"] = "0"
    if data["strix_system"]["id"] in (EXL3_268, MIA29):
        expected_env.update(EXL3_268_ENV)
    if exl3 and single:
        # v6 on one card: the run's devices polled every 1 ms, each token's light row sent to the helper once, each
        # Engram layer waiting for its own table's rows; no HC_MIX_ROWS and no light cut (slower reads on one card),
        # reads of 128 tokens or more through the chunk path as before
        expected_env.update({"DS4_RUN_POLL_MS": "1", "DS4_LIGHT_X_ONCE": "1", "DS4_EG_LATE": "1"})
    if cfg["env"] != expected_env:
        drifted = sorted(key for key in set(cfg["env"]) | set(expected_env) if cfg["env"].get(key) != expected_env.get(key))
        fail("qualified Maya DS4 environment drifted: " + ", ".join(drifted))
    expected_identity = {
        "exe": release + "/source/build-hip/maya-ds4", "cwd": release + "/source", "tokenizer": maya["pack"] + "/tokenizer",
        "sampling": {"temperature": 1.0, "top_p": 1.0}, "reasoning_effort": "high", "backend": "hip",
        "host": service["host"], "log": state + "/native.log",
        "lib_dirs": [release + "/rocblas/install/lib", release + "/rocm/lib"],
    }
    for key, value in expected_identity.items():
        if cfg.get(key) != value:
            fail("qualified Maya DS4 server setting drifted: " + key)
    if exl3:
        # no background compaction while it serves: kcompactd moving pages the GPUs map stopped both XTX for 100-300 ms
        # in the first request after a load (the driver binds the process's host memory again)
        if data["strix_policy"].get("vm_compaction_proactiveness") != 0 or \
                data["strix_policy"].get("vm_watermark_boost_factor") != 0 or data["strix_policy"].get("vm_extfrag_threshold") != 1000:
            fail("the EXL3 release runs with vm.compaction_proactiveness and vm.watermark_boost_factor at 0 and extfrag_threshold at 1000")
        if apu and (data["strix_policy"].get("cpu_boost") != 0 or data["strix_policy"].get("gpu_dpm") != "auto"):
            fail("EXL3 APU policy must use CPU boost off and GPU DPM auto as measured")
        # (the EXL3 floor is the effective non-CMA memory the qualified run measured after its load, less a margin)
        if not 2 * 1024 * 1024 <= service["minimum_effective_non_cma_kib"] <= 14 * 1024 * 1024:
            fail("the EXL3 release's non-CMA floor must lie between 2 and 14 GiB")
    elif service["minimum_effective_non_cma_kib"] != 14 * 1024 * 1024:
        fail("Maya requires the qualified 14 GiB non-CMA floor")
    validate_deepseek_qualification(data["strix_qualification"], service["context"], reference=single or apu, cold_second=exl3)


def validate_deepseek_qualification(qualification: dict, context: int, reference: bool = False, cold_second: bool = False,
                                    points: int = 0, needle: bool = True,
                                    reference_id: str = "maya-ds4-exl3-dual-xtx") -> None:
    """The DeepSeek dual RX 7900 XTX qualification: answer quality, the eleven-point retrieval ladder and the real-code
    prompt on the installed service at the release's allocation, and the deepest needle."""
    sections = {"answer_quality", "retrieval_ladder", "long_context", "qualified_configuration"}
    if not reference and needle:sections.add("deep_needle")
    if set(qualification) != sections:
        fail("Maya DS4 qualification sections drifted")
    quality = qualification["answer_quality"]
    if reference:
        if quality != {"reference": reference_id}:
            fail(f"APU/single quality references the measured dual-card qualification ({reference_id}) only")
    else:
        scores = [quality.get(key) for key in ("coding", "gsm8k", "math", "total")]
        if not all(type(score) is int and 0 <= score <= 30 for score in scores) or sum(scores[:3]) != scores[3] or quality.get("thinking") is not False:
            fail("Maya DS4 answer-quality scores must be integers that sum to the total, without thinking")
    ladder = qualification["retrieval_ladder"]
    found = re.fullmatch(r"(\d+)/(\d+)", str(ladder.get("values")))
    if set(ladder) != {"allocation_tokens", "points", "values", "largest_input_tokens"} or \
            ladder["allocation_tokens"] != context or ladder["points"] != (points or (5 if cold_second else 11)) or \
            not 0 < ladder["largest_input_tokens"] < context or not found or \
            int(found.group(1)) > int(found.group(2)) or int(found.group(2)) != 5 * ladder["points"]:
        fail("Maya DS4 retrieval ladder must hold five or eleven five-value points at the release's allocation")
    long = qualification["long_context"]
    numbers = ("input_tokens", "output_tokens", "first_request_prefill_tokens_per_second",
               "first_request_decode_tokens_per_second", *(
                   ("second_run_prefill_tokens_per_second", "second_run_decode_tokens_per_second") if cold_second else
                   ("reused_prompt_cached_tokens", "reused_prompt_decode_tokens_per_second")))
    if set(long) != {"prompt_sha256", "allocation_tokens", *numbers}:
        fail("Maya DS4 long-context record drifted")
    require_sha(long["prompt_sha256"], "Maya DS4 long-context prompt")
    if long["allocation_tokens"] != context or not all(type(long[k]) in (int, float) and math.isfinite(long[k]) and long[k] > 0 for k in numbers) or not long["input_tokens"] < context:
        fail("Maya DS4 long-context record must hold positive readings on the release's allocation")
    if not cold_second and not long["reused_prompt_cached_tokens"] < long["input_tokens"]:
        fail("Maya DS4 long-context record must hold less than its input cached on reuse")
    if not reference and needle:
        needle = qualification["deep_needle"]
        if set(needle) != {"allocation_tokens", "input_tokens", "values", "measured"} or \
                needle["allocation_tokens"] != context or not 0 < needle["input_tokens"] < context or \
                not re.fullmatch(r"\d+/5", str(needle["values"])):
            fail("Maya DS4 deep-needle record drifted")
    if not isinstance(qualification["qualified_configuration"], str) or not qualification["qualified_configuration"]:
        fail("Maya DS4 qualification must state its qualified_configuration")


def validate_maya_nemochonk(data: dict, root: Path) -> None:
    """Maya HIP EXL3 3.0 bpw (Mistral 5 Flash): maya-nemochonk on the two cards tensor parallel in the mixed layout (or on
    one card in the lead + helper layout) with the Radeon 8060S as the expert helper, drafting with the MTP block, at a
    1M allocation with the KV history streamed; or on the Radeon 8060S alone in the one-GPU tiered layout, KV streaming
    off."""
    service, target, maya = data["strix_service"], data["strix_target"], data["strix_maya"]
    paths, files = data["strix_paths"], target["files"]
    release, models, state = paths["release"], paths["models"], paths["state"]
    sub = maya.get("model_subdirectory")
    if (target["repository"], target["quantization"], target["subdirectory"]) != \
            ("Mia-AiLab/NemoChonk-Flash-422B-A24B-Preview-EXL3-3.0bpw", "EXL3 3.0 bpw", "") or \
            {item["name"] for item in files} != NEMOCHONK_FILES or len(files) != len(NEMOCHONK_FILES) or \
            service["parallel_slots"] != 1:
        fail("Maya NemoChonk requires Mia-AiLab's pinned EXL3 3.0 bpw files and one session")
    require_sha(target["revision"], "target revision", HEX40)
    if not isinstance(sub, str) or not sub or any(item.get("local_subdirectory") != sub for item in files):
        fail("Maya NemoChonk files must live in strix_maya.model_subdirectory under strix_paths.models")
    # the pack deletes exactly the 36 safetensors shards once their parts are verified; the small files stay
    if {item["name"] for item in files if item.get("consumed_by_pack") is True} != set(NEMOCHONK_SHARDS) or \
            any("consumed_by_pack" in item and item["consumed_by_pack"] is not True for item in files):
        fail("the pack consumes exactly the 36 source shards (consumed_by_pack: true)")
    extras = data.get("strix_extra_artifacts") or []
    if [(e.get("repository"), e.get("local_subdirectory"), e.get("name"), e.get("subdirectory")) for e in extras] != \
            [(*NEMOCHONK_MTP_BASE, ""), (*NEMOCHONK_MTP_EXPERTS, "")]:
        fail("Maya NemoChonk downloads ggml-org's MTP GGUF and TensorFold's EXL3 MTP experts, in that order")
    for extra in extras:
        require_sha(extra["sha256"], extra["name"])
        require_sha(extra["revision"], extra["name"] + " revision", HEX40)
        if type(extra["size"]) is not int or extra["size"] <= 0 or "consumed_by_pack" in extra:
            fail(f"{extra['name']} must be pinned by a positive size and kept")
    if data["strix_draft"] != {"repository": extras[1]["repository"], "revision": extras[1]["revision"], "files": []}:
        fail("Maya NemoChonk's drafter is made on the host from its two pinned sources")
    if maya.get("requirements_lock", "requirements.lock") != "requirements.lock":
        fail("Maya NemoChonk uses the Maya Python lock, requirements.lock")
    profile = maya["expert_profile"]
    if set(profile) != {"file", "size", "sha256"} or not str(profile["file"]).endswith(".nc_eprof") or \
            type(profile["size"]) is not int or profile["size"] <= 0:
        fail("the NemoChonk expert-profile seed is a pinned .nc_eprof build input")
    require_build_inputs(root, {"requirements.lock": maya["requirements_sha256"], profile["file"]: profile["sha256"]})
    if (root / MAYA_FILES / profile["file"]).stat().st_size != profile["size"]:
        fail("expert profile size drifted")
    tool = maya["pack_tool"]
    if set(tool) != {"files"} or set(tool["files"]) != set(NEMOCHONK_PACK_TOOLS):
        fail("the NemoChonk pack and drafter are made with the engine source's own tools")
    for digest in tool["files"].values():
        require_sha(digest, "NemoChonk pack tool")
    nc = maya["nemochonk"]
    drafter = nc.get("drafter") or {}
    base_path = NEMOCHONK_MTP_BASE[1] + "/" + NEMOCHONK_MTP_BASE[2]
    if set(nc) != {"pack_prefix", "pack_name", "dense", "parts", "parts_total_size", "parts_listing_sha256",
                   "meta_from", "tokenizer", "tokenizer_files", "drafter", "pack_spare_bytes"} or \
            type(nc["pack_spare_bytes"]) is not int or nc["pack_spare_bytes"] <= 0 or \
            (nc["pack_prefix"], nc["pack_name"], nc["dense"], nc["parts"]) != \
            ("NemoChonk-Flash-422B-A24B-EXL3-3.0bpw", "NemoChonk-Flash-422B-A24B-Preview-EXL3-3.0bpw", "exl3", 37) or \
            type(nc["parts_total_size"]) is not int or nc["parts_total_size"] <= 0 or nc["meta_from"] != base_path or \
            nc["tokenizer"] != sub + "/maya-nemochonk/tokenizer" or set(nc["tokenizer_files"]) != NEMOCHONK_TOKENIZER_FILES:
        fail("strix_maya.nemochonk drifted")
    require_sha(nc["parts_listing_sha256"], "NemoChonk pack part listing")
    for name, digest in nc["tokenizer_files"].items():
        require_sha(digest, "NemoChonk tokenizer " + name)
    if set(drafter) != {"tf", "base", "out", "check", "size", "reserve_bytes"} or \
            type(drafter["reserve_bytes"]) is not int or drafter["reserve_bytes"] <= 0 or drafter["base"] != base_path or \
            drafter["tf"] != NEMOCHONK_MTP_EXPERTS[1] + "/" + NEMOCHONK_MTP_EXPERTS[2] or \
            drafter["out"] != NEMOCHONK_MTP_EXPERTS[1] + "/mtp-NemoChonk-Flash-422B-A24B-TF-EXL3.gguf" or \
            drafter["check"] != 8 or type(drafter["size"]) is not int or drafter["size"] <= 0:
        fail("strix_maya.nemochonk.drafter drifted")
    pack = maya["pack"]
    if pack != f"{models}/{sub}/maya-nemochonk-dx" or maya.get("pack_kind") != "nemochonk-exl3":
        fail("the NemoChonk pack lives in strix_maya.model_subdirectory as maya-nemochonk-dx")
    tokenizer = f"{models}/{nc['tokenizer']}"
    cfg = maya["server"]
    single = data["strix_system"]["id"] == NEMOCHONK_SINGLE
    apu = data["strix_system"]["id"] == NEMOCHONK_APU
    expected_args = ["--serve", "--backend", "hip", "--model", f"{pack}/{nc['pack_prefix']}-00001-of-00037.gguf",
                     "--max-context", str(service["context"]), "--kv", "auto",
                     "--gpus", "0" if apu else "0,1" if single else "0,1,2", "--drafting", "mtp",
                     *(["--kv-streaming", "off"] if apu else ["--kv-streaming", "on", "--kv-resident", "32768"]),
                     "--mtp", f"{models}/{drafter['out']}"]
    if cfg["args"] != expected_args:
        fail("qualified Maya NemoChonk arguments drifted")
    expected_env = {**NEMOCHONK_ENV, "MAYA_NC_PROFILE": state + "/expert-profile.nc_eprof"}
    if not apu:
        expected_env.update(NEMOCHONK_DUAL_ADD)
    if single:
        expected_env = {key: value for key, value in expected_env.items() if key not in NEMOCHONK_SINGLE_DROP}
        expected_env.update(NEMOCHONK_SINGLE_ADD)
    if apu:
        expected_env = {**NEMOCHONK_APU_ENV, "MAYA_NC_PROFILE": state + "/expert-profile.nc_eprof"}
    expected_env.update({**NEMOCHONK_SLOTS, "MAYA_NC_SLOT_DIR": state + "/nc-slots"})
    if cfg["env"] != expected_env:
        drifted = sorted(key for key in set(cfg["env"]) | set(expected_env) if cfg["env"].get(key) != expected_env.get(key))
        fail("qualified Maya NemoChonk environment drifted: " + ", ".join(drifted))
    expected_identity = {
        "exe": release + "/source/build-hip/maya-nemochonk", "cwd": release + "/source", "tokenizer": tokenizer,
        "chat_template": tokenizer + "/chat_template.jinja", "backend": "hip", "host": service["host"],
        "sampling": {"temperature": 1.0, "top_p": 1.0, "min_p": 0.005}, "reasoning_effort": "high",
        "log": state + "/native.log", "lib_dirs": [release + "/rocm/lib"],
    }
    for key, value in expected_identity.items():
        if cfg.get(key) != value:
            fail("qualified Maya NemoChonk server setting drifted: " + key)
    installer = cfg["installer"]
    if {key: value for key, value in installer.items() if key != "written"} != {
        # (the setup's own key and name for these files: the web UI and status read "Mistral 5 Flash" from them)
        "family": "nemochonk", "quant": "NemoChonk-Flash-422B-A24B-Preview-EXL3-3.0bpw", "nemochonk_quant": "flash-exl3-3.0",
        "mtp": "builtin", "drafting": "mtp",
        "models_dir": str(Path(models).parent), "model_dir": f"{models}/{sub}",
    } or not isinstance(installer.get("written"), str):
        fail("Maya NemoChonk installer record drifted")
    # as the DeepSeek EXL3 releases: no background compaction while it serves, the measured non-CMA floor
    policy = data["strix_policy"]
    if (policy.get("vm_compaction_proactiveness"), policy.get("vm_watermark_boost_factor"),
            policy.get("vm_extfrag_threshold")) != (0, 0, 1000):
        fail("the NemoChonk release runs with vm.compaction_proactiveness and vm.watermark_boost_factor at 0 and "
             "extfrag_threshold at 1000")
    if not 2 * 1024 * 1024 <= service["minimum_effective_non_cma_kib"] <= 14 * 1024 * 1024:
        fail("the NemoChonk release's non-CMA floor must lie between 2 and 14 GiB")
    # the 8060S alone, as the DeepSeek APU release: CPU boost off and GPU DPM auto (the CPU's heat throttles the shared
    # die), and no card OverDrive to offer
    if apu and ((policy.get("cpu_boost"), policy.get("gpu_dpm")) != (0, "auto") or "strix_gpu_od" in data):
        fail("the NemoChonk APU release runs with CPU boost off and GPU DPM auto, without strix_gpu_od")
    # one card or the 8060S alone reads a prompt at a fraction of the two cards' rate: the ladder stops at 128K (four
    # points) and no 1M needle; the 8060S alone cites the two cards' answer quality (the same weights and engine)
    validate_deepseek_qualification(data["strix_qualification"], service["context"], cold_second=True,
                                    points=4 if single or apu else 5, needle=not (single or apu), reference=apu,
                                    reference_id=NEMOCHONK)


def validate_maya_glm(data: dict, root: Path) -> None:
    """Maya HIP Maya-M (GLM-5.3-Flash): a layer split over the two cards, each part with the Radeon 8060S as its
    expert helper, drafting with the model's own MTP layer."""
    service, target, maya = data["strix_service"], data["strix_target"], data["strix_maya"]
    paths, files, rocblas = data["strix_paths"], target["files"], data["strix_rocblas"]
    release, models, pack = paths["release"], paths["models"], maya["pack"]
    if len(files) != 3 or service["parallel_slots"] != 1:
        fail("Maya GLM dual RX 7900 XTX requires three Maya-M shards and one session")
    if (target["quantization"], target["subdirectory"]) != ("Maya-M IQ2_S", "Maya-M") or \
            [item["name"] for item in files] != [f"GLM-5.3-Flash-Maya-M-IQ2_S-{i:05d}-of-00003.gguf" for i in (1, 2, 3)] or \
            any(item.get("local_subdirectory") != "Maya-M" for item in files):
        fail("Maya GLM requires the three Maya-M IQ2_S shards in Maya-M/")
    if data.get("strix_extra_artifacts"):
        fail("Maya GLM serves the target shards alone; it has no extra artifacts")
    if data["strix_draft"] != {"repository": target["repository"], "revision": target["revision"], "files": []}:
        fail("Maya GLM drafts with the model's own MTP layer from the target shards: no separate drafter")
    if maya.get("requirements_lock") != "requirements-glm.lock":
        fail("Maya GLM uses its own Python lock, requirements-glm.lock")
    require_sha(maya["requirements_sha256"], "Maya GLM Python lock")
    require_build_inputs(root, {
        maya["requirements_lock"]: maya["requirements_sha256"],
        "rocblas-stock-tensile.cmake": rocblas["initializer_sha256"],
    })
    profile, tool = maya["expert_profile"], maya["pack_tool"]
    if set(profile) != {"path", "size", "sha256"} or profile["path"] != "data/expert-profile-glm.bin" or \
            not isinstance(profile["size"], int) or profile["size"] <= 0:
        fail("the GLM expert profile ships in the engine source as data/expert-profile-glm.bin")
    require_sha(profile["sha256"], "GLM expert profile")
    if tool.get("path") != "tools/iq_pack.py" or set(tool) != {"path", "sha256"}:
        fail("the GLM pack is built with the engine source's tools/iq_pack.py")
    require_sha(tool["sha256"], "GLM pack tool")
    if set(maya["pack_files"]) != GLM_PACK_FILES:
        fail("GLM pack file set drifted (compat-bf16.json names the model shard and is pinned normalized)")
    for name, digest in maya["pack_files"].items():
        require_sha(digest, "GLM pack " + name)
    require_sha(maya["pack_compat_bf16_normalized_sha256"], "GLM pack compat-bf16.json (normalized)")
    if not pack.startswith(models + "/Maya-M/") or "/" in pack[len(models + "/Maya-M/"):]:
        fail("the GLM pack lives beside the shards it indexes, in Maya-M/")
    cfg = maya["server"]
    expected_args = ["--glm-pack", pack, "--max-context", "524288", "--expert-cache", "auto", "--prefill", "auto",
                     "--kv-streaming", "on", "--expert-profile", f"{release}/source/{profile['path']}"]
    if cfg["args"] != expected_args:
        fail("qualified Maya GLM arguments drifted")
    tables = ":".join(f"{release}/source/tools/hip/{name}" for name in GLM_HIPBLASLT_TABLES)
    expected_env = {
        "MAYA_GLM_RESERVE_MB": "1024", "MAYA_GLM_RAM_HEADROOM_GB": "16", "MAYA_GLM_RAM_GB": "80",
        "MAYA_GLM_RAM_RESIDENT": "1", "MAYA_GLM_PREFILL_SUB": "1024", "MAYA_GLM_PREFILL_MB": "6144",
        "MAYA_HIPBLASLT_TUNING": tables, "MAYA_GLM_EXPERT_HELPER": "2", "MAYA_GLM_SPLIT": "25",
        "MAYA_GLM_DEVS": "0,1", "MAYA_GLM_PARALLEL_LOAD": "0", "MAYA_GLM_GU22_TUNED": "1", "MAYA_GLM_MV_RDNA": "1",
        "MAYA_GLM_DSA_SCORE2": "rl1b8", "MAYA_GLM_MLA_ATTN2": "h32lvc", "MAYA_GLM_HELPER_CHECK": "8",
        "ROCBLAS_USE_HIPBLASLT": "0", "ROCBLAS_TENSILE_LIBPATH": release + "/rocm/lib/rocblas/library",
        # Conversations kept on disk in the state directory; conversation checkpoints stay at the engine default.
        "MAYA_GLM_SLOTS": "4", "MAYA_GLM_SLOT_GB": "32", "MAYA_GLM_SLOT_KEEP": "1",
        "MAYA_GLM_SLOT_DIR": paths["state"] + "/slots",
    }
    if cfg["env"] != expected_env:
        drifted = sorted(key for key in set(cfg["env"]) | set(expected_env) if cfg["env"].get(key) != expected_env.get(key))
        fail("qualified Maya GLM environment drifted: " + ", ".join(drifted))
    expected_identity = {
        "exe": release + "/source/build-hip/maya", "cwd": release + "/source", "tokenizer": pack + "/tokenizer",
        "layer_split": "25", "sampling": {"temperature": 1.0, "top_p": 0.95}, "reasoning_effort": "high",
        "backend": "hip", "host": service["host"], "log": paths["state"] + "/native.log",
        "lib_dirs": [release + "/rocblas/install/lib", release + "/rocm/lib"],
    }
    for key, value in expected_identity.items():
        if cfg.get(key) != value:
            fail("qualified Maya GLM server setting drifted: " + key)
    installer = cfg["installer"]
    if {key: value for key, value in installer.items() if key != "written"} != {
        "models_dir": models, "quant": "Maya-M", "gguf": None, "gguf_dir": None, "draft": "mtp",
        "speed_calibration": installer.get("speed_calibration"),
    } or not isinstance(installer.get("written"), str) or installer["speed_calibration"].get("skipped") is not True:
        fail("Maya GLM installer record drifted")
    if service["minimum_effective_non_cma_kib"] != 12 * 1024 * 1024:
        fail("Maya GLM requires the measured runs' 12 GiB non-CMA floor")
    if data["strix_policy"] != {"cpu_governor": "performance", "cpu_min_khz": 2000000, "cpu_boost": 0, "gpu_dpm": "auto",
                                "stapm_mw": 120000, "fast_mw": 120000, "slow_mw": 120000, "expected_watts": "120.000"}:
        fail("Maya GLM host policy drifted from the measured runs' policy")
    qualification = data["strix_qualification"]
    if set(qualification) != {"answer_quality", "retrieval_ladder", "long_context", "conversation_switch",
                              "multi_conversation", "qualified_configuration"}:
        fail("Maya GLM qualification sections drifted")
    quality = qualification["answer_quality"]
    if set(quality) != {"coding", "gsm8k", "math", "total", "scoring", "thinking", "allocation_tokens", "output_caps"} or \
            quality["thinking"] is not False or quality["allocation_tokens"] != 131072 or \
            quality["output_caps"] != {"coding": 512, "gsm8k": 1024, "math": 2048}:
        fail("Maya GLM answer quality must be qualified without thinking at the 512 / 1024 / 2048 output caps "
             "and its 131,072-token allocation")
    scores = [quality[key] for key in ("coding", "gsm8k", "math", "total")]
    if not all(type(score) is int and 0 <= score <= 30 for score in scores) or sum(scores[:3]) != scores[3] or \
            not isinstance(quality["scoring"], str):
        fail("Maya GLM answer-quality scores must be integers that sum to the total")
    ladder = qualification["retrieval_ladder"]
    allocations = ladder.get("allocations") or []
    if set(ladder) != {"workload", "largest_input_tokens", "allocations"} or \
            [(row.get("allocation_tokens"), row.get("points")) for row in allocations] != \
            [(131072, 7), (262144, 4), (524288, 1)]:
        fail("Maya GLM retrieval ladder must hold 7, 4 and 1 points at 131,072, 262,144 and 524,288 tokens")
    largest = 0
    for row in allocations:
        low, high = row["input_tokens_range"]
        found = re.fullmatch(r"(\d+)/(\d+)", str(row["values"]))
        if not found or int(found.group(1)) > int(found.group(2)) or not 0 < low <= high < row["allocation_tokens"]:
            fail(f"Maya GLM retrieval ladder at {row['allocation_tokens']} tokens is malformed")
        for key in ("decode_tokens_per_second", "prefill_tokens_per_second"):
            if key in row and len(row[key]) != row["points"]:
                fail(f"Maya GLM retrieval ladder at {row['allocation_tokens']} tokens: one {key} per point")
        largest = max(largest, high)
    if ladder["largest_input_tokens"] != largest:
        fail("Maya GLM retrieval ladder's largest input differs from its points")
    # The DeepSeek dual RX 7900 XTX row's real-code prompt (its bytes), cold and then with its input cached, on the
    # installed service: the retrieval filler routes to few experts and reads faster than real text.
    long = qualification["long_context"]
    numbers = ("input_tokens", "output_tokens", "first_request_prefill_tokens_per_second",
               "first_request_decode_tokens_per_second", "reused_prompt_cached_tokens",
               "reused_prompt_decode_tokens_per_second")
    if set(long) != {"prompt_sha256", "allocation_tokens", *numbers}:
        fail("Maya GLM long-context record drifted")
    require_sha(long["prompt_sha256"], "Maya GLM long-context prompt")
    if long["allocation_tokens"] != service["context"] or \
            not all(isinstance(long[key], (int, float)) and long[key] > 0 for key in numbers if key != "reused_prompt_cached_tokens") or \
            not isinstance(long["reused_prompt_cached_tokens"], int) or long["reused_prompt_cached_tokens"] < 0 or \
            not long["reused_prompt_cached_tokens"] < long["input_tokens"] < long["allocation_tokens"]:
        fail("Maya GLM long-context record must hold positive readings on the release's allocation, "
             "with less than its input cached on reuse")
    switch = qualification["conversation_switch"]
    if set(switch) != {"set_aside_input_tokens", "restored_tokens", "restore_seconds", "new_input_tokens",
                       "request_seconds", "cold_request_seconds", "conditions"} or \
            not 0 < switch["restored_tokens"] <= switch["set_aside_input_tokens"] or \
            not switch["request_seconds"] < switch["cold_request_seconds"]:
        fail("Maya GLM conversation switch record drifted")
    for key in ("multi_conversation", "qualified_configuration"):
        if not isinstance(qualification[key], str) or not qualification[key]:
            fail(f"Maya GLM qualification must state its {key}")


def validate_benchmarks(root: Path) -> None:
    data = json.loads((root / "benchmarks/results.json").read_text())
    defaults = []
    for path in sorted((root / "ansible/releases").glob("*.yml")):
        manifest = yaml.safe_load(path.read_text())
        identity = manifest["strix_system"]["id"]
        if pending_fields(manifest):
            # A draft has no published measurements of its own yet (the results may still hold its predecessor's);
            # it is never the default.
            if manifest["strix_system"]["selected_default"]:
                fail("a draft release cannot be the default: " + identity)
            continue
        system = data["systems"][identity]
        if system["name"] != manifest["strix_system"]["name"]:
            fail("benchmark stack name differs from manifest")
        if system["manifest_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
            fail("benchmark manifest identity drifted: " + identity)
        if manifest["strix_system"]["selected_default"]:
            defaults.append(identity)
    if defaults != [data["default_system"]] or defaults != ["strata-qwen-q4xl"]:
        fail("the release set must select Qwen / Strata as its single default")
    gsq_manifest = yaml.safe_load((root / "ansible/releases/maya-ds4-gsq-dual-xtx-512k.yml").read_text())
    if not pending_fields(gsq_manifest):
        gsq = data["systems"]["maya-ds4-gsq-dual-xtx"]
        for sid in ("maya-ds4-maya-s-dual-xtx", "maya-ds4-maya-xs-dual-xtx"):
            reference = data["systems"][sid]
            curve, baseline_curve = gsq["context_scaling"], reference["context_scaling"]
            if len(curve) != 11 or len(baseline_curve) != 11:
                fail("GSQ and comparisons must retain the same eleven-point retrieval procedure")
            for a, b in zip(curve, baseline_curve):
                if any(a[k] != b[k] for k in ("actual_input_tokens", "prompt_sha256", "cached_tokens")):
                    fail("GSQ and comparisons retrieval workload identities differ")
                if a["cached_tokens"] != 0 or a["needle_passes"] != 5 or a["allocation_tokens"] != 524288:
                    fail("GSQ retrieval benchmark is not a cold five-value point at512K")
            if gsq["maya_bench"]["inputs_sha256"] != reference["maya_bench"]["inputs_sha256"]:
                fail("GSQ and comparisons Maya benchmark inputs differ")
            if not reference.get("benchmark_only") or any(k in reference for k in ("manifest", "manifest_sha256", "release_id")):
                fail("benchmark-only comparisons must not have an installable manifest")
            if pending_fields(reference):
                fail("benchmark-only draft: PENDING-155")
            for row in baseline_curve + [reference["deep_needle"]]:
                if row["cached_tokens"] != 0 or row["needle_passes"] != 5 or row["allocation_tokens"] != 524288:
                    fail("comparison retrieval must be a cold five-value point at512K")
            for artifact in reference["target"]["files"] + reference["target"]["engram"]["files"]:
                if Path(artifact["name"]).parts[0] not in ("Maya-S", "Maya-XS", "dspark") or ".." in Path(artifact["name"]).parts:
                    fail("benchmark-only file must use a published Maya-S/, Maya-XS/ or dspark/ path")
                require_sha(artifact["sha256"], "benchmark-only model file")
                if type(artifact["size"]) is not int or artifact["size"] <= 0:
                    fail("benchmark-only model file size must be positive")
        fixture = root / "benchmarks/maya-bench-inputs.json"
        if hashlib.sha256(fixture.read_bytes()).hexdigest() != gsq["maya_bench"]["inputs_sha256"]:
            fail("the published Maya benchmark inputs differ from the measurements")
        q = gsq_manifest["strix_qualification"]
        long = gsq["long_context"]
        if long["cached_tokens"] != 0 or any(long[k] != q["long_context"][k]
                                               for k in ("input_tokens", "output_tokens", "allocation_tokens")) or \
                long["reused_prompt"]["cached_tokens"] != q["long_context"]["reused_prompt_cached_tokens"] or \
                long["decode_tokens_per_second"] != q["long_context"]["first_request_decode_tokens_per_second"] or \
                long["prefill_tokens_per_second"] != q["long_context"]["first_request_prefill_tokens_per_second"] or \
                long["reused_prompt"]["decode_tokens_per_second"] != q["long_context"]["reused_prompt_decode_tokens_per_second"]:
            fail("GSQ benchmark and release long-context readings differ")
        if any(gsq["quality"][k] != q["answer_quality"][k] for k in ("coding", "gsm8k", "math", "total", "thinking")):
            fail("GSQ benchmark and release quality readings differ")
        if gsq["runtime"]["source_commit"] != gsq_manifest["strix_runtime"]["source_commit"]:
            fail("GSQ benchmark engine differs from the release")
    for exl3_id, exl3_file in EXL3_SYSTEMS.items():
        exl3_path = root / "ansible/releases" / exl3_file
        if not exl3_path.exists():
            continue
        manifest = yaml.safe_load(exl3_path.read_text())
        if not pending_fields(manifest):
            e = data["systems"][exl3_id]
            q = manifest["strix_qualification"]
            context = manifest["strix_service"]["context"]
            curve = e["context_scaling"]
            common = {p["actual_input_tokens"]: p for p in data["systems"]["maya-ds4-gsq-dual-xtx"]["context_scaling"]}
            if len(curve) != q["retrieval_ladder"]["points"] or len({p["actual_input_tokens"] for p in curve}) != len(curve) or max(p["actual_input_tokens"] for p in curve) != q["retrieval_ladder"]["largest_input_tokens"]:
                fail("EXL3 retrieval ladder differs from qualification")
            def positive_rates(point):
                return all(type(point.get(k)) in (int, float) and math.isfinite(point[k]) and point[k] > 0 for k in ("prefill_tokens_per_second", "decode_tokens_per_second"))
            for point in curve:
                reference = common.get(point["actual_input_tokens"])
                second = point.get("second_run", {})
                if reference is None or point["prompt_sha256"] != reference["prompt_sha256"] or point["allocation_tokens"] != context or point["cached_tokens"] != 0 or point["needle_passes"] != 5 or second.get("cached_tokens") != 0 or second.get("needle_passes") != 5 or not positive_rates(point) or not positive_rates(second):
                    fail("EXL3 retrieval workload identity, second run or allocation differs")
            if q["retrieval_ladder"]["values"] != f"{sum(p['needle_passes'] for p in curve)}/{5 * len(curve)}":
                fail("EXL3 retrieval values differ from qualification")
            if "deep_needle" in q:
                needle = e.get("near_capacity_needle", {})
                if needle.get("actual_input_tokens") != q["deep_needle"]["input_tokens"] or needle.get("allocation_tokens") != context or needle.get("cached_tokens") != 0 or f"{needle.get('needle_passes')}/5" != q["deep_needle"]["values"]:
                    fail("EXL3 near-capacity retrieval differs from qualification")
                require_sha(needle["prompt_sha256"], "EXL3 near-capacity prompt")
            elif "near_capacity_needle" in e:
                fail("EXL3 unmeasured near-capacity retrieval must be absent")
            c, qc = e["long_context"], q["long_context"]
            second = c.get("second_run", {})
            pairs = {"prefill_tokens_per_second": "first_request_prefill_tokens_per_second", "decode_tokens_per_second": "first_request_decode_tokens_per_second"}
            if "reused_prompt" in c or c["cached_tokens"] != 0 or any(c[k] != qc[k] for k in ("input_tokens", "output_tokens", "allocation_tokens", "prompt_sha256")) or any(c[k] != qc[v] for k, v in pairs.items()) or second.get("cached_tokens") != 0 or second.get("prefill_tokens_per_second") != qc["second_run_prefill_tokens_per_second"] or second.get("decode_tokens_per_second") != qc["second_run_decode_tokens_per_second"]:
                fail("EXL3 long-context first/second run readings differ from qualification")
            if "reference" in q["answer_quality"]:
                if e["quality"] != q["answer_quality"]:
                    fail("EXL3 quality reference differs from qualification")
            elif any(e["quality"][k] != q["answer_quality"][k] for k in ("coding", "gsm8k", "math", "total", "thinking")) or e["quality"]["perplexity"]["value"] != q["answer_quality"]["perplexity"]:
                fail("EXL3 quality readings differ from qualification")
            if e["runtime"]["source_commit"] != manifest["strix_runtime"]["source_commit"] or e["runtime"]["benchmark_binary_sha256"] != manifest["strix_runtime"]["server_sha256"]:
                fail("EXL3 engine identity differs from qualification")
            bench = e["maya_bench"]
            if set(bench) != {"procedure", "this_release", "aggregation"} or "--bench" not in bench["procedure"] or "upstream_benchmark" in e:
                fail("EXL3 source-native benchmark procedure drifted")
            first = bench["this_release"]
            if set(first) != {"decode_mean_tokens_per_second", "prefill_tokens_per_second", "second_run"} or set(first["second_run"]) != {"decode_mean_tokens_per_second", "prefill_tokens_per_second"}:
                fail("EXL3 benchmark requires both source-native runs")
            for reading in (first, first["second_run"]):
                prefill = reading["prefill_tokens_per_second"]
                if set(prefill) != {"2048", "8192"} or not all(type(x) in (int, float) and math.isfinite(x) and x > 0 for x in (reading["decode_mean_tokens_per_second"], *prefill.values())):
                    fail("EXL3 source-native benchmark readings must be positive and finite")
    baseline = data["systems"]["qwen-vulkan-q4xl"]["context_scaling"]
    strata = data["systems"]["strata-qwen-q4xl"]
    curve = strata["context_scaling"]
    if len(baseline) != 10 or len(curve) != 10:
        fail("Qwen must retain all ten measured context points")
    for a, b in zip(baseline, curve):
        keys = ("prompt_sha256", "actual_input_tokens", "cached_tokens")
        if any(a[k] != b[k] for k in keys) or a["cached_tokens"] != 0:
            fail("Qwen comparison workload identities differ")
        require_sha(a["prompt_sha256"], "Qwen prompt")
        for point in (a, b):
            require_sha(point["evidence_sha256"], "Qwen measurement evidence")
    four_slot = strata["four_slot_context_scaling"][0]
    if any(four_slot[k] != baseline[6][k] for k in ("prompt_sha256", "actual_input_tokens", "cached_tokens")):
        fail("four-slot point differs from the matched 128K workload")


def scan_public_tree(root: Path) -> None:
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or any(part in {".git", ".venv"} for part in relative.parts):
            continue
        if relative == Path("ansible/inventory/hosts.yml") or path.suffix not in TEXT_SUFFIXES:
            continue
        if path.resolve() == Path(__file__).resolve():
            continue
        if path.stat().st_size > 2_000_000:
            fail(f"unexpected large text file: {relative}")
        text = path.read_text(encoding="utf-8")
        for label, pattern in FORBIDDEN_PUBLIC_PATTERNS.items():
            if pattern.search(text):
                fail(f"possible {label} in {relative}")


def main() -> None:
    if len(sys.argv) != 2:
        fail("usage: validate_release.py RELEASE.yml")
    manifest = Path(sys.argv[1]).resolve()
    root = Path(__file__).resolve().parents[1]
    data = validate_manifest(manifest, root)
    scan_public_tree(root)
    validate_benchmarks(root)
    summary = {
        "release": data["strix_release_id"],
        "system": data["strix_system"]["name"],
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "target_bytes": data["strix_target"]["total_size"],
        "draft_bytes": data["strix_draft"].get("size"),
        "public_tree_scan": "passed",
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
