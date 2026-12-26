"""The release validator: every published release passes, and a draft release (a PENDING pin or result, alone or in
a sentence) fails until the qualified host supplies it. A draft's structure is checked with the PENDING filled in."""

from __future__ import annotations

import copy
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("validate_release", ROOT / "scripts/validate_release.py")
assert SPEC is not None and SPEC.loader is not None
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)
GLM = ROOT / "ansible/releases/maya-glm-dual-xtx-512k.yml"
GSQ = ROOT / "ansible/releases/maya-ds4-gsq-dual-xtx-512k.yml"
EXL3 = ROOT / "ansible/releases/maya-ds4-exl3-dual-xtx-1m.yml"
EXL3_SINGLE = ROOT / "ansible/releases/maya-ds4-exl3-single-xtx-1m.yml"
EXL3_268 = ROOT / "ansible/releases/maya-ds4-exl3-268-dual-xtx-1m.yml"
MIA29 = ROOT / "ansible/releases/maya-ds4-exl3-1214-29-dual-xtx-1m.yml"
NEMOCHONK = ROOT / "ansible/releases/maya-nemochonk-flash-exl3-dual-xtx-1m.yml"
NEMOCHONK_SINGLE = ROOT / "ansible/releases/maya-nemochonk-flash-exl3-single-xtx-1m.yml"
NEMOCHONK_APU = ROOT / "ansible/releases/maya-nemochonk-flash-exl3-apu-1m.yml"
DUMMY_HEX64 = "0123456789abcdef" * 4
# Typed dummies where the validator requires a type other than a 64-hex digest.
DUMMIES = {"tag_object": "0123456789abcdef0123456789abcdef01234567",
           "source_commit": "0123456789abcdef0123456789abcdef01234567",
           "source_tree": "0123456789abcdef0123456789abcdef01234567", "release_tag": "maya-nemochonk-flash-exl3-1m-tag",
           "measured": "2026-12-22", "scoring": "30/30",
           "coding": 10, "gsm8k": 10, "math": 10, "total": 30, "largest_input_tokens": 122880, "values": "55/55",
           "first_request_prefill_tokens_per_second": 1000.0, "first_request_decode_tokens_per_second": 40.0,
           "reused_prompt_decode_tokens_per_second": 45.0, "second_run_prefill_tokens_per_second": 1100.0,
           "second_run_decode_tokens_per_second": 45.0, "input_tokens": 130048, "output_tokens": 768,
           "parts_total_size": 166000000000, "size": 1}


def without_pending(node: object, key: str = "") -> object:
    """The manifest with every PENDING filled: a whole value by a well-formed dummy, a word in a sentence by 'done'."""
    if isinstance(node, dict):
        return {name: without_pending(value, name) for name, value in node.items()}
    if isinstance(node, list):
        return [without_pending(value, key) for value in node]
    if node == VALIDATOR.PENDING:
        return DUMMIES.get(key, DUMMY_HEX64)
    if isinstance(node, str):
        return VALIDATOR.PENDING_WORD.sub("done", node)
    return node


class ReleaseValidatorTest(unittest.TestCase):
    def validate(self, data: dict, root: Path = ROOT) -> dict:
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "release.yml"
            manifest.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
            return VALIDATOR.validate_manifest(manifest, root)

    def assert_fails(self, data: dict, message: str, root: Path = ROOT) -> None:
        with self.assertRaises(SystemExit) as raised:
            self.validate(data, root)
        self.assertIn(message, str(raised.exception))

    def glm(self) -> dict:
        return yaml.safe_load(GLM.read_text(encoding="utf-8"))

    def test_every_release_validates_or_is_a_draft(self) -> None:
        for path in sorted((ROOT / "ansible/releases").glob("*.yml")):
            with self.subTest(release=path.name):
                data = yaml.safe_load(path.read_text(encoding="utf-8"))
                if VALIDATOR.pending_fields(data):
                    with self.assertRaises(SystemExit) as raised:
                        VALIDATOR.validate_manifest(path, ROOT)
                    self.assertTrue(str(raised.exception).startswith("ERROR: draft release: "))
                else:
                    VALIDATOR.validate_manifest(path, ROOT)

    def test_glm_is_qualified(self) -> None:
        self.assertEqual(VALIDATOR.pending_fields(self.glm()), [])
        self.assertEqual(self.validate(self.glm())["strix_release_id"], "maya-glm-dual-xtx-512k-v1")

    def test_a_missing_python_lock_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(ROOT / "patches", root / "patches")
            shutil.copytree(ROOT / VALIDATOR.MAYA_FILES, root / VALIDATOR.MAYA_FILES)
            (root / VALIDATOR.MAYA_FILES / "requirements-glm.lock").unlink()
            self.assert_fails(without_pending(self.glm()),
                              "Maya build input missing: ansible/roles/maya_runtime/files/requirements-glm.lock", root)

    def test_glm_validates_once_filled_and_rejects_drift(self) -> None:
        data = without_pending(self.glm())
        self.assertEqual(self.validate(data)["strix_system"]["id"], "maya-glm-dual-xtx")
        for mutate, message in (
            (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_GLM_SPLIT="24"), "environment drifted: MAYA_GLM_SPLIT"),
            (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_GLM_CKPTS="0"), "environment drifted: MAYA_GLM_CKPTS"),
            (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_GLM_SLOT_DIR="/tmp/slots"), "MAYA_GLM_SLOT_DIR"),
            (lambda d: d["strix_maya"]["server"]["env"].pop("MAYA_GLM_SLOT_KEEP"), "MAYA_GLM_SLOT_KEEP"),
            (lambda d: d["strix_maya"]["server"]["args"].remove("--kv-streaming"), "arguments drifted"),
            (lambda d: d["strix_maya"]["server"]["args"].__setitem__(3, "131072"), "arguments drifted"),
            (lambda d: d["strix_service"].update(context=131072), "allocate exactly 524288 tokens"),
            (lambda d: d["strix_service"].update(memory_high="118G"), "cgroup memory envelope drifted"),
            (lambda d: d["strix_maya"].pop("family"), "does not match maya-glm-dual-xtx"),
            (lambda d: d["strix_maya"].update(requirements_sha256=DUMMY_HEX64), "build input drifted: requirements-glm.lock"),
            (lambda d: d["strix_maya"]["pack_files"].update({"compat-bf16.json": DUMMY_HEX64}), "pack file set"),
            (lambda d: d["strix_maya"]["server"].update(gpu=[0, 1]), "server identity"),
            (lambda d: d["strix_qualification"]["answer_quality"]["output_caps"].update(math=4096), "output caps"),
            (lambda d: d["strix_qualification"]["answer_quality"].update(total=30), "sum to the total"),
            (lambda d: d["strix_qualification"]["retrieval_ladder"]["allocations"][0].update(points=10), "7, 4 and 1"),
            (lambda d: d["strix_qualification"]["retrieval_ladder"].update(largest_input_tokens=1), "largest input"),
            (lambda d: d["strix_qualification"]["retrieval_ladder"]["allocations"][1]["decode_tokens_per_second"].pop(),
             "one decode_tokens_per_second per point"),
            (lambda d: d["strix_qualification"]["long_context"].pop("reused_prompt_cached_tokens"),
             "long-context record drifted"),
            (lambda d: d["strix_qualification"]["long_context"].update(allocation_tokens=131072),
             "long-context record must hold"),
            (lambda d: d["strix_qualification"]["long_context"].update(
                reused_prompt_cached_tokens=d["strix_qualification"]["long_context"]["input_tokens"]),
             "long-context record must hold"),
            (lambda d: d["strix_target"].update(total_size=d["strix_target"]["total_size"]
                                                - d["strix_target"]["files"].pop()["size"]), "three Maya-M shards"),
            (lambda d: d["strix_target"]["files"][2].update(size=1), "target file total"),
        ):
            broken = copy.deepcopy(data)
            mutate(broken)
            with self.subTest(expect=message):
                self.assert_fails(broken, message)


    def gsq(self) -> dict:
        data = without_pending(yaml.safe_load(GSQ.read_text(encoding="utf-8")))
        data["strix_qualification"]["deep_needle"]["values"] = "5/5"   # (the dummy "55/55" is the ladder's form)
        return data

    def test_gsq_validates_once_filled_and_rejects_drift(self) -> None:
        data = self.gsq()
        self.assertEqual(self.validate(data)["strix_release_id"], "maya-ds4-gsq-dual-xtx-512k-v6")
        maya = data["strix_maya"]
        self.assertEqual((maya["model_subdirectory"], maya["dense_q8_0"]["tensors"], maya["dense_q8_0"]["size"]),
                         ("IQ2_XS", 524, 8236072960))
        self.assertEqual(maya["server"]["env"], {'DS4_INDEX_TC': '1', 'DS4_COMMIT_CAP_GB': '145', 'ROCBLAS_USE_HIPBLASLT': '0', 'ROCBLAS_TENSILE_LIBPATH': '/opt/strix-halo/releases/maya-ds4-gsq-dual-xtx-512k-v6/rocm/lib/rocblas/library', 'DS4_HELPER': '2', 'DS4_HELPER_GB': '95', 'DS4_WARM_CAP_GB': '14.9', 'DS4_HELPER_CHECK': '1', 'DS4_LANE_SPIN_US': '200', 'DS4_HELPER_RECENT': '8', 'DS4_Q8_BATCH': '1', 'DS4_Q8_CHECK': '1', 'DS4_TP_GGUF_UNEVEN': '1', 'DS4_TP_CHECK': '1', 'DS4_FLOW_TP': '1', 'DS4_ATTN_WMMA': '1', 'DS4_CHUNK_MIN': '512', 'DS4_HC_FUSE': '2', 'DS4_ROUTE_FUSE': '2', 'DS4_DRAFT_VRAM': '96,48,32', 'DS4_DRAFT_DEV': '1,0,0', 'DS4_FLOW_HELPER': '1', 'DS4_FLOW_PUMP_WAIT': '0', 'DS4_YOCO_TP': '1', 'DS4_TP_BORROW': '1', 'DS4_ATTN_SLAB_MB': '64', 'DS4_W16_MB': '128', 'DS4_AR2': '2', 'DS4_FLOW_DOWN_SHARE': '1', 'DS4_AR2_DECODE': '1', 'DS4_FLOW_DOWN_PART': '1', 'DS4_DECODE_TRIM': '15', 'DS4_LT_STORE': '/var/lib/strix-halo-inference/lt-picks.txt', 'DS4_LT_VERBOSE': '1', 'MAYA_DS4_SLOT_KEEP': '1', 'MAYA_DS4_SLOT_CAP': '16', 'MAYA_DS4_SLOT_GB': '16', 'MAYA_DS4_SLOT_DIR': '/var/lib/strix-halo-inference/ds4-slots', 'MAYA_DS4_DSPARK_CUM': '0.35', 'MAYA_DS4_RESTORE_TAIL': '0'})
        for mutate, message in (
            (lambda d: d["strix_maya"]["server"]["env"].pop("MAYA_DS4_SLOT_KEEP"), "MAYA_DS4_SLOT_KEEP"),
            (lambda d: d["strix_maya"]["server"]["env"].update(
                MAYA_DS4_SLOT_DIR=d["strix_paths"]["state"] + "/slots"), "MAYA_DS4_SLOT_DIR"),
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_HC_FUSE="1"), "environment drifted: DS4_HC_FUSE"),
            (lambda d: d["strix_maya"]["server"]["args"].__setitem__(3, "262144"), "arguments drifted"),
            (lambda d: d["strix_maya"]["server"]["args"].__delitem__(slice(-2, None)), "arguments drifted"),
            (lambda d: d["strix_service"].update(context=262144), "allocate exactly 524288 tokens"),
            (lambda d: d["strix_maya"]["server"].update(log="/tmp/native.log"), "server setting drifted: log"),
            (lambda d: d["strix_qualification"]["retrieval_ladder"].update(points=10), "eleven five-value points"),
            (lambda d: d["strix_qualification"]["retrieval_ladder"].update(values="50/50"), "eleven five-value points"),
            (lambda d: d["strix_qualification"]["long_context"].update(allocation_tokens=131072),
             "long-context record must hold"),
            (lambda d: d["strix_qualification"]["long_context"].update(reused_prompt_cached_tokens=130048),
             "long-context record must hold"),
            (lambda d: d["strix_qualification"].pop("deep_needle"), "qualification sections drifted"),
            (lambda d: d["strix_maya"].update(model_subdirectory="Maya-S"), "strix_maya.model_subdirectory"),
            (lambda d: d["strix_target"]["files"][1].update(local_subdirectory="Maya-S"), "strix_maya.model_subdirectory"),
            (lambda d: d["strix_maya"]["dense_q8_0"].update(tensors=0), "dense_q8_0 drifted"),
            (lambda d: d["strix_maya"]["dense_q8_0"].update(converter_sha256="0" * 64), "build input drifted"),
            (lambda d: d["strix_maya"]["dense_q8_0"].pop("from"), "dense_q8_0 drifted"),
            (lambda d: d["strix_maya"]["dense_q8_0"].update(active_tensors=["head.weight"]), "dense_q8_0 drifted"),
            (lambda d: d["strix_maya"]["ds4_geometry"].update(dspark_block_size=5), "ds4_geometry"),
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_DECODE_TRIM="7"), "environment drifted: DS4_DECODE_TRIM"),
            (lambda d: d["strix_maya"]["server"]["env"].pop("DS4_INDEX_TC"), "environment drifted: DS4_INDEX_TC"),
            (lambda d: d["strix_qualification"]["answer_quality"].update(math=9), "sum to the total"),
        ):
            broken = copy.deepcopy(data)
            mutate(broken)
            with self.subTest(expect=message):
                self.assert_fails(broken, message)

    def exl3(self) -> dict:
        data = without_pending(yaml.safe_load(EXL3.read_text(encoding="utf-8")))
        qualification = data["strix_qualification"]
        qualification["deep_needle"]["values"] = "5/5"
        qualification["retrieval_ladder"]["largest_input_tokens"] = 983040
        data["strix_service"]["minimum_effective_non_cma_kib"] = 8 * 1024 * 1024
        return data

    def test_exl3_ds4_pin_matches_public_model_path(self) -> None:
        data = yaml.safe_load(EXL3.read_text(encoding="utf-8"))
        normalized = (ROOT / "tests/fixtures/exl3-ds4-normalized.txt").read_text(encoding="utf-8")
        import hashlib
        self.assertEqual(hashlib.sha256(normalized.encode()).hexdigest(),
                         data["strix_maya"]["pack_ds4_normalized_sha256"])
        model = data["strix_paths"]["models"] + "/" + data["strix_maya"]["model_subdirectory"]
        packed = normalized.replace("model_dir MODEL_DIR", "model_dir " + model)
        self.assertEqual(hashlib.sha256(packed.encode()).hexdigest(), data["strix_maya"]["pack_files"]["ds4.txt"])

    def test_exl3_validates_once_filled_and_rejects_drift(self) -> None:
        data = self.exl3()
        self.assertEqual(self.validate(data)["strix_system"]["id"], "maya-ds4-exl3-dual-xtx")
        for change, message in (
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_EXL3_LEND="0"), "environment drifted: DS4_EXL3_LEND"),
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_TP_BORROW="1"), "environment drifted: DS4_TP_BORROW"),
            (lambda d: d["strix_maya"]["server"]["args"].__setitem__(3, "524288"), "arguments drifted"),
            (lambda d: d["strix_service"].update(context=524288), "must allocate exactly 1048576"),
            (lambda d: d["strix_maya"]["pack_tool"]["files"].pop("tools/ds4/st.py"), "pack.py and its helpers"),
            (lambda d: d["strix_maya"].update(pack=d["strix_maya"]["pack"] + "-x"),
             "must live in strix_maya.model_subdirectory"),
        ):
            broken = copy.deepcopy(data)
            change(broken)
            with self.subTest(message=message):
                self.assert_fails(broken, message)

    def nemochonk(self, root: Path, manifest: Path = NEMOCHONK) -> dict:
        """The NemoChonk draft with its PENDING filled, and a stand-in expert-profile seed in a copy of the build inputs."""
        data = without_pending(yaml.safe_load(manifest.read_text(encoding="utf-8")))
        qualification = data["strix_qualification"]
        # two cards: five points and the 1M needle; one card or the 8060S alone: four points (to 128K), no needle
        ladder = qualification["retrieval_ladder"]
        ladder["values"] = f"{5 * ladder['points']}/{5 * ladder['points']}"
        if "deep_needle" in qualification:
            qualification["deep_needle"]["values"] = "5/5"
        shutil.copytree(ROOT / "patches", root / "patches")
        shutil.copytree(ROOT / VALIDATOR.MAYA_FILES, root / VALIDATOR.MAYA_FILES)
        profile = data["strix_maya"]["expert_profile"]
        seed = b"a stand-in for the calibrated expert profile"
        (root / VALIDATOR.MAYA_FILES / profile["file"]).write_bytes(seed)
        import hashlib
        profile.update(size=len(seed), sha256=hashlib.sha256(seed).hexdigest())
        return data

    def test_nemochonk_draft_names_its_missing_profile(self) -> None:
        data = yaml.safe_load(NEMOCHONK.read_text(encoding="utf-8"))
        profile = VALIDATOR.MAYA_FILES / data["strix_maya"]["expert_profile"]["file"]
        if VALIDATOR.pending_fields(data) and not (ROOT / profile).is_file():
            self.assert_fails(data, f"build input missing: {profile}")

    def test_nemochonk_validates_once_filled_and_rejects_drift(self) -> None:
        dual = yaml.safe_load(EXL3.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = self.nemochonk(root)
            self.assertEqual(self.validate(data, root)["strix_system"]["id"], "maya-nemochonk-flash-exl3-dual-xtx")
            release = data["strix_paths"]["release"]
            for change, message in (
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_PROFILE_SAVE_S="0"),
                 "environment drifted: MAYA_NC_PROFILE_SAVE_S"),
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_DPOL_DRIFT="1"),
                 "environment drifted: MAYA_NC_DPOL_DRIFT"),
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_PROFILE="/tmp/p.nc_eprof"),
                 "environment drifted: MAYA_NC_PROFILE"),
                (lambda d: d["strix_maya"]["server"]["args"].__setitem__(-3, "65536"), "arguments drifted"),
                (lambda d: d["strix_maya"]["server"]["sampling"].update(min_p=0.0), "server setting drifted: sampling"),
                (lambda d: d["strix_maya"]["server"].update(lib_dirs=[release + "/rocblas/install/lib", release + "/rocm/lib"]),
                 "server setting drifted: lib_dirs"),
                (lambda d: d["strix_maya"]["server"].update(gpu=[0, 1]), "server identity"),
                (lambda d: d["strix_service"].update(context=524288), "must allocate exactly 1048576"),
                (lambda d: d["strix_target"]["files"][2].pop("consumed_by_pack"), "consumes exactly the 36 source shards"),
                (lambda d: d["strix_target"]["files"][1].update(consumed_by_pack=True), "consumes exactly the 36 source shards"),
                (lambda d: d["strix_extra_artifacts"].reverse(), "in that order"),
                (lambda d: d.update(strix_rocblas=dual["strix_rocblas"]), "without the per-architecture rocBLAS"),
                (lambda d: d["strix_runtime"].update(ggml_commit=dual["strix_runtime"]["ggml_commit"]),
                 "without the per-architecture rocBLAS"),
                (lambda d: d["strix_maya"]["nemochonk"].update(dense="q8_0"), "strix_maya.nemochonk drifted"),
                (lambda d: d["strix_maya"]["nemochonk"]["tokenizer_files"].pop("vocab.json"), "strix_maya.nemochonk drifted"),
                (lambda d: d["strix_maya"]["nemochonk"]["drafter"].update(check=4), "nemochonk.drafter drifted"),
                (lambda d: d["strix_maya"].update(pack=d["strix_maya"]["pack"].replace("-dx", "")), "maya-nemochonk-dx"),
                (lambda d: d["strix_maya"]["pack_tool"]["files"].pop("tools/gguf_reader.py"), "engine source's own tools"),
                (lambda d: d["strix_maya"]["expert_profile"].update(sha256="0" * 64), "build input drifted"),
                (lambda d: d["strix_maya"]["server"]["installer"].update(quant="flash"), "installer record drifted"),
                (lambda d: d["strix_policy"].update(vm_extfrag_threshold=500), "extfrag_threshold"),
                (lambda d: d["strix_qualification"]["retrieval_ladder"].update(points=11), "five or eleven"),
                (lambda d: d["strix_qualification"].pop("deep_needle"), "qualification sections drifted"),
            ):
                broken = copy.deepcopy(data)
                change(broken)
                with self.subTest(message=message):
                    self.assert_fails(broken, message, root)

    def test_nemochonk_single_validates_once_filled_and_rejects_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = self.nemochonk(root, NEMOCHONK_SINGLE)
            self.assertEqual(self.validate(data, root)["strix_system"]["id"], "maya-nemochonk-flash-exl3-single-xtx")
            for change, message in (
                (lambda d: d["strix_maya"]["server"]["args"].__setitem__(13, "0,1,2"), "arguments drifted"),
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_KV_HOST_SHARE="1"),
                 "environment drifted: MAYA_NC_KV_HOST_SHARE"),
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_MOE_LATE_PART="1"),
                 "environment drifted: MAYA_NC_MOE_LATE_PART"),
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_TP_MIXED_ROOM_MIB="950,1300"),
                 "environment drifted: MAYA_NC_TP_MIXED_ROOM_MIB"),
                (lambda d: d["strix_maya"]["server"]["env"].pop("MAYA_NC_TP_MIXED"), "environment drifted: MAYA_NC_TP_MIXED"),
                (lambda d: d["strix_maya"]["server"]["env"].pop("MAYA_NC_EXL3_WMMA1"),
                 "environment drifted: MAYA_NC_EXL3_WMMA1"),
                (lambda d: d["strix_maya"]["server"]["env"].pop("MAYA_NC_MTP_SHARE"), "environment drifted: MAYA_NC_MTP_SHARE"),
                (lambda d: d["strix_maya"]["server"].update(gpu=[0, 1, 2]), "server identity"),
                (lambda d: d["strix_maya"].pop("gpu_from_topology"), "gpu_from_topology"),
                (lambda d: d["strix_platform"]["discrete_gpus"][0].pop("at_least"), "at least one RX 7900 XTX"),
            ):
                broken = copy.deepcopy(data)
                change(broken)
                with self.subTest(message=message):
                    self.assert_fails(broken, message, root)

    def test_nemochonk_apu_validates_once_filled_and_rejects_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = self.nemochonk(root, NEMOCHONK_APU)
            self.assertEqual(self.validate(data, root)["strix_system"]["id"], "maya-nemochonk-flash-exl3-apu")
            args = data["strix_maya"]["server"]["args"]
            gpus, streaming = args.index("--gpus") + 1, args.index("--kv-streaming") + 1
            xtx = {"name": "AMD Radeon RX 7900 XTX", "pci_id": "1002:744c", "count": 1, "at_least": True}
            for change, message in (
                (lambda d: d["strix_maya"]["server"]["args"].__setitem__(gpus, "0,1"), "arguments drifted"),
                (lambda d: d["strix_maya"]["server"]["args"].__setitem__(streaming, "on"), "arguments drifted"),
                (lambda d: d["strix_maya"]["server"]["args"].__setitem__(slice(streaming + 1, streaming + 1),
                                                                        ["--kv-resident", "32768"]), "arguments drifted"),
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_TP_MIXED="1"), "environment drifted: MAYA_NC_TP_MIXED"),
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_KV_HOST_SHARE="1"),
                 "environment drifted: MAYA_NC_KV_HOST_SHARE"),
                (lambda d: d["strix_maya"]["server"]["env"].update(MAYA_NC_UMA_HEADROOM_GIB="24"),
                 "environment drifted: MAYA_NC_UMA_HEADROOM_GIB"),
                (lambda d: d["strix_maya"]["server"]["env"].pop("MAYA_NC_MTP_FULL_VRAM"),
                 "environment drifted: MAYA_NC_MTP_FULL_VRAM"),
                (lambda d: d["strix_maya"]["server"].update(gpu=[0, 1]), "server identity"),
                (lambda d: (d["strix_maya"].pop("apu_from_topology"), d["strix_maya"].update(gpu_from_topology=True)),
                 "gpu_from_topology"),
                (lambda d: d["strix_maya"].pop("apu_from_topology"), "topology-derived APU"),
                (lambda d: d["strix_platform"].update(discrete_gpus=[xtx]), "declares no RX 7900 XTX"),
                (lambda d: d["strix_policy"].update(cpu_boost=1), "CPU boost off and GPU DPM auto"),
                (lambda d: d["strix_policy"].update(gpu_dpm="high"), "CPU boost off and GPU DPM auto"),
                (lambda d: d.update(strix_gpu_od={"enabled": False}), "without strix_gpu_od"),
                (lambda d: d["strix_qualification"].update(answer_quality={"coding": 10, "gsm8k": 10, "math": 10,
                                                                           "total": 30, "thinking": False}),
                 "quality references"),
                (lambda d: d["strix_qualification"]["answer_quality"].update(reference="maya-ds4-exl3-dual-xtx"),
                 "quality references"),
                (lambda d: d["strix_qualification"]["retrieval_ladder"].update(points=5, values="25/25"),
                 "five or eleven"),
                (lambda d: d["strix_qualification"].update(deep_needle={"allocation_tokens": 1048576,
                                                                       "input_tokens": 1040000, "values": "5/5",
                                                                       "measured": "2026-12-23"}),
                 "qualification sections drifted"),
            ):
                broken = copy.deepcopy(data)
                change(broken)
                with self.subTest(message=message):
                    self.assert_fails(broken, message, root)

    def test_only_nemochonk_builds_without_rocblas(self) -> None:
        data = self.exl3()
        del data["strix_rocblas"]
        self.assert_fails(data, "only the NemoChonk release builds without the per-architecture rocBLAS")

    def test_exl3_268_validates_once_filled_and_rejects_drift(self) -> None:
        data = without_pending(yaml.safe_load(EXL3_268.read_text(encoding="utf-8")))
        qualification = data["strix_qualification"]
        qualification["deep_needle"]["values"] = "5/5"
        qualification["retrieval_ladder"].update(values="25/25", largest_input_tokens=491520)
        qualification["long_context"].update(second_run_prefill_tokens_per_second=1000.0,
                                             second_run_decode_tokens_per_second=40.0)
        self.assertEqual(self.validate(data)["strix_system"]["id"], "maya-ds4-exl3-268-dual-xtx")
        model = data["strix_paths"]["models"] + "/" + data["strix_maya"]["model_subdirectory"]
        normalized = (ROOT / "tests/fixtures/exl3-ds4-normalized.txt").read_text(encoding="utf-8")
        import hashlib
        self.assertEqual(hashlib.sha256(normalized.replace("model_dir MODEL_DIR", "model_dir " + model).encode()).hexdigest(),
                         data["strix_maya"]["pack_files"]["ds4.txt"])
        two_25 = yaml.safe_load(EXL3.read_text(encoding="utf-8"))["strix_target"]["files"]
        for change, message in (
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_CHUNK_MIN="64"), "environment drifted: DS4_CHUNK_MIN"),
            (lambda d: d["strix_maya"]["server"]["env"].pop("DS4_SETTLE_POOL"), "environment drifted: DS4_SETTLE_POOL"),
            (lambda d: d["strix_maya"]["server"]["env"].pop("DS4_SETTLE_POOL_PROMPT"),
             "environment drifted: DS4_SETTLE_POOL_PROMPT"),
            (lambda d: d["strix_target"].update(files=two_25, total_size=sum(f["size"] for f in two_25)),
             "the quant's pinned files"),
        ):
            broken = copy.deepcopy(data)
            change(broken)
            with self.subTest(message=message):
                self.assert_fails(broken, message)

    def test_mia29_validates_and_needs_the_1214_engram_shards(self) -> None:
        data = yaml.safe_load(MIA29.read_text(encoding="utf-8"))
        self.assertEqual(self.validate(data)["strix_system"]["id"], "maya-ds4-exl3-1214-29-dual-xtx")
        for change, message in (
            (lambda d: d["strix_extra_artifacts"].pop(), "1214's Engram shards 47 + 48"),
            (lambda d: d["strix_maya"]["server"]["env"].pop("DS4_SETTLE_POOL"), "environment drifted: DS4_SETTLE_POOL"),
        ):
            broken = copy.deepcopy(data)
            change(broken)
            with self.subTest(message=message):
                self.assert_fails(broken, message)

    def test_exl3_single_validates_once_filled_and_rejects_drift(self) -> None:
        data = without_pending(yaml.safe_load(EXL3_SINGLE.read_text(encoding="utf-8")))
        qualification = data["strix_qualification"]
        qualification["retrieval_ladder"]["largest_input_tokens"] = 491520
        self.assertEqual(self.validate(data)["strix_system"]["id"], "maya-ds4-exl3-single-xtx")
        for change, message in (
            (lambda d: d["strix_maya"]["server"]["args"].__setitem__(slice(4, 4), ["--tp", "2"]), "arguments drifted"),
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_HELPER="2"), "environment drifted: DS4_HELPER"),
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_EXL3_LEND="1"), "environment drifted: DS4_EXL3_LEND"),
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_AR2="2"), "environment drifted: DS4_AR2"),
            (lambda d: d["strix_maya"]["server"].update(gpu=[0, 1, 2]), "service contract"),
            (lambda d: d["strix_maya"].pop("gpu_from_topology"), "gpu_from_topology"),
            (lambda d: d["strix_platform"]["discrete_gpus"][0].pop("at_least"), "at least one RX 7900 XTX"),
        ):
            broken = copy.deepcopy(data)
            change(broken)
            with self.subTest(message=message):
                self.assert_fails(broken, message)

    def test_exl3_apu_selects_only_apu_and_references_quality(self) -> None:
        data = yaml.safe_load((ROOT / "ansible/releases/maya-ds4-exl3-apu-1m.yml").read_text())
        self.assertEqual(self.validate(data)["strix_system"]["id"], "maya-ds4-exl3-apu")
        for change, message in (
            (lambda d: d["strix_maya"]["server"]["env"].update(DS4_HELPER="1"), "environment drifted"),
            (lambda d: d["strix_maya"].pop("apu_from_topology"), "topology-derived APU"),
            (lambda d: d["strix_qualification"]["answer_quality"].update(reference="unmeasured"), "quality references"),
            (lambda d: d["strix_policy"].update(cpu_boost=1), "APU policy"),
            (lambda d: d["strix_policy"].update(vm_extfrag_threshold=500), "extfrag_threshold"),
        ):
            broken = copy.deepcopy(data)
            change(broken)
            with self.subTest(message=message):
                self.assert_fails(broken, message)

    def test_gsq_reporting_rejects_other_prompts_or_cache_counts(self) -> None:
        import json
        for mutate, message in (
            (lambda d: d["systems"]["maya-ds4-gsq-dual-xtx"]["context_scaling"][0].update(prompt_sha256="0" * 64),
             "retrieval workload identities differ"),
            (lambda d: d["systems"]["maya-ds4-gsq-dual-xtx"]["long_context"]["reused_prompt"].update(cached_tokens=0),
             "release long-context readings differ"),
            (lambda d: d["systems"]["maya-ds4-gsq-dual-xtx"]["maya_bench"].update(inputs_sha256="0" * 64),
             "Maya benchmark inputs differ"),
        ):
            with self.subTest(message=message), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                shutil.copytree(ROOT / "benchmarks", root / "benchmarks")
                shutil.copytree(ROOT / "ansible/releases", root / "ansible/releases")
                path = root / "benchmarks/results.json"
                data = json.loads(path.read_text())
                mutate(data)
                path.write_text(json.dumps(data))
                with self.assertRaisesRegex(SystemExit, message):
                    VALIDATOR.validate_benchmarks(root)

    def test_exl3_prompt_light_is_pinned(self) -> None:
        data = yaml.safe_load(EXL3.read_text())
        self.validate(data)
        for value in (None, "0", "63", "128"):
            changed = copy.deepcopy(data)
            if value is None:
                del changed["strix_maya"]["server"]["env"]["MAYA_DS4_PROMPT_LIGHT"]
            else:
                changed["strix_maya"]["server"]["env"]["MAYA_DS4_PROMPT_LIGHT"] = value
            self.assert_fails(changed, "environment drifted")

    def test_exl3_reporting_matches_qualification(self) -> None:
        import json
        mutations = (
            lambda d: d["context_scaling"][0].update(actual_input_tokens=1),
            lambda d: d["context_scaling"][0].update(allocation_tokens=524288),
            lambda d: d["context_scaling"][0].update(cached_tokens=1),
            lambda d: d["near_capacity_needle"].update(actual_input_tokens=520000),
            lambda d: d["long_context"]["second_run"].update(cached_tokens=1),
            lambda d: d["quality"].update(total=d["quality"]["total"] - 1),
            lambda d: d["quality"]["perplexity"].update(value=7.8),
            lambda d: d["runtime"].update(source_commit="0" * 40),
            lambda d: d["maya_bench"].update(inputs_sha256="0" * 64),
            lambda d: d["maya_bench"]["this_release"]["second_run"].update(decode_mean_tokens_per_second=-1),
            lambda d: d["context_scaling"][0]["second_run"].update(cached_tokens=1),
        )
        for i, mutate in enumerate(mutations):
            with self.subTest(mutation=i), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                shutil.copytree(ROOT / "benchmarks", root / "benchmarks")
                shutil.copytree(ROOT / "ansible/releases", root / "ansible/releases")
                path = root / "benchmarks/results.json"
                data = json.loads(path.read_text())
                mutate(data["systems"]["maya-ds4-exl3-dual-xtx"])
                path.write_text(json.dumps(data))
                with self.assertRaisesRegex(SystemExit, "EXL3"):
                    VALIDATOR.validate_benchmarks(root)

    def test_benchmark_only_pending_is_refused(self) -> None:
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(ROOT / "benchmarks", root / "benchmarks")
            shutil.copytree(ROOT / "ansible/releases", root / "ansible/releases")
            path = root / "benchmarks/results.json"
            data = json.loads(path.read_text())
            data["systems"]["maya-ds4-maya-s-dual-xtx"]["quality"]["total"] = "PENDING-155"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(SystemExit, "benchmark-only draft: PENDING-155"):
                VALIDATOR.validate_benchmarks(root)

    def test_a_draft_is_skipped_by_the_benchmark_check(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(ROOT / "benchmarks", root / "benchmarks")
            shutil.copytree(ROOT / "ansible/releases", root / "ansible/releases")
            if VALIDATOR.pending_fields(self.gsq()):
                VALIDATOR.validate_benchmarks(root)   # (the draft's predecessor's results do not fail it)
            data = self.gsq()
            data["strix_system"]["selected_default"] = True
            (root / "ansible/releases" / GSQ.name).write_text(yaml.safe_dump(
                data if VALIDATOR.pending_fields(data) else dict(data, strix_qualification="PENDING"), sort_keys=False))
            with self.assertRaises(SystemExit) as raised:
                VALIDATOR.validate_benchmarks(root)
            self.assertIn("a draft release cannot be the default", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
