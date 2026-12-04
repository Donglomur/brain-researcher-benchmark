"""Generated relocation/admission/scoring controls; no authentic data or native runs."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

def invented_files(schema, lengths):
    """Complete invented wire products, never authentic morphology or answers.

    Each tree has one branch so a sparse error reaches equal-cell aggregation.
    The fixture is intentionally small; it tests the public numerical contract,
    not reconstruction of the released 21,116-branch morphology.
    """
    rows = {name: [] for name in schema.TABLES}
    for cell, length in zip(schema.CELLS, lengths):
        cell_row = {key: "0" for key in schema.TABLES["cells.csv"]["columns"]}
        cell_row.update(cell_id=cell, species="mouse" if cell.startswith("Mse_") else "human",
                        n_nodes="2", n_components="1", n_tips="1", n_segments="1",
                        max_order="1", analysis_eligible="1", has_author_sections="1")
        rows["cells.csv"].append(cell_row)
        rows["branches.csv"].append(dict(cell_id=cell, start_id="1", end_id="2",
            component_root="1", order="1", terminal="1", n_edges="1",
            length_um=str(length), mean_edge_diameter_um="1"))
        rows["author_sections.csv"].append(dict(cell_id=cell, section_id="1", original_nodes="2",
            length_um="1", declared_diameter_um="1", reloaded_size_um="0.5", order="1"))
        rows["components.csv"].append(dict(cell_id=cell, root_id="1", n_nodes="2",
                                            length_um="1", n_tips="1"))
    out = {}
    for name, spec in schema.TABLES.items():
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=spec["columns"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows[name])
        out[name] = buffer.getvalue().encode()
    thresholds = ["edge_thin_fraction_1.0", "edge_thin_fraction_1.310202", "edge_thin_fraction_1.6"]
    species = {key: 0 for key in ["mean_length_um", "sd_length_um", "mean_segments",
                                  "sd_segments", "mean_max_order"] + thresholds}
    species["n_cells"] = 5
    section = dict(n_cells=5, mean_declared_diameter_thin_fraction=1,
        sd_declared_diameter_thin_fraction=0, mean_reloaded_size_thin_fraction=1,
        sd_reloaded_size_thin_fraction=0)
    matched = {"n_cells": 5, **{key: 0 for key in thresholds}}
    summary = {
        "schema_version": 1, "analysis_scope": "post_inspection_source_consistent_subset_descriptive",
        "species": {key: species for key in ("human", "mouse")}, "human_mouse_length_ratio": 1,
        "leave_one_cell_out": [{"omitted_cell": cell, "length_ratio": 1, "edge_thin_difference": 0}
                               for cell in sorted(schema.CELLS)],
        "section_estimator_conventions": {key: section for key in ("human", "mouse")},
        "matched_annotated_edge_estimator": {key: matched for key in ("human", "mouse")},
        "excluded_from_subset": [], "paper_reported_n_individuals": {"human": 3, "mouse": 2}}
    out["summary.json"] = json.dumps(summary, sort_keys=True).encode()
    return out

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    root = Path(__file__).absolute().parent
    raw = (root / "SOURCE_MANIFEST.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.manifest_sha256:
        raise ValueError("reviewed manifest required before helper execution")
    manifest = json.loads(raw)
    body = (root / "portable.py").read_bytes()
    if {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()} != manifest["files"]["portable.py"]:
        raise ValueError("helper identity before execution")
    module = types.ModuleType("purkinje_portable_tested")
    module.__file__ = str(root / "portable.py")
    exec(compile(body, module.__file__, "exec"), module.__dict__)

    class Controls(unittest.TestCase):
        def setUp(self):
            self.temp = tempfile.TemporaryDirectory(prefix="purkinje-relocation-invented-")
            self.base = Path(self.temp.name).resolve()
            self.copy = self.base / "different root with spaces"
            shutil.copytree(root, self.copy)
            self.old_popen = subprocess.Popen
            subprocess.Popen = lambda *a, **k: (_ for _ in ()).throw(AssertionError("native dispatch forbidden"))
        def tearDown(self):
            subprocess.Popen = self.old_popen
            self.temp.cleanup()
        def load(self):
            return module.load_executor(self.copy, args.manifest_sha256)
        def test_complete_dependency_relocation_and_module_isolation(self):
            before = {n:sys.modules.get(n) for n in ("common","schema","numeric_score","paired_packet")}
            old = Path.cwd()
            try:
                os.chdir(self.base)
                executor = self.load()
            finally:
                os.chdir(old)
            self.assertEqual(before, {n:sys.modules.get(n) for n in before})
            self.assertEqual([len(executor.paired.inventory(c)) for c in ("A","B")], [16,18])
            self.assertEqual(executor.modules["numeric_score"].__file__,
                             str(self.copy / module.PRODUCER / "numeric_score.py"))
            self.assertEqual(executor.paired.contract["scope"]["trees"],10)
            self.assertEqual(executor.paired.contract["scope"]["components"],13)
            self.assertEqual(executor.paired.contract["scope"]["table_numerical_fields"],31)
            self.assertEqual(executor.paired.contract["scope"]["summary_errors"],58)
            self.assertFalse(executor.used)
        def test_changed_adapter_rejected_without_execution(self):
            marker = self.base / "never-created"
            p = self.copy / module.ADAPTER
            p.write_text("from pathlib import Path\nPath("+repr(str(marker))+").write_text('bad')\n")
            with self.assertRaises(ValueError): self.load()
            self.assertFalse(marker.exists())
        def test_stale_scorer_or_reference_descriptor_rejected(self):
            for name in ("numeric_score.py","REFERENCE_PINS.json"):
                p = self.copy / module.PRODUCER / name
                original = p.read_bytes()
                p.write_bytes(original[:-1]+b" ")
                with self.assertRaises(ValueError): self.load()
                p.write_bytes(original)
        def test_unknown_member_and_symlink_root_refused(self):
            p=self.copy/"unexpected.py";p.write_text("raise RuntimeError('not imported')\n")
            with self.assertRaises(ValueError):self.load()
            p.unlink()
            alias=self.base/"alias";alias.symlink_to(self.copy,target_is_directory=True)
            with self.assertRaises(ValueError):module.load_executor(alias,args.manifest_sha256)
        def test_fifo_and_hardlink_refused_before_open(self):
            p=self.copy/module.ADAPTER;original=p.read_bytes();p.unlink();os.mkfifo(p)
            with self.assertRaises(ValueError):self.load()
            p.unlink();p.write_bytes(original)
            extra=self.base/"hardlink";os.link(p,extra)
            with self.assertRaises(ValueError):self.load()
        def test_disabled_templates_and_invalid_closed_pair_never_read_targets(self):
            executor=self.load()
            requests={c:json.loads((self.copy/module.PAIRED/("RUN_REQUEST_"+c+".template.json")).read_bytes())
                      for c in ("A","B")}
            pins={c:executor.paired_module.pin(executor.paired_module.encode(requests[c])) for c in ("A","B")}
            with self.assertRaises(ValueError):
                executor.execute_pair(requests=requests,request_pins=pins,programs={},packet_roots={},
                    packet_receipts={},runtime={},owner_authorization={},owner_authorization_pin={},
                    root=self.base/"unused",budget=None,active_deadline=0)
            self.assertFalse((self.base/"unused").exists())
            reads=[]
            with self.assertRaises(ValueError):
                executor.grade_closed_pair(None,authority={},authority_pin={},
                    reference_reader=lambda:reads.append("forbidden"),budget=None)
            self.assertEqual(reads,[])
        def test_operator_map_covers_complete_external_operands(self):
            value=json.loads((self.copy/"OPERATOR_PATHS.template.json").read_bytes())
            executor=self.load()
            provider={n:{k:r[k] for k in ("bytes","sha256")} for n,r in executor.paired.inventory("B").items()
                      if r["source"].startswith("provider/")}
            refs={n:{k:r[k] for k in ("bytes","sha256")} for n,r in executor.paired.references["references"].items()}
            self.assertEqual(value["provider_files"],provider)
            self.assertEqual(value["private_reference_files"],refs)
            self.assertEqual((len(provider),len(refs)),(15,5))
            self.assertFalse(value["execution_selected"])
            self.assertTrue(value["template_only"])
        def score_invented(self, candidate_lengths, reference_lengths):
            executor = self.load()
            artifact = executor.paired.a
            schema, scorer = executor.paired.schema, executor.paired.scorer
            submission = self.base / "invented submission"
            reference = self.base / "invented reference"
            submission.mkdir(); reference.mkdir()
            for name, body in invented_files(schema, candidate_lengths).items():
                (submission / name).write_bytes(body)
            references = invented_files(schema, reference_lengths)
            for name, body in references.items():
                (reference / name).write_bytes(body)
            attempt = self.base / "captured attempt"
            receipt = artifact.freeze(submission, attempt, schema, scorer, producer_stopped=True)
            assets = {"references": {name: {"path": name, **artifact.pin(body)}
                                      for name, body in references.items()}}
            output = self.base / "private generated grade.json"
            try:
                result = artifact.score(reference, attempt, receipt["receipt"], output,
                                        schema, scorer, assets)
                grade = json.loads(output.read_bytes())["grade"]
                self.assertEqual(result["status"], grade["status"])
                self.assertEqual(grade["private_numeric_reference_loads"], 1)
                self.assertIsNone(grade["scientific_success"])
                self.assertFalse(grade["full_paper_reproduction"])
                self.assertFalse(executor.used)
                return grade
            finally:
                # freeze seals its generated output. Reopen only test-owned files
                # so temporary-directory cleanup does not depend on root access.
                attempt.chmod(0o700)
                for path in attempt.iterdir(): path.chmod(0o600)
                shutil.rmtree(attempt); shutil.rmtree(submission); shutil.rmtree(reference)
                if output.exists(): output.unlink()
        def test_portable_artifact_refuses_sparse_nonzero_underflow(self):
            tiny = float.fromhex("0x0.0000000000001p-1022")
            zero = [0.] * 10
            for nonzero in (tiny, 2*tiny):
                # The second case has representable RMSE but underflowed MAE.
                sparse = [nonzero] + [0.] * 9
                for candidate, reference in ((sparse, zero), (zero, sparse)):
                    with self.subTest(nonzero=nonzero, positive=candidate is sparse):
                        grade = self.score_invented(candidate, reference)
                        self.assertEqual(grade["status"], "unsupported_derived_numerics")
                        self.assertEqual(grade["reason"], "Nonzero error aggregate underflow")
                        self.assertIsNone(grade["comparison"])
                        self.assertTrue(grade["submission_valid"])
        def test_portable_artifact_preserves_exact_zero_and_subnormal_scores(self):
            tiny = float.fromhex("0x0.0000000000001p-1022")
            for candidate, reference, expected in (([0.]*10, [0.]*10, 0.),
                    ([tiny]*10, [0.]*10, tiny), ([0.]*10, [tiny]*10, tiny),
                    ([4*tiny]*10, [0.]*10, 4*tiny)):
                with self.subTest(candidate=candidate[0], reference=reference[0]):
                    grade = self.score_invented(candidate, reference)
                    self.assertEqual(grade["status"], "scored")
                    metrics = grade["comparison"]["metrics"]
                    self.assertEqual(metrics["primary_equal_cell_branch_length_rmse_um"], expected)
                    cells = metrics["tables"]["branches.csv"]["fields"]["length_um"]["per_cell"]
                    self.assertEqual(len(cells), 10)
                    for value in cells.values():
                        self.assertEqual(value["mae"], expected)
                        self.assertEqual(value["rmse"], expected)
            grade = self.score_invented([10*tiny]+[0.]*9, [0.]*10)
            self.assertEqual(grade["status"], "scored")
            self.assertEqual(grade["comparison"]["metrics"]["primary_equal_cell_branch_length_rmse_um"], 3*tiny)

    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Controls))
    print(json.dumps({"generated_controls":result.testsRun,"authentic_data_reads":0,
                      "candidate_executions":0,"native_runs":0,"authentic_scorer_runs":0,"count_delta":0},sort_keys=True))
    return 0 if result.wasSuccessful() else 1

if __name__ == "__main__":
    raise SystemExit(main())

