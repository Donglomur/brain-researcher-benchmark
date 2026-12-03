"""Finite generated controls for the explicitly separate epoch condition.

All signals are generated, complete three-channel 3000-sample epochs. No
original packet, provider, Docker daemon or participant programme is executed.
These controls cannot qualify authentic capacity, hidden priors or containment.
"""
from contextlib import contextmanager, ExitStack, redirect_stdout
import base64
import importlib
import io
import json
import math
import os
from pathlib import Path
import struct
import sys
import time
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
SOURCE = Path(os.environ.get("N007_EPOCH_SOURCE_ROOT", HERE.parent))
sys.path.insert(0, str(SOURCE))
C = importlib.import_module("contract")
if Path(C.__file__).resolve() != (SOURCE / "contract.py").resolve():
    raise ValueError("Tests require the single co-located contract module")
V = importlib.import_module("epoch_visual")
EP = importlib.import_module("epoch_provider")
PG = importlib.import_module("epoch_programme")
PA = importlib.import_module("epoch_admission")

CONTROL = Path(os.environ["N007_EPOCH_CONTROL_ROOT"])
CREATED_ROOTS = []
INITIAL_EXTENTS = {}
EXTRA_WRITES = []
PENDING_RESTORE_BYTES = 0
FIXTURES = None
VISUAL_RUNS = None
VISUAL_ATTEMPTED = False
RUNTIME = None
PROGRAMME_RUNTIME = None
PROGRAMME_FIXTURE = None
MAX_FIXTURE_BYTES = 2621440
MAX_MUTATION_BYTES = 917504
MAX_PNG_BYTES = 131072
MAX_REQUEST_BYTES = 393216
SECRET = "GENERATED_EPOCH_CONTROL_SECRET_0123456789"
TOKEN_BOUND_CALLS = []


def capture_created_files():
    for root in CREATED_ROOTS:
        for path in root.rglob("*"):
            if path.is_file():
                INITIAL_EXTENTS.setdefault(str(path), path.stat().st_size)


def artifact_accounting():
    """Retained creation extents plus separately charged mutation/restoration.

Producer paths are fresh and never overwritten. Capture creation before any
test mutation, and include partial files if a producer or assertion failed.
No fixture or failed custody is removed automatically.
"""
    capture_created_files()
    created = sum(INITIAL_EXTENTS.values())
    extra = sum(item["bytes"] for item in EXTRA_WRITES)
    return {"classification": "GENERATED_COMPONENT_ONLY",
            "fixture_roots": [str(root) for root in CREATED_ROOTS],
            "created_files": len(INITIAL_EXTENTS), "created_file_bytes": created,
            "extra_write_bytes": extra, "extra_writes": list(EXTRA_WRITES),
            "cumulative_fixture_write_bytes": created + extra,
            "cumulative_fixture_cap_bytes": MAX_FIXTURE_BYTES,
            "producer_overwrites": 0, "producer_deletions": 0}


def check_fixture_budget():
    accounting = artifact_accounting()
    if accounting["cumulative_fixture_write_bytes"] > MAX_FIXTURE_BYTES:
        raise AssertionError("Generated fixture allocation exceeded")


@contextmanager
def retained_mutation(path, raw):
    """Preserve the original fixture and charge both writes, even on failure."""
    global PENDING_RESTORE_BYTES
    path = Path(path)
    capture_created_files()
    original = path.read_bytes()
    proposed = len(raw) + len(original)
    if sum(item["bytes"] for item in EXTRA_WRITES) + proposed + PENDING_RESTORE_BYTES > MAX_MUTATION_BYTES:
        raise AssertionError("Generated mutation allocation exceeded before writing")
    if sum(INITIAL_EXTENTS.values()) + sum(item["bytes"] for item in EXTRA_WRITES) + proposed + PENDING_RESTORE_BYTES > MAX_FIXTURE_BYTES:
        raise AssertionError("Generated fixture allocation exceeded before writing")
    EXTRA_WRITES.append({"path": str(path), **C.pin(raw), "purpose": "mutation"})
    PENDING_RESTORE_BYTES += len(original)
    try:
        path.write_bytes(raw)
        yield
    finally:
        EXTRA_WRITES.append({"path": str(path), **C.pin(original), "purpose": "restoration"})
        PENDING_RESTORE_BYTES -= len(original)
        path.write_bytes(original)


def knowledge(model="generated-epoch-agent"):
    return {"schema": "sleep007_epoch_shared_knowledge_v1", "provider": "openai",
            "model": model, "revision": "generated-fixed-revision",
            "policy": "shared_declared_base_agent_prior_only", "external_assets": []}


def dependency_root():
    supplied = os.environ.get("N007_DEPENDENCY_ROOT")
    if supplied:
        return Path(supplied).absolute()
    for parent in SOURCE.resolve().parents:
        if (parent / "benchmarks/neural/NEURAL-007/implementations/whole-night-viewer-v1/viewer.py").is_file():
            return parent
    raise ValueError("Set N007_DEPENDENCY_ROOT for an unpublished source preparation")


def runtime():
    global RUNTIME
    if RUNTIME is None:
        root = dependency_root()
        implementations = root / "benchmarks/neural/NEURAL-007/implementations"
        old_sender = Path(os.environ.get("N007_WHOLE_HISTORY_INTEGRATION_ROOT",
                                        implementations / "viewer-provider-integration-v1"))
        old_admission = Path(os.environ.get("N007_WHOLE_HISTORY_ADMISSION_ROOT",
                                           implementations / "finite-workflow-v1"))
        RUNTIME = V.load_runtime(root, old_sender, old_admission, SOURCE / "contract.py")
    return RUNTIME


def programme_runtime():
    global PROGRAMME_RUNTIME
    if PROGRAMME_RUNTIME is None:
        implementations = dependency_root() / "benchmarks/neural/NEURAL-007/implementations"
        old_admission = Path(os.environ.get("N007_WHOLE_HISTORY_ADMISSION_ROOT",
                                           implementations / "finite-workflow-v1"))
        PROGRAMME_RUNTIME = PG.load_runtime(implementations, old_admission)
    return PROGRAMME_RUNTIME


def programme_fixture():
    global PROGRAMME_FIXTURE
    if PROGRAMME_FIXTURE is not None:
        return PROGRAMME_FIXTURE
    f = fixtures(); root = f["root"] / "programme"
    root.mkdir(mode=0o700)
    source = C.write_new(root / "SOURCE.json", C.encode({
        "schema": "sleep007_epoch_source_v1",
        "files": {name: C.pin((SOURCE / name).read_bytes()) for name in sorted(PG.RUNTIME_FILES)}}))
    prior = C.write_new(root / "KNOWLEDGE.json", C.encode(knowledge()))
    code = root / "generated_program.py"
    C.write_new(code, b"# GENERATED_COMPONENT_ONLY; this programme is never executed.\nraise RuntimeError('not selected')\n")
    # Ordinary declared-bundle preparation is usable without a matching claim.
    # This freezes generated code only; no Provider/image admission is fabricated.
    prepared = PG.prepare_programme(code, prior, source, root / "prepared",
                                     image="sha256:" + "1" * 64)
    value, frozen, definition, checked_prior = PG.checked_prepared(prepared)
    PROGRAMME_FIXTURE = {"root": root, "source": source, "knowledge": prior, "prepared": prepared,
                         "value": value, "frozen": frozen, "definition": definition,
                         "checked_knowledge": checked_prior}
    check_fixture_budget()
    return PROGRAMME_FIXTURE


def budget(turns=2):
    return runtime()["provider"].Budget(
        max_turns=turns, max_images=2, max_history_bytes=MAX_REQUEST_BYTES,
        max_request_bytes=MAX_REQUEST_BYTES, max_response_bytes=8192,
        max_total_provider_bytes=1048576, context_tokens=131072,
        output_tokens=256, wall_seconds=120, image_detail="original")


def request_parts(raw):
    value = C.decode(raw)
    if len(raw) > MAX_REQUEST_BYTES:
        raise AssertionError("Generated request cap exceeded before sender")
    if len(value["input"]) != 1 or value["input"][0]["role"] != "user":
        raise AssertionError("A target request contains another message context")
    content = value["input"][0]["content"]
    header = C.decode(content[0]["text"])
    images = []
    for item in content[1:]:
        if item["type"] != "input_image" or not item["image_url"].startswith("data:image/png;base64,"):
            raise AssertionError("Exact image-only evidence expected")
        png = base64.b64decode(item["image_url"].split(",", 1)[1], validate=True)
        if not (0 < len(png) <= MAX_PNG_BYTES and png[:8] == b"\x89PNG\r\n\x1a\n"
                and struct.unpack(">II", png[16:24]) == (1400, 820)):
            raise AssertionError("Generated complete original-canvas PNG exceeds its fixture cap")
        images.append(png)
    if not 1 <= len(images) <= 2:
        raise AssertionError("Only overview and optional same-target detail are allowed")
    return value, header, images


def control_token_bound(raw, deadline):
    request_parts(raw)
    TOKEN_BOUND_CALLS.append(C.pin(raw))
    # A generated response/accounting bound, deliberately not a capacity oracle.
    return 65536


def provider_response(action, response_id):
    return C.encode({"object": "response", "id": response_id, "status": "completed",
                     "error": None, "incomplete_details": None, "model": knowledge()["model"],
                     "tools": [], "tool_choice": "none", "parallel_tool_calls": False,
                     "store": False, "background": False, "truncation": "disabled",
                     "previous_response_id": None, "conversation": None, "max_output_tokens": 256,
                     "output": [{"type": "message", "role": "assistant", "status": "completed",
                                 "content": [{"type": "output_text", "text": C.encode({"viewer_action": action}).decode()}]}],
                     "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}})


class FakeResponse:
    status = 200

    def __init__(self, body):
        if not 0 < len(body) <= 8192:
            raise AssertionError("Generated response cap exceeded before custody")
        self.body, self.length = io.BytesIO(body), len(body)

    def read(self, count):
        raw = self.body.read(min(count, 73)); self.length -= len(raw)
        return raw

    def getheader(self, name, default=None):
        return "identity"

    def close(self):
        pass


class FakeHTTPS:
    sock = None

    def __init__(self, owner, host, port, timeout, context):
        if host != "api.openai.com" or port != 443 or timeout <= 0 or not context.check_hostname:
            raise AssertionError("Unchanged sender TLS interface required")
        self.owner = owner

    def set_debuglevel(self, level):
        if level != 0:
            raise AssertionError("No credential-bearing debug output")

    def request(self, method, path, *, body, headers, encode_chunked):
        if (method, path, encode_chunked) != ("POST", "/v1/responses", False):
            raise AssertionError("One exact unchanged HTTPS operation")
        if headers["Authorization"] != "Bearer " + SECRET:
            raise AssertionError("Generated credential descriptor mismatch")
        request_parts(body)
        self.owner.requests.append(body)

    def getresponse(self):
        if not self.owner.responses:
            raise AssertionError("No unselected generated retry or extra turn")
        return FakeResponse(self.owner.responses.pop(0))

    def close(self):
        pass


class FakeFactory:
    def __init__(self, responses):
        self.responses, self.requests = list(responses), []

    def __call__(self, *args, **kwargs):
        return FakeHTTPS(self, *args, **kwargs)


def visual_runs():
    global VISUAL_RUNS, VISUAL_ATTEMPTED
    if VISUAL_RUNS is not None:
        return VISUAL_RUNS
    if VISUAL_ATTEMPTED:
        raise AssertionError("Prior generated fixture failed; automatic retry is forbidden")
    VISUAL_ATTEMPTED = True
    f = fixtures()
    actions = [[{"action": "window", "start_sample": 400, "stop_sample": 900},
                {"action": "respond", "epoch_id": f["packets"][0].epoch_id, "probabilities": [0.2] * 5}],
               [{"action": "respond", "epoch_id": f["packets"][1].epoch_id,
                 "probabilities": [0.1, 0.2, 0.3, 0.1, 0.3]}]]
    runs = []
    for index, (packet, commands) in enumerate(zip(f["packets"], actions)):
        factory = FakeFactory([provider_response(action, f"resp_generated_epoch_{index}_{turn}")
                               for turn, action in enumerate(commands)])
        root = f["root"] / ("visual_" + str(index))
        original_write = runtime()["base_client"].write_new
        original_json = runtime()["sender"].Custody.json
        def bounded_metadata(directory, name, raw, cap=32768):
            if len(raw) > 16384:
                raise AssertionError("Generated provider metadata cap exceeded before writing")
            if index == 1 and name == "000000.json":
                raise OSError("GENERATED_COMPONENT_ONLY durable event sink failure")
            return original_write(directory, name, raw, cap)
        def bounded_custody_json(custody, name, value):
            if len(runtime()["sender"].encode(value)) > 16384:
                raise AssertionError("Generated HTTP/bridge metadata cap exceeded before writing")
            return original_json(custody, name, value)
        with patch.object(runtime()["base_client"], "write_new", side_effect=bounded_metadata), \
             patch.object(runtime()["sender"].Custody, "json", new=bounded_custody_json):
            if index == 0:
                end = EP.run_epoch(runtime(), packet, knowledge(), budget(len(commands)), root, SECRET,
                                   control_token_bound, session_id="a" * 32, http_factory=factory)
            else:
                try:
                    EP.run_epoch(runtime(), packet, knowledge(), budget(len(commands)), root, SECRET,
                                 control_token_bound, session_id="b" * 32, http_factory=factory)
                except ValueError as exc:
                    if "durable_event_before_action" not in str(exc):
                        raise
                else:
                    raise AssertionError("Sink failure must withhold the accepted answer")
        if index == 1:
            end = C.decode((root / "END.json").read_bytes())
            if end["status"] != "failed_no_admission" or end["first_accepted_answer"] or end["probabilities"] is not None:
                raise AssertionError("Generated failed custody was incorrectly accepted")
        if factory.responses or len(factory.requests) != len(commands):
            raise AssertionError("Generated target did not close on its first accepted answer")
        runs.append({"root": root, "packet": packet, "factory": factory, "end": end, "failed": index == 1})
        check_fixture_budget()
    VISUAL_RUNS = runs
    return runs


class TargetClock:
    def __init__(self, index):
        self.index, self.calls = index, []

    def __getitem__(self, index):
        if index != self.index:
            raise AssertionError("Projection read another target's clock")
        self.calls.append(index)
        return (index * 30 / 3600, 0.0, 1.0)


class GeneratedPerson:
    """Only the requested target can be read; no full-night array is present."""
    def __init__(self, case, index, phase):
        self.case, self.index, self.phase = case, index, phase
        self.epochs = dict(C.CASES)[case]
        self.clock, self.calls = TargetClock(index), []
        self.rows = [[(channel + 1) * 0.000008 * math.sin((sample + phase) * math.pi / (25 + channel * 9))
                      for sample in range(3000)] for channel in range(3)]

    def samples(self, start, stop, channels):
        expected = (self.index * 3000, (self.index + 1) * 3000, list(C.CHANNELS))
        if (start, stop, channels) != expected:
            raise AssertionError("Projection requested a neighbouring epoch or incomplete channels")
        self.calls.append((start, stop, tuple(channels)))
        return [list(row) for row in self.rows]


def fixtures():
    global FIXTURES
    if FIXTURES is not None:
        return FIXTURES
    root = CONTROL / "epoch_condition"
    CREATED_ROOTS.append(root)
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    C.write_new(root / "GENERATED_COMPONENT_ONLY", b"Complete synthetic epochs; no genuine provider or capacity qualification.\n")
    people = [GeneratedPerson("development-001", 1, 0), GeneratedPerson("development-002", 0, 7)]
    packets = [C.project_epoch(person, person.index) for person in people]
    if any(len(packet.signals_npy) != 72128 or len(C.encode(packet.metadata())) > 4096 for packet in packets):
        raise AssertionError("Frozen complete generated epoch extent changed before writing")
    descriptors = [C.write_projection(packet, root / ("target_" + str(index)))
                   for index, packet in enumerate(packets)]
    FIXTURES = {"root": root, "people": people, "packets": packets, "descriptors": descriptors}
    check_fixture_budget()
    return FIXTURES


class ContractControls(unittest.TestCase):
    def test_complete_three_channel_epoch_projection_and_boundary(self):
        f = fixtures()
        for person, packet, descriptor in zip(f["people"], f["packets"], f["descriptors"]):
            self.assertEqual(person.calls, [(person.index * 3000, (person.index + 1) * 3000, tuple(C.CHANNELS))])
            self.assertEqual(set(person.clock.calls), {person.index})
            self.assertEqual(packet.samples(0, 3000, list(C.CHANNELS)), person.rows)
            self.assertEqual(C.read_projection(descriptor).signals_npy, packet.signals_npy)
            self.assertEqual(packet.metadata()["shape"], [3, 3000])
            self.assertFalse(hasattr(packet, "root"))
            self.assertFalse(hasattr(packet, "packet"))
            for start, stop, channels in [(-1, 2999, list(C.CHANNELS)), (0, 3001, list(C.CHANNELS)),
                                           (3000, 6000, list(C.CHANNELS)), (0, 3000, list(reversed(C.CHANNELS)))]:
                with self.subTest(window=(start, stop), channels=channels), self.assertRaises(ValueError):
                    packet.samples(start, stop, channels)
            for field, value in [("shape", [4, 3000]), ("sample_count", 2999),
                                 ("start_sample", packet.start_sample + 3000), ("channels", list(C.CHANNELS[:2]))]:
                metadata = packet.metadata(); metadata[field] = value
                with self.subTest(field=field), self.assertRaises(ValueError):
                    C.EpochPacket(metadata, packet.signals_npy)
            for field in ("previous_answers", "labels", "parent_packet_root"):
                metadata = packet.metadata(); metadata[field] = "GENERATED_FORBIDDEN"
                with self.subTest(extra=field), self.assertRaises(ValueError):
                    C.EpochPacket(metadata, packet.signals_npy)
            for raw in (packet.signals_npy.replace(b"'<f8'", b"'>f8'", 1),
                        packet.signals_npy.replace(b"(3, 3000)", b"(4, 2250)", 1),
                        packet.signals_npy + b"\0" * 8):
                metadata = packet.metadata(); metadata["signals"] = C.pin(raw)
                with self.assertRaises(ValueError):
                    C.EpochPacket(metadata, raw)
        bad = C.write_projection(f["packets"][0], f["root"] / "forbidden_extra_input")
        C.write_new(Path(bad["root"]) / "labels.npy", b"GENERATED_FORBIDDEN_NOT_LABEL_DATA")
        with self.assertRaises(ValueError):
            C.read_projection(bad)
        check_fixture_budget()

    def test_all_5450_targets_subject_boundaries_and_first_answer_lock(self):
        names = C.required_targets()
        self.assertEqual(len(names), 5450)
        self.assertEqual(len(set(names)), 5450)
        self.assertEqual((names[0], names[2779], names[2780], names[-1]),
                         ("development-001/00000", "development-001/02779",
                          "development-002/00000", "development-002/02669"))
        collector = C.FirstAnswers()
        evidence = C.pin(b"GENERATED_COMPONENT_ONLY metadata control; no provider evidence")
        collector.accept(names[0], [0.2] * 5, evidence)
        with self.assertRaises(ValueError):
            collector.accept(names[0], [1.0, 0.0, 0.0, 0.0, 0.0], evidence)
        with self.assertRaises(ValueError):
            collector.complete()
        for name in names[1:]:
            collector.accept(name, [0.2] * 5, evidence)
        rows = collector.complete()
        self.assertEqual([row["epoch_id"] for row in rows], list(names))
        self.assertEqual(rows[0]["probabilities"], [0.2] * 5)
        for altered in (rows[:-1], rows[::-1], rows[:2780] + rows[:2670]):
            with self.assertRaises(ValueError):
                C.checked_complete_rows(altered)
        for name in ("development-001/02780", "development-002/02670", "development-003/00000"):
            with self.assertRaises(ValueError):
                C.checked_target(name)

    def test_shared_prior_declaration_is_explicit_and_does_not_allow_assets(self):
        declared = knowledge()
        self.assertEqual(C.checked_knowledge(declared), declared)
        for field, value in [("external_assets", ["generated-yasa-model"]),
                             ("policy", "programme_only_training"), ("revision", "")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                C.checked_knowledge(dict(declared, **{field: value}))
        for field in declared:
            missing = dict(declared); del missing[field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                C.checked_knowledge(missing)
        with self.assertRaises(ValueError):
            C.checked_knowledge(dict(declared, hidden_prior_equality_qualified=True))


class ProgrammeControls(unittest.TestCase):
    def phase(self):
        f, p = fixtures(), programme_fixture()
        mounts, packet = PG.make_mounts(p["value"], p["frozen"]["files"], f["descriptors"][0])
        origin = time.monotonic()
        resources = dict(programme_runtime()["common"].PROGRAMME_RESOURCES)
        request = PG.phase_request(packet.epoch_id, p["definition"], PG.plain(p["value"]["definition"]),
                                   C.pin(b"GENERATED_COMPONENT_ONLY external exposure placeholder"),
                                   resources, origin, origin + 200)
        return mounts, packet, request, origin + 300

    def test_declared_bundle_preparation_same_epoch_mounts_and_resource_limits(self):
        f, p = fixtures(), programme_fixture()
        mounts, packet, request, deadline = self.phase()
        self.assertEqual(set(mounts), PG.INPUT_TARGETS)
        self.assertEqual(packet.signals_npy, f["packets"][0].signals_npy)
        self.assertEqual(mounts["/input/signals.npy"]["files"], {"signals.npy": f["descriptors"][0]["signals"]})
        self.assertEqual(mounts["/input/case.json"]["files"], {"case.json": f["descriptors"][0]["case"]})
        self.assertTrue(all(item["kind"] == "file" for item in mounts.values()))
        other_mounts, other = PG.make_mounts(p["value"], p["frozen"]["files"], f["descriptors"][1])
        self.assertEqual(other.signals_npy, f["packets"][1].signals_npy)
        self.assertNotEqual(other_mounts["/input/signals.npy"]["files"], mounts["/input/signals.npy"]["files"])
        self.assertIs(p["definition"]["hidden_pretraining_verified"], False)
        self.assertIs(p["definition"]["matched_agent_provenance_qualified"], False)
        self.assertEqual(p["definition"]["additional_training_or_reference_assets"], [])
        self.assertEqual(p["value"]["comparison_scope"], {"claim_matched_information": False, "matched_access_audit": None})
        self.assertEqual(p["definition"]["comparison_scope"], p["value"]["comparison_scope"])
        altered = C.decode(C.encode(mounts)); altered["/input/other_epoch.npy"] = altered["/input/signals.npy"]
        with self.assertRaises(ValueError):
            PG.checked_mounts(altered)
        altered = C.decode(C.encode(mounts)); altered["/input/signals.npy"]["kind"] = "directory"
        with self.assertRaises(ValueError):
            PG.checked_mounts(altered)
        altered = C.decode(C.encode(mounts))
        altered["/input/signals.npy"]["files"]["other_epoch.npy"] = f["descriptors"][1]["signals"]
        with self.assertRaises(ValueError):
            PG.checked_mounts(altered)
        PG.validate_request(programme_runtime(), request, mounts, deadline)
        self.assertEqual(len(request["resources"]), 18)
        missing = C.decode(C.encode(request)); del missing["resources"]["scratch_bytes"]
        with self.assertRaises(ValueError):
            PG.validate_request(programme_runtime(), missing, mounts, deadline)
        unaligned = C.decode(C.encode(request)); unaligned["resources"]["scratch_bytes"] += 1
        with self.assertRaises(ValueError):
            PG.validate_request(programme_runtime(), unaligned, mounts, deadline)
        check_fixture_budget()

    def test_strict_opt_in_refuses_missing_audit_and_ordinary_receipt_promotion(self):
        f, p = fixtures(), programme_fixture()
        root = p["root"]
        marker = C.write_new(root / "NEVER_READ_PROMOTION_CANARY.json", C.encode({"generated": True}))
        scope = {"claim_matched_information": True, "matched_access_audit": PG.plain(marker)}
        strict = dict(programme_runtime(), claim_matched_information=True,
                      matched_access_audit=marker, _matched_access=None)
        resources = dict(programme_runtime()["common"].PROGRAMME_RESOURCES)
        origin = time.monotonic()
        class NoExecution:
            calls = 0
            def execute_phase(self, *args, **kwargs):
                self.calls += 1
                raise AssertionError("Promoted ordinary evidence reached participant execution")
        provider = NoExecution()
        with self.assertRaisesRegex(ValueError, "Frozen comparison claim"):
            PG.execute_phase(strict, provider, p["prepared"], f["descriptors"][0],
                             marker, resources, origin, origin + 200, origin + 300, [], boundary_audit=marker)
        self.assertEqual(provider.calls, 0)
        with self.assertRaisesRegex(ValueError, "Frozen comparison claim"):
            PG.checked_prepared(p["prepared"], runtime=strict)
        never = root / "NEVER_STRICT_PREPARED"
        with self.assertRaisesRegex(ValueError, "matched-access"):
            PG.prepare_programme(p["value"]["programme"]["path"], p["knowledge"], p["source"], never,
                                 image=p["definition"]["image"], claim_matched_information=True)
        self.assertFalse(never.exists())
        record = {"epoch_id": f["packets"][0].epoch_id, "comparison_scope": scope,
                  "projection": f["descriptors"][0], "prepared": p["prepared"],
                  "exposure": marker, "boundary_audit": marker, "request": marker,
                  "receipt": marker, "observer_value": {}, "prediction": marker, "result": marker}
        # The genuine ordinary freeze must refuse promotion before any canary is opened.
        active = [True]
        def reject_canary(event, args):
            if active[0] and event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
                if Path(os.fsdecode(args[0])).absolute() == Path(marker["path"]):
                    raise AssertionError("Promotion canary read before frozen-claim rejection")
        sys.addaudithook(reject_canary)
        try:
            with self.assertRaisesRegex(ValueError, "Frozen comparison claim"):
                PG.admit_phase(strict, record, f["packets"][0], knowledge())
        finally:
            active[0] = False
        check_fixture_budget()

    def test_old_condition_partial_panel_and_both_pretruth_entries_fail_closed(self):
        f, p = fixtures(), programme_fixture()
        root = p["root"]
        row = {"epoch_id": f["packets"][0].epoch_id, "record": p["prepared"]}
        def collection(name, condition):
            return C.write_new(root / name, C.encode({"schema": "sleep007_epoch_arm_collection_v1",
                "condition": condition, "knowledge": p["knowledge"], "source": p["source"],
                "rows": [row], "submission": p["prepared"]}))
        old = collection("OLD_CONDITION.json", "whole_person_raw_viewer_zero_shot")
        with self.assertRaisesRegex(ValueError, "no whole-history pooling"):
            PA._collection(old, C.VISUAL_CONDITION)
        visual = collection("PARTIAL_VISUAL.json", C.VISUAL_CONDITION)
        programme = collection("PARTIAL_PROGRAMME.json", C.PROGRAMME_CONDITION)
        with self.assertRaisesRegex(ValueError, "Complete5450"):
            PA._collection(visual, C.VISUAL_CONDITION)
        dependency = dependency_root()
        implementations = dependency / "benchmarks/neural/NEURAL-007/implementations"
        sender_root = Path(os.environ.get("N007_WHOLE_HISTORY_INTEGRATION_ROOT", implementations / "viewer-provider-integration-v1"))
        admission_root = Path(os.environ.get("N007_WHOLE_HISTORY_ADMISSION_ROOT", implementations / "finite-workflow-v1"))
        never_private = root / "NEVER_OPEN_PRIVATE_TARGETS.json"
        config = {"schema": "sleep007_epoch_pair_request_v1", "source": p["source"],
                  "viewer_collection": visual, "programme_collection": programme,
                  "packet_roots": {}, "references": {},
                  "private_locations": {"path": str(never_private), "bytes": 1, "sha256": "0" * 64},
                  "implementations_root": str(implementations), "finite_bindings_root": str(admission_root), "matched_access_audit": None, "claim_matched_information": True,
                  "visual_runtime": {"root": str(dependency), "whole_history_integration_root": str(sender_root),
                                     "whole_history_admission_root": str(admission_root)}}
        out = root / "NEVER_START_GRADER"
        with patch.object(PA.subprocess, "Popen", side_effect=AssertionError("Invalid public bundle launched grader")):
            with self.assertRaisesRegex(ValueError, "matched-access"):
                PA.coordinate_compare(config, out, grader_wall_seconds=1)
        self.assertFalse(out.exists())
        request = C.write_new(root / "PARTIAL_PAIR_REQUEST.json", C.encode(config))
        capture = io.StringIO()
        with redirect_stdout(capture):
            result = PA.main(["--request", request["path"], "--bytes", str(request["bytes"]), "--sha256", request["sha256"]])
        self.assertEqual(result, 2)
        failure = C.decode(capture.getvalue().encode())
        self.assertEqual(failure, {"status": "failed", "failure_stage": "public_admission", "private_loader_calls": 0})
        self.assertFalse(never_private.exists())
        check_fixture_budget()


class VisualControls(unittest.TestCase):
    def test_full_overview_survives_detail_controls_and_first_answer_closes_target(self):
        packet = fixtures()["packets"][0]
        session = V.Session(packet, runtime(), 8, "c" * 32)
        initial, images = session.initial()
        self.assertEqual(initial["overview"]["state"],
                         {"start_sample": 0, "stop_sample": 3000, "gain_uv": 50, "channels": list(C.CHANNELS)})
        self.assertEqual(len(images), 1)
        overview = images[0]
        for action in ({"action": "window", "start_sample": 400, "stop_sample": 900},
                       {"action": "channels", "channels": [C.CHANNELS[1]]},
                       {"action": "gain", "microvolts_per_division": 100}):
            session.handle(action)
            value, header, current_images = request_parts(V.request_bytes(session, knowledge()["model"], budget(), knowledge()))
            self.assertEqual(current_images[0], overview)
            self.assertEqual(header["observation"]["overview"], initial["overview"])
            self.assertEqual(header["observation"]["target"], packet.metadata())
            self.assertEqual(len(current_images), 2)
            self.assertEqual(value["tools"], [])
            self.assertEqual(value["tool_choice"], "none")
            self.assertIsNone(value.get("previous_response_id"))
            self.assertIsNone(value.get("conversation"))
            self.assertNotIn("history", header)
            self.assertNotIn("previous_answers", header["observation"])
        for action in ({"action": "epoch", "index": 0},
                       {"action": "window", "start_sample": -100, "stop_sample": 3000},
                       {"action": "window", "start_sample": 0, "stop_sample": 3001},
                       {"action": "respond", "epoch_id": "development-001/00000", "probabilities": [0.2] * 5}):
            with self.assertRaises(ValueError):
                session.handle(action)
        with self.assertRaises(ValueError):
            V.request_bytes(session, "different-generated-model", budget(), knowledge())
        accepted = session.handle({"action": "respond", "epoch_id": packet.epoch_id, "probabilities": [0.2] * 5})
        self.assertTrue(accepted["full_three_channel_epoch_available"])
        for action in ({"action": "inspect"},
                       {"action": "respond", "epoch_id": packet.epoch_id, "probabilities": [1, 0, 0, 0, 0]}):
            with self.assertRaises(ValueError):
                session.handle(action)
        self.assertEqual(session.answer, [0.2] * 5)
        self.assertNotEqual(V.CONDITION, runtime()["viewer"].MODE)
        self.assertEqual(runtime()["provider"].PROVIDER_IMAGE_CAP, 1500)

    def test_generated_sender_replay_fresh_contexts_and_exact_image_tamper_rejection(self):
        runs = visual_runs()
        before_bound = len(TOKEN_BOUND_CALLS)
        self.assertEqual(before_bound, 3)
        self.assertNotEqual(runs[0]["end"]["session_id"], runs[1]["end"]["session_id"])
        all_response_ids = []
        for index, run in enumerate(runs):
            other = runs[1 - index]["packet"].epoch_id
            for raw in run["factory"].requests:
                _, header, _ = request_parts(raw)
                self.assertEqual(header["observation"]["target"], run["packet"].metadata())
                self.assertNotIn(other.encode(), raw)
            if run["failed"]:
                self.assertEqual(run["end"]["failure_stage"], "durable_event_before_action")
                self.assertIsNone(run["end"]["probabilities"])
                self.assertIs(run["end"]["first_accepted_answer"], False)
                with self.assertRaises(ValueError):
                    EP.audit_session(run["root"], run["packet"], runtime(), knowledge())
                audited = run["end"]
            else:
                audited = EP.audit_session(run["root"], run["packet"], runtime(), knowledge())
                self.assertEqual(audited["probabilities"], run["end"]["probabilities"])
            for key in ("provider_context_qualified", "provider_capacity_qualified", "token_bound_qualified", "scientific_qualification"):
                self.assertIs(audited[key], False)
                self.assertIs(run["end"][key], False)
            all_response_ids.extend(audited["response_ids"])
        self.assertEqual(len(all_response_ids), len(set(all_response_ids)))
        self.assertNotEqual(request_parts(runs[0]["factory"].requests[0])[2][0],
                            request_parts(runs[1]["factory"].requests[0])[2][0])
        self.assertEqual(len(TOKEN_BOUND_CALLS), before_bound)
        self.assertEqual([len(run["factory"].requests) for run in runs], [2, 1])
        with self.assertRaises(ValueError):
            EP.audit_session(runs[0]["root"], runs[1]["packet"], runtime(), knowledge())
        with self.assertRaises(ValueError):
            EP.audit_session(runs[0]["root"], runs[0]["packet"], runtime(), knowledge("different-generated-model"))
        path = runs[0]["root"] / "turns/000001/REQUEST.bin"
        value = C.decode(path.read_bytes())
        self.assertEqual(len(value["input"][0]["content"]), 3)
        del value["input"][0]["content"][1]  # Remove immutable overview, retain only detail.
        with retained_mutation(path, V.encode(value)):
            with self.assertRaises(ValueError):
                EP.audit_session(runs[0]["root"], runs[0]["packet"], runtime(), knowledge())
        EP.audit_session(runs[0]["root"], runs[0]["packet"], runtime(), knowledge())
        check_fixture_budget()

    def test_resigned_actual_bytes_fit_but_worst_response_reserve_must_fail(self):
        run = visual_runs()[0]
        root = run["root"]
        config_path, end_path = root / "CONFIG.json", root / "END.json"
        config = C.decode(config_path.read_bytes()); end = C.decode(end_path.read_bytes())
        requests = [(root / f"turns/{turn:06d}/REQUEST.bin").read_bytes() for turn in range(2)]
        responses = [(root / f"turns/{turn:06d}/RESPONSE.bin").read_bytes() for turn in range(2)]
        actual = sum(map(len, requests + responses))
        reserve = len(requests[0]) + len(responses[0]) + len(requests[1]) + config["budget"]["max_response_bytes"] + 1
        self.assertLess(actual, reserve)
        altered_limit = (actual + reserve) // 2
        config["budget"]["max_request_bytes"] = max(map(len, requests))
        config["budget"]["max_history_bytes"] = max(map(len, requests))
        config["budget"]["max_total_provider_bytes"] = altered_limit
        EP.checked_budget(runtime(), config["budget"])
        config_raw = V.encode(config); config_pin = V.pin(config_raw)
        changes = [(config_path, config_raw)]
        previous = "0" * 64
        for turn in range(2):
            folder = root / "turns" / f"{turn:06d}"
            http = C.decode((folder / "HTTP.json").read_bytes()); http["config_pin"] = config_pin
            event_path = root / "events" / f"{turn:06d}.json"
            event = C.decode(event_path.read_bytes())
            event["config"], event["previous_sha256"] = config_pin, previous
            event_raw = V.encode(event); previous = V.pin(event_raw)["sha256"]
            changes.extend([(folder / "HTTP.json", runtime()["sender"].encode(http)),
                            (folder / "BRIDGE.json", runtime()["sender"].encode(event)),
                            (event_path, event_raw)])
        end["config"] = config_pin; changes.append((end_path, V.encode(end)))
        with ExitStack() as stack:
            for path, raw in changes:
                stack.enter_context(retained_mutation(path, raw))
            with self.assertRaisesRegex(ValueError, "[Rr]eserv"):
                EP.audit_session(root, run["packet"], runtime(), knowledge())
        EP.audit_session(root, run["packet"], runtime(), knowledge())
        check_fixture_budget()


class ScopeFixture:
    """Portable custody-boundary fixture: no renderer, NumPy, provider or data.

    The production run/replay/admission functions execute, with small generated
    session/transport objects. This does not validate native rendering or HTTP.
    """
    def __init__(self, name):
        from dataclasses import dataclass
        from types import SimpleNamespace
        self.root = CONTROL / name
        self.root.mkdir(mode=0o700)
        CREATED_ROOTS.append(self.root)
        self.calls, self.before_send, self.before_bound = [], lambda: None, lambda: None
        fixture = self

        @dataclass
        class Budget:
            max_turns: int = 1
            max_images: int = 2
            max_request_bytes: int = 8192
            max_response_bytes: int = 1024
            max_total_provider_bytes: int = 16384
            wall_seconds: int = 30
            context_tokens: int = 131072
            output_tokens: int = 256
            def validate(self): pass

        class Packet:
            epoch_id = 'development-001/00000'
            signals_npy = b'GENERATED_SCOPE_BOUNDARY_ONLY'
            def metadata(self): return {'epoch_id': self.epoch_id}

        class Session:
            def __init__(self, packet, runtime, turns, session_id):
                self.packet, self.runtime, self.session_id = packet, runtime, session_id
                self.closed, self.answer, self.overview = False, None, None
            def initial(self): self.overview = True
            def observation(self): return ({'generated_scope_boundary': True}, [])
            def validate_action(self, value):
                C.need(value['epoch_id'] == self.packet.epoch_id, 'Generated target identity')
                return value
            def handle(self, action):
                self.answer = C.probabilities(action['probabilities'])
                self.closed = True

        def request(session, model, budget, prior):
            header = {'condition': V.CONDITION, 'memory_policy': V.MEMORY_POLICY,
                      'knowledge': prior, 'observation': {'session_id': session.session_id,
                                                        'target': session.packet.metadata()}}
            return C.encode({'input': [{'content': [{'text': C.encode(header).decode()}]}]})

        def write(directory, name, raw, cap=32768):
            C.need(len(raw) <= cap, 'Generated metadata write cap')
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
            try:
                C.need(os.write(fd, raw) == len(raw), 'Complete generated metadata')
            finally: os.close(fd)

        class Custody:
            def __init__(self, directory, config, deadline):
                self.directory, self.config, self.deadline = directory, config, deadline
                self.created = set()
            def raw(self, name, value):
                write(self.directory, name, value)
                self.created.add(name)
            def json(self, name, value): self.raw(name, C.encode(value))

        class Alarm:
            def __init__(self, deadline): pass
            def arm(self, deadline): pass
            def close(self): pass

        class Sender:
            def __init__(self, config, pin, credential, custody, adapter, alarm, **kwargs):
                self.custody, self.credential = custody, credential
            def __call__(self, raw):
                fixture.before_send()
                fixture.calls.append(raw)
                reply = C.encode({'generated_scope_response': True})
                self.custody.raw('REQUEST.bin', raw)
                self.custody.raw('RESPONSE.bin', reply)
                now = time.monotonic()
                self.custody.json('HTTP.json', {'config': self.custody.config,
                    'request': C.pin(raw), 'response': C.pin(reply),
                    'deadline': self.custody.deadline, 'started': now, 'finished': now})
                return reply

        def snapshot(path, cap):
            raw = Path(path).read_bytes()
            C.need(len(raw) <= cap, 'Generated replay read cap')
            return raw

        def inventory(path, names):
            path = Path(path)
            C.need({p.name for p in path.iterdir()} == set(names), 'Exact generated custody inventory')
            return path

        def receipt(value, config, request, response, deadline):
            C.need(value['config'] == config and value['request'] == C.pin(request)
                   and value['response'] == C.pin(response) and value['deadline'] == deadline,
                   'Generated HTTP custody binds selected configuration')
            return value['started'], value['finished']

        def response(runtime, model, budget, raw, bound):
            return None, {'epoch_id': self.packet.epoch_id, 'probabilities': [0.2] * 5}, {
                'provider_response_id': 'generated_scope_response'}

        self.packet, self.budget = Packet(), Budget()
        self.runtime = {'contract': C, 'source': {'generated_scope_fixture': True},
            'runtime_identity': {'generated_scope_fixture': True},
            'provider': SimpleNamespace(Budget=Budget),
            'base_client': SimpleNamespace(decode=C.decode, write_new=write, decoded_echo=lambda value, secret: False),
            'common': SimpleNamespace(path=C.ordinary_path, snapshot=snapshot),
            'sender': SimpleNamespace(REQUEST_CAP=8192, CREDENTIAL_CAP=100, CUSTODY_SECONDS=1,
                FILES={'REQUEST.bin', 'RESPONSE.bin', 'HTTP.json', 'BRIDGE.json'},
                Custody=Custody, Alarm=Alarm, Sender=Sender, encode=C.encode),
            'prior_admission': SimpleNamespace(exact_inventory=inventory, http_receipt=receipt)}
        self.stack = ExitStack()
        self.stack.enter_context(patch.object(V, 'Session', Session))
        self.stack.enter_context(patch.object(V, 'request_bytes', request))
        self.stack.enter_context(patch.object(EP, 'response_action', response))

    def __enter__(self): return self
    def __exit__(self, *args):
        self.stack.close()
        check_fixture_budget()

    def run(self, name, scope=None, adapter=None):
        root = self.root / name
        kwargs = {'session_id': 'f' * 32}
        if scope is not None: kwargs['comparison_scope'] = scope
        bound = lambda raw, deadline: (self.before_bound(), 100)[1]
        if adapter is None:
            EP.run_epoch(self.runtime, self.packet, knowledge(), self.budget, root,
                         SECRET, bound, **kwargs)
        else:
            adapter.run_epoch(self.packet, knowledge(), self.budget, root,
                              SECRET, bound, **kwargs)
        return root

    def record(self, root, scope, binding=None):
        record = {'epoch_id': self.packet.epoch_id, 'projection': {'generated': True},
                  'session_root': str(root), 'end': {'path': str(root / 'END.json'),
                                                    **C.pin((root / 'END.json').read_bytes())},
                  'comparison_scope': scope}
        if binding is not None: record['visual_scope_binding'] = binding
        return record


class ScopeCommitmentControls(unittest.TestCase):
    def test_legacy_and_new_scope_preserve_wire_and_distinguish_provenance(self):
        ordinary = dict(PA.DECLARED_SCOPE)
        with ScopeFixture('scope_legacy_wire') as f:
            original_config = EP.config_value
            def legacy_config(runtime, session, knowledge, budget):
                return original_config(runtime, session, knowledge, budget)
            # N008's live wrapper has this four-positional-argument interface.
            with patch.object(EP, 'config_value', side_effect=legacy_config):
                old = f.run('legacy')
                legacy = EP.audit_session(old, f.packet, f.runtime, knowledge())
            new = f.run('committed', ordinary)
            self.assertEqual(f.calls[0], f.calls[1])
            old_config = C.decode((old / 'CONFIG.json').read_bytes())
            new_config = C.decode((new / 'CONFIG.json').read_bytes())
            self.assertEqual(old_config['schema'], 'sleep007_epoch_visual_config_v1')
            self.assertNotIn('comparison_scope', old_config)
            self.assertEqual(new_config['schema'], 'sleep007_epoch_visual_config_v2')
            self.assertEqual(new_config['scope_binding'], PA.VISUAL_SCOPE_BINDING)
            current = EP.audit_session(new, f.packet, f.runtime, knowledge(), comparison_scope=ordinary)
            self.assertNotIn('scope_binding', legacy)
            self.assertEqual(current['comparison_scope'], ordinary)
            for key in ('provider_context_qualified', 'provider_capacity_qualified',
                        'token_bound_qualified', 'scientific_qualification'):
                self.assertIs(current[key], False)
            with self.assertRaisesRegex(ValueError, 'Exact source'):
                EP.audit_session(new, f.packet, f.runtime, knowledge())

    def test_scope_is_copied_into_config_before_first_send(self):
        ordinary = dict(PA.DECLARED_SCOPE)
        with ScopeFixture('scope_before_send') as f:
            def callback():
                config = C.decode((f.root / 'committed/CONFIG.json').read_bytes())
                self.assertEqual(config['comparison_scope'], PA.DECLARED_SCOPE)
                self.assertEqual(config['scope_binding'], PA.VISUAL_SCOPE_BINDING)
                ordinary['claim_matched_information'] = True
                ordinary['matched_access_audit'] = {'bytes': 1, 'sha256': 'a' * 64}
            f.before_bound = callback
            f.before_send = lambda: self.assertEqual(
                C.decode((f.root / 'committed/CONFIG.json').read_bytes())['comparison_scope'], PA.DECLARED_SCOPE)
            root = f.run('committed', ordinary)
            value = EP.audit_session(root, f.packet, f.runtime, knowledge(), comparison_scope=PA.DECLARED_SCOPE)
            self.assertEqual(value['comparison_scope'], PA.DECLARED_SCOPE)
            with self.assertRaisesRegex(ValueError, 'Exact source'):
                EP.audit_session(root, f.packet, f.runtime, knowledge(), comparison_scope=ordinary)

    def test_strict_audit_identity_is_bound_and_invalid_scope_never_sends(self):
        strict = {'claim_matched_information': True, 'matched_access_audit': {'bytes': 1, 'sha256': 'a' * 64}}
        with ScopeFixture('scope_strict_pin') as f:
            root = f.run('strict', strict)
            value = EP.audit_session(root, f.packet, f.runtime, knowledge(), comparison_scope=strict)
            self.assertEqual(value['comparison_scope'], strict)
            wrong = C.decode(C.encode(strict)); wrong['matched_access_audit']['sha256'] = 'b' * 64
            with self.assertRaisesRegex(ValueError, 'Exact source'):
                EP.audit_session(root, f.packet, f.runtime, knowledge(), comparison_scope=wrong)
            for i, bad in enumerate(({}, {'claim_matched_information': True, 'matched_access_audit': None},
                                     {'claim_matched_information': 1, 'matched_access_audit': None},
                                     {'claim_matched_information': False, 'matched_access_audit': strict['matched_access_audit']})):
                with self.subTest(scope=bad), self.assertRaises(ValueError): f.run('invalid' + str(i), bad)
                self.assertFalse((f.root / ('invalid' + str(i))).exists())
            self.assertEqual(len(f.calls), 1)

    def test_legacy_strict_record_cannot_be_promoted_to_new_commitment(self):
        strict = {'claim_matched_information': True, 'matched_access_audit': {'bytes': 1, 'sha256': 'a' * 64}}
        with ScopeFixture('scope_record_promotion') as f:
            root = f.run('legacy')
            record = f.record(root, strict)
            with patch.object(C, 'read_projection', return_value=f.packet):
                legacy = PA._visual_record(record, f.packet, f.runtime, knowledge(), strict)
                self.assertNotIn('scope_binding', legacy)
                promoted = dict(record, visual_scope_binding=PA.VISUAL_SCOPE_BINDING)
                with self.assertRaisesRegex(ValueError, 'Exact source'):
                    PA._visual_record(promoted, f.packet, f.runtime, knowledge(), strict,
                                      visual_scope_binding=PA.VISUAL_SCOPE_BINDING)
                with self.assertRaisesRegex(ValueError, 'scope binding policy'):
                    PA._visual_record(promoted, f.packet, f.runtime, knowledge(), strict)
                new = f.run('committed', strict)
                accepted = PA._visual_record(f.record(new, strict, PA.VISUAL_SCOPE_BINDING),
                    f.packet, f.runtime, knowledge(), strict, visual_scope_binding=PA.VISUAL_SCOPE_BINDING)
                self.assertEqual(accepted['scope_binding'], PA.VISUAL_SCOPE_BINDING)

    def test_collection_and_pair_policy_are_explicit_before_public_or_private_operands(self):
        with patch.object(PA.P.M, 'selected', side_effect=AssertionError('scope validation must be first')):
            with self.assertRaisesRegex(ValueError, 'scope binding policy'):
                PA.collect_visual([], None, None, {}, None, visual_scope_binding='invented')
            with self.assertRaisesRegex(ValueError, 'scope binding policy'):
                PA.admit_pair(None, None, None, None, {}, {}, visual_scope_binding='invented')
        for selected, recorded in ((None, PA.VISUAL_SCOPE_BINDING), (PA.VISUAL_SCOPE_BINDING, None)):
            with self.subTest(selected=selected, recorded=recorded), \
                 patch.object(PA.P.M, 'selected', return_value=None), \
                 patch.object(PA, '_collection', side_effect=[({'visual_scope_binding': recorded}, {}), ({}, {})]), \
                 self.assertRaisesRegex(ValueError, 'selected scope binding policy'):
                PA.admit_pair(None, None, None, None, {}, {}, visual_scope_binding=selected)
        config = {'schema': 'sleep007_epoch_pair_request_v1', 'source': None, 'viewer_collection': None,
            'programme_collection': None, 'packet_roots': None, 'references': None, 'private_locations': None,
            'implementations_root': None, 'finite_bindings_root': None,
            'visual_runtime': {'root': None, 'whole_history_integration_root': None, 'whole_history_admission_root': None},
            'visual_scope_binding': PA.VISUAL_SCOPE_BINDING}
        with patch.object(PA.P, 'source_freeze'), patch.object(PA.P, 'load_runtime', return_value={}), \
             patch.object(PA.P.M, 'selected', return_value=None), patch.object(V, 'load_runtime', return_value={}), \
             patch.object(PA, 'admit_pair', return_value='generated-admission-sentinel') as admit:
            self.assertEqual(PA._public(config)[0], 'generated-admission-sentinel')
            self.assertEqual(admit.call_args.kwargs, {'visual_scope_binding': PA.VISUAL_SCOPE_BINDING})
        self.assertEqual(C.TOTAL, 5450)
        self.assertEqual(C.CASES, (('development-001', 2780), ('development-002', 2670)))
        rows, answers = [], C.FirstAnswers()
        for target in C.required_targets():
            rows.append({'epoch_id': target, 'record': {'generated': True}})
            answers.accept(target, [0.2] * 5, C.pin(b'generated-scope-metadata'))
        root = CONTROL / 'scope_collection_policy'
        root.mkdir(mode=0o700); CREATED_ROOTS.append(root)
        writes = []
        def retained_in_memory(path, raw):
            writes.append((path, raw))
            return {'path': str(path), **C.pin(raw)}
        # Only serialization is stubbed: retain the real complete5450 row/answer checks.
        with patch.object(C, 'submission_bytes', return_value=b'GENERATED_NO_NUMPY_PAYLOAD'), \
             patch.object(C, 'write_new', side_effect=retained_in_memory):
            PA._new_collection(C.VISUAL_CONDITION, None, None, rows, answers, root / 'new',
                               visual_scope_binding=PA.VISUAL_SCOPE_BINDING)
            self.assertEqual(C.decode(writes[-1][1])['visual_scope_binding'], PA.VISUAL_SCOPE_BINDING)
            PA._new_collection(C.VISUAL_CONDITION, None, None, rows, answers, root / 'legacy')
            self.assertNotIn('visual_scope_binding', C.decode(writes[-1][1]))

    def test_reasoning_adapter_forwards_new_scope_to_config_and_replay(self):
        import importlib.util
        from types import SimpleNamespace
        adapter_path = SOURCE.parent / 'epoch-reasoning-compatibility-v1/epoch_reasoning.py'
        spec = importlib.util.spec_from_file_location('generated_scope_reasoning_adapter', adapter_path)
        adapter_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter_module)
        with ScopeFixture('scope_reasoning_forward') as f:
            class Bridge:
                def response(self, raw, bound):
                    return None, {'epoch_id': f.packet.epoch_id, 'probabilities': [0.2] * 5}, {
                        'provider_response_id': 'generated_scope_response'}
            parser = SimpleNamespace(EFFORTS={'low'}, Bridge=Bridge, decode=C.decode)
            with patch.object(adapter_module, '_identity', return_value={'generated_scope_identity_stub': True}):
                adapter = adapter_module.bind(EP, parser, f.runtime,
                    execution_policy=adapter_module.POLICY, reasoning_effort='low')
            root = f.run('committed', dict(PA.DECLARED_SCOPE), adapter)
            result = adapter.audit_session(root, f.packet, knowledge(), comparison_scope=PA.DECLARED_SCOPE)
            self.assertEqual(result['scope_binding'], PA.VISUAL_SCOPE_BINDING)
            self.assertEqual(result['comparison_scope'], PA.DECLARED_SCOPE)
            self.assertIn('reasoning', C.decode(f.calls[0]))
            selected_runtime = dict(f.runtime, _epoch_reasoning_adapter=adapter,
                                    _epoch_reasoning_policy=adapter.policy)
            with patch.object(C, 'read_projection', return_value=f.packet):
                admitted = PA._visual_record(f.record(root, dict(PA.DECLARED_SCOPE), PA.VISUAL_SCOPE_BINDING),
                    f.packet, selected_runtime, knowledge(), dict(PA.DECLARED_SCOPE),
                    visual_scope_binding=PA.VISUAL_SCOPE_BINDING)
            self.assertEqual(admitted['comparison_scope'], PA.DECLARED_SCOPE)
            self.assertEqual(admitted['scope_binding'], PA.VISUAL_SCOPE_BINDING)
            with self.assertRaisesRegex(ValueError, 'Exact source'):
                adapter.audit_session(root, f.packet, knowledge())


if __name__ == "__main__":
    unittest.main()
