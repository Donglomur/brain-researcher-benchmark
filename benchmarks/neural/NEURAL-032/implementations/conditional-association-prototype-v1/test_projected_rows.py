"""Independent generated controls for an unqualified projected-row component.

Expected identities/support/eligibility are hand constructed. Numeric display
oracles use struct and Fraction, never the builder or sibling numerical engine.
This module does not authenticate data or qualify a participant benchmark.
"""
import copy
from fractions import Fraction
import math
import struct
import unittest
from unittest.mock import patch

from n032_exact_prototype.projected_rows import prepare_rows


NUMERIC_FIELDS = (
    "baseline_volume", "followup_volume", "coincident", "event_rate",
    "movement_amplitude", "local",
)
PREDICATES = ("lifecycle", "baseline", "followup", "local", "movement")
ZERO_TRANSFORMS = {
    "baseline_log_bits": "0000000000000000",
    "followup_log_bits": "0000000000000000",
    "response_bits": "0000000000000000",
}
NO_TRANSFORMS = {key: None for key in ZERO_TRANSFORMS}


def bits(value):
    return None if value is None else struct.pack(">d", value).hex()


def canonical_bits(value):
    return "0000000000000000" if value == 0 else bits(value)


def member(index=0, mouse="alpha", compartment="basal", count=1):
    return {
        "member_index0": index, "mouse_id": mouse, "compartment": compartment,
        "n_rows": count, "source_member": f"generated-member-{index}",
    }


def row(descriptor=None, position=0, **changes):
    descriptor = member() if descriptor is None else descriptor
    index = descriptor["member_index0"]
    result = {
        "row_id": f"m{index:02d}r{position:04d}",
        "mouse_id": descriptor["mouse_id"],
        "compartment": descriptor["compartment"],
        "member_index0": index, "source_row0": position,
        "baseline_flag": {"kind": "list", "value": []},
        "followup_flag": {"kind": "str", "value": ""},
        "baseline_volume": 1.0, "followup_volume": 1.0,
        "coincident": None, "event_rate": -2.0,
        "movement_amplitude": -3.0, "local": 4.0,
        "movement_spine": False,
    }
    result.update(changes)
    return result


def population():
    members = [
        member(0, "empty", "apical", 0),
        member(1, "alpha", "basal", 2),
        member(2, "beta", "apical", 1),
        member(3, "alpha", "apical", 1),
    ]
    rows = [row(m, index) for m in members for index in range(m["n_rows"])]
    return rows, members


def all_true():
    return {name: True for name in PREDICATES}


class ProjectedRowsControls(unittest.TestCase):
    def test_known_population_complete_outputs_and_deep_copies(self):
        rows, members = population()
        originals = copy.deepcopy((rows, members))
        result = prepare_rows(rows, members)
        self.assertEqual(set(result), {
            "scope", "recipe", "members", "mouse_order",
            "rows", "engine_rows", "support",
        })
        self.assertEqual(result["scope"], "unqualified_operator_component")
        self.assertEqual(
            result["recipe"], "projected-binary64-log-then-exact-subtract-rn64-v1"
        )
        self.assertEqual(result["members"], members)
        self.assertEqual(result["mouse_order"], ["empty", "alpha", "beta"])
        ids = ["m01r0000", "m01r0001", "m02r0000", "m03r0000"]
        self.assertEqual(result["support"], {
            "total_rows": 4, "eligible_ids": ids, "excluded_ids": [],
            "by_mouse": {
                "empty": {"total": 0, "eligible": 0, "basal": 0, "apical": 0},
                "alpha": {"total": 3, "eligible": 3, "basal": 2, "apical": 1},
                "beta": {"total": 1, "eligible": 1, "basal": 0, "apical": 1},
            },
            "overlap_mice": ["alpha"],
        })
        self.assertEqual(len(result["rows"]), 4)
        expected_engine = []
        for observed, original in zip(result["rows"], rows):
            self.assertEqual(set(observed), {
                "observation", "numeric_bits", "predicates",
                "failed_predicates", "disposition", "transforms",
            })
            self.assertEqual(observed["observation"], original)
            self.assertEqual(observed["numeric_bits"], {
                "baseline_volume": "3ff0000000000000",
                "followup_volume": "3ff0000000000000",
                "coincident": None, "event_rate": "c000000000000000",
                "movement_amplitude": "c008000000000000",
                "local": "4010000000000000",
            })
            self.assertEqual(observed["predicates"], all_true())
            self.assertEqual(observed["failed_predicates"], [])
            self.assertEqual(observed["disposition"], "eligible")
            self.assertEqual(observed["transforms"], ZERO_TRANSFORMS)
            expected_engine.append({
                "row_id": original["row_id"], "mouse_id": original["mouse_id"],
                "compartment": original["compartment"],
                "baseline_log_bits": "0000000000000000",
                "movement_bits": "c008000000000000",
                "local_bits": "4010000000000000",
                "response_bits": "0000000000000000",
            })
        self.assertEqual(result["engine_rows"], expected_engine)
        self.assertEqual((rows, members), originals)

        # Mutation checks cover nested flags, not only top-level dict identity.
        rows[0]["baseline_flag"]["value"].append("New Spine")
        members[0]["mouse_id"] = "changed-input"
        self.assertEqual(result["rows"][0]["observation"]["baseline_flag"]["value"], [])
        self.assertEqual(result["members"][0]["mouse_id"], "empty")
        result["rows"][1]["observation"]["baseline_flag"]["value"].append("Absent")
        result["members"][1]["source_member"] = "changed-output"
        self.assertEqual(rows[1]["baseline_flag"]["value"], [])
        self.assertEqual(members[1]["source_member"], "generated-member-1")

    def test_identity_preserving_reorder_and_eligible_overlap(self):
        rows, members = population()
        # Alpha's apical row is excluded: raw compartment overlap is insufficient.
        rows[-1]["local"] = None
        result = prepare_rows(list(reversed(rows)), [members[i] for i in (3, 1, 0, 2)])
        self.assertEqual([m["member_index0"] for m in result["members"]], [0, 1, 2, 3])
        self.assertEqual(result["mouse_order"], ["empty", "alpha", "beta"])
        self.assertEqual(
            [entry["observation"]["row_id"] for entry in result["rows"]],
            ["m01r0000", "m01r0001", "m02r0000", "m03r0000"],
        )
        self.assertEqual(result["support"], {
            "total_rows": 4,
            "eligible_ids": ["m01r0000", "m01r0001", "m02r0000"],
            "excluded_ids": ["m03r0000"],
            "by_mouse": {
                "empty": {"total": 0, "eligible": 0, "basal": 0, "apical": 0},
                "alpha": {"total": 3, "eligible": 2, "basal": 2, "apical": 0},
                "beta": {"total": 1, "eligible": 1, "basal": 0, "apical": 1},
            },
            "overlap_mice": [],
        })
        self.assertEqual(result, prepare_rows(rows, members))

    def test_lifecycle_membership_at_both_visits_and_representation(self):
        labels = ("New Spine", "Eliminated Spine", "Absent", "Shaft Spine")
        for visit in ("baseline_flag", "followup_flag"):
            for label in labels:
                for kind in ("str", "list", "tuple"):
                    with self.subTest(visit=visit, label=label, kind=kind):
                        value = label if kind == "str" else [label]
                        result = prepare_rows([row(**{visit: {"kind": kind, "value": value}})], [member()])
                        entry = result["rows"][0]
                        self.assertEqual(entry["disposition"], "lifecycle")
                        self.assertEqual(entry["failed_predicates"], ["lifecycle"])
                        self.assertEqual(entry["predicates"], dict(all_true(), lifecycle=False))
                        self.assertEqual(result["engine_rows"], [])
                        self.assertEqual(entry["transforms"], ZERO_TRANSFORMS)
            for kind, value, eligible in (
                ("str", "not New Spine", False),
                ("list", ["not New Spine"], True),
                ("tuple", ["not New Spine"], True),
                ("str", "new spine", True),
                ("list", [], True),
                ("tuple", [], True),
                ("str", "", True),
            ):
                with self.subTest(visit=visit, kind=kind, value=value):
                    result = prepare_rows([row(**{visit: {"kind": kind, "value": value}})], [member()])
                    self.assertEqual(result["rows"][0]["predicates"]["lifecycle"], eligible)
                    self.assertEqual(len(result["engine_rows"]), int(eligible))

    def test_all_failed_predicates_and_disposition_priority_are_retained(self):
        cases = [
            (
                dict(baseline_flag={"kind": "str", "value": "Absent"},
                     baseline_volume=None, followup_volume=0.0,
                     local=None, movement_amplitude=None),
                list(PREDICATES),
            ),
            (dict(baseline_volume=-1.0, followup_volume=None,
                  local=None, movement_amplitude=None), list(PREDICATES[1:])),
            (dict(followup_volume=-0.0, local=None, movement_amplitude=None),
             ["followup", "local", "movement"]),
            (dict(local=None, movement_amplitude=None), ["local", "movement"]),
            (dict(movement_amplitude=None), ["movement"]),
        ]
        descriptor = member(count=len(cases))
        rows = [row(descriptor, index, **changes) for index, (changes, _) in enumerate(cases)]
        result = prepare_rows(rows, [descriptor])
        for entry, (_, failed) in zip(result["rows"], cases):
            self.assertEqual(entry["failed_predicates"], failed)
            self.assertEqual(entry["disposition"], failed[0])
            self.assertEqual(entry["predicates"], {key: key not in failed for key in PREDICATES})
        self.assertEqual(result["engine_rows"], [])
        self.assertEqual(result["support"]["excluded_ids"], [r["row_id"] for r in rows])
        self.assertEqual(result["support"]["by_mouse"]["alpha"], {
            "total": 5, "eligible": 0, "basal": 0, "apical": 0,
        })

    def test_signed_predictors_and_ignored_values_do_not_select_support(self):
        descriptor = member(count=3)
        rows = [
            row(descriptor, 0, local=-8.0, movement_amplitude=-0.25,
                coincident=None, event_rate=None, movement_spine=False),
            row(descriptor, 1, local=0.0, movement_amplitude=0.0,
                coincident=-1e300, event_rate=1e300, movement_spine=True),
            row(descriptor, 2, local=1e300, movement_amplitude=-1e300,
                coincident=0.0, event_rate=-0.0, movement_spine=False),
        ]
        result = prepare_rows(rows, [descriptor])
        self.assertEqual(result["support"]["eligible_ids"], ["m00r0000", "m00r0001", "m00r0002"])
        self.assertEqual(result["support"]["excluded_ids"], [])
        for original, entry, engine in zip(rows, result["rows"], result["engine_rows"]):
            self.assertEqual(entry["observation"], original)
            self.assertEqual(entry["predicates"], all_true())
            self.assertEqual(engine["local_bits"], bits(original["local"]))
            self.assertEqual(engine["movement_bits"], bits(original["movement_amplitude"]))

    def test_original_negative_zero_and_canonical_transformed_zero(self):
        source = row(local=-0.0, movement_amplitude=-0.0, coincident=-0.0, event_rate=0.0)
        result = prepare_rows([source], [member()])
        entry = result["rows"][0]
        for field in ("local", "movement_amplitude", "coincident"):
            self.assertEqual(entry["numeric_bits"][field], "8000000000000000")
            self.assertEqual(bits(entry["observation"][field]), "8000000000000000")
        self.assertEqual(entry["numeric_bits"]["event_rate"], "0000000000000000")
        self.assertEqual(entry["transforms"], ZERO_TRANSFORMS)
        self.assertEqual(result["engine_rows"][0]["local_bits"], "8000000000000000")
        self.assertEqual(result["engine_rows"][0]["movement_bits"], "8000000000000000")
        self.assertEqual(result["engine_rows"][0]["response_bits"], "0000000000000000")

    def test_invalid_volume_support_keeps_rows_without_log_calls(self):
        cases = [(None, 1.0), (0.0, 1.0), (-0.0, 1.0), (-2.0, 1.0),
                 (1.0, None), (1.0, 0.0), (1.0, -2.0)]
        descriptor = member(count=len(cases))
        rows = [row(descriptor, index, baseline_volume=v, followup_volume=u)
                for index, (v, u) in enumerate(cases)]
        with patch("math.log", side_effect=AssertionError("invalid volumes must not reach log")) as log:
            result = prepare_rows(rows, [descriptor])
        log.assert_not_called()
        self.assertEqual(len(result["rows"]), 7)
        self.assertEqual(result["engine_rows"], [])
        for index, entry in enumerate(result["rows"]):
            self.assertEqual(entry["transforms"], NO_TRANSFORMS)
            self.assertEqual(entry["disposition"], "baseline" if index < 4 else "followup")
        self.assertEqual(result["support"]["total_rows"], 7)

    def test_transforms_remain_present_for_other_ineligible_rows(self):
        descriptor = member(count=3)
        rows = [
            row(descriptor, 0, baseline_flag={"kind": "str", "value": "Shaft Spine"}),
            row(descriptor, 1, local=None),
            row(descriptor, 2, movement_amplitude=None),
        ]
        result = prepare_rows(rows, [descriptor])
        self.assertEqual([entry["disposition"] for entry in result["rows"]],
                         ["lifecycle", "local", "movement"])
        self.assertEqual([entry["transforms"] for entry in result["rows"]],
                         [ZERO_TRANSFORMS, ZERO_TRANSFORMS, ZERO_TRANSFORMS])
        self.assertEqual(result["engine_rows"], [])

    def test_separate_logs_support_extreme_positive_volume_ratios(self):
        tiny = struct.unpack(">d", bytes.fromhex("0000000000000001"))[0]
        large = struct.unpack(">d", bytes.fromhex("7fefffffffffffff"))[0]
        self.assertTrue(math.isinf(large / tiny))
        self.assertEqual(tiny / large, 0.0)
        descriptor = member(count=2)
        rows = [row(descriptor, 0, baseline_volume=tiny, followup_volume=large),
                row(descriptor, 1, baseline_volume=large, followup_volume=tiny)]
        # Operational log values use this runtime as required; the subtraction
        # oracle is independent Fraction arithmetic plus CPython float rounding.
        expected = []
        for v, u in ((tiny, large), (large, tiny)):
            b, h = math.log(v), math.log(u)
            delta = Fraction.from_float(h) - Fraction.from_float(b)
            expected.append({
                "baseline_log_bits": canonical_bits(b),
                "followup_log_bits": canonical_bits(h),
                "response_bits": canonical_bits(float(delta)),
            })
        result = prepare_rows(rows, [descriptor])
        self.assertEqual([entry["transforms"] for entry in result["rows"]], expected)
        self.assertEqual(len(result["engine_rows"]), 2)
        self.assertEqual(result["support"]["excluded_ids"], [])

    def test_row_identity_population_and_schema_forgeries_are_rejected(self):
        rows, members = population()
        bad_populations = []
        changed = copy.deepcopy(rows); changed[1] = copy.deepcopy(changed[0]); bad_populations.append(changed)
        bad_populations.extend([rows[:-1], rows + [copy.deepcopy(rows[0])], tuple(rows), None])
        for field, value in (
            ("row_id", "m01r0009"), ("row_id", ""), ("mouse_id", "other"),
            ("compartment", "apical"), ("member_index0", 2),
            ("member_index0", True), ("source_row0", False),
            ("source_row0", -1), ("source_row0", 2),
        ):
            changed = copy.deepcopy(rows); changed[0][field] = value; bad_populations.append(changed)
        changed = copy.deepcopy(rows); del changed[0]["local"]; bad_populations.append(changed)
        changed = copy.deepcopy(rows); changed[0]["extra"] = 0; bad_populations.append(changed)
        changed = copy.deepcopy(rows); changed[0] = []; bad_populations.append(changed)
        for index, bad in enumerate(bad_populations):
            with self.subTest(case=index):
                with self.assertRaises(ValueError):
                    prepare_rows(bad, members)

    def test_member_schema_identity_and_capacity_limits_are_rejected(self):
        # Rows match the declared count wherever possible, so another unrelated
        # row-count failure cannot hide an accepted bool/type/capacity violation.
        bad_cases = [
            ([], []), (None, []), ((member(),), [row()]),
            ([member(1)], [row(member(1))]),
            ([member(), member()], [row(), row()]),
            ([member(count=-1)], []),
            ([member(count=True)], [row()]), ([member(count=False)], []),
            ([member(False)], [row()]),
            ([member(mouse="")], [row(member(mouse=""))]),
            ([member(mouse="x" * 257)], [row(member(mouse="x" * 257))]),
            ([member(compartment="other")], [row(member(compartment="other"))]),
            ([member(count=1144)], [row(position=i) for i in range(1144)]),
            ([member(i, count=0) for i in range(28)], []),
            ([member(i, mouse=f"mouse{i}", count=0) for i in range(21)], []),
        ]
        for field, value in (("source_member", ""), ("source_member", "x" * 257),
                             ("mouse_id", 1), ("n_rows", 0.0), ("member_index0", 0.0)):
            bad = member(count=0); bad[field] = value; bad_cases.append(([bad], []))
        missing = member(count=0); del missing["source_member"]; bad_cases.append(([missing], []))
        extra = member(count=0); extra["extra"] = 1; bad_cases.append(([extra], []))
        first, second = member(0, count=0), member(1, count=0)
        second["source_member"] = first["source_member"]; bad_cases.append(([first, second], []))
        bad_cases.append(([None], []))
        for index, (bad_members, rows) in enumerate(bad_cases):
            with self.subTest(case=index):
                with self.assertRaises(ValueError):
                    prepare_rows(rows, bad_members)

    def test_permitted_population_limits_and_empty_declared_mice(self):
        members = [member(index, mouse=f"mouse{index % 20}", count=0) for index in range(27)]
        members[0]["n_rows"] = 1143
        rows = [row(members[0], index) for index in range(1143)]
        result = prepare_rows(rows, list(reversed(members)))
        self.assertEqual(len(result["members"]), 27)
        self.assertEqual(result["mouse_order"], [f"mouse{i}" for i in range(20)])
        self.assertEqual(result["support"]["total_rows"], 1143)
        self.assertEqual(len(result["engine_rows"]), 1143)
        self.assertEqual(result["support"]["eligible_ids"][0], "m00r0000")
        self.assertEqual(result["support"]["eligible_ids"][-1], "m00r1142")
        self.assertEqual(result["support"]["by_mouse"]["mouse0"], {
            "total": 1143, "eligible": 1143, "basal": 1143, "apical": 0,
        })
        for mouse in result["mouse_order"][1:]:
            self.assertEqual(result["support"]["by_mouse"][mouse], {
                "total": 0, "eligible": 0, "basal": 0, "apical": 0,
            })
        self.assertEqual(result["support"]["overlap_mice"], [])

    def test_projected_numeric_types_nonfinite_and_movement_boolean(self):
        for field in NUMERIC_FIELDS:
            for value in (True, False, 1, "1.0", float("nan"), float("inf"), -float("inf")):
                with self.subTest(field=field, value=repr(value)):
                    with self.assertRaises(ValueError):
                        prepare_rows([row(**{field: value})], [member()])
        for value in (None, 0, 1, 0.0, "false"):
            with self.subTest(movement_spine=repr(value)):
                with self.assertRaises(ValueError):
                    prepare_rows([row(movement_spine=value)], [member()])

    def test_flag_schema_and_bounds_are_enforced_without_normalization(self):
        bad_flags = [
            None, "", [], {"kind": "str"}, {"kind": "str", "value": "", "extra": 1},
            {"kind": "unknown", "value": ""},
            {"kind": "str", "value": []}, {"kind": "str", "value": "x" * 1025},
            {"kind": "list", "value": ""}, {"kind": "tuple", "value": ()},
            {"kind": "list", "value": [1]}, {"kind": "tuple", "value": [False]},
            {"kind": "list", "value": [""] * 129},
            {"kind": "tuple", "value": ["x" * 1025]},
        ]
        for visit in ("baseline_flag", "followup_flag"):
            for index, flag in enumerate(bad_flags):
                with self.subTest(visit=visit, case=index):
                    with self.assertRaises(ValueError):
                        prepare_rows([row(**{visit: flag})], [member()])
        for flag in ({"kind": "str", "value": "x" * 1024},
                     {"kind": "list", "value": ["x" * 1024] * 128},
                     {"kind": "tuple", "value": ["x" * 1024] * 128}):
            result = prepare_rows([row(baseline_flag=flag)], [member()])
            self.assertEqual(result["rows"][0]["observation"]["baseline_flag"], flag)
            self.assertEqual(result["rows"][0]["disposition"], "eligible")

    def test_entire_population_admitted_before_any_log_transform(self):
        descriptor = member(count=2)
        rows = [row(descriptor, 0), row(descriptor, 1, coincident=float("nan"))]
        with patch("math.log", side_effect=AssertionError("log called before full admission")) as log:
            with self.assertRaises(ValueError):
                prepare_rows(rows, [descriptor])
        log.assert_not_called()

    def test_required_transform_failures_propagate_without_row_exclusion(self):
        for error in (ValueError("log-domain-sentinel"), OverflowError("log-overflow-sentinel"),
                      MemoryError("log-memory-sentinel")):
            with self.subTest(error=type(error).__name__):
                with patch("math.log", side_effect=error):
                    with self.assertRaises(type(error)) as captured:
                        prepare_rows([row()], [member()])
                self.assertIs(captured.exception, error)
        for value in (float("nan"), float("inf"), -float("inf"), True, 1):
            with self.subTest(invalid_log_result=repr(value)):
                with patch("math.log", return_value=value):
                    with self.assertRaises(ValueError):
                        prepare_rows([row()], [member()])


if __name__ == "__main__":
    unittest.main()
