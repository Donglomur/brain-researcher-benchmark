"""Generated controls only. No paper draws, recordings, or source fits."""
import copy
from decimal import Decimal, localcontext
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from metrics import Invalid, pccafa_metrics, spectrum


def raw(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def endpoints():
    return {c: {"psv_percent": 20 if c.startswith("across") else 10,
                "dshared": 5 if c.startswith("across") else 3} for c in ev.COMPONENTS}


def fixture():
    rows, candidates = [], []
    for n, i in ev.KEYS:
        identity = {"trials": n, "draw": i, "observations_sha256": hashlib.sha256(f"generated:{n}:{i}".encode()).hexdigest()}
        truth = endpoints()
        author = copy.deepcopy(truth)
        author["across_1"]["psv_percent"] += 2
        author["across_2"]["psv_percent"] -= 2
        author["within_1"]["dshared"] += 1
        author["within_2"]["dshared"] -= 1
        control = {c: {"psv_percent": 28, "dshared": 6} for c in ("across_1", "across_2")}
        rows.append({**identity, "truth": truth, "author": author, "pcca": control})
        candidates.append({**identity, "estimates": copy.deepcopy(truth)})
    support = {"schema": "pcca-fig3-support-v1", "task": ev.TASK,
               "preparation_sha256": "1" * 64, "protocol_sha256": "2" * 64, "rows": rows}
    candidate = {"schema": "pcca-fig3-submission-v1", "task": ev.TASK,
                 "support_sha256": hashlib.sha256(raw(support)).hexdigest(),
                 "condition": "paper_data", "rows": candidates}
    return support, candidate


def parameter_fixture(wrow, lrow, noise):
    return {
        "W1": [list(wrow) for _ in range(30)],
        "W2": [list(wrow) for _ in range(30)],
        "L1": [list(lrow) for _ in range(30)],
        "L2": [list(lrow) for _ in range(30)],
        "psi1": [noise] * 30, "psi2": [noise] * 30,
    }


def decimal_variance_percentages(parameters):
    # Independent raw-variance oracle: Decimal.from_float preserves the
    # admitted binary inputs without underflowing their squared loadings.
    result = {}
    with localcontext() as context:
        context.prec = 120
        for area in (1, 2):
            fractions = {"across": [], "within": []}
            for w, l, noise in zip(parameters[f"W{area}"],
                                   parameters[f"L{area}"],
                                   parameters[f"psi{area}"]):
                aw = sum((Decimal.from_float(x) ** 2 for x in w), Decimal(0))
                al = sum((Decimal.from_float(x) ** 2 for x in l), Decimal(0))
                total = aw + al + Decimal.from_float(noise)
                fractions["across"].append(100 * aw / total)
                fractions["within"].append(100 * al / total)
            for component, values in fractions.items():
                result[f"{component}_{area}"] = float(sum(values) / 30)
    return result


class Figure3Tests(unittest.TestCase):
    def test_original_signed_area_pooling_and_separate_losses(self):
        prepared, candidate = fixture()
        report = ev.compare(raw(prepared), raw(candidate))
        curve = report["source_curves"][0]
        self.assertEqual(curve["signed_error"]["author"], {"mean": 0, "std_population": 2, "n_area_values": 60})
        self.assertEqual(curve["independent_datasets"], 30)
        self.assertEqual(curve["signed_error"]["pcca"]["mean"], 8)
        self.assertEqual(report["improvement_diagnostics"][0]["paired_differences_by_draw"], [-2] * 30)
        self.assertEqual(len(report["per_draw"]), 180)
        self.assertEqual(len(report["source_curves"]), 24)
        self.assertIsNone(report["reproduction_pass"])
        self.assertIsNone(report["improvement_pass"])
        self.assertNotIn("pcca", report["source_curves"][2]["signed_error"])

    def test_conditions_are_retained_and_inputs_identical(self):
        prepared, candidate = fixture()
        first = ev.compare(raw(prepared), raw(candidate))
        candidate["condition"] = "paper_data_author_code"
        second = ev.compare(raw(prepared), raw(candidate))
        self.assertEqual(first["source_curves"], second["source_curves"])
        self.assertNotEqual(first["condition"], second["condition"])

    def test_trial_conditions_do_not_mix(self):
        prepared, candidate = fixture()
        for row in candidate["rows"]:
            row["estimates"]["across_1"]["psv_percent"] += row["trials"] / 100
            row["estimates"]["across_2"]["psv_percent"] += row["trials"] / 100
        report = ev.compare(raw(prepared), raw(candidate))
        for curve in report["source_curves"]:
            if curve["component"] == "across" and curve["metric"] == "psv_percent":
                self.assertEqual(curve["signed_error"]["candidate"]["mean"], curve["trials"] / 100)

    def test_missing_reordered_and_wrong_observation_fail(self):
        prepared, original = fixture()
        for mutation in (lambda c: c["rows"].pop(),
                         lambda c: c["rows"].reverse(),
                         lambda c: c["rows"][0].update(observations_sha256="0" * 64)):
            candidate = copy.deepcopy(original)
            mutation(candidate)
            with self.assertRaises(Invalid):
                ev.compare(raw(prepared), raw(candidate))

    def test_exact_support_binding(self):
        prepared, candidate = fixture()
        with self.assertRaises(Invalid):
            ev.compare(raw(prepared) + b"\n", raw(candidate))

    def test_duplicate_support_observation_and_invented_pcca_within_fail(self):
        prepared, candidate = fixture()
        prepared["rows"][1]["observations_sha256"] = prepared["rows"][0]["observations_sha256"]
        with self.assertRaises(Invalid):
            ev.support(raw(prepared))
        prepared, candidate = fixture()
        prepared["rows"][0]["pcca"]["within_1"] = {"psv_percent": 10, "dshared": 3}
        with self.assertRaises(Invalid):
            ev.support(raw(prepared))

    def test_nonfinite_duplicate_bool_and_extra_fields_fail(self):
        for content in (b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":Infinity}'):
            with self.assertRaises(Invalid):
                ev.decode(content)
        for value in (True, -1, 101, float("inf")):
            obj = endpoints()
            obj["across_1"]["psv_percent"] = value
            with self.assertRaises(Invalid):
                ev.endpoint(obj)
        prepared, candidate = fixture()
        candidate["arbitrary_drop_mask"] = []
        with self.assertRaises(Invalid):
            ev.compare(raw(prepared), raw(candidate))

    def test_json_bytes_require_utf8(self):
        document = '{"label":"\u00e9"}'
        expected = {"label": "\u00e9"}
        for prefix in (b"", b"\xef\xbb\xbf"):
            self.assertEqual(ev.decode(prefix + document.encode("utf-8")), expected)
        for encoding in ("utf-16", "utf-16-le", "utf-16-be",
                         "utf-32", "utf-32-le", "utf-32-be"):
            with self.subTest(encoding=encoding):
                with self.assertRaisesRegex(Invalid, "malformed JSON"):
                    ev.decode(document.encode(encoding))
        for content in (b'{"label":"\xed\xa0\x80"}', b'{"label":"\xff"}'):
            with self.subTest(content=content):
                with self.assertRaisesRegex(Invalid, "malformed JSON"):
                    ev.decode(content)
        # This change concerns byte encoding, not JSON string-value policy.
        self.assertEqual(ev.decode(b'{"label":"\\ud800"}'), {"label": "\ud800"})

    def test_complete_panels_require_utf8_for_both_documents(self):
        prepared, original = fixture()
        support_utf8 = raw(prepared)
        for condition in ev.CONDITIONS:
            candidate = copy.deepcopy(original)
            candidate["condition"] = condition
            for prefix in (b"", b"\xef\xbb\xbf"):
                with self.subTest(condition=condition, prefix=prefix):
                    support_bytes = prefix + support_utf8
                    bound = copy.deepcopy(candidate)
                    bound["support_sha256"] = hashlib.sha256(support_bytes).hexdigest()
                    report = ev.compare(support_bytes, prefix + raw(bound))
                    self.assertEqual(report["condition"], condition)
                    self.assertEqual(len(report["per_draw"]), 180)
                    self.assertEqual(len(report["source_curves"]), 24)
                    self.assertIsNone(report["reproduction_pass"])
                    self.assertIsNone(report["improvement_pass"])
                    self.assertEqual(report["source_curves"][0]["signed_error"]["author"],
                                     {"mean": 0, "std_population": 2, "n_area_values": 60})
            for encoding in ("utf-16", "utf-16-le", "utf-16-be",
                             "utf-32", "utf-32-le", "utf-32-be"):
                with self.subTest(condition=condition, encoding=encoding):
                    candidate_bytes = raw(candidate).decode("utf-8").encode(encoding)
                    with self.assertRaisesRegex(Invalid, "malformed JSON"):
                        ev.compare(support_utf8, candidate_bytes)
                    support_bytes = support_utf8.decode("utf-8").encode(encoding)
                    rebound = copy.deepcopy(candidate)
                    rebound["support_sha256"] = hashlib.sha256(support_bytes).hexdigest()
                    with self.assertRaisesRegex(Invalid, "malformed JSON"):
                        ev.compare(support_bytes, raw(rebound))

    def test_symlink_and_oversized_files_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "real"
            p.write_bytes(b"{}")
            symlink = Path(folder) / "link"
            symlink.symlink_to(p)
            with self.assertRaises(OSError):
                ev.read(symlink)
            p.write_bytes(b" " * (ev.CAP + 1))
            with self.assertRaises(Invalid):
                ev.read(p)

    def test_huge_json_integers_are_normal_refusals(self):
        prepared, candidate = fixture()
        candidate["rows"][-1]["estimates"]["across_1"]["psv_percent"] = 10 ** 1000
        with self.assertRaises(Invalid):
            ev.compare(raw(prepared), raw(candidate))
        with self.assertRaises(Invalid):
            ev.decode(b'{"value":' + b'1' * 6000 + b'}')

    def test_neuron_fraction_mean_differs_from_ratio_of_traces(self):
        # Fifteen neurons have total variance 2 and fifteen have total 10.
        # Mean channel fraction = (50 + 10)/2 = 30%; trace ratio = 1/6.
        params = {"W1": [[1.0] for _ in range(30)], "W2": [[1.0] for _ in range(30)],
                  "L1": [[] for _ in range(30)], "L2": [[] for _ in range(30)],
                  "psi1": [1.0] * 15 + [9.0] * 15, "psi2": [3.0] * 30}
        result = pccafa_metrics(params)
        for component, expected in (("across_1", 30.0), ("across_2", 25.0)):
            self.assertTrue(math.isclose(result[component]["psv_percent"], expected,
                                         rel_tol=2e-14, abs_tol=0.0))
            self.assertEqual(result[component]["dshared"], 1)
        self.assertEqual(result["within_1"], {"psv_percent": 0, "dshared": 0})


    def assert_variance_percentages(self, parameters, *, within_dimension=1):
        result = pccafa_metrics(parameters)
        ev.endpoint(result)
        expected = decimal_variance_percentages(parameters)
        for component, percentage in expected.items():
            actual = result[component]["psv_percent"]
            self.assertEqual(result[component]["dshared"],
                             within_dimension if component.startswith("within") else 1)
            if percentage == 0:
                self.assertEqual(actual, 0.0)
            else:
                self.assertGreater(actual, 0.0)
                self.assertTrue(
                    math.isclose(actual, percentage, rel_tol=2e-14,
                                 abs_tol=2 * math.ulp(percentage)),
                    (component, actual, percentage),
                )
        return result

    def test_variance_fractions_survive_underflowed_squares(self):
        for loading, noise in ((1.0, 0.0), (1e-200, 0.0),
                               (1.0, 1e100), (1e-200, 1e-300),
                               (1e-162, 1.0)):
            with self.subTest(loading=loading, noise=noise):
                self.assert_variance_percentages(
                    parameter_fixture([loading], [loading], noise))

    def test_variance_fractions_preserve_smallest_subnormal_loadings(self):
        unit = math.ulp(0.0)
        self.assert_variance_percentages(parameter_fixture([unit], [unit], 0.0))
        result = self.assert_variance_percentages(
            parameter_fixture([unit, unit], [], unit), within_dimension=0)
        for area in (1, 2):
            self.assertLessEqual(
                abs(result[f"across_{area}"]["psv_percent"] - 200 * unit),
                2 * unit,
            )

    def test_variance_fractions_average_neurons_across_scales(self):
        for scale in (1.0, 1e-200):
            parameters = parameter_fixture([1.0], [1.0], 0.0)
            for area in (1, 2):
                parameters[f"W{area}"][15:] = [[scale] for _ in range(15)]
                parameters[f"L{area}"][15:] = [[3 * scale] for _ in range(15)]
            result = self.assert_variance_percentages(parameters)
            for area in (1, 2):
                self.assertTrue(math.isclose(
                    result[f"across_{area}"]["psv_percent"], 30.0,
                    rel_tol=2e-14, abs_tol=0.0))

    def test_variance_fractions_retain_zero_variance_refusals(self):
        with self.assertRaisesRegex(Invalid, "invalid total variance"):
            pccafa_metrics(parameter_fixture([], [], 0.0))
        with self.assertRaisesRegex(Invalid, "zero energy"):
            pccafa_metrics(parameter_fixture([0.0], [], 1.0))

    def test_spectrum_rotation_and_source_boundary(self):
        original = [[math.sqrt(95), 0], [0, math.sqrt(5)]]
        root2 = math.sqrt(2)
        rotated = [[(a + b) / root2, (a - b) / root2] for a, b in original]
        self.assertEqual(spectrum(original)[1], 1)
        self.assertEqual(spectrum(rotated)[1], 1)
        self.assertEqual(spectrum([[math.sqrt(94.99999), 0], [0, math.sqrt(5.00001)]])[1], 2)
        with self.assertRaises(Invalid):
            spectrum([[0.0], [0.0]])

    def test_invalid_parameter_support(self):
        params = {"W1": [[1.0]] * 30, "W2": [[1.0]] * 30,
                  "L1": [[]] * 30, "L2": [[]] * 30, "psi1": [1.0] * 30, "psi2": [1.0] * 30}
        params["W2"] = [[1.0, 2.0]] * 30
        with self.assertRaises(Invalid):
            pccafa_metrics(params)
        params["W2"] = [[1.0]] * 30
        params["psi1"][0] = -1
        with self.assertRaises(Invalid):
            pccafa_metrics(params)


if __name__ == "__main__":
    unittest.main()
