"""Local correctness controls; no benchmark suite or GitHub job executes here."""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("construction_gate", ROOT / "scripts/maintenance/construction_control_outcomes.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
ORIGINAL = (ROOT / "tests/maintenance/fixtures/benchmark-construction-before-consolidation.yml").read_text()
CANDIDATE = (ROOT / ".github/workflows/benchmark-construction.yml").read_text()
SHA = "a" * 40
GUARD = "if: " + "$" + "{{ !cancelled() && steps.checkout.outcome == 'success' && steps.setup.outcome == 'success' }}"


def successful_steps():
    return {name: {"outcome": "success", "conclusion": "success"}
            for name in (*gate.PREREQUISITES, *gate.CONTROL_STEPS)}


def evaluate(steps, **overrides):
    options = dict(source_sha=SHA, run_id="123", run_attempt="1", runtime=(3, 11, 18))
    options.update(overrides)
    raw = steps if isinstance(steps, str) else json.dumps(steps)
    return gate.evaluate(raw, **options)


def run_body(block):
    match = re.search(r"^        run: \|\n((?:          .*(?:\n|$)|\n)+)", block, re.M)
    if not match:
        raise AssertionError("missing exact run block")
    return match.group(1).rstrip()


def original_jobs(text):
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([a-z0-9-]+):\n", body, flags=re.M)
    return {parts[i]: parts[i+1] for i in range(1, len(parts), 2)
            if parts[i] != "source-preflight"}


def candidate_steps(text):
    parts = re.split(r"^      - name: (.+)\n", text, flags=re.M)
    return {parts[i]: parts[i+1] for i in range(1, len(parts), 2)}


def assert_equivalent(candidate):
    original = original_jobs(ORIGINAL)
    steps = candidate_steps(candidate)
    if tuple(original) != gate.CONTROL_IDS:
        raise AssertionError("logical roster changed")
    if candidate.split("\njobs:\n", 1)[0] != ORIGINAL.split("\njobs:\n", 1)[0]:
        raise AssertionError("workflow trigger, permission or concurrency changed")
    required = [
        "    uses: ./.github/workflows/source-maintenance-preflight.yml",
        "    needs: source-preflight",
        "    runs-on: ubuntu-24.04",
        "    timeout-minutes: 12",
        "          python-version: '3.11.18'",
        "        uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
        "        uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065",
        "          persist-credentials: false",
    ]
    if any(item not in candidate for item in required):
        raise AssertionError("runtime, source prerequisite or action pin changed")
    if candidate.count("uses: actions/checkout@") != 1 or candidate.count("uses: actions/setup-python@") != 1:
        raise AssertionError("setup was not consolidated exactly once")
    for index, (name, before) in enumerate(original.items(), 1):
        after = steps.get(name)
        if after is None or run_body(before) != run_body(after):
            raise AssertionError(f"original command missing or changed: {name}")
        if (f"        id: control_{index}" not in after or GUARD not in after
                or "        continue-on-error: true" not in after
                or "        shell: bash" not in after):
            raise AssertionError("individual outcome or prerequisite guard lost")
    final = steps["Require every original control to succeed"]
    if "        if: always()" not in final or "continue-on-error:" in final:
        raise AssertionError("aggregate gate can be skipped or suppressed")
    if ("construction_control_outcomes.py --receipt" not in final
            or "CONSTRUCTION_STEP_OUTCOMES:" not in final
            or "toJSON(steps)" not in final):
        raise AssertionError("raw outcomes are not passed to the gate")
    artifact = steps["Preserve original control outcomes"]
    if "        if: always()" not in artifact or "          if-no-files-found: error" not in artifact:
        raise AssertionError("missing receipt is not rejected")
    return True


class OutcomeControls(unittest.TestCase):
    def test_complete_success_requires_all_seven_records(self):
        result = evaluate(successful_steps())
        self.assertTrue(result["all_controls_succeeded"])
        self.assertEqual([x["logical_id"] for x in result["controls"]], list(gate.CONTROL_IDS))
        self.assertEqual(len(result["prerequisites"]), 2)
        self.assertFalse(result["scientific_qualification"])

    def test_each_continued_failure_is_rejected_and_preserved(self):
        for name in gate.CONTROL_STEPS:
            with self.subTest(step=name):
                steps = successful_steps()
                steps[name] = {"outcome": "failure", "conclusion": "success"}
                result = evaluate(steps)
                self.assertFalse(result["all_controls_succeeded"])
                row = next(x for x in result["controls"] if x["step_id"] == name)
                self.assertEqual(row["outcome"], "failure")
                self.assertEqual(row["conclusion"], "success")
                self.assertEqual(len(result["controls"]), 5)

    def test_missing_control_cannot_pass(self):
        for name in gate.CONTROL_STEPS:
            with self.subTest(step=name):
                steps = successful_steps()
                del steps[name]
                self.assertFalse(evaluate(steps)["all_controls_succeeded"])

    def test_non_success_outcomes_cannot_pass(self):
        for outcome in ("skipped", "cancelled", "timed_out", "neutral", "", None, True):
            with self.subTest(outcome=outcome):
                steps = successful_steps()
                steps["control_3"] = {"outcome": outcome, "conclusion": "success"}
                self.assertFalse(evaluate(steps)["all_controls_succeeded"])

    def test_prerequisite_failure_cannot_use_ambient_runtime(self):
        for name in gate.PREREQUISITES:
            for outcome in ("failure", "skipped", "cancelled"):
                with self.subTest(step=name, outcome=outcome):
                    steps = successful_steps()
                    steps[name] = {"outcome": outcome, "conclusion": "success"}
                    self.assertFalse(evaluate(steps)["all_controls_succeeded"])

    def test_missing_prerequisite_cannot_pass(self):
        for name in gate.PREREQUISITES:
            with self.subTest(step=name):
                steps = successful_steps()
                del steps[name]
                self.assertFalse(evaluate(steps)["all_controls_succeeded"])

    def test_invalid_json_and_duplicate_keys_cannot_mask_failure(self):
        for raw in ("{", "null", "[]", '{"control_1": {"outcome": NaN}}',
                    '{"control_1":{"outcome":"failure"},"control_1":{"outcome":"success"}}'):
            with self.subTest(raw=raw):
                result = evaluate(raw)
                self.assertFalse(result["all_controls_succeeded"])
                json.dumps(result, allow_nan=False)

    def test_oversized_context_is_rejected(self):
        result = evaluate(" " * (gate.MAX_INPUT_BYTES + 1))
        self.assertFalse(result["all_controls_succeeded"])
        self.assertTrue(any("byte limit" in x for x in result["errors"]))

    def test_overflowing_numbers_and_excessive_nesting_produce_failure_receipts(self):
        for raw in ('{"control_1":{"outcome":1e999}}', '[' * 2000 + '0' + ']' * 2000):
            with self.subTest(raw=raw[:40]):
                result = evaluate(raw)
                self.assertFalse(result["all_controls_succeeded"])
                json.dumps(result, allow_nan=False)

    def test_non_string_outcomes_are_sanitized_without_hiding_failure(self):
        for value in ({"large": "x" * 10000}, ["failure"], 123):
            with self.subTest(kind=type(value).__name__):
                steps = successful_steps()
                steps["control_1"] = {"outcome": value, "conclusion": value}
                result = evaluate(steps)
                self.assertFalse(result["all_controls_succeeded"])
                self.assertIsNone(result["controls"][0]["outcome"])
                self.assertLess(len(json.dumps(result, allow_nan=False)), 10000)

    def test_unknown_control_or_malformed_record_is_rejected(self):
        for entry in (None, [], "success"):
            with self.subTest(entry=entry):
                steps = successful_steps()
                steps["control_1"] = entry
                self.assertFalse(evaluate(steps)["all_controls_succeeded"])
        steps = successful_steps()
        steps["control_6"] = {"outcome": "success", "conclusion": "success"}
        self.assertFalse(evaluate(steps)["all_controls_succeeded"])

    def test_wrong_runtime_or_provenance_is_rejected(self):
        for override in ({"runtime": (3, 11, 6)}, {"source_sha": "wrong"},
                         {"run_id": "0"}, {"run_attempt": "-1"}, {"run_id": "1\n"}):
            with self.subTest(override=override):
                self.assertFalse(evaluate(successful_steps(), **override)["all_controls_succeeded"])

    def test_failed_conclusion_cannot_pass_on_success_outcome(self):
        steps = successful_steps()
        steps["control_5"]["conclusion"] = "failure"
        self.assertFalse(evaluate(steps)["all_controls_succeeded"])

    def test_main_failure_receipt_and_overwrite_refusal(self):
        steps = successful_steps()
        steps["control_1"] = {"outcome": "failure", "conclusion": "success"}
        env = {"CONSTRUCTION_STEP_OUTCOMES": json.dumps(steps), "GITHUB_SHA": SHA,
               "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "receipt.json"
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(gate.sys, "version_info", (3, 11, 18)), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(["--receipt", str(output)]), 1)
                before = output.read_bytes()
                self.assertEqual(len(json.loads(before)["controls"]), 5)
                with self.assertRaises(FileExistsError):
                    gate.main(["--receipt", str(output)])
                self.assertEqual(output.read_bytes(), before)

    def test_main_success_and_invalid_context_receipts(self):
        for raw, expected in ((json.dumps(successful_steps()), 0), ("{", 1)):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "receipt.json"
                env = {"CONSTRUCTION_STEP_OUTCOMES": raw, "GITHUB_SHA": SHA,
                       "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}
                with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(gate.sys, "version_info", (3, 11, 18)), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(gate.main(["--receipt", str(output)]), expected)
                self.assertEqual(json.loads(output.read_text())["all_controls_succeeded"], expected == 0)


class WorkflowEquivalenceControls(unittest.TestCase):
    def test_exact_original_commands_profiles_and_limits_are_preserved(self):
        self.assertTrue(assert_equivalent(CANDIDATE))

    def test_changed_command_and_removed_control_are_rejected(self):
        control_block = candidate_steps(CANDIDATE)[gate.CONTROL_IDS[2]]
        mutations = (CANDIDATE.replace("90s python", "45s python", 1),
                     CANDIDATE.replace(" -I -S -B ", " -B ", 1),
                     CANDIDATE.replace("      - name: " + gate.CONTROL_IDS[2] + "\n" + control_block, ""),
                     CANDIDATE.replace("python-version: '3.11.18'", "python-version: '3.12.8'"))
        for candidate in mutations:
            with self.subTest(candidate=candidate[:40]):
                with self.assertRaises(AssertionError):
                    assert_equivalent(candidate)

    def test_skippable_or_masked_gate_and_missing_prerequisite_guard_are_rejected(self):
        mutations = (
            CANDIDATE.replace("./.github/workflows/source-maintenance-preflight.yml", "./.github/workflows/other-preflight.yml"),
            CANDIDATE.replace(" && steps.setup.outcome == 'success'", "", 1),
            CANDIDATE.replace("        id: bundle_gate\n", "        id: bundle_gate\n        continue-on-error: true\n"),
            CANDIDATE.replace("        if: always()\n", "        if: success()\n", 1),
            CANDIDATE.replace("toJSON(steps)", "toJSON(steps.control_1.conclusion)"),
        )
        for candidate in mutations:
            with self.subTest(candidate=candidate[:40]):
                with self.assertRaises(AssertionError):
                    assert_equivalent(candidate)


if __name__ == "__main__":
    unittest.main(verbosity=2)
