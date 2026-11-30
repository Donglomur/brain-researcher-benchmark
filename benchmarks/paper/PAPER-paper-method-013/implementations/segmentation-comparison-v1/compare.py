"""Paired segmentation diagnostics on the complete original manual ROI panel.

Both supplied methods use the same captured source target for each video. These
metrics do not authenticate the methods' native execution or award improvement.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
from pathlib import Path
import types

HERE = Path(__file__).resolve().parent
TASK_ID = "PAPER-paper-method-013"
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_REPORT_BYTES = 1024 * 1024
DEPENDENCIES = {
    "legacy": ("initial-evaluator-v1/evaluator.py", 19913,
               "d4c42871688a1e8f72a77db824ca16652840ddbb484b3bef0902d95172339c1c"),
    "panel": ("source-panel-v1/source_panel.py", 13387,
              "44af5fc21105d956806fa57746a4ce9b3d0fbca505af4d770a95aceca27aac6b"),
    "roi_pins": ("source-panel-v1/roi_sources.json", 3255,
                 "1be99b9055a9dac1c7be20380aac204fe815e7be796c8cf6569e992f2e93499c"),
}


class ComparisonError(ValueError):
    """An incomplete or inconsistent panel cannot produce paired diagnostics."""


def require(condition, message):
    if not condition:
        raise ComparisonError(message)


def _pin(body):
    return {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def _read(path, maximum):
    with Path(path).open("rb") as stream:
        body = stream.read(maximum + 1)
    require(len(body) <= maximum, "input exceeds byte limit")
    return body


def _json(body):
    def pairs(items):
        output = {}
        for key, value in items:
            require(key not in output, "duplicate JSON key")
            output[key] = value
        return output
    def invalid(_value):
        raise ComparisonError("nonfinite JSON number")
    def number(value):
        result = float(value)
        require(math.isfinite(result), "nonfinite JSON number")
        return result
    value = json.loads(body, object_pairs_hook=pairs, parse_constant=invalid, parse_float=number)
    require(isinstance(value, dict), "JSON object required")
    return value


def _snapshot(path):
    body = _read(path, MAX_MANIFEST_BYTES)
    return _json(body), _pin(body)


def _module(name, body, path, legacy=None):
    tree = ast.parse(body, filename=str(path))
    if legacy is not None:
        # Remove only the exact pinned four-statement filesystem importer. Every
        # numerical/validation function is unchanged and receives captured LEGACY.
        expected = ast.parse('''_SPEC = importlib.util.spec_from_file_location(
    "deepcaimx_retained_evaluator", HERE.parent / "initial-evaluator-v1/evaluator.py")
assert _SPEC is not None and _SPEC.loader is not None
LEGACY = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(LEGACY)
''').body
        positions = []
        for wanted in expected:
            matches = [i for i, node in enumerate(tree.body)
                       if ast.dump(node, include_attributes=False) == ast.dump(wanted, include_attributes=False)]
            require(len(matches) == 1, "source-panel importer shape changed")
            positions.append(matches[0])
        require(positions == list(range(positions[0], positions[0] + 4)),
                "source-panel importer order changed")
        tree.body = [node for i, node in enumerate(tree.body) if i not in positions]
    module = types.ModuleType("deepcaimx_captured_" + name)
    module.__file__ = str(path)
    if legacy is not None:
        module.LEGACY = legacy
    exec(compile(tree, str(path), "exec"), module.__dict__)
    return module


def load_dependencies(implementation_root=None):
    """Authenticate all three captured bodies before any scientific import/code."""
    root = Path(implementation_root) if implementation_root is not None else HERE.parent
    captured, pins = {}, {}
    for role, (relative, size, sha) in DEPENDENCIES.items():
        path = root / relative
        body = _read(path, size)
        require(_pin(body) == {"bytes": size, "sha256": sha},
                "dependency byte identity mismatch: " + role)
        captured[role] = body, path
        pins[role] = {"path_relative_to_implementations": relative, **_pin(body)}
    roi_pins = _json(captured["roi_pins"][0])
    legacy = _module("legacy", *captured["legacy"])
    panel = _module("panel", *captured["panel"], legacy=legacy)
    require(panel.TASK_ID == TASK_ID and panel.LEGACY is legacy, "dependency task/loader mismatch")
    require(roi_pins.get("author_revision") == panel.AUTHOR_REVISION
            and isinstance(roi_pins.get("recordings"), dict)
            and set(roi_pins["recordings"]) == set(panel.RECORDINGS),
            "complete original source-pin roster required")
    return {"legacy": legacy, "panel": panel, "roi_pins": roi_pins, "source_pins": pins}


def _compare(reference_path, baseline_path, candidate_path, source_root, dependencies):
    panel, legacy = dependencies["panel"], dependencies["legacy"]
    paths = {"reference": Path(reference_path), "baseline": Path(baseline_path),
             "candidate": Path(candidate_path)}
    snapshots = {role: _snapshot(path) for role, path in paths.items()}
    reference, reference_pin = snapshots["reference"]
    refs = panel._roster(reference, panel.REFERENCE_SCHEMA)
    require(reference.get("author_revision") == panel.AUTHOR_REVISION, "wrong author revision")
    require(reference.get("conversion") == panel.CONVERSION, "wrong manual ROI conversion")
    rows, methods = {}, {}
    for role in ("baseline", "candidate"):
        prediction, prediction_pin = snapshots[role]
        rows[role] = panel._roster(prediction, panel.PREDICTION_SCHEMA)
        require(prediction.get("policy_id") == panel.POLICY_ID, "matching policy acknowledgement required")
        require(prediction.get("reference_manifest_sha256") == reference_pin["sha256"],
                "both methods must target the captured reference manifest")
        for field in ("method_id", "implementation_identity"):
            require(isinstance(prediction.get(field), str) and bool(prediction[field].strip()),
                    field + " required")
        methods[role] = {"method_id": prediction["method_id"],
                         "implementation_identity": prediction["implementation_identity"],
                         "prediction_manifest_sha256": prediction_pin["sha256"], "recordings": []}
    require(methods["baseline"]["method_id"].strip() != methods["candidate"]["method_id"].strip(),
            "distinct method IDs required; identical implementation identities are allowed")
    pins = dependencies["roi_pins"]
    require(pins.get("author_revision") == panel.AUTHOR_REVISION
            and isinstance(pins.get("recordings"), dict)
            and set(pins["recordings"]) == set(panel.RECORDINGS), "complete source-pin roster required")
    paired = []
    for rid, depth in panel.RECORDINGS.items():
        # One source target is shared by both methods. Retain only this video's
        # targets and one prediction at a time; source/mask helpers use snapshots.
        body, identity = panel.authenticated_source(Path(source_root), rid, pins["recordings"])
        for key, value in identity.items():
            require(refs[rid].get(key) == value, rid + ": reference source identity mismatch")
        target = panel.decode_mat(body)
        cached = panel._load_masks(refs[rid], paths["reference"])
        require(legacy.np.array_equal(target, cached), rid + ": converted masks differ from source")
        require(refs[rid].get("roi_count") == len(target), rid + ": reference ROI count mismatch")
        del cached, body
        scores = {}
        for role in ("baseline", "candidate"):
            predicted = panel._load_masks(rows[role][rid], paths[role])
            scores[role] = panel.score_masks(target, predicted)
            methods[role]["recordings"].append({"recording_id": rid, "depth_um": depth, **scores[role]})
            del predicted
        paired.append({"recording_id": rid, "depth_um": depth,
                       "baseline_f1": scores["baseline"]["f1"],
                       "candidate_f1": scores["candidate"]["f1"],
                       "f1_delta": scores["candidate"]["f1"] - scores["baseline"]["f1"]})
        del target
    require(len(paired) == 10, "complete ten-video paired panel required")
    for method in methods.values():
        method["summary"] = panel.summarize(method["recordings"])
    delta = float(legacy.np.mean([row["f1_delta"] for row in paired]))
    require(math.isfinite(delta), "undefined paired macro difference")
    import scipy
    return {
        "schema": "deepcaimx-paired-segmentation-comparison/v1", "task_id": TASK_ID,
        "matching_policy": panel.POLICY_ID, "methods": methods, "paired_recordings": paired,
        "summary": {"video_count": 10, "macro_video_f1_delta": delta,
                    "difference_definition": "equal_mean_of_all_ten_candidate_minus_baseline_video_F1"},
        "input_pins": {role: snapshot[1] for role, snapshot in snapshots.items()},
        "source_pins": dependencies["source_pins"],
        "author_roi_revision": panel.AUTHOR_REVISION,
        "source_loading": "authenticated_captured_modules_with_only_source_panel_path_importer_replaced",
        "runtime": {"numpy": legacy.np.__version__, "scipy": scipy.__version__},
        "published_f1": {"mean": 0.847, "sd": 0.037, "video_count": 10,
                         "role": "reported_literature_value_not_a_native_rerun"},
        "scope": "complete_original_manual_ROI_segmentation_panel_only",
        "baseline_provenance": "operator_designated_not_verified_author_execution",
        "decision": "not_made", "scientific_improvement": "not_evaluated",
        "scientific_reproduction": "not_established",
        "uncertainty": {"interval": None, "test": None,
                        "status": "donor_clustered_procedure_and_effect_require_predeclaration"},
        "remaining_limits": [
            "Eight donors support ten videos; descriptive video SD is not independent-donor uncertainty.",
            "Source target identity does not authenticate either method's training, execution, checkpoint or baseline competence.",
            "Physical movie identity, crop/frame mapping and native assembly remain unresolved.",
            "Manual targets are public upstream; operator-side scoring does not establish historical blindness or protected execution.",
            "Trace accuracy and runtime are separate original endpoints required for broader denoise/detect/demix claims.",
            "Matching conflicts remain fail-closed; first-prediction tie handling is the retained prospective policy.",
            "Matched access/budgets, meaningful effects and scientific/readiness qualification remain unresolved.",
        ],
    }


def compare(reference_path, baseline_path, candidate_path, source_root, dependencies=None):
    """Complete comparison; injected dependencies are generated/control evidence."""
    injected = dependencies is not None
    deps = load_dependencies() if dependencies is None else dependencies
    result = _compare(reference_path, baseline_path, candidate_path, source_root, deps)
    result["reference_authentication"] = (
        "not_established_for_injected_dependencies" if injected
        else "original_manual_ROI_bytes_and_cache_verified")
    return result


def run_comparison(reference_path, baseline_path, candidate_path, source_root,
                   output_path=None, implementation_root=None):
    output = None if output_path is None else Path(output_path)
    require(output is None or (not output.exists() and not output.is_symlink()), "output already exists")
    deps = load_dependencies(implementation_root)
    result = _compare(reference_path, baseline_path, candidate_path, source_root, deps)
    result["reference_authentication"] = "original_manual_ROI_bytes_and_cache_verified"
    body = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode("utf8")
    require(len(body) <= MAX_REPORT_BYTES, "complete report exceeds byte limit")
    if output is not None:
        with output.open("xb") as stream:
            require(stream.write(body) == len(body), "short report write")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--source-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        run_comparison(args.reference, args.baseline, args.candidate, args.source_root, args.output)
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "paired segmentation rejected: " + type(exc).__name__ + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
