"""Generated controls for the complete source-bootstrap reporting component.

The independent integer-index oracle exercises sampling and all 72 companions.
Publisher CSV / unchanged author-function parity is a separate admitted proof;
these generated controls never establish native or historical provenance.
"""
from __future__ import annotations

import copy
from contextlib import redirect_stderr
import io
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
IMPLEMENTATIONS = HERE.parents[1]
SPEC = importlib.util.spec_from_file_location(
    "deeprecon_bootstrap_companions_under_test", HERE.parent / "bootstrap_companions.py")
B = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(B)

SUBJECTS = tuple(f"sub{i:02d}" for i in range(1, 6))
TARGET_ORDER = SUBJECTS[1:] + SUBJECTS[:1]
PAIRS = tuple(itertools.permutations(SUBJECTS, 2))
ROIS = ("VC", "V1", "V2", "V3", "V4", "HVC")
METHODS = ("brain_loss", "content_loss")
AXES = ("pattern", "profile")
GROUPS = tuple(itertools.product(ROIS, METHODS, AXES))
STATISTICS = ("bootstrap_mean", "percentile_2_5", "percentile_97_5")
FIELDS = ("source", "target", "roi", "method", "axis")
DEPENDENCY_FILES = (
    "published-reference-v1/published_reference.py",
    "published-reference-continuous-v1/continuous.py",
    "initial-evaluator-v1/ncc_evaluator.py",
)
LATE_GROUP = ("HVC", "content_loss", "profile")
LATE_KEY = PAIRS[-1] + LATE_GROUP


def generated_reference():
    # Nonuniform dyadic values make direction/order/RNG substitutions observable.
    # Group offsets distinguish every ROI/method/axis without exceeding [-1,1].
    return {pair + group: (i * i + 7 * i - 190) / 2048 + g / 128
            for g, group in enumerate(GROUPS) for i, pair in enumerate(PAIRS)}


def generated_csv(values):
    rows = ["Source,Target,ROI,Method,pattern_mean,profile_mean"]
    for source, target in PAIRS:
        for roi, method in itertools.product(ROIS, METHODS):
            rows.append(",".join((source, target, roi, method,
                                 str(values[source, target, roi, method, "pattern"]),
                                 str(values[source, target, roi, method, "profile"]))))
    return ("\n".join(rows) + "\n").encode("utf-8")


def replay_from(values, reverse=False):
    rows = [dict(zip(FIELDS, key), mean_r=value,
                 eligible_count=50 if key[-1] == "pattern" else 17,
                 total_count=50 if key[-1] == "pattern" else 17,
                 undefined_count=0) for key, value in sorted(values.items())]
    if reverse:
        rows.reverse()
    return {"task_id": "PAPER-paper-method-029",
            "source_commit": "c264167c2b5a0fa71709a58ae5b50a042f6d7a79",
            "population": "public_deeprecon", "images": 50, "repeats": 24,
            "source_pairs": 20, "methods": list(METHODS), "rois": list(ROIS),
            "normalized": {"pair_rows": rows}}


def independent_schedule(*, source_order=SUBJECTS, target_order=TARGET_ORDER,
                         modern=False, direct_pairs=False):
    """Draw indices, separately from the production kernel's string choices.

    RNG is deliberately local. Each proposal consumes both indices even when
    self-pair rejection discards it; accepted pairs are sampled with replacement.
    """
    rng = np.random.default_rng(42) if modern else np.random.RandomState(42)
    if direct_pairs:
        return rng.randint(0, len(PAIRS), size=(1000, 20)), 0
    pair_indices = {pair: i for i, pair in enumerate(PAIRS)}
    rows, rejected = [], 0
    for _ in range(1000):
        accepted = []
        while len(accepted) < 20:
            a, b = rng.integers(0, 5, size=2) if modern else rng.randint(0, 5, size=2)
            source, target = source_order[int(a)], target_order[int(b)]
            if source == target:
                rejected += 1
                continue
            accepted.append(pair_indices[(source, target)])
        rows.append(accepted)
    return np.asarray(rows, dtype=np.int64), rejected


def independent_statistics(values, group, schedule):
    pair_values = np.asarray([values[pair + group] for pair in PAIRS], dtype=np.float64)
    replicates = np.mean(pair_values[schedule], axis=1)
    return {"bootstrap_mean": float(np.mean(replicates)),
            "percentile_2_5": float(np.percentile(replicates, 2.5, method="linear")),
            "percentile_97_5": float(np.percentile(replicates, 97.5, method="linear"))}


def companion_map(report):
    return {(row["roi"], row["method"], row["axis"], row["statistic"]): row
            for row in report["companions"]}


def late_row(replay):
    return next(row for row in replay["normalized"]["pair_rows"]
                if tuple(row[name] for name in FIELDS) == LATE_KEY)


class BootstrapCompanionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dependencies = B.load_dependencies()
        cls.canonical_reference = generated_reference()
        cls.reference = dict(reversed(list(cls.canonical_reference.items())))
        cls.reference_before = copy.deepcopy(cls.reference)
        cls.replay = replay_from(cls.canonical_reference, reverse=True)
        cls.replay_before = copy.deepcopy(cls.replay)
        cls.schedule, cls.rejected = independent_schedule()
        cls.expected = {group: independent_statistics(cls.reference, group, cls.schedule)
                        for group in GROUPS}
        cls.changed = dict(cls.canonical_reference)
        cls.changed[PAIRS[0] + LATE_GROUP] += 1 / 16
        cls.changed[PAIRS[-1] + LATE_GROUP] -= 1 / 16
        cls.rng_before = np.random.get_state()
        # Three complete calls, 120 group bootstraps total, shared by all checks.
        cls.report = B.derive_companions(cls.reference, dependencies=cls.dependencies)
        cls.identity = B.derive_companions(cls.canonical_reference, replay=cls.replay,
                                           dependencies=cls.dependencies)
        cls.cancelling = B.derive_companions(cls.reference, replay=replay_from(cls.changed),
                                             dependencies=cls.dependencies)
        cls.rng_after = np.random.get_state()

    def assert_refused_before_bootstrap(self, reference=None, replay=None):
        with mock.patch.object(self.dependencies["kernel"], "source_pair_bootstrap",
                               side_effect=AssertionError("bootstrap reached before full admission")):
            with self.assertRaises(ValueError):
                B.derive_companions(self.reference if reference is None else reference,
                                    replay=replay, dependencies=self.dependencies)

    def test_complete_480_inputs_24_groups_and_72_unique_companions(self):
        self.assertEqual(len(self.reference), 480)
        self.assertEqual(self.report["schema"], "deeprecon_figure2_bootstrap_companions/v1")
        self.assertEqual(self.report["pair_axis_values"], 480)
        self.assertEqual(self.report["group_count"], 24)
        self.assertEqual(self.report["companion_count"], 72)
        groups = self.report["groups"]
        self.assertEqual(len(groups), 24)
        self.assertEqual([(r["roi"], r["method"], r["axis"]) for r in groups], list(GROUPS))
        self.assertTrue(all(r["pairs"] == 20 for r in groups))
        keys = [tuple(r[k] for k in ("roi", "method", "axis", "statistic"))
                for r in self.report["companions"]]
        self.assertEqual(len(keys), 72)
        self.assertEqual(set(keys), {g + (s,) for g in GROUPS for s in STATISTICS})
        self.assertIsNone(self.report["pair_comparison"])

    def test_every_companion_matches_independent_index_sampler_and_linear_quantiles(self):
        actual = companion_map(self.report)
        for group in GROUPS:
            for statistic in STATISTICS:
                with self.subTest(group=group, statistic=statistic):
                    self.assertEqual(actual[group + (statistic,)]["reference_value"],
                                     self.expected[group][statistic])
        for row in self.report["groups"]:
            group = (row["roi"], row["method"], row["axis"])
            self.assertEqual(row["reference"], self.expected[group])

    def test_asymmetric_fixture_discriminates_rng_and_both_first_occurrence_orders(self):
        expected = self.expected[GROUPS[0]]
        variants = {"modern_generator": {"modern": True},
                    "wrong_target_order": {"target_order": SUBJECTS},
                    "wrong_source_order": {"source_order": tuple(reversed(SUBJECTS))},
                    "direct_pair_resampling": {"direct_pairs": True}}
        for label, kwargs in variants.items():
            with self.subTest(substitution=label):
                wrong, _ = independent_schedule(**kwargs)
                self.assertFalse(np.array_equal(wrong, self.schedule))
                self.assertNotEqual(independent_statistics(self.reference, GROUPS[0], wrong), expected)

    def test_replacement_self_rejection_and_bootstrap_mean_are_distinct(self):
        self.assertGreater(self.rejected, 0)
        self.assertEqual(self.schedule.shape, (1000, 20))
        self.assertTrue(any(len(set(row)) < 20 for row in self.schedule.tolist()))
        group = GROUPS[0]
        observed = float(np.mean([self.reference[p + group] for p in PAIRS]))
        self.assertNotEqual(self.expected[group]["bootstrap_mean"], observed)
        self.assertLess(self.expected[group]["percentile_2_5"],
                        self.expected[group]["percentile_97_5"])
        # A without-replacement draw of all 20 pairs would collapse every mean.
        without_replacement = np.tile(np.arange(20), (1000, 1))
        self.assertNotEqual(independent_statistics(self.reference, group, without_replacement),
                            self.expected[group])

    def test_identity_replay_has_480_and_72_exact_zero_differences(self):
        pairwise = self.identity["pair_comparison"]
        self.assertEqual(pairwise, self.dependencies["continuous"].compare_continuous(
            self.canonical_reference, self.replay))
        self.assertEqual(len(pairwise["rows"]), 480)
        self.assertEqual(len(self.identity["companions"]), 72)
        for row in pairwise["rows"]:
            self.assertEqual(row["signed_error"], 0.0)
            self.assertEqual(row["absolute_error"], 0.0)
        for row in self.identity["companions"]:
            self.assertEqual(row["reference_value"], row["replay_value"])
            self.assertEqual(row["signed_error"], 0.0)
            self.assertEqual(row["absolute_error"], 0.0)

    def test_cancelling_late_pair_changes_remain_visible_in_full_support(self):
        pairwise = self.cancelling["pair_comparison"]
        changed = [row for row in pairwise["rows"] if row["signed_error"] != 0]
        self.assertEqual(len(changed), 2)
        self.assertEqual({(r["roi"], r["method"], r["axis"]) for r in changed}, {LATE_GROUP})
        summary = next(r for r in pairwise["summaries"]
                       if (r["roi"], r["method"], r["axis"]) == LATE_GROUP)
        self.assertEqual(summary["mean_signed_error"], 0.0)
        self.assertEqual(summary["maximum_absolute_pair_error"], 1 / 16)
        expected_late = independent_statistics(self.changed, LATE_GROUP, self.schedule)
        self.assertNotEqual(expected_late, self.expected[LATE_GROUP])
        for key, row in companion_map(self.cancelling).items():
            expected = expected_late[key[-1]] if key[:3] == LATE_GROUP else self.expected[key[:3]][key[-1]]
            self.assertEqual(row["replay_value"], expected)
            difference = expected - row["reference_value"]
            self.assertEqual(row["signed_error"], difference)
            self.assertEqual(row["absolute_error"], abs(difference))

    def test_input_order_does_not_change_original_group_or_pair_correspondence(self):
        self.assertNotEqual(list(self.reference), list(self.canonical_reference))
        ref = companion_map(self.report)
        replayed = companion_map(self.identity)
        self.assertEqual({k: v["reference_value"] for k, v in ref.items()},
                         {k: v["reference_value"] for k, v in replayed.items()})
        self.assertEqual(self.reference, self.reference_before)
        self.assertEqual(self.replay, self.replay_before)

    def test_global_numpy_rng_is_not_changed(self):
        self.assertEqual(self.rng_before[0], self.rng_after[0])
        np.testing.assert_array_equal(self.rng_before[1], self.rng_after[1])
        self.assertEqual(self.rng_before[2:], self.rng_after[2:])

    def test_generated_arithmetic_cannot_promote_reference_or_scientific_status(self):
        for report in (self.report, self.identity, self.cancelling):
            self.assertEqual(report["decision"], "not_made")
            self.assertEqual(report["reference_authentication"], "not_established_by_pure_function")
            self.assertEqual(report["scientific_reproduction"],
                             "not_established_by_aggregate_reference_arithmetic")
            self.assertEqual(report["scientific_improvement"], "not_evaluated")
            for forbidden in ("paper_win", "sota", "native_execution_verified"):
                self.assertNotEqual(report.get(forbidden), True)

    def test_runtime_records_exact_source_recipe_and_distinct_reduction_claims(self):
        runtime = self.report["runtime"]
        self.assertEqual(runtime["numpy"], np.__version__)
        self.assertEqual(runtime["random_engine"], "numpy_legacy_RandomState")
        self.assertEqual(runtime["seed"], 42)
        self.assertEqual(runtime["replicates"], 1000)
        self.assertEqual(runtime["accepted_pairs_per_replicate"], 20)
        self.assertEqual(runtime["source_order"], list(SUBJECTS))
        self.assertEqual(runtime["target_order"], list(TARGET_ORDER))
        self.assertEqual(runtime["kernel_replicate_reduction"], "numpy.mean")
        self.assertEqual(runtime["author_replicate_reduction"], "pandas.Series.mean")
        self.assertEqual(runtime["percentile_rule"], "numpy.percentile_default_linear")
        self.assertEqual(self.report["historical_plot_runtime_identity"], "not_established")

    def test_caller_cannot_change_bootstrap_seed_or_replicate_count(self):
        for kwargs in ({"iterations": 99}, {"replicates": 99}, {"seed": 7}):
            with self.subTest(kwargs=kwargs), self.assertRaises(TypeError):
                B.derive_companions(self.reference, dependencies=self.dependencies, **kwargs)

    def test_missing_late_reference_member_and_group_are_refused_before_math(self):
        for removed in ({LATE_KEY}, {pair + LATE_GROUP for pair in PAIRS}):
            reference = {k: v for k, v in self.reference.items() if k not in removed}
            self.assert_refused_before_bootstrap(reference=reference)

    def test_extra_or_relabelled_reference_support_is_refused_before_math(self):
        invalid_keys = [("sub01", "sub01") + LATE_GROUP,
                        PAIRS[-1] + ("extra_roi", "content_loss", "profile"),
                        PAIRS[-1] + ("HVC", "extra_method", "profile"),
                        PAIRS[-1] + ("HVC", "content_loss", "extra_axis")]
        for key in invalid_keys:
            with self.subTest(key=key):
                reference = dict(self.reference)
                reference[key] = reference.pop(LATE_KEY)
                self.assert_refused_before_bootstrap(reference=reference)

    def test_invalid_late_normalized_values_are_not_dropped_or_clipped(self):
        for value in (None, True, False, float("nan"), float("inf"), -float("inf"), 1.01, -1.01):
            with self.subTest(value=value):
                reference = dict(self.reference)
                reference[LATE_KEY] = value
                self.assert_refused_before_bootstrap(reference=reference)
                replay = copy.deepcopy(self.replay)
                late_row(replay)["mean_r"] = value
                self.assert_refused_before_bootstrap(replay=replay)

    def test_replay_cannot_omit_duplicate_or_replace_the_late_member(self):
        for mode in ("missing", "duplicate", "self_pair", "wrong_axis"):
            with self.subTest(mode=mode):
                replay = copy.deepcopy(self.replay)
                rows = replay["normalized"]["pair_rows"]
                row = late_row(replay)
                if mode == "missing":
                    rows.remove(row)
                elif mode == "duplicate":
                    replacement = copy.deepcopy(next(r for r in rows if r is not row))
                    rows[rows.index(row)] = replacement
                elif mode == "self_pair":
                    row["target"] = row["source"]
                else:
                    row["axis"] = "wrong_axis"
                self.assert_refused_before_bootstrap(replay=replay)

    def test_empty_or_undefined_late_feature_support_is_not_omitted(self):
        changes = ({"eligible_count": 0}, {"undefined_count": 1},
                   {"eligible_count": 18, "total_count": 17},
                   {"eligible_count": 1, "total_count": 1},
                   {"eligible_count": True}, {"total_count": None})
        for fields in changes:
            with self.subTest(fields=fields):
                replay = copy.deepcopy(self.replay)
                late_row(replay).update(fields)
                self.assert_refused_before_bootstrap(replay=replay)
        replay = copy.deepcopy(self.replay)
        pattern = next(r for r in replay["normalized"]["pair_rows"] if r["axis"] == "pattern")
        pattern.update(total_count=49, eligible_count=49)
        self.assert_refused_before_bootstrap(replay=replay)

    def test_replay_provenance_and_population_declarations_are_required(self):
        changes = {"task_id": "wrong-task", "source_commit": "0" * 40,
                   "population": "generated_control", "images": 49, "repeats": 23,
                   "source_pairs": 19, "methods": list(reversed(METHODS)),
                   "rois": list(reversed(ROIS))}
        for field, value in changes.items():
            with self.subTest(field=field):
                replay = copy.deepcopy(self.replay)
                replay[field] = value
                self.assert_refused_before_bootstrap(replay=replay)

    def test_summary_only_replay_cannot_replace_the_480_pair_values(self):
        replay = copy.deepcopy(self.replay)
        replay["normalized"] = {"companions": copy.deepcopy(self.identity["companions"])}
        self.assert_refused_before_bootstrap(replay=replay)


class DependencyAndBoundaryTests(unittest.TestCase):
    def copy_dependencies(self, root):
        for relative in DEPENDENCY_FILES:
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((IMPLEMENTATIONS / relative).read_bytes())

    def test_all_three_exact_dependency_bodies_load_from_relocated_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.copy_dependencies(root)
            dependencies = B.load_dependencies(implementation_root=root)
            self.assertEqual(set(dependencies), {"reference", "continuous", "kernel", "source_pins"})
            self.assertEqual(len(dependencies["source_pins"]), 3)
            self.assertEqual(dependencies["reference"].SOURCE_BYTES, 15637)
            self.assertTrue(callable(dependencies["continuous"].compare_continuous))
            self.assertTrue(callable(dependencies["kernel"].source_pair_bootstrap))

    def test_tampering_each_dependency_body_is_refused(self):
        for relative in DEPENDENCY_FILES:
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                self.copy_dependencies(root)
                path = root / relative
                path.write_bytes(path.read_bytes() + b"\n# tampered dependency\n")
                with mock.patch.object(B, "_module", side_effect=AssertionError(
                        "dependency code executed before the entire closure authenticated")):
                    with self.assertRaises(ValueError):
                        B.load_dependencies(implementation_root=root)

    def test_unavailable_dependency_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises((ValueError, OSError)):
                B.load_dependencies(implementation_root=Path(temporary))

    def test_unauthenticated_source_csv_cannot_produce_an_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, output = root / "generated-not-publisher.csv", root / "report.json"
            source.write_bytes(b"Source,Target,ROI,Method,pattern_mean,profile_mean\n")
            with mock.patch.object(B, "load_dependencies", side_effect=AssertionError(
                    "kernel closure loaded before publisher bytes authenticated")):
                with self.assertRaises(ValueError):
                    B.run_reference(source, output_path=output)
            self.assertFalse(output.exists())

    def test_existing_output_is_never_replaced_even_on_failed_admission(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, output = root / "invalid.csv", root / "report.json"
            source.write_bytes(b"not the publisher source")
            output.write_bytes(b"retained prior report\n")
            with self.assertRaises((ValueError, OSError)):
                B.run_reference(source, output_path=output)
            self.assertEqual(output.read_bytes(), b"retained prior report\n")


    def test_strict_replay_json_fails_before_dependencies_or_output(self):
        # Replace only the publisher-byte admission constants to reach this I/O
        # boundary with generated bytes. The unpatched refusal test above and
        # the separately admitted authentic-CSV proof cover real authentication.
        source_body = generated_csv(generated_reference())
        invalid = (b'{"x":1,"x":2}', b'{"outer":{"x":1,"x":2}}',
                   b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}',
                   b'{"x":1e999}', b'{"x":-1e999}', b'{"unfinished":')
        for replay_body in invalid:
            with self.subTest(payload=replay_body), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source, replay, output = root / "generated.csv", root / "replay.json", root / "out.json"
                source.write_bytes(source_body)
                replay.write_bytes(replay_body)
                with mock.patch.object(B, "SOURCE_BYTES", len(source_body)), \
                        mock.patch.object(B, "SOURCE_SHA256", hashlib.sha256(source_body).hexdigest()), \
                        mock.patch.object(B, "load_dependencies", side_effect=AssertionError(
                            "kernel closure loaded before replay JSON admission")):
                    with self.assertRaises(ValueError):
                        B.run_reference(source, replay, output)
                self.assertFalse(output.exists())

    def test_captured_inputs_are_parsed_without_reopening_mutated_paths(self):
        values = generated_reference()
        source_body = generated_csv(values)
        replay_value = replay_from(values)
        replay_body = json.dumps(replay_value).encode()
        dependencies = B.load_dependencies()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, replay, output = root / "generated.csv", root / "replay.json", root / "out.json"
            source.write_bytes(source_body)
            replay.write_bytes(replay_body)

            def after_capture(_root):
                source.write_bytes(b"changed after capture")
                replay.write_bytes(b"changed after capture")
                return dependencies

            def admitted_snapshot(reference, actual, deps):
                self.assertFalse(output.exists())
                self.assertEqual(reference, values)
                self.assertEqual(actual, replay_value)
                self.assertIs(deps, dependencies)
                # This is an I/O ordering control, never a numerical parity test.
                return {"schema": "generated_io_control_not_a_scientific_report"}

            with mock.patch.object(B, "SOURCE_BYTES", len(source_body)), \
                    mock.patch.object(B, "SOURCE_SHA256", hashlib.sha256(source_body).hexdigest()), \
                    mock.patch.object(B, "load_dependencies", side_effect=after_capture), \
                    mock.patch.object(B, "derive_companions", side_effect=admitted_snapshot):
                report = B.run_reference(source, replay, output)
            self.assertEqual(report["input_pins"]["publisher_csv"],
                             {"bytes": len(source_body), "sha256": hashlib.sha256(source_body).hexdigest()})
            self.assertEqual(report["input_pins"]["replay"],
                             {"bytes": len(replay_body), "sha256": hashlib.sha256(replay_body).hexdigest()})
            self.assertEqual(json.loads(output.read_bytes()), report)

    def test_late_invalid_replay_cannot_publish_a_partial_report(self):
        values = generated_reference()
        source_body = generated_csv(values)
        replay = replay_from(values)
        late_row(replay)["undefined_count"] = 1
        dependencies = B.load_dependencies()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, packet, output = root / "generated.csv", root / "replay.json", root / "out.json"
            source.write_bytes(source_body)
            packet.write_text(json.dumps(replay))
            with mock.patch.object(B, "SOURCE_BYTES", len(source_body)), \
                    mock.patch.object(B, "SOURCE_SHA256", hashlib.sha256(source_body).hexdigest()), \
                    mock.patch.object(B, "load_dependencies", return_value=dependencies), \
                    mock.patch.object(dependencies["kernel"], "source_pair_bootstrap",
                                      side_effect=AssertionError("late invalid replay reached bootstrap")):
                with self.assertRaises(ValueError):
                    B.run_reference(source, packet, output)
            self.assertFalse(output.exists())

    def test_serialization_and_size_refusal_leave_no_output(self):
        source_body = generated_csv(generated_reference())
        dependencies = B.load_dependencies()
        cases = (({"generated": float("nan")}, 1024 * 1024),
                 ({"generated": "larger than one byte"}, 1))
        for result, maximum in cases:
            with self.subTest(result=result), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source, output = root / "generated.csv", root / "out.json"
                source.write_bytes(source_body)
                with mock.patch.object(B, "SOURCE_BYTES", len(source_body)), \
                        mock.patch.object(B, "SOURCE_SHA256", hashlib.sha256(source_body).hexdigest()), \
                        mock.patch.object(B, "load_dependencies", return_value=dependencies), \
                        mock.patch.object(B, "derive_companions", return_value=result), \
                        mock.patch.object(B, "MAX_REPORT_BYTES", maximum):
                    with self.assertRaises(ValueError):
                        B.run_reference(source, output_path=output)
                self.assertFalse(output.exists())

    def test_cli_rejects_bad_source_and_caller_bootstrap_options_without_child_processes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, output = root / "invalid.csv", root / "out.json"
            source.write_bytes(b"not publisher bytes")
            base = ["--source-csv", str(source), "--output", str(output)]
            for extra in ([], ["--iterations", "10"], ["--seed", "7"]):
                with self.subTest(extra=extra), redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as caught:
                        B.main(base + extra)
                    self.assertEqual(caught.exception.code, 2)
                self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
