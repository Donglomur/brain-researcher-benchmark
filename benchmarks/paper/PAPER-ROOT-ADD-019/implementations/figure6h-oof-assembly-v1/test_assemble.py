"""Invented complete-contract controls; no authentic observations or model runs."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest import mock


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    exec(compile(path.read_bytes(), str(path), "exec"), result.__dict__)
    return result


HERE = Path(__file__).resolve().parent
assembly = module("assembly_under_test", HERE / "assemble.py")
prepare = module("unchanged_fold_preparation", HERE.parent / "figure6h-fold-input-v1/prepare.py")


def fixture():
    """18 sessions, eight invented rats, five units, 21 trials, unequal tenfolds."""
    score, projection = prepare.dependencies()
    panel = {"schema": "ach_fig6h_projection_panel_input_v1", "task": assembly.TASK,
             "source_cohort_manifest_sha256": "c" * 64, "sessions": []}
    manifest = {"schema": "ach_fig6h_oof_manifest_v1", "task": assembly.TASK,
                "preparation_sha256": "e" * 64, "sessions": []}
    for s in range(18):
        trials = ["original_%02d_%03d" % (s, 100 - r) for r in range(21)]
        fast = [r % 2 == 0 for r in range(21)]
        slow = [not x for x in fast]
        labels = [int(x) for x in fast]
        record = {"schema": "ach_fig6h_projection_input_v1", "task": assembly.TASK,
                  "source_code_sha256": projection.SOURCE_SHA256, "source_export_sha256": "d" * 64,
                  "session_id": "source_session_%02d" % s, "rat_id": "rat_%d" % (s % 8),
                  "source_session_index_one_based": 3 + 2 * s, "trial_ids": trials,
                  "selection": {"is_fast": fast, "is_slow": slow,
                                "trial_indices_one_based": list(range(1, 22)), "literal_labels": labels},
                  "units": [{"unit_id": "unit_%d" % u, "trial_ids": list(trials),
                             "son_time_s": [-0.1, 0.0, 0.5, 0.6],
                             "son_values": [[10000 * s + 100 * r + 10 * u + t for t in range(4)]
                                            for r in range(21)]} for u in range(5)]}
        panel["sessions"].append(record)
        manifest["sessions"].append({"session_id": record["session_id"], "rat_id": record["rat_id"],
                                     "unit_count": 5, "trial_ids": list(trials),
                                     "folds": [r % 10 + 1 for r in range(21)], "labels": labels})
    plan = {"schema": "ach_fig6h_candidate_plan_v1", "task": assembly.TASK,
            "program_sha256": "a" * 64, "setting_ids": ["candidate_%02d" % i for i in range(11)]}
    inputs, receipts, responses = [], [], []
    for fold in range(1, 11):
        public, receipt = prepare.prepare_fold(panel, manifest, fold)
        response = {"schema": "ach_fig6h_fold_predictions_v1", "task": assembly.TASK,
                    "held_out_fold": fold, "participant_input_sha256": score.digest(public),
                    "program_sha256": plan["program_sha256"], "setting_ids": list(plan["setting_ids"]),
                    "sessions": []}
        for s, mapping in enumerate(receipt["sessions"]):
            response["sessions"].append({"session_id": mapping["session_id"], "trials": [
                {"trial_id": row["trial_id"],
                 "predictions": [(s + row["source_retained_row_zero_based"] + k // 2) % 2 for k in range(11)]}
                for row in reversed(mapping["held_out"])]})
        response["sessions"].reverse()
        inputs.append(public)
        receipts.append(receipt)
        responses.append(response)
    return manifest, inputs, receipts, responses, plan


class AssemblyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = fixture()

    def fresh(self):
        return copy.deepcopy(self.original)

    def reject(self, edit):
        values = self.fresh()
        edit(*values)
        with self.assertRaises(ValueError):
            assembly.assemble(*values)

    def test_complete_contract_original_order_and_unchanged_scorer(self):
        manifest, inputs, receipts, responses, plan = self.fresh()
        # Fold/session/trial responses arrive out of order; output must be source ordered.
        result = assembly.assemble(manifest, list(reversed(inputs)), receipts[3:] + receipts[:3],
                                   list(reversed(responses)), plan)
        self.assertEqual(len(result["sessions"]), 18)
        for s, record in enumerate(result["sessions"]):
            self.assertEqual(record["trial_ids"], manifest["sessions"][s]["trial_ids"])
            self.assertEqual(record["folds"], manifest["sessions"][s]["folds"])
            self.assertEqual(record["predictions"], [[(s + r + k // 2) % 2 for r in range(21)]
                                                     for k in range(11)])
        scored = assembly.scorer().score_bundle(manifest, result, "candidate")
        self.assertEqual(scored["mean_session_accuracy_percent"], 100)
        self.assertEqual(scored["sessions"][0]["errors_by_setting"], [21, 21, 0, 0, 21, 21, 0, 0, 21, 21, 0])
        self.assertEqual(scored["sessions"][0]["selected_index_zero_based"], 2)
        self.assertEqual(scored["sessions"][1]["selected_index_zero_based"], 0)
        self.assertEqual(scored["sessions"][0]["fold_sizes"], [3] + [2] * 9)
        self.assertEqual((manifest, inputs, receipts, responses, plan), self.original)

    def test_fold_support_and_types(self):
        for group in (1, 2, 3):
            for corruption in ("missing", "extra", "duplicate", "bool"):
                with self.subTest(group=group, corruption=corruption):
                    def edit(*values):
                        records = values[group]
                        if corruption == "missing": records.pop()
                        elif corruption == "extra": records.append(copy.deepcopy(records[0]))
                        elif corruption == "duplicate": records[-1] = copy.deepcopy(records[0])
                        else: records[0]["held_out_fold"] = True
                    self.reject(edit)

    def test_response_support(self):
        for corruption in ("missing_session", "extra_session", "duplicate_session", "unknown_session",
                           "missing_trial", "duplicate_trial", "extra_trial", "training_trial"):
            with self.subTest(corruption=corruption):
                def edit(m, p, r, answers, plan):
                    sessions = answers[0]["sessions"]
                    if corruption == "missing_session": sessions.pop()
                    elif corruption == "extra_session": sessions.append(copy.deepcopy(sessions[0]))
                    elif corruption == "duplicate_session": sessions[-1] = copy.deepcopy(sessions[0])
                    elif corruption == "unknown_session": sessions[0]["session_id"] = "not_a_session"
                    else:
                        trials = sessions[0]["trials"]
                        if corruption == "missing_trial": trials.pop()
                        elif corruption == "duplicate_trial": trials[-1] = copy.deepcopy(trials[0])
                        elif corruption == "extra_trial": trials.append({"trial_id": "held_out_999999", "predictions": [0] * 11})
                        else: trials[0]["trial_id"] = "training_000001"
                self.reject(edit)

    def test_response_binary_settings_and_operator_plan(self):
        for value in (True, False, 0.0, 2, -1, None, "0", float("nan")):
            with self.subTest(prediction=repr(value)):
                self.reject(lambda m, p, r, a, plan: a[0]["sessions"][0]["trials"][0]["predictions"].__setitem__(0, value))
        self.reject(lambda m, p, r, a, plan: a[0]["sessions"][0]["trials"][0]["predictions"].pop())
        self.reject(lambda m, p, r, a, plan: a[0]["setting_ids"].reverse())
        self.reject(lambda m, p, r, a, plan: a[0].__setitem__("program_sha256", "b" * 64))
        # Even unanimous participant declarations cannot replace the operator plan.
        self.reject(lambda m, p, r, a, plan: [x.__setitem__("program_sha256", "b" * 64) for x in a])
        self.reject(lambda m, p, r, a, plan: plan["setting_ids"].__setitem__(1, plan["setting_ids"][0]))
        self.reject(lambda m, p, r, a, plan: plan.__setitem__("program_sha256", "untrusted"))

    def test_bindings_maps_and_unqualified_flags(self):
        changes = [
            lambda m, p, r, a, plan: r[0].__setitem__("participant_input_sha256", "b" * 64),
            lambda m, p, r, a, plan: r[0].__setitem__("operator_manifest_sha256", "b" * 64),
            lambda m, p, r, a, plan: r[0].__setitem__("source_panel_sha256", "b" * 64),
            lambda m, p, r, a, plan: r[0].__setitem__("source_projection_sha256", "b" * 64),
            lambda m, p, r, a, plan: r[0].__setitem__("source_cohort_manifest_sha256", "b" * 64),
            lambda m, p, r, a, plan: a[0].__setitem__("participant_input_sha256", r[1]["participant_input_sha256"]),
            lambda m, p, r, a, plan: r[0]["sessions"][0].__setitem__("source_rat_id", "rat_wrong"),
            lambda m, p, r, a, plan: r[0]["sessions"][0].__setitem__("source_session_id", "wrong"),
            lambda m, p, r, a, plan: r[0]["sessions"][0]["held_out"][0].__setitem__("source_retained_row_zero_based", 1),
            lambda m, p, r, a, plan: r[0]["sessions"][0]["held_out"][0].__setitem__("source_retained_row_zero_based", False),
            lambda m, p, r, a, plan: r[0]["sessions"][0]["held_out"][0].__setitem__("source_trial_id", "wrong"),
            lambda m, p, r, a, plan: r[0]["sessions"][0]["training"].pop(),
            lambda m, p, r, a, plan: r[0]["sessions"].reverse(),
            lambda m, p, r, a, plan: r[0].__setitem__("secure_execution_established", True),
        ]
        for i, edit in enumerate(changes):
            with self.subTest(change=i): self.reject(edit)

    def test_rehashed_public_corruption_still_rejected(self):
        # A matching hash is not enough to admit wrong maps, role labels or neural inputs.
        changes = [
            lambda v: v["sessions"][0]["training"][0].__setitem__("label", 1),
            lambda v: v["sessions"][0]["held_out"][0].__setitem__("label", 0),
            lambda v: v["sessions"][0]["held_out"][0]["predictors"].__setitem__(0, 999),
            lambda v: v["sessions"][0]["feature_columns"][0].__setitem__("time_s", 0.25),
            lambda v: v["sessions"][0]["feature_columns"][0].__setitem__("unit_index_one_based", True),
            lambda v: v["sessions"][0]["training"][0].__setitem__("trial_id", "held_out_000001"),
            lambda v: v["sessions"][0]["held_out"][0]["predictors"].pop(),
            lambda v: v["sessions"].reverse(),
        ]
        for i, change in enumerate(changes):
            with self.subTest(change=i):
                def edit(m, p, r, a, plan):
                    change(p[0])
                    digest = assembly.scorer().digest(p[0])
                    r[0]["participant_input_sha256"] = a[0]["participant_input_sha256"] = digest
                self.reject(edit)

    def test_swapped_receipt_public_pair(self):
        # Relabel a different fold's receipt without changing the public input.
        def wrong_receipt(m, p, r, a, plan):
            r[0] = copy.deepcopy(r[1])
            r[0]["held_out_fold"] = 1
        self.reject(wrong_receipt)
        # Even rehashing a copied pair cannot turn fold-two rows into fold one.
        def wrong_pair(m, p, r, a, plan):
            p[0], r[0] = copy.deepcopy(p[1]), copy.deepcopy(r[1])
            p[0]["held_out_fold"] = r[0]["held_out_fold"] = 1
            digest = assembly.scorer().digest(p[0])
            r[0]["participant_input_sha256"] = a[0]["participant_input_sha256"] = digest
        self.reject(wrong_pair)

    def test_contract_schema_and_extra_private_fields(self):
        for group in (1, 2, 3):
            self.reject(lambda *values: values[group][0].__setitem__("schema", "wrong"))
            self.reject(lambda *values: values[group][0].__setitem__("task", "wrong"))
            self.reject(lambda *values: values[group][0].__setitem__("extra", "forbidden"))
        self.reject(lambda m, p, r, a, plan: m["sessions"].pop())
        self.reject(lambda m, p, r, a, plan: m["sessions"][0]["folds"].__setitem__(0, 0))
        self.reject(lambda m, p, r, a, plan: a[0]["sessions"][0]["trials"][0].__setitem__("label", 1))

    def test_cli_serialization_without_fixture_files(self):
        manifest, inputs, receipts, responses, plan = self.fresh()
        objects = {"manifest": manifest, "plan": plan}
        argv = ["assemble.py", "--manifest", "manifest", "--candidate-plan", "plan", "--output", "private-output"]
        for fold, group in enumerate(zip(inputs, receipts, responses), 1):
            names = ["%s-%d" % (role, fold) for role in ("input", "receipt", "response")]
            objects.update(zip(names, group))
            argv += ["--fold-artifacts"] + names
        writer = mock.mock_open()
        with mock.patch.object(sys, "argv", argv), mock.patch.object(assembly, "Path") as path, \
             mock.patch.object(assembly.scorer(), "load_json", side_effect=objects.__getitem__):
            path.return_value.exists.return_value = False
            path.return_value.open = writer
            assembly.main()
        writer.assert_called_once_with("x", encoding="utf-8")
        serialized = "".join(call.args[0] for call in writer().write.call_args_list)
        self.assertEqual(json.loads(serialized), assembly.assemble(manifest, inputs, receipts, responses, plan))
        # Existing outputs fail before loading any private artifact.
        with mock.patch.object(sys, "argv", argv), mock.patch.object(assembly, "Path") as path, \
             mock.patch.object(assembly.scorer(), "load_json") as loader:
            path.return_value.exists.return_value = True
            with self.assertRaises(ValueError): assembly.main()
            loader.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
