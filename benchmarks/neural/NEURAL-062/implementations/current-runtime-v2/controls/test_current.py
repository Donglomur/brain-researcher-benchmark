"""Generated operator controls. No authentic source, authority, fitting or targets.

Positive entry controls replace unavailable external admission/cohort/NWB inputs
and numerical summaries, then stop at the preparation handoff. One valid eight-
image control executes real index/reference construction and generation in memory.
The operator,
programme controller, installed source verification, projection, method admission,
file custody and failure receipt are real. These controls do not qualify execution.
"""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import copy
import hashlib
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[4]
PRIVATE = HERE / "source/private"
OLD = HERE.parent / "registered-runtime"
sys.path.insert(0, str(PRIVATE))
import admission
import cohort
import cohort_binding
import contract
import delivery_io as io
import extract
import prepare
import programme


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MANIFEST = json.loads((HERE / "manifest.json").read_text())
ENTRY = ROOT / MANIFEST["operator_source"]["path"]
operator = load("neural062_current_operator", ENTRY)
LOCK = json.loads((HERE / "source/SOURCE_LOCK.json").read_text())
RECORD = {"asset": {"file_hash": "0" * 128}, "published_rois": [[1, 10]],
          "mouse_id": "generated_mouse", "ophys_experiment_id": "1",
          "cre_line": "Slc17a7-IRES2-Cre", "targeted_structure": "VISp",
          "experience_level": "Familiar", "project_code": "VisualBehavior",
          "passive": "False", "indicator": "GCaMP6f", "targeted_imaging_depth": 200}
LIMITS = {"read_bytes": 8_000_000, "write_bytes": 1_000_000,
          "jobs": 1, "wall_seconds": 10}


def table(group, ids, starts, **extra):
    n = len(ids)
    return {"group": group, "ids": np.array(ids), "starts": np.array(starts),
            "image_names": ["generated_image"] * n, "omitted": np.zeros(n, dtype=bool),
            "blocks": ["change_detection"] * n, "changes": [1] * n,
            "ends": [t + .25 for t in starts], "active": [True] * n, **extra}


class Array(list):
    def __getitem__(self, index):
        result = super().__getitem__(index)
        return Array(result) if isinstance(index, slice) else result

    def tolist(self):
        return list(self)

    def asstr(self):
        return self


class Subject:
    def __getitem__(self, index):
        return b"generated_mouse"


class PreparationBoundary(Exception):
    """Stop before programme target files, models, candidate execution or scoring."""


@contextmanager
def source_fixture(tables, extra_groups=()):
    by_group = {t["group"]: t for t in tables}

    @contextmanager
    def opened(path, binding):
        yield object()

    def internal(f, path):
        if path == "general/subject/subject_id":
            return Subject()
        if path == "intervals":
            return dict.fromkeys(list(by_group) + list(extra_groups))
        _, group, name = path.split("/")
        if name != "stimulus_block_name":
            raise AssertionError(path)
        return Array(by_group[group]["blocks"])

    def vector(f, path, n, kind, cap):
        _, group, name = path.split("/")
        values = by_group[group][{"is_change": "changes", "stop_time": "ends",
                                 "active": "active"}[name]]
        assert len(values) == n
        return values

    with patch.multiple(extract.src, opened_source=opened, internal=internal,
                        presentations=lambda f: tables, vector=vector), \
         patch.object(extract.src, "neural", return_value=(None,) * 3) as neural, \
         patch.object(extract, "behavior", return_value=(None,) * 4) as behavior, \
         patch.object(extract, "summaries", return_value=[0.] * 14) as summaries, \
         patch.object(extract, "behavior_mean", return_value=(2., 1.)):
        yield neural, behavior, summaries


class CurrentEntryTests(unittest.TestCase):
    def selected_operator(self):
        """Use the maintained caller's authenticated current runtime declaration."""
        sys.path.insert(0, str(ROOT / "src"))
        try:
            from neurobench.cli import runtime_manifests, verified_runtime
            path, manifest = runtime_manifests(ROOT)["NEURAL-062"]
            self.assertEqual(path, HERE / "manifest.json")
            self.assertFalse(verified_runtime(path, manifest, ROOT))
            pin = manifest["operator_source"]
            entry = ROOT / pin["path"]
            self.assertEqual(io.pin(entry.read_bytes()), {k: pin[k] for k in ("bytes", "sha256")})
            self.assertEqual(entry, ENTRY)
            return load("neural062_selected_operator", entry)
        finally:
            sys.path.pop(0)

    def run_entry(self, tables, *, extra_groups=(), source=None, error=PreparationBoundary,
                  record=RECORD, build_index=False):
        """Follow the manifest operator through source admission into real preparation."""
        with tempfile.TemporaryDirectory(prefix="n062-current-") as tmp:
            inputs = Path(tmp).resolve()
            script = b"# generated never-executed participant\n"
            (inputs / "participant.py").write_bytes(script)
            secret = b"g" * 32
            (inputs / "key").write_bytes(secret)
            config = {"source": LOCK["files"] if source is None else source,
                      "limits": LIMITS, "cohort": {"path": "external-cohort.json"},
                      "programmes": {mode: {"path": "participant.py", "pin": io.pin(script)}
                                     for mode in ("F", "I")},
                      "key": {"path": "key", "pin": io.pin(secret)}, "assets": []}
            captured = {}
            built = {}
            original_build_index = prepare.build_index
            original_read = io.read

            def external_cohort_read(path, cap, *args, **kwargs):
                if Path(path) == inputs / "external-cohort.json":
                    self.assertEqual(args, (cohort_binding.PIN,))
                    self.assertEqual(kwargs, {"retain": False})
                    return cohort_binding.PIN
                return original_read(path, cap, *args, **kwargs)

            def preparation(projections, pins, key, root, cohort_path):
                self.assertEqual(root, PRIVATE)
                self.assertEqual(key, secret)
                q = io.json_file(projections / "1.json", 16_000_000, pins["1"])
                prepare.validate_projection(q, record, root)
                captured.update(q)
                if build_index:
                    # Run the actual preparer and its real source generation on a
                    # valid eight-image table. Only authentic cohort I/O is doubled.
                    index, plan, gold = original_build_index(projections, pins, key, root, cohort_path)
                    built.update(index=index, plan=plan, gold=gold)
                raise PreparationBoundary("generated preparation boundary; no scoring")

            output = inputs / "work"
            with ExitStack() as stack:
                # External authority and full authentic cohort are not supplied.
                stack.enter_context(patch.object(admission, "admit", return_value=config))
                stack.enter_context(patch.object(cohort_binding, "load", return_value={"rows": [record]}))
                stack.enter_context(patch.object(cohort, "validate", return_value=(
                    {"1": record}, {"1": {"path": "generated.nwb", "bytes": 1}})))
                stack.enter_context(patch.object(io, "read", side_effect=external_cohort_read))
                handoff = stack.enter_context(patch.object(prepare, "build_index", side_effect=preparation))
                controls = stack.enter_context(source_fixture(tables, extra_groups))
                with self.assertRaises(error) as raised:
                    self.selected_operator().run_operator(
                        inputs / "config.json", {}, "no-grant", "no-key", {}, output, LIMITS)
                if output.exists():
                    failure = io.json_file(output / "FAILURE.json")
                    self.assertIsNone(failure["primary_score"])
                    self.assertEqual(failure["completed"], [])
                    self.assertEqual(failure["expected_original_experiments"], 1936)
                    self.assertEqual(failure["exception_type"], error.__name__)
                    self.assertFalse((output / "REFERENCE.json").exists())
                    self.assertEqual(list((output / "jobs").iterdir()), [])
                if error is PreparationBoundary:
                    handoff.assert_called_once()
                else:
                    handoff.assert_not_called()
            if build_index:
                self.assertEqual(built["index"]["vocabulary"]["A"], ["image" + str(i) for i in range(8)])
                self.assertEqual(built["index"]["generation"], built["plan"]["generation"])
                self.assertEqual(built["index"]["generation"], built["gold"]["generation"])
                cases = [c for c in built["gold"]["cases"] if c["context"] == "CHANGE"]
                self.assertEqual(len(cases), 1)
                self.assertEqual(len(cases[0]["rows"]), 8)
            return captured, controls, str(raised.exception)

    def test_selected_registry_and_manifest_are_current(self):
        # A source-containing commit precedes registry registration. Pre-registration
        # builders can explicitly omit only this test, then must run the whole suite.
        registry = json.loads((ROOT / "benchmarks/registry.json").read_text())
        task = next(t for t in registry["tasks"] if t["id"] == "NEURAL-062")
        self.assertEqual(ROOT / task["runtime_package"], HERE)
        self.assertEqual(ROOT / task["runtime_manifest"]["path"], HERE / "manifest.json")
        self.assertEqual({k: task["runtime_manifest"][k] for k in ("bytes", "sha256")},
                         io.pin((HERE / "manifest.json").read_bytes()))
        self.assertEqual(ENTRY, HERE / "operator.py")
        self.assertEqual(io.pin(ENTRY.read_bytes()),
                         {k: MANIFEST["operator_source"][k] for k in ("bytes", "sha256")})

    def test_operator_excludes_cross_table_event_before_post(self):
        q, (_, _, summaries), _ = self.run_entry([
            table("a", [1, 2], [1., 3.]), table("b", [1], [1.2])])
        self.assertEqual([(r["group"], r["presentation_id"]) for r in q["rows"]],
                         [("a", 2), ("b", 1)])
        self.assertEqual(q["census"]["near_next_presentation"], 1)
        self.assertEqual(q["census"]["all_source_image_rows"], 3)
        self.assertNotIn(1., [call.args[3] for call in summaries.call_args_list])
        self.assertEqual(q["format"], "neural062_projection_v2")
        self.assertIn("timeline.py", q["method"])

    def test_operator_allows_exact_post_endpoint(self):
        q, _, _ = self.run_entry([table("a", [1], [1.]), table("b", [1], [1.55])])
        self.assertEqual(len(q["rows"]), 2)
        self.assertEqual(q["census"]["near_next_presentation"], 0)
        self.assertEqual(q["rows"][0]["covariates"], [2.] * 4 + [1.] * 4)

    def test_operator_reaches_real_eight_image_preparation_and_generation(self):
        record = RECORD | {"image_set": "A", "split": "test"}
        # The 1.0 row would otherwise be an extra row of image0. The 1.2 onset
        # bounds it, leaving one complete eight-class stratum for real preparation.
        current = table("current", list(range(9)), [1.] + list(map(float, range(3, 11))),
                        image_names=["image0"] + ["image" + str(i) for i in range(8)])
        next_event = table("other", [1], [1.2], omitted=[True], image_names=["omitted"])
        q, _, _ = self.run_entry([current, next_event], record=record, build_index=True)
        self.assertEqual(len(q["rows"]), 8)
        self.assertEqual(q["census"]["near_next_presentation"], 1)

    def test_operator_filters_only_after_building_complete_timeline(self):
        for variant in ({"omitted": [True], "image_names": ["omitted"]},
                        {"blocks": ["other_stimulus_block"]},
                        {"changes": [float("nan")]}, {"ends": [1.21]}):
            with self.subTest(variant=variant):
                q, (_, _, summaries), _ = self.run_entry([
                    table("a", [1], [1.]), table("b", [2], [1.2], **variant)])
                self.assertEqual(q["rows"], [])
                self.assertEqual(q["census"]["near_next_presentation"], 1)
                summaries.assert_not_called()

    def test_operator_refuses_ambiguous_timeline_before_native_values(self):
        _, controls, message = self.run_entry(
            [table("a", [1], [1.]), table("b", [1], [1.])], error=ValueError)
        self.assertIn("Coincident", message)
        for control in controls:
            control.assert_not_called()

    def test_operator_refuses_unknown_interval_domains_without_reducing_cohort(self):
        for group in ("movie_presentations", "spontaneous", "trials"):
            with self.subTest(group=group):
                _, controls, message = self.run_entry(
                    [table("a", [1], [1.])], extra_groups=[group], error=ValueError)
                self.assertIn("Unqualified interval-table domain: " + group, message)
                for control in controls:
                    control.assert_not_called()

    def test_operator_rejects_predecessor_or_changed_source_before_input(self):
        stale = json.loads((OLD / "source/SOURCE_LOCK.json").read_text())["files"]
        tampered = copy.deepcopy(LOCK["files"])
        next(p for p in tampered if p["path"] == "private/timeline.py")["pin"]["sha256"] = "0" * 64
        for source in (stale, tampered, LOCK["files"][:-1]):
            with self.subTest(roles=len(source)):
                _, controls, message = self.run_entry([], source=source, error=ValueError)
                self.assertIn("exact complete installed source set", message)
                for control in controls:
                    control.assert_not_called()

    def test_operator_refuses_stale_imported_predecessor(self):
        stale = types.SimpleNamespace(__file__=str(OLD / "source/private/extract.py"))
        with patch.dict(sys.modules, {"extract": stale}), \
             self.assertRaisesRegex(ValueError, "Conflicting installed source module: extract"):
            operator.run_operator(None, None, None, None, None, None, None)

    def test_preparation_rejects_stale_format_method_and_accepts_current(self):
        q, _, _ = self.run_entry([table("a", [1], [1.])])
        prepare.validate_projection(q, RECORD, PRIVATE)
        for change in ("format", "method"):
            altered = copy.deepcopy(q)
            if change == "format":
                altered["format"] = "neural062_projection_v1"
            else:
                altered["method"].pop("timeline.py")
            with self.assertRaisesRegex(ValueError, "Exact projection source/method/record"):
                prepare.validate_projection(altered, RECORD, PRIVATE)
        predecessor = load("neural062_predecessor_prepare", OLD / "source/private/prepare.py")
        with self.assertRaisesRegex(ValueError, "Exact projection source/method/record"):
            predecessor.validate_projection(q, RECORD, OLD / "source/private")

    def test_generation_binds_timeline_and_original_cohort_gate(self):
        # Only the unavailable authentic cohort read is doubled; assert its exact
        # fixed pin, then use real source reads and generation hashing.
        read = io.read
        calls = []
        cohort_path = PRIVATE / "not-installed-authentic-cohort.json"

        def supplied(path, cap, *args, **kwargs):
            if Path(path) == cohort_path:
                self.assertEqual(args, (cohort_binding.PIN,))
                self.assertEqual(kwargs, {"retain": False})
                calls.append(path)
                return cohort_binding.PIN
            return read(path, cap, *args, **kwargs)

        key = b"g" * 32
        source = {n: read(PRIVATE / n, 16_000_000, retain=False) for n in
                  ("prepare.py", "protocol.py", "extract.py", "nwb_source.py",
                   "delivery_io.py", "cohort_binding.py", "timeline.py")}
        source["COHORT.json"] = cohort_binding.PIN
        source["PROTOCOL.json"] = read(HERE / "source/public/PROTOCOL.json", 200_000, retain=False)
        expected = io.pin(io.canonical({"source": source, "projection_pins": {},
                                       "key_sha256": hashlib.sha256(key).hexdigest()}))["sha256"]
        with patch.object(io, "read", side_effect=supplied):
            self.assertEqual(prepare.generation(PRIVATE, {}, key, cohort_path), expected)
        self.assertEqual(calls, [cohort_path])

    def test_complete_source_closure_and_historical_scope_are_preserved(self):
        self.assertEqual(programme.verify_source(PRIVATE, {"source": LOCK["files"]}), LOCK)
        bindings = json.loads((HERE / "SOURCE_BINDINGS.json").read_text())
        self.assertEqual(len(bindings["unchanged_roles"]), 26)
        for row in bindings["unchanged_roles"]:
            self.assertEqual((HERE / row["current"]).read_bytes(),
                             (ROOT / row["predecessor"]["path"]).read_bytes())
        self.assertEqual((PRIVATE / "timeline.py").read_bytes(),
                         (HERE.parent / "presentation-timeline-v2/timeline.py").read_bytes())
        predecessor = json.loads((OLD / "manifest.json").read_text())
        self.assertEqual(MANIFEST["scope"], predecessor["scope"])
        self.assertEqual(MANIFEST["admission"], predecessor["admission"])
        self.assertEqual(extract.p.WINDOWS["POST"][-1], .55)
        self.assertEqual(cohort_binding.PIN, bindings["external_cohort_pin"])
        self.assertEqual(io._OWNER.get(), None)

    def test_actual_admission_rejects_stale_source_grant_before_signature(self):
        # A deliberately invalid generated grant exercises real admission; no
        # trusted authority or qualifying evidence is created by this control.
        with tempfile.TemporaryDirectory(prefix="n062-admission-") as tmp:
            path = Path(tmp).resolve()
            key = b"g" * 32
            config = {"schema": "neural062.programme.v1", "release": "visual-behavior-ophys1.1.0",
                      "execution_id": "0" * 64, "cohort": {"path": "cohort", "pin": cohort_binding.PIN},
                      "key": {"path": "key", "pin": io.pin(key)}, "limits": LIMITS,
                      "source": LOCK["files"],
                      "assets": [{"experiment": str(i), "path": str(i) + ".nwb", "bytes": 1,
                                  "blake2b_512": "0" * 128} for i in range(1936)],
                      "environment": {"image": "generated@sha256:" + "0" * 64, "memory_bytes": 1,
                                      "cpus": 1, "pids": 1, "job_seconds": 1},
                      "programmes": {mode: {"path": "candidate.py", "pin": io.pin(b"x")}
                                     for mode in ("F", "I")}}
            self.assertIs(contract.programme(config), config)
            truncated = copy.deepcopy(config)
            truncated["assets"].pop()
            with self.assertRaisesRegex(ValueError, "all1936"):
                contract.programme(truncated)
            raw = io.canonical(config)
            (path / "root").write_bytes(raw)
            (path / "key").write_bytes(key)
            stale = json.loads((OLD / "source/SOURCE_LOCK.json").read_text())["files"]
            grant = {"payload": {"schema": "neural062.execution-grant.v1",
                                 "root_sha256": io.pin(raw)["sha256"],
                                 "source_sha256": io.pin(io.canonical(stale))["sha256"],
                                 "environment": config["environment"], "purposes": [],
                                 "qualification_evidence": []}, "signature_hex": "0" * 128}
            io.put(path / "grant", grant)
            owner = programme.Owner(LIMITS)
            try:
                with self.assertRaisesRegex(ValueError, "source/environment binding"):
                    admission.admit(path / "root", io.pin(raw), path / "grant",
                                    path / "key", io.pin(key), owner)
            finally:
                owner.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
