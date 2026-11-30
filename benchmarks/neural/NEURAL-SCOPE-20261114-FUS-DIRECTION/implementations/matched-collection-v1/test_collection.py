"""Generated source controls only: no authentic signals, providers or models."""
import base64
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
SOURCE_ROOT = Path(os.environ.get("FUS_SOURCE_ROOT", str(HERE.parent)))
CONTROL_ROOT = (Path(os.environ["FUS_CONTROL_DIR"]) if "FUS_CONTROL_DIR" in os.environ
                else Path(tempfile.mkdtemp(prefix="fus-controls-")))
SCRATCH = CONTROL_ROOT / "scratch"
READS = []
WRITES = 0
WRITE_CAP = int(os.environ.get("FUS_CONTROL_WRITE_CAP", "3145728"))
_write = os.write


def audit(event, args):
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.fsdecode(args[0])).absolute()
        mode, flags = args[1], args[2]
        reading = (isinstance(mode, str) and "r" in mode) or (mode is None and flags & os.O_ACCMODE == os.O_RDONLY)
        if reading and path.is_relative_to(HERE) and path.is_file():
            READS.append({"path": str(path), "bytes": path.stat().st_size})


sys.addaudithook(audit)


def measured_write(fd, body):
    global WRITES
    if WRITES + len(body) > WRITE_CAP:
        raise OSError("generated-control cumulative write ceiling reached")
    count = _write(fd, body)
    WRITES += count
    return count


os.write = measured_write


def retain(path, body):
    global WRITES
    if WRITES + len(body) > WRITE_CAP:
        raise OSError("generated-control cumulative write ceiling reached")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(body)
    WRITES += len(body)


def load_collection():
    frozen = json.loads((HERE / "SOURCE.json").read_bytes())
    for item in frozen["runtime"]:
        root = HERE if item["source"] == "component" else SOURCE_ROOT
        raw = (root / item["path"]).read_bytes()
        if len(raw) != item["bytes"] or hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise RuntimeError("frozen runtime identity changed before imports")
    spec = importlib.util.spec_from_file_location("fus_collection_under_test", HERE / "collection.py")
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


C = load_collection()


def fixture():
    delivery, scorer = C.capture_source(SOURCE_ROOT)
    records, by_id = [], {}
    counter = 0
    for rid, animal, system, count, days in scorer.ROSTER:
        trials = []
        for i in range(count):
            counter += 1
            eligible = i < 16
            qid = f"q_{counter:032x}" if eligible else None
            trial = {"source_trial_id": f"invented-{counter}", "source_order": i,
                     "disposition": "eligible" if eligible else "adjudicated_excluded",
                     "query_id": qid, "direction": i % 8 if eligible else None,
                     "timing": {"cue": 2, "memory_start": 3, "memory_end": 5, "go": 5,
                                "baseline_start": 0, "baseline_end": 1,
                                "acquisition_start": 3, "acquisition_end": 4} if eligible else None,
                     "exclusion_reason": None if eligible else "missing_target",
                     "adjudication_sha256": None if eligible else "2" * 64}
            trials.append(trial)
            if eligible:
                by_id[qid] = trial
        records.append({"record_id": rid, "native_hz": 1 if count else None,
                        "reconciliation_sha256": "3" * 64,
                        "clock_mapping_sha256": "4" * 64 if count else None,
                        "representation_sha256": "5" * 64 if count else None, "trials": trials})
    intake = {"schema": "fus_adjudicated_intake_v1", "contract_sha256": scorer.CONTRACT_SHA256,
              "source_roster_sha256": scorer.ROSTER_SHA256, "source_archive_sha256": "1" * 64,
              "intake_review_sha256": "2" * 64, "records": records}
    packets, receipts = {}, {}
    for f, record in enumerate(r for r in records if r["trials"]):
        fold = f"fold_{f:032x}"
        prepared = {"schema": "fus_fullfield_fold_receipt_v1", "status": "source_component_completed",
                    "fold_key": fold, "roster_records": 49, "positive_records": 48,
                    "declared_source_trials": 20622, "training_records": 47, "training_maps": 752,
                    "training_valid_pixels": 752, "training_invalid_pixels": 0,
                    "held_adjudicated_exclusions": len(record["trials"]) - 16, "scale": 1.0,
                    "calibration_maps": 8, "query_maps": 8, "invalid_pixels": 0, "saturated_pixels": 0,
                    **{k: False for k in delivery._HOLDS}}

        def load(qid):
            trial = by_id[qid]
            is_support = trial["source_order"] < 8
            payload = {"schema": "fus_fullfield_map_v1", "fold_key": fold, "query_id": qid,
                       "role": "calibration" if is_support else "query", "scale": 1.0, "shape": [1, 1],
                       "spatial_pitch": [1, 1], "spatial_pitch_unit": "invented-unit", "native_hz": 1,
                       "source_float": "binary64", "rgb": bytes([trial["direction"] * 30] * 3),
                       "invalid_pixels": 0, "saturated_pixels": 0}
            if is_support:
                payload["direction"] = trial["direction"]
            return payload

        def stage(raw):
            packets[json.loads(raw)["query_id"]] = raw

        receipts[record["record_id"]] = delivery.prepare_packets(
            intake, prepared, load, stage, held_record_id=record["record_id"], max_map_bytes=3,
            max_packet_bytes=8192, max_total_packet_bytes=65536)
    return intake, receipts, packets, by_id, scorer


def policy(packets):
    # Invented software fixture limits, not authentic workload/scientific values.
    construction = {"packet_bytes": max(map(len, packets.values())),
                    "total_packet_bytes": sum(map(len, packets.values())),
                    "query_packets": len(packets), "deliveries": 2 * len(packets)}
    sha = C.digest(C.wire(construction))
    return {"schema": "fus_matched_collection_policy_v1", "construction": construction, "compute_unit": "fixture_steps",
            "limits": {"requests_per_query": 4, "requests_total": 800, "request_bytes": 2048,
                       "tool_result_bytes": 2048, "tool_output_bytes_total": 8192,
                       "final_response_bytes": 2048, "capture_bytes": 2 * 1024 * 1024,
                       "query_elapsed_ns": 10_000_000_000, "call_elapsed_ns": 5_000_000_000,
                       "arm_elapsed_ns": 90_000_000_000, "call_compute_units": 10,
                       "query_compute_units": 20, "arm_compute_units": 100},
            "arms": {"native_A": {"construction_sha256": sha, "tool_calls_per_query": 0, "tool_calls_total": 0},
                     "tools_C": {"construction_sha256": sha, "tool_calls_per_query": 2, "tool_calls_total": 20}}}


MANIFEST = {"schema": "fus_permitted_tools_v1", "compute_unit": "fixture_steps", "runner_sha256": "9" * 64,
            "tools": [{"id": "fixture_probe", "access": C.STRICT_ACCESS,
            "implementation_sha256": "8" * 64, "arguments_schema": {"channel": "integer"},
            "result_schema": {"maps": "integer"}}]}


class CollectionControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.intake, cls.receipts, cls.packets, cls.by_id, cls.scorer = fixture()
        cls.policy = policy(cls.packets)

    def new_panel(self, suffix="", **overrides):
        directory = SCRATCH / (self._testMethodName + suffix)
        directory.mkdir(parents=True, exist_ok=False)
        kwargs = {"intake": self.intake, "receipts": self.receipts, "policy": self.policy,
                  "manifest": MANIFEST, "packet_loader": self.packets.__getitem__,
                  "evidence_path": directory / "evidence.jsonl", "source_root": SOURCE_ROOT}
        kwargs.update(overrides)
        panel = C.Panel(**kwargs)
        self.addCleanup(panel.close)
        return panel, kwargs["evidence_path"]

    def request(self, packet, action="final", seq=0, **extra):
        r = {k: packet[k] for k in ("arm", "fold_key", "query_id")}
        r.update(action=action, seq=seq)
        if action == "final":
            y = self.by_id[packet["query_id"]]["direction"]
            r["probabilities"] = [int(i == y) for i in range(8)]
        else:
            r.update(tool_id="fixture_probe", arguments={"channel": 0})
        r.update(extra)
        return C.wire(r)

    def tools(self, panel):
        first = panel.open_next()
        panel.request(self.request(first))
        return panel.open_next()

    def output(self, dispatch, **changes):
        r = {k: dispatch[k] for k in ("tool_call_id", "tool_id", "implementation_sha256", "packet_sha256")}
        completion = {k: dispatch[k] for k in ("tool_call_id", "implementation_sha256", "packet_sha256", "runner_sha256")}
        completion.update(state="completed", termination_observed=True, reason="returned", exit_code=0)
        r.update(result={"maps": 9}, stdout="generated fixture only", stderr="", status="success",
                 elapsed_ns=1, compute_units=1, compute_unit="fixture_steps", completion=completion)
        r.update(changes)
        return C.wire(r)

    def test_complete_48_fold_pair_existing_scorer_and_durable_tamper(self):
        calls = []
        def loader(qid):
            calls.append(qid)
            return self.packets[qid]
        panel, path = self.new_panel(packet_loader=loader)
        previous, expected_raw, dispatched = None, [], 0
        for index in range(768):
            packet = panel.open_next()
            self.assertEqual(C.digest(packet["packet"]), C.digest(self.packets[packet["query_id"]]))
            if packet["arm"] == "tools_C":
                self.assertIs(packet["packet"], previous)
            else:
                previous = packet["packet"]
            if index == 0:
                expected_raw.append(b"{")
                self.assertEqual(panel.request(b"{")["status"], "failed")
            elif index == 1:
                panel.response_failure("invented missing participant response")
            else:
                seq = 0
                if packet["arm"] == "tools_C" and dispatched < 2:
                    raw = self.request(packet, "tool_call")
                    expected_raw.append(raw)
                    dispatch = panel.request(raw)["dispatch"]
                    result = self.output(dispatch)
                    expected_raw.append(result)
                    self.assertEqual(panel.tool_result(result)["result"], {"maps": 9})
                    seq, dispatched = 1, dispatched + 1
                raw = self.request(packet, seq=seq)
                expected_raw.append(raw)
                self.assertEqual(panel.request(raw)["status"], "final")
        receipt = panel.finish()
        self.assertEqual(len(calls), 384)
        self.assertEqual(len(set(calls)), 384)
        self.assertEqual(receipt["declared_slots"], 20622)
        self.assertTrue(all(receipt[k] is False for k in C.HOLDS))
        scores = {}
        for arm in C.ARMS:
            predictions = json.loads(panel.predictions(arm))
            self.assertEqual(len(predictions), 383)
            scores[arm] = self.scorer.evaluate(self.intake, predictions, condition=arm)
            self.assertEqual(len(scores[arm]["source_census"]), 49)
            self.assertEqual(len(scores[arm]["sessions"]), 48)
            self.assertEqual(scores[arm]["prediction_issues"]["missing_queries"], 1)
            self.assertAlmostEqual(scores[arm]["primary"], 1 - 1 / 416)
            self.assertAlmostEqual(scores[arm]["overall"]["equal_animal_mean"]["brier"], 1 / 208)
            self.assertAlmostEqual(scores[arm]["overall"]["equal_animal_mean"]["angular_error_deg"], 45 / 104)
        self.assertEqual(self.scorer.paired_delta(scores["tools_C"], scores["native_A"])["overall"]["equal_animal_mean"]["accuracy"], 0)
        body = path.read_bytes()
        events = [json.loads(line) for line in body.splitlines()]
        previous_hash = "0" * 64
        raw_records = []
        for number, (line, event) in enumerate(zip(body.splitlines(keepends=True), events)):
            self.assertEqual(event["seq"], number)
            self.assertEqual(event["previous_sha256"], previous_hash)
            previous_hash = C.digest(line)
            if "raw" in event["detail"]:
                raw = base64.b64decode(event["detail"]["raw"]["base64"], validate=True)
                self.assertEqual(len(raw), event["detail"]["raw"]["bytes"])
                self.assertEqual(C.digest(raw), event["detail"]["raw"]["sha256"])
                raw_records.append(raw)
        self.assertEqual(raw_records, expected_raw)
        self.assertEqual(C.digest(body), receipt["transcript_sha256"])
        retain(path.with_name("ORIGINAL_COMPLETE.jsonl"), body)
        retain(path.with_name("COMPLETE_RECEIPT.json"), C.wire(receipt))
        # Preserve original complete evidence, then check equal-size tampering before export.
        with path.open("r+b") as handle:
            handle.write(b"!")
        global WRITES
        WRITES += 1
        with self.assertRaises(C.CollectionHeld):
            panel.predictions("native_A")

    def test_all_eligible_arithmetic_and_complete_ceiling(self):
        counts = {row[0]: row[3] for row in self.scorer.ROSTER}
        result = C.population_requirements(self.scorer.ROSTER, counts)
        self.assertEqual(result, {"records": 49, "declared_slots": 20622, "positive_folds": 48,
                                  "query_packets": 20238, "deliveries": 40476})
        counts["L-S45-R1"] = 1
        with self.assertRaises(C.AdmissionError):
            C.population_requirements(self.scorer.ROSTER, counts)
        p = copy.deepcopy(self.policy)
        p["construction"]["deliveries"] -= 1
        sha = C.digest(C.wire(p["construction"]))
        for a in C.ARMS:
            p["arms"][a]["construction_sha256"] = sha
        with self.assertRaises(C.AdmissionError):
            self.new_panel(policy=p)

    def test_zero_record_and_last_fold_required_before_loader(self):
        i = dict(self.intake, records=[r for r in self.intake["records"] if r["record_id"] != "L-S45-R1"])
        with self.assertRaises(self.scorer.ConstructionError):
            # Independently loaded scorer types differ; inspect parent class below instead.
            self.scorer.validate_intake(i)
        for suffix, overrides in (("zero", {"intake": i}), ("last", {"receipts": dict(list(self.receipts.items())[:-1])})):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                self.new_panel(suffix, packet_loader=lambda _: self.fail("loader before admission"), **overrides)

    def test_missing_policy_budget_and_construction_parity(self):
        for suffix in ("missing", "parity"):
            p = copy.deepcopy(self.policy)
            if suffix == "missing":
                del p["limits"]["call_compute_units"]
            else:
                p["arms"]["tools_C"]["construction_sha256"] = "0" * 64
            with self.subTest(suffix=suffix), self.assertRaises(C.AdmissionError):
                self.new_panel(suffix, policy=p)

    def test_native_tool_and_unknown_action_refuse_before_dispatch(self):
        for suffix, action in (("native", "tool_call"), ("unknown", "read_private_targets")):
            panel, path = self.new_panel(suffix)
            packet = panel.open_next()
            result = panel.request(self.request(packet, action))
            self.assertEqual(result["status"], "failed")
            self.assertNotIn(b'"kind":"tool_dispatch"', path.read_bytes())
            with self.assertRaises(C.AdmissionError):
                panel.predictions("native_A")

    def test_unknown_tool_and_argument_schema_fail_closed(self):
        for suffix, extra in (("id", {"tool_id": "other"}), ("schema", {"arguments": {"path": "private"}})):
            panel, path = self.new_panel(suffix)
            packet = self.tools(panel)
            self.assertEqual(panel.request(self.request(packet, "tool_call", **extra))["status"], "failed")
            self.assertNotIn(b'"kind":"tool_dispatch"', path.read_bytes())

    def test_wrong_query_and_stale_sequence_are_first_failures(self):
        for suffix, extra in (("query", {"query_id": "q_" + "f" * 32}), ("seq", {"seq": 1}), ("arm", {"arm": "tools_C"})):
            panel, _ = self.new_panel(suffix)
            packet = panel.open_next()
            self.assertEqual(panel.request(self.request(packet, **extra))["status"], "failed")
            with self.assertRaises(C.AdmissionError):
                panel.request(self.request(packet))

    def test_final_is_first_and_cannot_be_replaced(self):
        panel, path = self.new_panel()
        packet = panel.open_next()
        self.assertEqual(panel.request(self.request(packet))["status"], "final")
        original_size = path.stat().st_size
        with self.assertRaises(C.AdmissionError):
            panel.request(self.request(packet))
        self.assertGreater(path.stat().st_size, original_size)
        self.assertIn(b'"kind":"late_request_refused"', path.read_bytes())

    def test_pending_result_and_participant_forged_result_refuse(self):
        for suffix in ("pending", "forged"):
            panel, _ = self.new_panel(suffix)
            packet = self.tools(panel)
            if suffix == "pending":
                panel.request(self.request(packet, "tool_call"))
                raw = self.request(packet, seq=1)
            else:
                raw = self.request(packet, "tool_result")
            self.assertEqual(panel.request(raw)["status"], "failed")

    def test_unbound_runner_and_missing_consumption_hold_collection(self):
        for suffix in ("pin", "missing", "schema"):
            panel, path = self.new_panel(suffix)
            packet = self.tools(panel)
            dispatch = panel.request(self.request(packet, "tool_call"))["dispatch"]
            output = json.loads(self.output(dispatch))
            if suffix == "pin":
                output["implementation_sha256"] = "0" * 64
            elif suffix == "missing":
                del output["compute_units"]
            else:
                output["result"] = {"maps": True}
            raw = C.wire(output)
            with self.assertRaises(C.CollectionHeld):
                panel.tool_result(raw)
            self.assertIn(base64.b64encode(raw), path.read_bytes())
            with self.assertRaises(C.CollectionHeld):
                panel.open_next()

    def test_exact_request_byte_boundary_and_excess_retained(self):
        seed = {"arm": "native_A", "fold_key": next(iter(self.receipts.values()))["fold_key"], "query_id": next(iter(self.packets))}
        raw = self.request(seed)
        for suffix, limit, status in (("equal", len(raw), "final"), ("excess", len(raw) - 1, "failed")):
            p = copy.deepcopy(self.policy)
            p["limits"]["request_bytes"] = limit
            panel, path = self.new_panel(suffix, policy=p)
            packet = panel.open_next()
            raw = self.request(packet)
            self.assertEqual(panel.request(raw)["status"], status)
            self.assertIn(base64.b64encode(raw), path.read_bytes())

    def test_tool_call_count_and_request_count_excess(self):
        for suffix in ("call", "request"):
            p = copy.deepcopy(self.policy)
            if suffix == "call":
                p["arms"]["tools_C"]["tool_calls_per_query"] = 1
            else:
                p["limits"]["requests_per_query"] = 1
            panel, _ = self.new_panel(suffix, policy=p)
            packet = self.tools(panel)
            dispatch = panel.request(self.request(packet, "tool_call"))["dispatch"]
            panel.tool_result(self.output(dispatch))
            self.assertEqual(panel.request(self.request(packet, "tool_call", seq=1))["status"], "failed")

    def test_complete_tool_output_and_compute_budget_excess_hold(self):
        for suffix in ("bytes", "compute", "elapsed"):
            p = copy.deepcopy(self.policy)
            if suffix == "bytes":
                p["limits"]["tool_result_bytes"] = 1
            panel, path = self.new_panel(suffix, policy=p)
            packet = self.tools(panel)
            dispatch = panel.request(self.request(packet, "tool_call"))["dispatch"]
            changes = {"compute_units": 11} if suffix == "compute" else {"elapsed_ns": 5_000_000_001} if suffix == "elapsed" else {}
            raw = self.output(dispatch, **changes)
            with self.assertRaises(C.CollectionHeld):
                panel.tool_result(raw)
            self.assertIn(base64.b64encode(raw), path.read_bytes())

    def test_capture_budget_counts_full_base64_envelope(self):
        p = copy.deepcopy(self.policy)
        p["limits"]["capture_bytes"] = 4096
        panel, _ = self.new_panel(policy=p)
        panel.open_next()
        with self.assertRaises(C.CollectionHeld):
            panel.request(b"x" * 4096)
        with self.assertRaises(C.AdmissionError):
            panel.predictions("native_A")

    def test_packet_hash_support_and_loading_failures_hold(self):
        for suffix, loader in (("hash", lambda qid: self.packets[qid] + b" "),
                               ("load", lambda _: (_ for _ in ()).throw(OSError("invented loader failure")))):
            panel, _ = self.new_panel(suffix, packet_loader=loader)
            with self.assertRaises(C.CollectionHeld):
                panel.open_next()
        changed = copy.deepcopy(self.receipts)
        rid = next(iter(changed))
        first = changed[rid]["packets"][0]
        packet = json.loads(self.packets[first["query_id"]])
        packet["calibration"][0]["direction_degrees"] = 1
        raw = C.wire(packet)
        first.update(bytes=len(raw), sha256=C.digest(raw))
        changed[rid]["total_packet_bytes"] = sum(p["bytes"] for p in changed[rid]["packets"])
        panel, _ = self.new_panel("support", receipts=changed, packet_loader=lambda _: raw)
        with self.assertRaises(C.CollectionHeld):
            panel.open_next()

    def test_input_receipt_population_flags_and_identity_refusals(self):
        for suffix in ("count", "intake", "qualified", "order"):
            changed = copy.deepcopy(self.receipts)
            row = next(iter(changed.values()))
            if suffix == "count":
                row["query_packets"] = 7
            elif suffix == "intake":
                row["intake_sha256"] = "0" * 64
            elif suffix == "qualified":
                row["scientifically_qualified"] = True
            else:
                row["packets"].reverse()
            with self.assertRaises(C.AdmissionError):
                self.new_panel(suffix, receipts=changed)

    def test_log_identity_and_write_failures_hold(self):
        panel, path = self.new_panel("identity")
        path.rename(path.with_name("retained-moved-evidence.jsonl"))
        retain(path, b"")
        with self.assertRaises(C.CollectionHeld):
            panel.open_next()
        panel, _ = self.new_panel("write")
        with mock.patch.object(C.os, "write", side_effect=OSError("invented disk failure")):
            with self.assertRaises(C.CollectionHeld):
                panel.open_next()

    def test_dependency_same_size_mutation_refused_before_input(self):
        mirror = SCRATCH / (self._testMethodName + "mirror")
        for relative in C.DEPENDENCIES:
            body = (SOURCE_ROOT / relative).read_bytes()
            if relative.endswith("roster.py"):
                body = b"#" + body[1:]
            retain(mirror / relative, body)
        with self.assertRaises(C.AdmissionError):
            self.new_panel(source_root=mirror, packet_loader=lambda _: self.fail("loader reached"))

    def test_manifest_strict_access_numeric_arguments_and_named_compute_unit(self):
        for suffix in ("access", "network", "argument", "unit", "runner"):
            manifest = copy.deepcopy(MANIFEST)
            if suffix == "access":
                del manifest["tools"][0]["access"]
            elif suffix == "network":
                manifest["tools"][0]["access"]["network"] = True
            elif suffix == "argument":
                manifest["tools"][0]["arguments_schema"] = {"path": "string"}
            elif suffix == "unit":
                manifest["compute_unit"] = "unrelated_units"
            else:
                manifest["runner_sha256"] = "missing"
            with self.assertRaises(C.AdmissionError):
                self.new_panel(suffix, manifest=manifest)

    def test_bound_termination_and_unsolicited_duplicate_output_holds(self):
        for suffix in ("unsolicited", "duplicate", "missing", "incomplete", "wrong_runner", "tool_error"):
            panel, path = self.new_panel(suffix)
            packet = self.tools(panel)
            if suffix == "unsolicited":
                raw = b'{"unexpected":"complete original output"}'
            else:
                dispatch = panel.request(self.request(packet, "tool_call"))["dispatch"]
                value = json.loads(self.output(dispatch))
                if suffix == "duplicate":
                    panel.tool_result(C.wire(value))
                elif suffix == "missing":
                    del value["completion"]
                elif suffix == "incomplete":
                    value["completion"]["state"] = "runner_failed"
                elif suffix == "wrong_runner":
                    value["completion"]["runner_sha256"] = "0" * 64
                elif suffix == "tool_error":
                    value["status"] = "failed"
                    value["completion"].update(reason="tool_error", exit_code=1)
                raw = C.wire(value)
            if suffix == "tool_error":
                self.assertEqual(panel.tool_result(raw)["status"], "failed")
                self.assertIsNotNone(panel.open_next())
            else:
                with self.assertRaises(C.CollectionHeld):
                    panel.tool_result(raw)
                with self.assertRaises(C.CollectionHeld):
                    panel.open_next()
                self.assertIn(b'"kind":"runner_output_refused"', path.read_bytes())
            self.assertIn(base64.b64encode(raw), path.read_bytes())

    def test_final_bytes_and_global_request_total_exact_and_excess(self):
        seed = {"arm": "native_A", "fold_key": next(iter(self.receipts.values()))["fold_key"], "query_id": next(iter(self.packets))}
        length = len(self.request(seed))
        for suffix, exact in (("equal", True), ("excess", False)):
            p = copy.deepcopy(self.policy)
            p["limits"]["final_response_bytes"] = length if exact else length - 1
            panel, _ = self.new_panel("final" + suffix, policy=p)
            packet = panel.open_next()
            self.assertEqual(panel.request(self.request(packet))["status"], "final" if exact else "failed")
            p = copy.deepcopy(self.policy)
            p["limits"]["requests_total"] = 2 if exact else 1
            panel, _ = self.new_panel("total" + suffix, policy=p)
            self.assertEqual(panel.request(self.request(panel.open_next()))["status"], "final")
            self.assertEqual(panel.request(self.request(panel.open_next()))["status"], "final" if exact else "failed")

    def test_tool_result_per_call_and_aggregate_bytes_exact_and_excess(self):
        seed = {"arm": "tools_C", "fold_key": next(iter(self.receipts.values()))["fold_key"], "query_id": next(iter(self.packets))}
        dispatch = {"tool_call_id": C.digest(self.request(seed, "tool_call")), "tool_id": "fixture_probe",
                    "implementation_sha256": "8" * 64, "runner_sha256": "9" * 64,
                    "packet_sha256": C.digest(self.packets[seed["query_id"]])}
        length = len(self.output(dispatch))
        for key in ("tool_result_bytes", "tool_output_bytes_total"):
            for exact in (True, False):
                p = copy.deepcopy(self.policy)
                boundary = length if key == "tool_result_bytes" else 2 * length
                p["limits"][key] = boundary if exact else boundary - 1
                panel, path = self.new_panel(key + str(exact), policy=p)
                packet = self.tools(panel)
                real = panel.request(self.request(packet, "tool_call"))["dispatch"]
                raw = self.output(real)
                self.assertEqual(len(raw), length)
                if key == "tool_output_bytes_total":
                    self.assertEqual(panel.tool_result(raw)["status"], "tool_result")
                    real = panel.request(self.request(packet, "tool_call", seq=1))["dispatch"]
                    raw = self.output(real)
                    self.assertEqual(len(raw), length)
                if exact:
                    self.assertEqual(panel.tool_result(raw)["status"], "tool_result")
                else:
                    with self.assertRaises(C.CollectionHeld):
                        panel.tool_result(raw)
                self.assertIn(base64.b64encode(raw), path.read_bytes())

    def test_tool_total_and_query_arm_compute_exact_and_excess(self):
        for key in ("call_compute_units", "query_compute_units", "arm_compute_units"):
            for exact in (True, False):
                p = copy.deepcopy(self.policy)
                boundary = 2 if key == "call_compute_units" else 4
                p["limits"][key] = boundary if exact else boundary - 1
                panel, _ = self.new_panel(key + str(exact), policy=p)
                packet = self.tools(panel)
                dispatch = panel.request(self.request(packet, "tool_call"))["dispatch"]
                raw = self.output(dispatch, compute_units=2)
                if key != "call_compute_units":
                    self.assertEqual(panel.tool_result(raw)["status"], "tool_result")
                    if key == "arm_compute_units":
                        panel.request(self.request(packet, seq=1))
                        packet = self.tools(panel)
                        seq = 0
                    else:
                        seq = 1
                    dispatch = panel.request(self.request(packet, "tool_call", seq=seq))["dispatch"]
                    raw = self.output(dispatch, compute_units=2)
                if exact:
                    self.assertEqual(panel.tool_result(raw)["status"], "tool_result")
                else:
                    with self.assertRaises(C.CollectionHeld):
                        panel.tool_result(raw)
        for exact in (True, False):
            p = copy.deepcopy(self.policy)
            p["arms"]["tools_C"].update(tool_calls_per_query=1, tool_calls_total=2 if exact else 1)
            panel, _ = self.new_panel("tooltotal" + str(exact), policy=p)
            packet = self.tools(panel)
            dispatch = panel.request(self.request(packet, "tool_call"))["dispatch"]
            panel.tool_result(self.output(dispatch))
            panel.request(self.request(packet, seq=1))
            packet = self.tools(panel)
            answer = panel.request(self.request(packet, "tool_call"))
            self.assertEqual(answer["status"], "operator_dispatch" if exact else "failed")

    def test_call_query_arm_elapsed_exact_and_excess(self):
        for key in ("call_elapsed_ns", "query_elapsed_ns", "arm_elapsed_ns"):
            for exact in (True, False):
                p = copy.deepcopy(self.policy)
                boundary = 4 if key == "arm_elapsed_ns" else 2
                p["limits"][key] = boundary if exact else boundary - 1
                panel, _ = self.new_panel(key + str(exact), policy=p)
                with mock.patch.object(C.time, "monotonic_ns", return_value=0) as clock:
                    packet = self.tools(panel)
                    if key == "call_elapsed_ns":
                        dispatch = panel.request(self.request(packet, "tool_call"))["dispatch"]
                        raw = self.output(dispatch, elapsed_ns=2)
                        if exact:
                            self.assertEqual(panel.tool_result(raw)["status"], "tool_result")
                        else:
                            with self.assertRaises(C.CollectionHeld):
                                panel.tool_result(raw)
                    else:
                        clock.return_value = 2
                        if key == "arm_elapsed_ns":
                            self.assertEqual(panel.request(self.request(packet))["status"], "final")
                            packet = self.tools(panel)
                            clock.return_value = 4
                        self.assertEqual(panel.request(self.request(packet))["status"], "final" if exact else "failed")

    def test_each_construction_cap_and_exact_capture_header(self):
        for key in C.CONSTRUCTION:
            p = copy.deepcopy(self.policy)
            p["construction"][key] -= 1
            sha = C.digest(C.wire(p["construction"]))
            for arm in C.ARMS:
                p["arms"][arm]["construction_sha256"] = sha
            with self.assertRaises(C.AdmissionError):
                self.new_panel(key, policy=p)
        baseline, path = self.new_panel("baseline")
        initial = path.stat().st_size
        exact = initial
        old_digits = len(str(self.policy["limits"]["capture_bytes"]))
        while initial + len(str(exact)) - old_digits != exact:
            exact = initial + len(str(exact)) - old_digits
        p = copy.deepcopy(self.policy)
        p["limits"]["capture_bytes"] = exact
        panel, path = self.new_panel("equal", policy=p)
        self.assertEqual(path.stat().st_size, exact)
        with self.assertRaises(C.CollectionHeld):
            panel.open_next()
        p["limits"]["capture_bytes"] = exact - 1
        with self.assertRaises(C.CollectionHeld):
            self.new_panel("excess", policy=p)


if __name__ == "__main__":
    CONTROL_ROOT.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(exist_ok=False)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CollectionControls)
    names = [test.id() for test in suite]
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"schema": "fus_generated_control_accounting_v1", "methods": names,
              "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
              "named_reads": READS, "named_read_bytes": sum(r["bytes"] for r in READS),
              "scratch_cumulative_written_bytes_before_this_report": WRITES,
              "control_write_ceiling_bytes": WRITE_CAP,
              "fixture": {"declared_slots": 20622, "records": 49, "positive_folds": 48,
                          "queries_per_arm": 384, "all_eligible_arithmetic_queries": 20238,
                          "exclusions_are_invented_fixture_inputs": True,
                          "authentic_capacity_qualification": False}}
    retain(CONTROL_ROOT / "CONTROL_RUNTIME_ACCOUNTING.json", C.wire(report))
    print("CONTROL_ROOT=" + str(CONTROL_ROOT))
    sys.exit(not result.wasSuccessful())
