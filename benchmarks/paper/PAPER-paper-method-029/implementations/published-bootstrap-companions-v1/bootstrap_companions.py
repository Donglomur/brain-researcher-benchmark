"""Complete Figure 2 source-bootstrap companions; descriptive arithmetic only.

The publication reader, continuous pair diagnostics and corrected bootstrap
kernel are captured and authenticated before any of their code is executed.
Neither aggregate agreement nor these pair-bootstrap bars qualifies native
reproduction, independent-subject inference or improvement.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import itertools
import json
import math
from pathlib import Path
import types

HERE = Path(__file__).resolve().parent
TASK_ID = "PAPER-paper-method-029"
STATISTICS = ("bootstrap_mean", "percentile_2_5", "percentile_97_5")
SOURCE_BYTES = 15637
SOURCE_SHA256 = "f6beffbcad700f3e24208016daabe18d802805404f32a0585e2f9333fd4968fb"
MAX_REPLAY_BYTES = 64 * 1024 * 1024
MAX_REPORT_BYTES = 1024 * 1024
DEPENDENCIES = {
    "reference": ("published-reference-v1/published_reference.py", 12446,
                  "3e4d5d23fbd740999f60b8deaaa9689db72bc3821f07259639716b70d60263f8"),
    "continuous": ("published-reference-continuous-v1/continuous.py", 6327,
                   "15e8a3a07ca7a26c925fda201aa5a1803c52646ccb19adf71066657ab66fd8aa"),
    "kernel": ("initial-evaluator-v1/ncc_evaluator.py", 22288,
               "94555aa2dc263dbbd2887ec242a133d9cea437be606b71b4c24c4fb867617b6b"),
}


class CompanionError(ValueError):
    """Incomplete, unbound or undefined input cannot produce a complete report."""


def require(value, message):
    if not value:
        raise CompanionError(message)


def _pin(body):
    return {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def _read(path, limit):
    with Path(path).open("rb") as stream:
        body = stream.read(limit + 1)
    require(len(body) <= limit, "input exceeds byte bound")
    return body


def _module(name, body, path, reference=None):
    tree = ast.parse(body, filename=str(path))
    if reference is not None:
        # Replace only the pinned top-level path loader with the already captured
        # reader. Every numerical/validation function body remains unchanged.
        matches = [n for n in tree.body if isinstance(n, ast.Assign)
                   and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                   and n.targets[0].id == "reference_api"]
        require(len(matches) == 1, "continuous dependency loader shape changed")
        node = matches[0]
        require(isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "_load_predecessor"
                and not node.value.args and not node.value.keywords,
                "continuous dependency loader shape changed")
        tree.body.remove(node)
    module = types.ModuleType("paper029_captured_" + name)
    module.__file__ = str(path)
    if reference is not None:
        module.reference_api = reference
    exec(compile(tree, str(path), "exec"), module.__dict__)
    return module


def load_dependencies(implementation_root=None):
    """Authenticate the entire three-file closure before executing captured bytes."""
    root = Path(implementation_root) if implementation_root is not None else HERE.parent
    captured, pins = {}, {}
    for name, (relative, size, digest) in DEPENDENCIES.items():
        path = root / relative
        body = _read(path, size)
        require(_pin(body) == {"bytes": size, "sha256": digest},
                "dependency byte identity mismatch: " + name)
        captured[name] = (body, path)
        pins[name] = {"path_relative_to_implementations": relative, **_pin(body)}
    reference = _module("reference", *captured["reference"])
    continuous = _module("continuous", *captured["continuous"], reference=reference)
    kernel = _module("kernel", *captured["kernel"])
    require(reference.SUBJECTS == kernel.SUBJECTS
            and reference.ROIS == kernel.ROIS and reference.METHODS == kernel.METHODS,
            "dependency population constants differ")
    return {"reference": reference, "continuous": continuous,
            "kernel": kernel, "source_pins": pins}


def _validate_reference(reference, api):
    require(isinstance(reference, dict) and set(reference) == api.EXPECTED_KEYS,
            "complete 480-value reference panel required")
    for value in reference.values():
        require(type(value) in (int, float), "numeric reference value required")
        api.finite_correlation(value, "reference pair mean")
    return {key: float(value) for key, value in reference.items()}


def _statistics(values, roi, method, axis, api, kernel):
    pairs = {(source, target): values[(source, target, roi, method, axis)]
             for source, target in itertools.permutations(api.SUBJECTS, 2)}
    result = kernel.source_pair_bootstrap(pairs, iterations=1000)
    require(result["replicates"] == 1000 and result["seed"] == 42
            and result["unit"] == "accepted_nonself_pair_draw_not_independent_subject",
            "bootstrap recipe changed")
    require(all(type(result[key]) is float and math.isfinite(result[key])
                for key in STATISTICS), "undefined bootstrap companion")
    return {key: result[key] for key in STATISTICS}


def derive_companions(reference, replay=None, dependencies=None):
    """Report all companions from admitted pair values, without source attestation.

    This pure-data route is suitable for generated controls. Only run_reference
    authenticates a publisher byte snapshot. Optional replay is the complete
    existing normalized panel, never a supplied 72-summary replacement.
    """
    deps = dependencies if dependencies is not None else load_dependencies()
    api, continuous, kernel = (deps[k] for k in ("reference", "continuous", "kernel"))
    published = _validate_reference(reference, api)
    actual = None if replay is None else api.replay_values(replay)
    # Admit every pair before any bootstrap arithmetic. Keep the existing full
    # discrepancy report so cancelling errors cannot disappear in 72 summaries.
    pair_comparison = None if replay is None else continuous.compare_continuous(published, replay)
    groups, companions = [], []
    for roi, method, axis in itertools.product(api.ROIS, api.METHODS, api.AXES):
        expected = _statistics(published, roi, method, axis, api, kernel)
        observed = None if actual is None else _statistics(actual, roi, method, axis, api, kernel)
        group = {"roi": roi, "method": method, "axis": axis, "pairs": 20,
                 "reference": expected}
        if observed is not None:
            group["replay"] = observed
        groups.append(group)
        for statistic in STATISTICS:
            row = {"roi": roi, "method": method, "axis": axis,
                   "statistic": statistic, "reference_value": expected[statistic]}
            if observed is not None:
                delta = observed[statistic] - expected[statistic]
                row.update(replay_value=observed[statistic], signed_error=delta,
                           absolute_error=abs(delta))
            companions.append(row)
    require(len(groups) == 24 and len(companions) == 72, "incomplete companion panel")
    return {
        "schema": "deeprecon_figure2_bootstrap_companions/v1", "task_id": TASK_ID,
        "pair_axis_values": 480, "group_count": 24, "companion_count": 72,
        "groups": groups, "companions": companions, "pair_comparison": pair_comparison,
        "reference_authentication": "not_established_by_pure_function",
        "reference_scope": "source_algorithm_derived_from_exposed_published_pair_means",
        "source_pins": deps["source_pins"],
        "source_loading": "authenticated_snapshots_with_only_continuous_path_loader_replaced",
        "runtime": {"numpy": kernel.np.__version__, "random_engine": "numpy_legacy_RandomState",
                    "seed": 42, "replicates": 1000, "accepted_pairs_per_replicate": 20,
                    "source_order": list(api.SUBJECTS),
                    "target_order": ["sub02", "sub03", "sub04", "sub05", "sub01"],
                    "kernel_replicate_reduction": "numpy.mean",
                    "author_replicate_reduction": "pandas.Series.mean",
                    "percentile_rule": "numpy.percentile_default_linear"},
        "decision": "not_made",
        "scientific_reproduction": "not_established_by_aggregate_reference_arithmetic",
        "scientific_improvement": "not_evaluated",
        "historical_plot_runtime_identity": "not_established",
        "native_replay_provenance": "not_authenticated_by_result_declarations",
        "source_function_parity": "requires_separately_recorded_selected_runtime_evidence",
        "limits": [
            "All 480 pair values and 72 companions are mandatory; no cross-endpoint win scalar is computed.",
            "Twenty directed pairs share five people; these source bootstrap bars are descriptive, not independent-subject improvement inference.",
            "Published aggregates cannot authenticate original fMRI, ceilings, masks, normalization, converter fitting or submitted computation.",
            "The current kernel and author per-replicate reductions require explicit selected-runtime parity; seed equality alone is insufficient.",
            "Derived references do not establish historical author execution or replace unresolved historical numeric targets automatically.",
            "Matched paper+data and paper+data+author-code access, budgets, protected evaluation, meaningful effect and valid uncertainty remain unresolved.",
        ],
    }


def _strict_json(body):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "duplicate JSON key")
            result[key] = value
        return result
    def invalid(value):
        raise CompanionError("nonfinite JSON value")
    def number(value):
        result = float(value)
        require(math.isfinite(result), "nonfinite JSON value")
        return result
    return json.loads(body, object_pairs_hook=pairs, parse_constant=invalid, parse_float=number)


def run_reference(source_csv, replay_path=None, output_path=None, implementation_root=None):
    """Capture/authenticate inputs and publish only a complete serialized report."""
    output = None if output_path is None else Path(output_path)
    require(output is None or (not output.exists() and not output.is_symlink()),
            "output already exists")
    source_body = _read(source_csv, 65536)
    require(_pin(source_body) == {"bytes": SOURCE_BYTES, "sha256": SOURCE_SHA256},
            "publisher CSV byte identity mismatch")
    replay_body = None if replay_path is None else _read(replay_path, MAX_REPLAY_BYTES)
    replay = None if replay_body is None else _strict_json(replay_body)
    deps = load_dependencies(implementation_root)
    reference = deps["reference"].parse_source_csv(source_body)
    result = derive_companions(reference, replay, deps)
    result["reference_authentication"] = "publisher_byte_identity_verified"
    result["input_pins"] = {"publisher_csv": _pin(source_body)}
    if replay_body is not None:
        result["input_pins"]["replay"] = _pin(replay_body)
    body = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode("utf-8")
    require(len(body) <= MAX_REPORT_BYTES, "report exceeds byte bound")
    if output is not None:
        with output.open("xb") as stream:
            require(stream.write(body) == len(body), "short report write")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source-csv", required=True)
    parser.add_argument("--replay")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        run_reference(args.source_csv, args.replay, args.output)
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "bootstrap companion report rejected: " + type(exc).__name__ + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
