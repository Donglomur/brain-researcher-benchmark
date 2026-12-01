#!/usr/bin/env python3
"""Operator-private candidate OOF assembly; no fitting, fold creation or custody."""
import argparse
from functools import lru_cache
import hashlib
import importlib.util
import json
from pathlib import Path

TASK = "PAPER-ROOT-ADD-019"
SCORE_SHA256 = "8a325fb671bd86f15f0e1c949483a27a58d98a6c277adc3fbc37114baffa43c0"


def need(condition, message):
    if not condition:
        raise ValueError(message)


@lru_cache(maxsize=1)
def scorer():
    path = Path(__file__).resolve().parents[1] / "figure6h-oof-score-v1/score.py"
    body = path.read_bytes()
    need(hashlib.sha256(body).hexdigest() == SCORE_SHA256,
         "scorer dependency changed; review before adoption")
    spec = importlib.util.spec_from_file_location("ach_assembly_score", path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(body, str(path), "exec"), module.__dict__)
    return module


def pin(value, where):
    need(isinstance(value, str) and len(value) == 64 and
         all(c in "0123456789abcdef" for c in value), where + ": invalid SHA256")


def by_fold(records, where):
    need(isinstance(records, list) and len(records) == 10,
         where + ": all ten folds required")
    indexed = {}
    for record in records:
        need(isinstance(record, dict), where + ": expected object")
        fold = record.get("held_out_fold")
        need(type(fold) is int and 1 <= fold <= 10, where + ": invalid fold")
        need(fold not in indexed, where + ": duplicate fold")
        indexed[fold] = record
    return indexed


def keyed(records, key, expected, where):
    need(isinstance(records, list), where + ": expected list")
    result = {}
    for record in records:
        need(isinstance(record, dict), where + ": expected object")
        name = record.get(key)
        need(isinstance(name, str) and name in expected, where + ": extra/unknown identity")
        need(name not in result, where + ": duplicate identity")
        result[name] = record
    need(set(result) == set(expected), where + ": incomplete support")
    return result


def assemble(manifest, fold_inputs, receipts, responses, candidate_plan):
    """Restore source order using trusted operator receipts and supplied folds.

    The plan and receipts must come from operator custody, not the participant.
    Digest agreement is consistency only: it cannot establish authentic data,
    isolation, actual execution or a candidate frozen before label exposure.
    Persistent workers across folds can recover held-out labels from training.
    """
    score = scorer()
    exact = score.exact_keys
    sessions = score.validate_manifest(manifest)
    exact(candidate_plan, ["schema", "task", "program_sha256", "setting_ids"], "candidate plan")
    need(candidate_plan["schema"] == "ach_fig6h_candidate_plan_v1" and
         candidate_plan["task"] == TASK, "wrong candidate plan schema/task")
    program = candidate_plan["program_sha256"]
    settings = candidate_plan["setting_ids"]
    pin(program, "operator candidate program")
    score.identifiers(settings, "operator candidate settings")
    need(len(settings) == 11, "all eleven candidate settings required")
    inputs = by_fold(fold_inputs, "inputs")
    trusted = by_fold(receipts, "receipts")
    returned = by_fold(responses, "responses")
    manifest_hash = score.digest(manifest)
    source_binding = None
    features, row_hashes = {}, {}
    output = [{"session_id": session["session_id"], "trial_ids": list(session["trial_ids"]),
               "folds": list(session["folds"]),
               "predictions": [[None] * len(session["trial_ids"]) for _ in settings]}
              for session in sessions]
    for fold in range(1, 11):
        public, receipt, response = inputs[fold], trusted[fold], returned[fold]
        exact(public, ["schema", "task", "held_out_fold", "sessions"], "fold input")
        need(public["schema"] == "ach_fig6h_fold_input_v1" and public["task"] == TASK,
             "wrong input schema/task")
        exact(receipt, ["schema", "task", "held_out_fold", "participant_input_sha256",
                        "operator_manifest_sha256", "source_panel_sha256",
                        "source_projection_sha256", "source_cohort_manifest_sha256",
                        "sessions", "source_admission_established", "secure_execution_established",
                        "readiness_promoted", "limits"], "operator receipt")
        need(receipt["schema"] == "ach_fig6h_fold_input_receipt_v1" and receipt["task"] == TASK,
             "wrong receipt schema/task")
        for flag in ("source_admission_established", "secure_execution_established", "readiness_promoted"):
            need(receipt[flag] is False, "receipt must preserve unqualified status")
        need(isinstance(receipt["limits"], list) and receipt["limits"] and
             all(isinstance(x, str) and x for x in receipt["limits"]), "invalid receipt limits")
        for key in ("participant_input_sha256", "operator_manifest_sha256", "source_panel_sha256",
                    "source_projection_sha256", "source_cohort_manifest_sha256"):
            pin(receipt[key], "receipt " + key)
        public_hash = score.digest(public)
        need(receipt["participant_input_sha256"] == public_hash, "input/receipt digest mismatch")
        need(receipt["operator_manifest_sha256"] == manifest_hash, "receipt/manifest digest mismatch")
        binding = tuple(receipt[k] for k in ("source_panel_sha256", "source_projection_sha256",
                                             "source_cohort_manifest_sha256"))
        if source_binding is None:
            source_binding = binding
        need(binding == source_binding, "cross-fold source binding mismatch")
        exact(response, ["schema", "task", "held_out_fold", "participant_input_sha256",
                         "program_sha256", "setting_ids", "sessions"], "fold response")
        need(response["schema"] == "ach_fig6h_fold_predictions_v1" and response["task"] == TASK,
             "wrong response schema/task")
        need(response["participant_input_sha256"] == public_hash, "response/input digest mismatch")
        need(response["program_sha256"] == program, "candidate program differs from operator plan")
        need(response["setting_ids"] == settings, "candidate settings/order differ from operator plan")
        need(isinstance(public["sessions"], list) and len(public["sessions"]) == 18 and
             isinstance(receipt["sessions"], list) and len(receipt["sessions"]) == 18,
             "complete input/receipt session panel required")
        aliases = ["session_%02d" % i for i in range(1, 19)]
        answer_sessions = keyed(response["sessions"], "session_id", aliases, "response sessions")
        for i, (session, view, mapping) in enumerate(zip(sessions, public["sessions"], receipt["sessions"])):
            alias = aliases[i]
            exact(view, ["session_id", "feature_columns", "training", "held_out"], "public session")
            exact(mapping, ["session_id", "source_session_id", "source_rat_id", "training", "held_out"],
                  "private session map")
            need(view["session_id"] == alias and mapping["session_id"] == alias and
                 mapping["source_session_id"] == session["session_id"] and
                 mapping["source_rat_id"] == session["rat_id"], "session alias/source/order mismatch")
            columns = view["feature_columns"]
            need(isinstance(columns, list) and columns, "nonempty feature columns required")
            for column in columns:
                exact(column, ["unit_index_one_based", "time_s"], "feature column")
                unit = column["unit_index_one_based"]
                need(type(unit) is int and 1 <= unit <= session["unit_count"] and
                     score.finite(column["time_s"]), "invalid feature column")
            feature_hash = score.digest(columns)
            if i not in features:
                features[i] = feature_hash
            need(feature_hash == features[i], "cross-fold feature columns changed")
            held_alias_to_row = {}
            for role in ("training", "held_out"):
                rows = [row for row, assigned in enumerate(session["folds"])
                        if (assigned == fold) == (role == "held_out")]
                need(isinstance(view[role], list) and isinstance(mapping[role], list) and
                     len(view[role]) == len(rows) == len(mapping[role]), "role row coverage mismatch")
                for number, (row, item, link) in enumerate(zip(rows, view[role], mapping[role]), 1):
                    trial_alias = role + "_%06d" % number
                    keys = ["trial_id", "predictors"] + (["label"] if role == "training" else [])
                    exact(item, keys, "public " + role + " row")
                    exact(link, ["trial_id", "source_trial_id", "source_retained_row_zero_based"],
                          "private row map")
                    need(item["trial_id"] == trial_alias and link["trial_id"] == trial_alias and
                         link["source_trial_id"] == session["trial_ids"][row] and
                         type(link["source_retained_row_zero_based"]) is int and
                         link["source_retained_row_zero_based"] == row, "trial alias/source/order mismatch")
                    predictors = item["predictors"]
                    need(isinstance(predictors, list) and len(predictors) == len(columns) and
                         all(score.finite(x) for x in predictors), "invalid neural predictor row")
                    row_hash = score.digest(predictors)
                    identity = (i, row)
                    if identity not in row_hashes:
                        row_hashes[identity] = row_hash
                    need(row_hash == row_hashes[identity], "cross-fold neural row changed")
                    if role == "training":
                        need(type(item["label"]) is int and item["label"] == session["labels"][row],
                             "training label/manifest mismatch")
                    else:
                        held_alias_to_row[trial_alias] = row
            answer = answer_sessions[alias]
            exact(answer, ["session_id", "trials"], "response session")
            answers = keyed(answer["trials"], "trial_id", held_alias_to_row, "held-out answers")
            for trial_alias, row in held_alias_to_row.items():
                item = answers[trial_alias]
                exact(item, ["trial_id", "predictions"], "held-out answer")
                predictions = item["predictions"]
                need(isinstance(predictions, list) and len(predictions) == 11 and
                     all(type(x) is int and x in (0, 1) for x in predictions),
                     "exactly eleven binary predictions required")
                for setting, prediction in enumerate(predictions):
                    need(output[i]["predictions"][setting][row] is None, "duplicate original OOF row")
                    output[i]["predictions"][setting][row] = prediction
    need(all(value is not None for session in output for row in session["predictions"] for value in row),
         "incomplete original OOF coverage")
    return {"schema": "ach_fig6h_oof_predictions_v1", "role": "candidate",
            "manifest_sha256": manifest_hash, "program_sha256": program,
            "setting_ids": list(settings), "sessions": output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="operator-private original-fold manifest")
    parser.add_argument("--candidate-plan", required=True, help="operator-owned program/settings declaration")
    parser.add_argument("--fold-artifacts", nargs=3, action="append", required=True,
                        metavar=("INPUT", "RECEIPT", "RESPONSE"), help="repeat once per fold")
    parser.add_argument("--output", required=True, help="fresh operator-private candidate bundle")
    args = parser.parse_args()
    need(not Path(args.output).exists(), "output already exists")
    load = scorer().load_json
    groups = [[load(paths[column]) for paths in args.fold_artifacts] for column in range(3)]
    result = assemble(load(args.manifest), *groups, load(args.candidate_plan))
    with Path(args.output).open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    main()
