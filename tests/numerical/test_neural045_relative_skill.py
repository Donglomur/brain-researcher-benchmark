"""Synthetic native-trajectory grading; no fitting or producer-isolation claim."""
import importlib
import importlib.util
import math
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "benchmarks/shared/reward-spacing/programme"
NAMESPACE = "_neural045_relative_skill_controls"


class Neural045RelativeSkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            NAMESPACE, PACKAGE / "neural/neuro/__init__.py",
            submodule_search_locations=[str(PACKAGE / "neural/neuro")])
        package = importlib.util.module_from_spec(spec)
        sys.modules[NAMESPACE] = package
        spec.loader.exec_module(package)
        cls.base, cls.prepare, cls.scoring, cls.workflow = (
            importlib.import_module(NAMESPACE + "." + name)
            for name in ("base", "prepare", "scoring", "workflow"))

    @classmethod
    def tearDownClass(cls):
        for name in list(sys.modules):
            if name == NAMESPACE or name.startswith(NAMESPACE + "."):
                del sys.modules[name]

    def prepared_inputs(self):
        shared = self.base.read_json(PACKAGE / "neural/spec/SHARED_SOURCE_CONTRACT.json")
        support = {row["source_condition"]: {
            "state": "source_unscorable", "reason": "Invented grading control only."}
            for row in shared["cohorts"]}
        animals = []
        for index, condition in enumerate(["60s"] * 4 + ["600s"]):
            session = {
                "id": "s" + str(index), "day": 1, "duration": 12.,
                "times": [i / 4 for i in range(49)], "fluorescence": [0.] * 49,
                "max_gap": .3,
                "history": {"duration_known": True, "delivered_count_known": True,
                            "lick_history_known": True},
                "events": [
                    {"id": "cue", "kind": "cue", "time": 5., "trial_id": "0", "delivered": None},
                    {"id": "out", "kind": "outcome", "time": 6.25, "trial_id": "0", "delivered": True}],
            }
            animals.append({"id": "a" + str(index), "aliases": ["alias" + str(index)],
                            "condition": condition, "sex": "unknown", "hardware": "invented",
                            "sessions": [session]})
        corpus = {"schema": "reward_neural_operator_export_v1", "synthetic": True,
                  "source_receipts": [{"kind": "invented_zero_signal"}],
                  "qualification": {}, "support": support, "animals": animals}
        bank = self.prepare.prepare(corpus, "NEURAL-045", "cue_time", "cue")
        training, private = self.prepare.split(bank, "60s", "condition")
        public = self.prepare.project(bank, training, private, "F_X_full_permitted")
        self.assertEqual({row["animal"] for row in training}, {"a4"})
        self.assertEqual({row["animal"] for row in private}, {"a0", "a1", "a2", "a3"})
        self.assertEqual(public["split_estimand"], "condition_transfer")
        self.assertTrue({row["condition"] for row in training}.isdisjoint(
            row["condition"] for row in private))
        for row in private:
            self.assertEqual(row["signal"]["times"], [i / 4 for i in range(17)])
            self.assertEqual(row["target"], [0.] * 17)
        return public, private

    def grade_constants(self, candidate_values, reference_values):
        public, private = self.prepared_inputs()
        base = self.base
        with tempfile.TemporaryDirectory(prefix="neural045-relative-") as temporary:
            root = Path(temporary)
            plan = {"synthetic": True, "jobs": ["candidate", "R0"],
                    "programs": {"candidate": "c" * 64, "R0": "d" * 64},
                    "terminal_routines": {}, "reference_roles": {"R0": "R0"},
                    "reference_jobs": {"candidate": "R0"}}
            base.write_json(root / "plan.json", plan, True)
            base.write_json(root / "shared/public.json", public, True)
            base.write_json(root / "shared/private.json", private, True)
            jobs = {}
            for job, values in (("candidate", candidate_values), ("R0", reference_values)):
                folder = root / "jobs" / job
                (folder / "public").mkdir(parents=True)
                (folder / "operator").mkdir()
                # Both jobs bind identical immutable fixture bytes, including all animals.
                (folder / "public/input.json").hardlink_to(root / "shared/public.json")
                (folder / "operator/targets.json").hardlink_to(root / "shared/private.json")
                submission = {
                    "schema": "sealed_neural_predictions_v1", "task": "NEURAL-045",
                    "cell_id": "F_X_full_permitted", "input_digest": base.digest(public),
                    "predictions": {row["id"]: [values[index]] * len(row["times"])
                                    for index, row in enumerate(public["query"])},
                    "model_artifact_digests": {},
                }
                self.scoring.validate_submission(submission, public)
                base.write_json(folder / "operator/sealed_submission.json", submission, True)
                jobs[job] = {
                    "state": "sealed", "input_digest": base.digest(public),
                    "private_digest": base.digest(private), "submission_digest": base.digest(submission),
                    "task": "NEURAL-045", "cell_id": "F_X_full_permitted",
                    "program_sha256": plan["programs"][job],
                }
            # The closed custody envelope is test scaffolding. This exercises the
            # complete grading method, without running or qualifying producers.
            base.write_json(root / "state.json", {
                "phase": "closed", "private_targets_opened": False, "plan_digest": base.digest(plan),
                "jobs": jobs, "history": [], "terminal_routines": {}}, True)
            result = self.workflow.Workflow(root).grade_once()
            self.assertEqual(base.read_json(root / "closed_results.json"), result)
            state = base.read_json(root / "state.json")
            self.assertEqual(state["phase"], "interpretation")
            self.assertTrue(state["private_targets_opened"])
            self.assertEqual(state["results_digest"], base.digest(result))
            for row in result.values():
                self.assertEqual(set(row["metrics"]["animals"]), {"a0", "a1", "a2", "a3"})
                self.assertEqual(row["target_count"], 4)
                self.assertFalse(row["scientific_qualification"])
            self.assertEqual(result["candidate"]["metrics"]["reference_job"], "R0")
            return result

    def test_overflow_mean_remains_finite(self):
        result = self.grade_constants([1.] * 4, [float.fromhex("0x1p-511")] * 4)
        metrics = result["candidate"]["metrics"]
        self.assertTrue(math.isfinite(metrics["reference_relative_skill"]))
        self.assertEqual(metrics["reference_relative_skill"], -float.fromhex("0x1p1022"))
        self.assertEqual(metrics["undefined_reference_animals"], [])
        for animal in metrics["animals"]:
            self.assertEqual(metrics["animals"][animal]["mse"], 1.)
            self.assertEqual(result["R0"]["metrics"]["animals"][animal]["mse"],
                             float.fromhex("0x1p-1022"))

    def test_ordinary_positive_skill(self):
        result = self.grade_constants([.5] * 4, [1.] * 4)
        self.assertEqual(result["candidate"]["metrics"]["reference_relative_skill"], .75)
        self.assertEqual(result["candidate"]["metrics"]["undefined_reference_animals"], [])

    def test_ordinary_negative_skill_is_not_clipped(self):
        result = self.grade_constants([2.] * 4, [1.] * 4)
        self.assertEqual(result["candidate"]["metrics"]["reference_relative_skill"], -3.)
        self.assertEqual(result["candidate"]["metrics"]["undefined_reference_animals"], [])

    def test_zero_reference_is_undefined_without_dropping_animals(self):
        result = self.grade_constants([1.] * 4, [0., 1., 1., 1.])
        metrics = result["candidate"]["metrics"]
        self.assertIsNone(metrics["reference_relative_skill"])
        self.assertEqual(metrics["undefined_reference_animals"], ["a0"])
        self.assertEqual(result["R0"]["metrics"]["animals"]["a0"]["mse"], 0.)
        self.assertEqual(set(metrics["animals"]), {"a0", "a1", "a2", "a3"})


if __name__ == "__main__":
    unittest.main()
