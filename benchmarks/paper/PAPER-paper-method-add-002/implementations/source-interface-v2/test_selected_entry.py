"""Generated selected-route controls; no original observations or fitting."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
TASK = "PAPER-paper-method-add-002"


def selected():
    # Exercise the maintained current selector, not a parallel test-only resolver.
    cli_path = ROOT / "src/neurobench/cli.py"
    cli_spec = importlib.util.spec_from_file_location("current_neurobench_cli", cli_path)
    cli = importlib.util.module_from_spec(cli_spec)
    cli_spec.loader.exec_module(cli)
    manifest_path, manifest = cli.runtime_manifests(ROOT)[TASK]
    if manifest_path != HERE / "manifest.json":
        raise ValueError("maintained selector did not select the successor")
    if cli.verified_runtime(manifest_path, manifest, ROOT):
        raise ValueError("source integration must not enable generic scoring")
    path = ROOT / manifest["entrypoints"]["comparison"]["path"]
    if path != HERE / "bridge.py":
        raise ValueError("successor is not the selected source entry")
    spec = importlib.util.spec_from_file_location("selected_slicetca_bridge", path)
    module = importlib.util.module_from_spec(spec)
    source = path.read_bytes()
    pin = next(p for p in manifest["source_closure"] if p["path"] == str(path.relative_to(ROOT)))
    if hashlib.sha256(source).hexdigest() != pin["sha256"] or len(source) != pin["bytes"]:
        raise ValueError("selected bridge differs")
    exec(compile(source, str(path), "exec"), module.__dict__)
    return module, manifest


class SelectedSourceEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b, cls.manifest = selected()

    def cli(self, command, arguments):
        argv = self.manifest["entrypoints"][command]["argv"]
        argv = [sys.executable if v == "{python}" else v for v in argv]
        return subprocess.run(argv + arguments, cwd=ROOT, capture_output=True, text=True, timeout=30)

    def test_selected_closure_and_frozen_predecessors(self):
        self.assertIs(self.b.e, self.b.p.endpoints)
        self.assertEqual(Path(self.b.e.__file__), HERE.parent / "source-endpoints-v2/endpoints.py")
        for pin in self.manifest["source_closure"] + self.manifest["predecessors"]:
            with self.subTest(path=pin["path"]):
                body = (ROOT / pin["path"]).read_bytes()
                self.assertEqual(len(body), pin["bytes"])
                self.assertEqual(hashlib.sha256(body).hexdigest(), pin["sha256"])
        self.assertEqual(self.manifest["status"], "source_only_inactive")
        for field in ("run", "score", "program_execution"):
            self.assertIsNone(self.manifest[field])
        self.assertFalse(any(self.manifest["admission"].values()))

    def test_selected_producer_layouts_preserve_support_and_sse(self):
        values = np.broadcast_to([1, 0, 0, 0, 0, 0, 0, 1], (2, 2, 8))
        target = np.zeros(values.shape)
        prediction = np.broadcast_to([100., 10., 2., 3., 4., 5., 20., 100.], values.shape)
        layouts = [np.array(values, order="C"), np.array(values, order="F"),
                   np.repeat(values, 2, axis=2)[:, :, ::2]]
        results = []
        for mask in layouts:
            original = mask.copy()
            result = self.b.p.score_reconstruction_cell(target, prediction, mask, cut_bins=1)
            results.append(result)
            self.assertEqual(result["heldout_entries_before_trim"], 24)
            self.assertEqual(result["heldout_entries_after_trim"], 16)
            self.assertEqual(result["heldout_sse"], 216.)
            self.assertEqual(result["heldout_mse"], 13.5)
            self.assertAlmostEqual(result["source_cv_root_error"], math.sqrt(13.5))
            self.assertEqual(result["source_zero_filled_training_mse"], 2500.)
            np.testing.assert_array_equal(mask, original)
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], results[2])

    def test_selected_source_first_last_zero_rule_and_zero_cut(self):
        values = np.broadcast_to([1, 0, 0, 1, 0, 0, 1], (2, 3, 7))
        expected = np.broadcast_to([True, True, False, True, False, True, True], values.shape)
        for order in ("C", "F"):
            mask = np.array(values, order=order)
            np.testing.assert_array_equal(self.b.e.source_trimmed_mask(mask, 1), expected)
            np.testing.assert_array_equal(self.b.e.source_trimmed_mask(mask, 0), values)
            np.testing.assert_array_equal(mask, values)

    def test_actual_selected_cli_layouts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            values = np.broadcast_to([1, 0, 0, 0, 0, 0, 0, 1], (2, 2, 8))
            prediction = np.broadcast_to([100., 10., 2., 3., 4., 5., 20., 100.], values.shape)
            reports = []
            for order in ("C", "F"):
                source, out = root / (order + ".npz"), root / (order + ".json")
                np.savez(source, target=np.zeros(values.shape), prediction=prediction,
                         training_mask=np.array(values, order=order))
                run = self.cli("reconstruction", ["--input", str(source), "--cut-bins", "1", "--summary", str(out)])
                self.assertEqual(run.returncode, 0, run.stderr)
                reports.append(json.loads(out.read_text()))
            self.assertEqual(reports[0], reports[1])
            self.assertEqual(reports[0]["heldout_sse"], 216.)
            self.assertEqual(reports[0]["heldout_entries_after_trim"], 16)

    def test_actual_selected_cli_refuses_empty_and_nonbinary_support(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, mask, reason in [
                ("empty", np.zeros((2, 2, 2), order="F"), "trimming leaves no held-out"),
                ("nonbinary", np.full((2, 2, 2), .5), "exactly 0 or 1")]:
                source, out = root / (name + ".npz"), root / (name + ".json")
                np.savez(source, target=np.zeros(mask.shape), prediction=np.zeros(mask.shape), training_mask=mask)
                run = self.cli("reconstruction", ["--input", str(source), "--cut-bins", "1", "--summary", str(out)])
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(reason, run.stderr)
                self.assertFalse(out.exists())

    def test_selected_finite_summary_and_true_overflow(self):
        target = np.zeros((2, 2, 2)); target[1] = 1e-100
        prediction = target.copy(); prediction[:, 1] = 1.
        result = self.b.e.trajectory_r2(target, prediction)
        np.testing.assert_allclose(result["r2"], [1., -4e200], rtol=1e-14)
        self.assertAlmostEqual(result["mean"] / -2e200, 1., places=13)
        self.assertAlmostEqual(result["population_sd"] / 2e200, 1., places=13)
        target = np.zeros((2, 5, 2)); target[1] = 1e-154
        result = self.b.e.trajectory_r2(target, np.full_like(target, .5))
        self.assertAlmostEqual(result["mean"] / -1e308, 1., places=13)
        self.assertEqual(result["population_sd"], 0.)
        ordinary = np.array([[[0., 0.], [0., 0.]], [[2., 0.], [2., 0.]]])
        predicted = ordinary.copy(); predicted[:, 1, 0] = 1.
        result = self.b.e.trajectory_r2(ordinary, predicted)
        self.assertEqual((result["mean"], result["population_sd"]), (.5, .5))
        target = np.zeros((2, 1, 2)); target[1] = 5e-155
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            with self.assertRaisesRegex(ValueError, "R2 overflow"):
                self.b.e.trajectory_r2(target, np.full_like(target, .5))

    def test_actual_selected_cli_full_source_fold_extremes_and_bad_indices(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            movement = np.zeros((150, 511, 2)); movement[66:145] = 1e-154
            arrays = {"movement": movement}
            for reach in self.b.e.CONDITIONS:
                plan = self.b.e.source_schedule(reach)
                prediction = np.full((20, 5, 80, plan["test"].shape[-1], 2), .1)
                prediction[:, :, 0] = 0.
                arrays[reach + "_prediction"] = prediction
                arrays[reach + "_test_indices"] = plan["test"]
            source, out, details = root / "input.npz", root / "summary.json", root / "details.npz"
            np.savez(source, **arrays)
            arguments = ["--input", str(source), "--recipe", "source_code_ridge1", "--summary", str(out), "--private-details", str(details)]
            run = self.cli("decoding", arguments)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(out.read_text())
            for reach, total in (("straight", 5300), ("curved", 4900)):
                summary = report["conditions"][reach]
                self.assertEqual(summary["repeated_test_occurrences"], total)
                self.assertAlmostEqual(summary["mean_trial_fold_repeat_r2"] / -8e307, 1., places=12)
                self.assertEqual(summary["mean_within_fold_population_sd"], 0.)
            self.assertEqual(report["combined_decoding_reconstruction_paper_win"], "not_evaluated")
            arrays["straight_test_indices"] = arrays["straight_test_indices"].copy()
            arrays["straight_test_indices"][0, 0, 0] = -1
            np.savez(root / "invalid.npz", **arrays)
            run = self.cli("decoding", ["--input", str(root / "invalid.npz"), "--recipe", "source_code_ridge1", "--summary", str(root / "bad.json"), "--private-details", str(root / "bad.npz")])
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse((root / "bad.json").exists())
            self.assertFalse((root / "bad.npz").exists())

    def test_selected_bridge_full_condition_average_extreme_summary(self):
        movement = np.zeros((150, 511, 2)); movement[66:145] = 1e-154
        labels = np.arange(12.)
        bank = {"movement": movement, "target_angle": np.resize(labels, 511)}
        schedules = self.b.average_schedule()
        for reach, schedule in schedules.items():
            prediction = np.full((20, 2, 80, 12, 2), .1)
            prediction[:, :, 0] = 0.
            packet = {f"averaged/{reach}/prediction": prediction,
                      f"averaged/{reach}/labels": labels,
                      f"averaged/{reach}/train_indices": schedule["train"],
                      f"averaged/{reach}/test_indices": schedule["test"]}
            result = self.b._averaged_metrics(packet, bank, reach)
            self.assertAlmostEqual(result["mean"] / -8e307, 1., places=12)
            self.assertEqual(result["r2"].shape, (20, 2, 12))
            self.assertTrue(np.all(result["group_counts"] > 0))
            with self.assertRaisesRegex(ValueError, "averaged prediction must start"):
                prediction[:, :, 0] = 1.
                self.b._averaged_metrics(packet, bank, reach)

    def test_endpoint_tampering_refuses_before_operator_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            current, endpoint = root / "source-interface-v2", root / "source-endpoints-v2"
            current.mkdir(); endpoint.mkdir()
            for name in ("bridge.py", "producer.py"):
                (current / name).write_bytes((HERE / name).read_bytes())
            (endpoint / "endpoints.py").write_bytes((HERE.parent / "source-endpoints-v2/endpoints.py").read_bytes() + b'\nraise RuntimeError("UNTRUSTED_EXECUTED")\n')
            run = subprocess.run([sys.executable, "-I", "-B", str(current / "bridge.py"), "score-reconstruction", "--input", str(root / "never-open.npz"), "--cut-bins", "1", "--summary", str(root / "out.json")], capture_output=True, text=True, timeout=30)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("source-endpoints-v2 dependency hash differs", run.stderr)
            self.assertNotIn("UNTRUSTED_EXECUTED", run.stderr)
            self.assertFalse((root / "out.json").exists())

    def test_predecessor_bank_cannot_be_relabelled_as_successor(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = next(p["sha256"] for p in self.manifest["predecessors"] if p["path"].endswith("source-producer-v1/producer.py"))
            body = json.dumps({"task_id": TASK, "producer_sha256": old, "status": "complete_original_array_preparation_only"}).encode()
            (root / "COMPLETE.json").write_bytes(body)
            with self.assertRaisesRegex(ValueError, "unrecognized prepared bank"):
                self.b.load_prepared_bank(root, hashlib.sha256(body).hexdigest())


if __name__ == "__main__":
    unittest.main()
