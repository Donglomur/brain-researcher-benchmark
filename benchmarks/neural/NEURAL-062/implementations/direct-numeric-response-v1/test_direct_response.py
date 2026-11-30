"""Standard-library generated controls; no authentic data, model or provider."""
import copy
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import struct
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("n062_direct_response", HERE / "direct_response.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
PHASE = Path(os.environ.get("NEURAL062_PHASE_INPUT", str(MODULE.PHASE_INPUT)))
PUBLIC = Path(os.environ.get("NEURAL062_PUBLIC_CODE", str(MODULE.PUBLIC_CODE)))


def identity(value):
    return hashlib.sha256(value.encode()).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")


def pin(body):
    return {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def put(path, value):
    body = encoded(value)
    path.write_bytes(body)
    return pin(body)


def npy(rows, width):
    header = repr({"descr": "<f4", "fortran_order": False, "shape": (len(rows), width)}).encode("latin1")
    header += b" " * ((64 - (10 + len(header) + 1) % 64) % 64) + b"\n"
    return b"\x93NUMPY\x01\x00" + struct.pack("<H", len(header)) + header + b"".join(
        struct.pack("<" + "f" * width, *row) for row in rows)


class Unreadable:
    def read(self, size):
        raise AssertionError("A refused replacement must never be read")


class DirectResponseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(dir=os.environ.get("NEURAL062_TEST_TMP"))
        cls.root = Path(cls.temporary.name)
        cls.sources = MODULE.load_sources(PHASE, PUBLIC)
        cls.phase, cls.protocol, cls.original_io, _ = cls.sources
        cls.generation = identity("generated-generation")
        cls.cases = [identity("generated-case-%d" % i) for i in range(1, 137)]
        cls.limits = {"state_bytes": 128, "fit_context_bytes": 20000, "infer_context_bytes": 20000,
                      "fit_response_bytes": 2048, "infer_response_bytes": 2048,
                      "total_context_bytes": 30_000_000, "total_response_bytes": 3_000_000,
                      "total_state_bytes": 100_000}
        cls.cells = []
        for index, case in enumerate(cls.cases, 1):
            for arm in MODULE.ARMS:
                fit, fit_pin = cls.phase_fixture(cls.root / (str(index) + arm + "f"), case, arm, "fit", 8)
                infer, infer_pin = cls.phase_fixture(cls.root / (str(index) + arm + "q"), case, arm, "infer", 0 if index % 17 == 0 else 2)
                cls.cells.append({"case": case, "arm": arm, "fit": fit, "infer": infer,
                                  "fit_view_pin": fit_pin, "infer_view_pin": infer_pin})
        cls.prototype = MODULE.DirectCondition(cls.cells, cls.cases, cls.generation, cls.limits,
                                               cls.root / "initial-admission", sources=cls.sources)
        cls.blank_records = copy.deepcopy(cls.prototype._records)
        cls.counter = 0

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    @classmethod
    def phase_fixture(cls, path, case, arm, phase, count):
        path.mkdir()
        width = len(cls.protocol.names(arm))
        rows = [[float(row + col / 8) for col in range(width)] for row in range(count)]
        if rows:
            rows[0][:4] = [-0.0, float("nan"), struct.unpack("<f", b"\x01\x00\x00\x00")[0], 3.4028234663852886e38]
        if phase == "fit":
            rows = [row + [index, (index + 1) / 8] for index, row in enumerate(rows)]
        array_name = "train.npy" if phase == "fit" else "query.npy"
        body = npy(rows, width + (2 if phase == "fit" else 0))
        (path / array_name).write_bytes(body)
        view = {"format": "neural062_phase_view_v1", "phase": phase, "generation": cls.generation,
                "case": case, "arm": arm, "feature_names": list(cls.protocol.names(arm)),
                "classes": list(range(8)), "array_name": array_name,
                "array": {**pin(body), "shape": [count, width + (2 if phase == "fit" else 0)]}}
        if phase == "fit":
            groups = {"schema": "neural062.train-mouse-groups.v1", "rows": count,
                      "runs": [{"group": identity("generated-" + name), "count": 2} for name in ("A", "B", "A", "B")]}
            view["groups_pin"] = put(path / "TRAIN_GROUPS.json", groups)
        else:
            view["query_ids"] = [identity(case + ":query:" + str(i)) for i in range(count)]
        return path, put(path / "VIEW.json", view)

    def setUp(self):
        type(self).counter += 1
        self.output = self.root / ("attempt-" + str(self.counter))

    def owner(self):
        # Lifecycle controls reuse the one real complete generated admission,
        # avoiding dozens of unchanged full-source scans. Only mutable response
        # custody/output is reset. Constructor-negative controls call the actual
        # constructor; the full-census test exercises every real capture/preflight.
        owner = copy.copy(self.prototype)
        owner._records = copy.deepcopy(self.blank_records)
        owner.first_error = owner.first_failure = None
        owner.secondary_errors = []
        owner._exported = False
        owner.output = self.original_io.fresh(self.output)
        return owner

    def fitted(self, state="actual participant fixture state", case_index=0, arm="CONTEXT"):
        owner = self.owner()
        case = self.cases[case_index]
        owner.present_fit(case, arm)
        raw = encoded(owner.fit_response(case, arm, state))
        owner.capture_fit(case, arm, io.BytesIO(raw))
        return owner, case, arm

    def answer(self, owner, case, arm):
        value = owner.prediction(case, arm, owner._plans[(case, arm)]["queries"])
        for row in value["probabilities"]:
            row["p"] = [0.125] * 8
        return encoded(value)

    def test_complete_census_544_outputs(self):
        owner = self.owner()
        fit_rows = query_rows = empty = 0
        for case, arm in owner.order:
            fit = json.loads(owner.present_fit(case, arm))
            fit_rows += len(fit["rows"])
            self.assertEqual(len(fit["rows"][0]["features"]), {"CONTEXT": 32, "PRE": 46, "POST": 46, "PRE_POST": 60}[arm])
            state = "captured-" + case[:8] + "-" + arm
            owner.capture_fit(case, arm, io.BytesIO(encoded(owner.fit_response(case, arm, state))))
            infer = json.loads(owner.present_infer(case, arm))
            self.assertEqual(infer["fit_state"], state)
            query_rows += len(infer["rows"])
            empty += not infer["rows"]
            checked = owner.capture_infer(case, arm, io.BytesIO(self.answer(owner, case, arm)))
            self.assertEqual(checked["rows"], len(infer["rows"]))
        results = owner.export_complete()
        self.assertEqual((len(results), fit_rows, query_rows, empty), (544, 4352, 1024, 32))
        self.assertEqual([(v["case"], v["arm"]) for v in results], list(owner.order))
        self.assertEqual(sum(len(v["probabilities"]) for v in results), 1024)
        self.assertEqual(sum(not v["probabilities"] for v in results), 32)
        self.assertTrue(owner.status()["successful_export"])
        results[0]["probabilities"].clear()
        self.assertEqual(len(json.loads(owner._records[owner.order[0]]["infer_raw"])["probabilities"]), 2)

    def test_full_phase_rows_match_original_helper(self):
        for cell in self.cells[:4]:
            key = (cell["case"], cell["arm"])
            for phase_name in ("fit", "infer"):
                packet = json.loads(self.prototype._plans[key][phase_name])
                with self.phase.open_phase(cell[phase_name], PUBLIC) as original:
                    expected = list(original.rows())
                for actual, old in zip(packet["rows"], expected):
                    old["features"] = MODULE._features(old["features"])
                    self.assertEqual(actual, old)
                self.assertEqual(len(packet["rows"]), len(expected))

    def test_float32_missing_signed_zero_lossless(self):
        packet = json.loads(self.prototype._plans[self.prototype.order[0]]["fit"])
        values = packet["rows"][0]["features"]
        self.assertEqual(struct.pack("<f", values[0]), b"\x00\x00\x00\x80")
        self.assertIsNone(values[1])
        self.assertEqual(struct.pack("<f", values[2]), b"\x01\x00\x00\x00")
        self.assertEqual(struct.pack("<f", values[3]), b"\xff\xff\x7f\x7f")

    def test_fit_classes_weights_group_runs(self):
        fit = json.loads(self.prototype._plans[self.prototype.order[0]]["fit"])
        self.assertEqual(fit["classes"], list(range(8)))
        self.assertEqual([r["label"] for r in fit["rows"]], list(range(8)))
        self.assertEqual([r["weight"] for r in fit["rows"]], [(i + 1) / 8 for i in range(8)])
        self.assertEqual([r["group"] for r in fit["rows"]], [identity("generated-" + x) for x in ("A", "A", "B", "B", "A", "A", "B", "B")])

    def test_fit_excludes_queries(self):
        owner = self.owner()
        body = owner.present_fit(self.cases[0], "CONTEXT")
        packet = json.loads(body)
        self.assertEqual(set(packet), {"format", "phase", "generation", "case", "arm", "feature_names", "classes", "rows"})
        for query in owner._plans[(self.cases[0], "CONTEXT")]["queries"]:
            self.assertNotIn(query.encode(), body)
        self.assertNotIn(str(self.root).encode(), body)

    def test_infer_excludes_fit_transcripts(self):
        owner, case, arm = self.fitted("permitted learned information")
        packet = json.loads(owner.present_infer(case, arm))
        self.assertEqual(set(packet), {"format", "phase", "generation", "case", "arm", "feature_names", "classes", "rows", "fit_state"})
        self.assertTrue(all(set(row) == {"id", "features"} for row in packet["rows"]))
        self.assertNotIn(identity("generated-A"), json.dumps(packet))
        self.assertNotIn("transcript", packet)
        self.assertNotIn("training", packet)

    def test_captured_participant_state_only(self):
        state = 'participant deliberately retained training knowledge: {"label":7}'
        owner, case, arm = self.fitted(state)
        self.assertEqual(json.loads(owner.present_infer(case, arm))["fit_state"], state)
        original = encoded(owner.fit_response(case, arm, state))
        self.assertEqual(owner._records[(case, arm)]["fit_raw"], original)
        self.assertEqual(owner._records[(case, arm)]["state_pin"], pin(state.encode()))

    def test_state_case_panel_binding(self):
        owner = self.owner()
        case, arm = self.cases[0], "CONTEXT"
        owner.present_fit(case, arm)
        wrong = owner.fit_response(self.cases[1], "PRE", "other-cell")
        with self.assertRaisesRegex(ValueError, "current-cell"):
            owner.capture_fit(case, arm, io.BytesIO(encoded(wrong)))
        self.assertEqual(owner._records[(case, arm)]["fit_raw"], encoded(wrong))

    def test_state_byte_boundary_and_one_over(self):
        owner, case, arm = self.fitted("é" * 64)
        self.assertEqual(json.loads(owner.present_infer(case, arm))["fit_state"], "é" * 64)
        # A separate cell in the same original admitted condition gets129 UTF-8
        # bytes; its first response is retained and must not become state.
        case2 = self.cases[1]
        owner.present_fit(case2, arm)
        with self.assertRaisesRegex(ValueError, "FIT-state byte cap"):
            owner.capture_fit(case2, arm, io.BytesIO(encoded(owner.fit_response(case2, arm, "é" * 64 + "x"))))
        self.assertIsNone(owner._records[(case2, arm)]["state_pin"])

    def test_state_serialization_capacity_worst_case(self):
        owner, case, arm = self.fitted("\x00" * 128)
        body = owner.present_infer(case, arm)
        self.assertEqual(len(body), len(owner._plans[(case, arm)]["infer"]) + 6 * 128)
        limits = dict(self.limits)
        limits["fit_response_bytes"] = len(encoded(owner.fit_response(case, arm, ""))) + 6 * 128 - 1
        failed = self.root / "escaped-capacity-failure"
        with self.assertRaisesRegex(ValueError, "escaped FIT-state"):
            MODULE.DirectCondition(self.cells, self.cases, self.generation, limits, failed, sources=self.sources)
        self.assertFalse(failed.exists())

    def test_empty_infer_cells_retained(self):
        owner, case, arm = self.fitted(case_index=16)
        self.assertEqual(json.loads(owner.present_infer(case, arm))["rows"], [])
        checked = owner.capture_infer(case, arm, io.BytesIO(self.answer(owner, case, arm)))
        self.assertEqual(checked["rows"], 0)
        self.assertEqual(json.loads(owner._records[(case, arm)]["infer_raw"])["probabilities"], [])

    def test_original_probability_grammar_preflight(self):
        owner, case, arm = self.fitted()
        owner.present_infer(case, arm)
        wrong = json.loads(self.answer(owner, case, arm))
        wrong["probabilities"][0]["p"] = [0.1] * 8
        with self.assertRaisesRegex(ValueError, "simplex"):
            owner.capture_infer(case, arm, io.BytesIO(encoded(wrong)))
        self.assertEqual(owner._records[(case, arm)]["infer_raw"], encoded(wrong))

    def test_missing_duplicate_or_extra_cells(self):
        for cells in (self.cells[:-1], self.cells + [self.cells[0]], self.cells[:-1] + [self.cells[0]]):
            with self.assertRaises(ValueError):
                MODULE.DirectCondition(cells, self.cases, self.generation, self.limits, self.output, sources=self.sources)
        with self.assertRaises(ValueError):
            MODULE.DirectCondition(self.cells, self.cases[:-1] + [self.cases[0]], self.generation, self.limits, self.output, sources=self.sources)
        self.assertFalse(self.output.exists())

    def test_cross_panel_query_support_required(self):
        cells = copy.deepcopy(self.cells)
        path, _ = self.phase_fixture(self.root / "wrong-panel-query", self.cases[0], "PRE", "infer", 2)
        view = json.loads((path / "VIEW.json").read_bytes())
        view["query_ids"].reverse()
        cells[1]["infer"], cells[1]["infer_view_pin"] = path, put(path / "VIEW.json", view)
        with self.assertRaisesRegex(ValueError, "Cross-panel original query"):
            MODULE.DirectCondition(cells, self.cases, self.generation, self.limits, self.output, sources=self.sources)
        self.assertFalse(self.output.exists())

    def test_wrong_feature_width_or_phase_binding(self):
        cells = copy.deepcopy(self.cells)
        cells[0]["fit"] = cells[0]["infer"]
        cells[0]["fit_view_pin"] = cells[0]["infer_view_pin"]
        with self.assertRaisesRegex(ValueError, "phase binding"):
            MODULE.DirectCondition(cells, self.cases, self.generation, self.limits, self.output, sources=self.sources)
        path, _ = self.phase_fixture(self.root / "wrong-width", self.cases[0], "CONTEXT", "infer", 2)
        view = json.loads((path / "VIEW.json").read_bytes())
        view["feature_names"].pop()
        cells = copy.deepcopy(self.cells)
        cells[0]["infer"], cells[0]["infer_view_pin"] = path, put(path / "VIEW.json", view)
        with self.assertRaisesRegex(ValueError, "Unchanged features"):
            MODULE.DirectCondition(cells, self.cases, self.generation, self.limits, self.output, sources=self.sources)

    def test_source_pin_drift(self):
        raw = PHASE.read_bytes()
        changed = self.root / "changed-phase-input.py"
        changed.write_bytes(b" " + raw[1:])
        with self.assertRaisesRegex(ValueError, "Selected source pin"):
            MODULE.load_sources(changed, PUBLIC)

    def test_detached_projection_and_state_integrity(self):
        owner, case, arm = self.fitted("captured state")
        fit = json.loads(owner._plans[(case, arm)]["fit"])
        fit["rows"][0]["features"][0] = 12345
        self.assertEqual(struct.pack("<f", json.loads(owner._plans[(case, arm)]["fit"])["rows"][0]["features"][0]), b"\x00\x00\x00\x80")
        state_path = owner._records[(case, arm)]["state_path"]
        state_path.chmod(0o600)
        state_path.write_bytes(b"changed state!")
        with self.assertRaises(ValueError):
            owner.present_infer(case, arm)
        self.assertEqual(owner.status()["first_failure"]["stage"], "present_infer")

    def test_fit_failure_blocks_infer_and_replacement(self):
        owner = self.owner()
        case, arm = self.cases[0], "CONTEXT"
        owner.present_fit(case, arm)
        with self.assertRaises(ValueError) as first:
            owner.capture_fit(case, arm, io.BytesIO(b'{"malformed":'))
        for operation in (lambda: owner.capture_fit(case, arm, Unreadable()), lambda: owner.present_infer(case, arm)):
            with self.assertRaises(ValueError) as later:
                operation()
            self.assertIs(later.exception, first.exception)
        self.assertEqual(owner._records[(case, arm)]["fit_raw"], b'{"malformed":')

    def test_infer_failure_retains_first_response(self):
        owner, case, arm = self.fitted()
        owner.present_infer(case, arm)
        with self.assertRaises(ValueError) as first:
            owner.capture_infer(case, arm, io.BytesIO(b'{"wrong":true}'))
        with self.assertRaises(ValueError) as later:
            owner.capture_infer(case, arm, Unreadable())
        self.assertIs(later.exception, first.exception)
        self.assertEqual(owner._records[(case, arm)]["infer_raw"], b'{"wrong":true}')

    def test_duplicate_final_refused(self):
        owner, case, arm = self.fitted()
        owner.present_infer(case, arm)
        body = self.answer(owner, case, arm)
        owner.capture_infer(case, arm, io.BytesIO(body))
        with self.assertRaisesRegex(ValueError, "One original response"):
            owner.capture_infer(case, arm, Unreadable())
        self.assertEqual(owner._records[(case, arm)]["infer_raw"], body)

    def test_full_panel_completion_required(self):
        owner, case, arm = self.fitted()
        owner.present_infer(case, arm)
        owner.capture_infer(case, arm, io.BytesIO(self.answer(owner, case, arm)))
        with self.assertRaisesRegex(ValueError, "All 544"):
            owner.export_complete()
        self.assertEqual(len(owner.status()["coordinates"]), 544)
        self.assertEqual(sum(r["stage"] == "unexposed" for r in owner.status()["coordinates"]), 543)

    def test_whole_condition_capacity_before_exposure(self):
        limits = dict(self.limits)
        limits["total_context_bytes"] = 1
        with self.assertRaisesRegex(ValueError, "Whole-condition context"):
            MODULE.DirectCondition(self.cells, self.cases, self.generation, limits, self.output, sources=self.sources)
        self.assertFalse(self.output.exists())

    def test_no_implicit_context_carryover(self):
        owner, case, arm = self.fitted("state for first cell")
        other = self.cases[1]
        owner.present_fit(other, "POST")
        owner.capture_fit(other, "POST", io.BytesIO(encoded(owner.fit_response(other, "POST", "state for second cell"))))
        infer = owner.present_infer(other, "POST")
        self.assertNotIn(b"state for first cell", infer)
        self.assertNotIn(case.encode(), infer)
        self.assertEqual(json.loads(infer)["fit_state"], "state for second cell")
        self.assertNotIn(str(self.root).encode(), infer)

    def test_status_preserves_scientific_holds(self):
        status = self.prototype.status()
        for key in ("provider_verified", "fresh_context_verified", "authentic_source_verified", "runtime_qualified", "scientifically_qualified", "successful_export"):
            self.assertIs(status[key], False)
        self.assertEqual(status["canonical_task_count_delta"], 0)
        self.assertEqual(status["native_retirement_receipts"], 0)
        self.assertEqual(status["programme_barrier_receipts"], 0)
        self.assertEqual(len(status["coordinates"]), 544)


if __name__ == "__main__":
    unittest.main(verbosity=2)
