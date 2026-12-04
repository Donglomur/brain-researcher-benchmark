"""Generated source/interface controls; no authentic arrays or native execution."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

PACKAGE = Path(__file__).resolve().parents[1]
FAMILY = "authoring/neural007-cachefree-source-20261105/"
RAW = FAMILY + "runtime-source-v4/"
REGISTRATION = FAMILY + "finite-registration-source-v1/"


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, PACKAGE / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def pin(body):
    return {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


adapter = load("candidate_adapter", "authoring/sleep-eog/candidate-adapter-v1/candidate_adapter.py")
helper = load("integration_helper", "authoring/sleep-eog/candidate-adapter-integration-v2/worker.py")
grader = load("raw_finite_grade_worker", RAW + "grade_worker.py")
outer = load("raw_finite_outer", RAW + "run_outer.py")
bridge = load("raw_finite_bridge", REGISTRATION + "adapter.py")
packet = load("raw_finite_packet", "authoring/sleep-eog/raw-program-runner-v1/packet_io.py")
outer.bind_endpoint({"docker_host": "unix:///generated-control/no-daemon.sock"})
sys.path.insert(0, str(PACKAGE / RAW))
import sleep_common
import driver


class SourceAndAdmission(unittest.TestCase):
    def test_closed_current_and_historical_identities(self):
        provenance = json.loads((PACKAGE / "PROVENANCE.json").read_text())
        for name, record in provenance["restored_members"].items():
            actual = pin((PACKAGE / name).read_bytes())
            self.assertEqual(actual, record["current"], name)
            if record["change"] == "byte-identical":
                self.assertEqual(actual, record["original"], name)
        for relative in (RAW + "FREEZE.json", REGISTRATION + "FREEZE.json"):
            freeze = json.loads((PACKAGE / relative).read_text())
            for name, expected in freeze["files"].items():
                self.assertEqual(pin((PACKAGE / name).read_bytes()), expected, name)
        self.assertEqual(bridge.RAW_FREEZE, {"path": RAW + "FREEZE.json", **pin((PACKAGE / RAW / "FREEZE.json").read_bytes())})
        self.assertEqual(bridge.RAW_ENTRY, {"path": RAW + "run_outer.py", **pin((PACKAGE / RAW / "run_outer.py").read_bytes())})
        self.assertFalse(provenance["qualification_transferred"])
        for name, key in (("raw-source-freeze.json", "original_raw_freeze"),
                          ("registration-source-freeze.json", "original_registration_freeze")):
            self.assertEqual(pin((PACKAGE / "historical" / name).read_bytes()),
                             {k: provenance[key][k] for k in ("bytes", "sha256")})

    def test_public_scientific_helpers_match_operator_pins(self):
        plan = json.loads((PACKAGE / "benchmarks/neuroscience/neural-007-whole-night-sleep-scoring/operator_assets.json").read_text())
        for descriptor in plan["source_files"].values():
            self.assertEqual(pin((PACKAGE / descriptor["path"]).read_bytes()),
                             {k: descriptor[k] for k in ("bytes", "sha256")})
        self.assertEqual([(c["case_id"], c["epochs"]) for c in plan["cases"]],
                         [("development-001", 2780), ("development-002", 2670)])

    def test_exact_raw_mounts_and_no_cache_or_private_mounts(self):
        profile = json.loads((PACKAGE / RAW / "profile.json").read_text())
        with mock.patch.object(sleep_common, "profile", return_value=profile):
            units = sleep_common.units()
        self.assertEqual([u["unit_id"] for u in units], ["development-001", "development-002"])
        for unit in units:
            assets = unit["public_inputs"]
            destinations = {a["mount_destination"] for a in assets}
            expected = {f"/training/raw/train-{i:03d}/{name}" for i in range(1, 7)
                        for name in ("manifest.json", "signals.npy", "clock.npz")}
            expected |= {f"/training/labels/train-{i:03d}_labels.npz" for i in range(1, 7)}
            expected |= {"/input/raw/manifest.json", "/input/raw/signals.npy", "/input/raw/clock.npz", "/input/case.json"}
            expected |= {"/public/tools/packet_io.py", "/public/tools/schema_features.py", "/public/tools/fixed_rf.py"}
            self.assertEqual(destinations, expected)
            self.assertEqual(len(assets), 31)
            self.assertTrue(all(a["read_only"] is True for a in assets))
            other = "development-002" if unit["unit_id"] == "development-001" else "development-001"
            self.assertFalse(any("/cases/" + other + "/" in a["path"] or
                                 a["path"].endswith("/" + other + ".case.json") for a in assets))
            self.assertFalse(any("yasa" in a["path"].lower() or "/private/" in a["path"] for a in assets))

    def test_explicit_endpoint_refuses_implicit_or_remote_daemon(self):
        for endpoint in ("", "tcp://localhost:2375", "unix://relative", "unix:///tmp/../daemon", "unix:///tmp/a\nb", "unix:///tmp/a,b"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                outer.bind_endpoint({"docker_host": endpoint})
        with self.assertRaises(KeyError):
            outer.bind_endpoint({})
        outer.bind_endpoint({"docker_host": "unix:///generated-control/no-daemon.sock"})
        self.assertEqual(os.environ["NEURAL007_DOCKER_HOST"], "unix:///generated-control/no-daemon.sock")

    def test_bridge_rejects_duplicate_nonfinite_and_changed_metadata(self):
        for body in (b'{"a": 1, "a": 2}', b'{"a": NaN}', b'[]'):
            with self.assertRaises(ValueError):
                bridge.decode(body)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "source.json").write_bytes(b'{}')
            with mock.patch.object(bridge, "ROOT", root):
                good = {"path": "source.json", **pin(b'{}')}
                self.assertEqual(bridge.pinned(good, 100), b'{}')
                with self.assertRaises(ValueError):
                    bridge.pinned({**good, "sha256": "0" * 64}, 100)
                with self.assertRaises(ValueError):
                    bridge.pinned({**good, "path": "../source.json"}, 100)

    def test_real_bridge_prepares_captured_raw_dispatch_without_execution(self):
        # Exercise the complete current source closure and real delegation setup,
        # with invented operator metadata; do not invoke the returned dispatcher.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve() / "component"
            shutil.copytree(PACKAGE, root)
            (root / "artifacts-build").mkdir()
            plan = root / "generated-plan.json"; plan.write_text('{"generated_control_only": true}')
            review = root / "generated-review.json"
            review.write_text(json.dumps({
                "registration_freeze_sha256": pin((root / REGISTRATION / "FREEZE.json").read_bytes())["sha256"],
                "freeze_sha256": bridge.RAW_FREEZE["sha256"],
                "plan": {"path": plan.name, **pin(plan.read_bytes())}}))
            args = type("Args", (), {"review": review, "output": root / "artifacts-build/fresh"})()
            with mock.patch.object(bridge, "ROOT", root), mock.patch.object(bridge, "HERE", root / REGISTRATION):
                raw, budget, registration, reviewed, selected_plan = bridge.prepare(args)
                self.assertTrue(callable(raw["dispatch"]))
                self.assertEqual(raw["ROOT"], root)
                self.assertEqual(selected_plan["path"], plan.name)
                self.assertFalse(args.output.exists())
                self.assertEqual(registration["path"], REGISTRATION + "FREEZE.json")
                self.assertEqual(reviewed["path"], review.name)
                self.assertTrue(callable(budget))
                (root / RAW / "driver.py").write_text("raise AssertionError('must never execute')\n")
                with self.assertRaisesRegex(ValueError, "identity"):
                    bridge.prepare(args)

    def test_driver_never_grades_incomplete_or_unclosed_producer(self):
        class Budget:
            def write(self, path, body, mode=0o444, **unused):
                Path(path).write_bytes(body)
        units = [{"unit_id": "development-001"}, {"unit_id": "development-002"}]
        for first in ({"unit_id": "development-001", "status": "output_boundary_rejected", "all_owned_absent": True},
                      {"unit_id": "development-001", "status": "unit_committed", "all_owned_absent": False}):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve(); program = root / "program.py"; program.write_text("pass\n")
                with mock.patch.object(driver, "units", return_value=units), \
                     mock.patch.object(driver, "run_unit", return_value=first) as execute, \
                     mock.patch.object(driver, "grade") as grade:
                    if first["all_owned_absent"]:
                        result = driver.attempt(program, root / "attempt", Budget(), driver.time.monotonic() + 1100, driver.time.monotonic() + 1200)
                        self.assertEqual(result["status"], "output_boundary_rejected")
                    else:
                        with self.assertRaisesRegex(ValueError, "fully absent"):
                            driver.attempt(program, root / "attempt", Budget(), driver.time.monotonic() + 1100, driver.time.monotonic() + 1200)
                    self.assertEqual(execute.call_count, 1)
                    grade.assert_not_called()

    def test_raw_geometry_is_exact_without_allocating_whole_night(self):
        self.assertEqual(packet.manifest("development-001", 2780)["signal_shape"], [3, 8340000])
        with self.assertRaises(ValueError):
            packet.manifest("development-001", 2779)
        header = io.BytesIO()
        np.lib.format.write_array_header_1_0(header, {"descr": "<f8", "fortran_order": False, "shape": (3, 8340000)})
        size = header.tell() + 3 * 8340000 * 8
        self.assertEqual(packet.header(io.BytesIO(header.getvalue()), size, (3, 8340000), "f", exact_dtype="<f8")[0], False)
        with self.assertRaises(ValueError):
            packet.header(io.BytesIO(header.getvalue()), size - 8, (3, 8340000), "f", exact_dtype="<f8")


class ActualGraderInterface(unittest.TestCase):
    """Exercise unchanged raw grade_worker with invented full-sized probabilities."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        for name in ("source", "submission", "comparators", "private", "tmp"):
            (self.root / name).mkdir()
        self.cases = (("development-001", 2780), ("development-002", 2670))
        self.parts = {}; combined = {"class_order": np.asarray(adapter.CLASS_ORDER)}
        for case, epochs in self.cases:
            values = {"class_order": np.asarray(adapter.CLASS_ORDER),
                      case + "__epoch_id": np.asarray([f"{case}/{i:05d}" for i in range(epochs)]),
                      case + "__probabilities": np.full((epochs, 5), 0.2, dtype=np.float64)}
            self.parts[case] = values
            np.savez(self.root / "submission" / (case + ".npz"), **values)
            combined.update(values)
            # Invented all-W labels, one private unscored epoch per person.
            stage = np.zeros(epochs, dtype=np.int64); stage[0] = -1
            np.savez(self.root / "private" / (case + "_labels.npz"),
                     epoch_id=values[case + "__epoch_id"], stage=stage, score_mask=stage >= 0)
        for name in ("YASA", "RF"):
            np.savez(self.root / "comparators" / (name + ".npz"), **combined)
        manifest = {"generated_control_only": True}
        (self.root / "private/manifest.json").write_text(json.dumps(manifest))
        self.plan = {"cases": [{"case_id": c, "epochs": n} for c, n in self.cases],
                     "comparators": {n: pin((self.root / "comparators" / (n + ".npz")).read_bytes()) for n in ("YASA", "RF")},
                     "private_files": {q.name: pin(q.read_bytes()) for q in (self.root / "private").iterdir()},
                     "private_manifest_expected": manifest, "scope": "generated interface control, not authentic evidence"}
        self.invocation = {"parts": {c: pin((self.root / "submission" / (c + ".npz")).read_bytes()) for c, _ in self.cases},
                           "producer_resources_absent": True, "same_program_sha256": "a" * 64}

    def run_grader(self):
        (self.root / "source/operator_assets.json").write_text(json.dumps(self.plan))
        (self.root / "source/invocation.json").write_text(json.dumps(self.invocation))
        output = io.StringIO(); private_opens = []
        def mapped(path):
            # Only route the worker's container-absolute paths into this fixture.
            path = Path(path)
            self.assertTrue(path.is_absolute())
            self.assertIn(path.parts[1], {"source", "submission", "comparators", "private", "tmp"})
            if path.parts[1] == "private": private_opens.append(str(path))
            return self.root / str(path).lstrip("/")
        with mock.patch.object(grader, "Path", side_effect=mapped), contextlib.redirect_stdout(output):
            code = grader.main()
        return code, json.loads(output.getvalue()), private_opens

    def update_candidate(self, case, values, compressed=False):
        path = self.root / "submission" / (case + ".npz")
        (np.savez_compressed if compressed else np.savez)(path, **values)
        self.invocation["parts"][case] = pin(path.read_bytes())

    def test_complete_5450_epoch_five_class_grading_and_private_order(self):
        code, report, opened = self.run_grader()
        self.assertEqual(code, 0); self.assertEqual(report["status"], "scored")
        self.assertEqual(report["private_loader_calls"], 1)
        self.assertEqual(opened, ["/private"])
        self.assertAlmostEqual(report["score"], 0.2)  # W ties win; absent classes contribute zero.
        rows = report["result"]["candidate"]["per_person"]
        self.assertEqual([r["full_epochs"] for r in rows], [2780, 2670])
        self.assertEqual([r["scored_epochs"] for r in rows], [2779, 2669])
        self.assertIsNone(report["scientific_success"])

    def test_malformed_submissions_refused_before_private_targets(self):
        case = "development-002"
        for kind in ("missing_epoch", "wrong_id", "nan", "row_sum", "wrong_classes", "extra", "object", "compressed"):
            values = {k: v.copy() for k, v in self.parts[case].items()}
            if kind == "missing_epoch":
                values[case + "__epoch_id"] = values[case + "__epoch_id"][:-1]
                values[case + "__probabilities"] = values[case + "__probabilities"][:-1]
            elif kind == "wrong_id": values[case + "__epoch_id"][0] = case + "/00001"
            elif kind == "nan": values[case + "__probabilities"][0, 0] = np.nan
            elif kind == "row_sum": values[case + "__probabilities"][0, :] = 0.1
            elif kind == "wrong_classes": values["class_order"] = values["class_order"][::-1]
            elif kind == "extra": values["unexpected"] = np.asarray([1])
            elif kind == "object": values[case + "__probabilities"] = values[case + "__probabilities"].astype(object)
            self.update_candidate(case, values, compressed=kind == "compressed")
            with self.subTest(kind=kind):
                code, report, opened = self.run_grader()
                self.assertEqual(code, 0); self.assertEqual(report["status"], "invalid_submission")
                self.assertEqual(report["private_loader_calls"], 0); self.assertEqual(opened, [])

    def test_wrong_candidate_digest_refused_before_private_targets(self):
        self.invocation["parts"]["development-001"]["sha256"] = "0" * 64
        _, report, opened = self.run_grader()
        self.assertEqual(report["status"], "invalid_submission")
        self.assertEqual(report["private_loader_calls"], 0); self.assertEqual(opened, [])

    def test_invalid_comparator_is_operator_error_before_private_targets(self):
        self.plan["comparators"]["RF"]["sha256"] = "0" * 64
        code, report, opened = self.run_grader()
        self.assertEqual(code, 1); self.assertEqual(report["status"], "operator_error")
        self.assertEqual(report["private_loader_calls"], 0); self.assertEqual(opened, [])

    def test_unclosed_producer_invocation_never_opens_targets(self):
        self.invocation["producer_resources_absent"] = False
        code, report, opened = self.run_grader()
        self.assertEqual(code, 1); self.assertEqual(report["status"], "operator_error")
        self.assertEqual(report["private_loader_calls"], 0); self.assertEqual(opened, [])


if __name__ == "__main__":
    unittest.main()
