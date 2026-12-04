"""Public raw finite source consumers; no candidate or scientific execution."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
TASK_DIRECTORY = "benchmarks/neural/NEURAL-007"
PACKAGE = TASK_DIRECTORY + "/implementations/raw-finite-programme-v1"
IDENTIFIER = "neural007-raw-finite-programme-v1"
ENTRY = PACKAGE + "/authoring/neural007-cachefree-source-20261105/finite-registration-source-v1/adapter.py"


def document(path):
    return json.loads((ROOT / path).read_bytes())


def identity(path):
    body = (ROOT / path).read_bytes()
    return {"path": path, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class RawFiniteRegistrationConsumers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = document("benchmarks/registry.json")
        cls.record = next(r for r in cls.registry["implementations"] if r["id"] == IDENTIFIER)
        cls.task = next(r for r in cls.registry["tasks"] if r["id"] == "NEURAL-007")

    def test_registered_component_and_cli_have_exact_owner_and_route(self):
        cli = module("neural007_registration_cli", "src/neurobench/cli.py")
        result = cli.public_metadata_command("implementations", ROOT, task_id="NEURAL-007")
        selected = [r for r in result["implementations"] if r["id"] == IDENTIFIER]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["path"], PACKAGE)
        self.assertEqual(selected[0]["owner_ids"], ["NEURAL-007"])
        self.assertEqual(selected[0]["role"], "reviewed_source_component")
        self.assertEqual(selected[0]["scientific_readiness"], "unknown")
        self.assertIn({"label": "Cache-free raw finite programme: source, operator entry and limits",
                       "path": TASK_DIRECTORY + "/docs/raw-finite-programme-v1.md"}, result["documentation"])

    def test_source_commit_consistency_and_approved_package_identity(self):
        commit = self.record["source_commit"]
        self.assertRegex(commit, r"^[0-9a-f]{40}$")
        self.assertNotEqual(commit, "0" * 40)
        self.assertEqual({r["commit"] for r in self.record["evidence"]}, {commit})
        self.assertEqual({r["path"] for r in self.record["evidence"]},
                         {PACKAGE + "/README.md", PACKAGE + "/SOURCE.json"})
        for row in self.record["evidence"]:
            self.assertEqual({k: row[k] for k in ("path", "bytes", "sha256")}, identity(row["path"]))
        source = document(PACKAGE + "/SOURCE.json")
        self.assertEqual(identity(PACKAGE + "/SOURCE.json")["sha256"],
                         "84935f0e92807fe5ec0003c6cb333d7edc3fdb53277fb25c1f12ceffa8e81edf")
        members = {str(p.relative_to(ROOT / PACKAGE)) for p in (ROOT / PACKAGE).rglob("*")
                   if p.is_file() and p.name != "SOURCE.json"}
        self.assertEqual(len(members) + 1, 50)
        self.assertEqual(members, set(source["files"]))
        for name, pin in source["files"].items():
            actual = identity(PACKAGE + "/" + name)
            self.assertEqual(pin, {k: actual[k] for k in ("bytes", "sha256")})
        # The registration apply procedure separately proves Git containment;
        # a syntactically valid SHA alone is not evidence of that property.

    def test_current_understanding_binds_raw_source_without_qualification(self):
        engine = module("neural007_registration_understanding", "src/neurobench/neural_understanding.py")
        contract = engine.load_neural_understanding(ROOT, "NEURAL-007")
        evidence = {row["id"]: row for row in contract["evidence"]}
        for identifier, path in (("raw_finite_programme_source", ENTRY),
                                 ("raw_finite_current_source", PACKAGE + "/SOURCE.json"),
                                 ("raw_finite_programme_documentation", PACKAGE + "/README.md")):
            self.assertEqual(evidence[identifier]["path"], path)
            self.assertEqual(evidence[identifier]["sha256"], identity(path)["sha256"])
            self.assertIn(identifier, contract["access_modes"]["frozen_program"]["evidence_ids"])
        self.assertEqual(contract["disposition"], "partial_delivery")
        self.assertEqual(contract["implementation"]["target_fidelity"], "scoped_target")
        self.assertEqual(contract["empirical_claims"]["new_model_trials"], 0)
        self.assertEqual(contract["empirical_claims"]["new_human_results"], 0)
        self.assertEqual(contract["evaluation"]["primary"]["name"], "equal_person_fixed_five_class_macro_F1")
        self.assertTrue(any("native" in text and "raw finite" in text
                            for text in contract["implementation"]["missing"]))

    def test_legacy_feature_selector_and_historical_task_are_preserved(self):
        legacy = TASK_DIRECTORY + "/implementations/registered-runtime/manifest.json"
        self.assertEqual(self.task["runtime_manifest"], identity(legacy))
        self.assertEqual(self.task["runtime_manifest"]["sha256"],
                         "d10a5f338c183269cb7702f3e6b8285674e943caade04f3c693084d699fd4909")
        self.assertEqual(identity(TASK_DIRECTORY + "/historical/task.pre-understanding.v1.json")["sha256"],
                         "0f797d5108157b3f527bfaea7f8e4926bb20d47c504c85eff5e1440183b9af9c")
        current = document(TASK_DIRECTORY + "/task.json")
        for flag in ("runnable", "research_qualified", "submission_ready"):
            self.assertIs(current["admission"][flag], False)
        self.assertFalse(document(PACKAGE + "/PROVENANCE.json")["qualification_transferred"])

    def test_ci_authenticates_complete_raw_package_with_exact_test_count(self):
        manifest = document("benchmarks/integrity/parallel-source-controls.v1.json")
        rows = [r for r in manifest["commands"] if r["cwd"] == PACKAGE]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["task_id"], "NEURAL-007")
        self.assertEqual(row["group"], "numpy")
        self.assertEqual(row["argv"], ["${PYTHON}", "-I", "-B", "tests/test_raw_finite.py", "-v"])
        self.assertEqual((row["expected_tests"], row["expected_skips"], row["timeout_seconds"]), (13, 0, 30))
        self.assertEqual(row["fixtures"], [])
        files = set(document(PACKAGE + "/SOURCE.json")["files"]) | {"SOURCE.json"}
        self.assertEqual(set(row["test_paths"]), {PACKAGE + "/" + path for path in files})

    def test_source_ownership_covers_raw_component_and_external_inputs_stay_external(self):
        inventory = document("benchmarks/integrity/source-ownership.json")
        documentation = TASK_DIRECTORY + "/docs/raw-finite-programme-v1.md"
        doc_rows = [r for r in inventory["files"] if r["path"] == documentation]
        self.assertEqual(len(doc_rows), 1)
        self.assertEqual(doc_rows[0]["owner"], "task:NEURAL-007")
        self.assertEqual({k: doc_rows[0][k] for k in ("path", "bytes", "sha256")}, identity(documentation))
        members = {r["path"]: r for r in inventory["files"] if r["owner"] == "artifact:" + IDENTIFIER}
        expected = {PACKAGE + "/" + path for path in document(PACKAGE + "/SOURCE.json")["files"]} | {PACKAGE + "/SOURCE.json"}
        self.assertEqual(set(members), expected)
        self.assertFalse(any(Path(path).suffix in {".npy", ".npz", ".edf", ".h5", ".pkl"} for path in members))
        for path, record in members.items():
            self.assertEqual({k: record[k] for k in ("path", "bytes", "sha256")}, identity(path))
        self.assertEqual(self.record["status"], "constructed_source")
        self.assertEqual(self.record["scientific_readiness"], "unknown")


if __name__ == "__main__":
    unittest.main()
