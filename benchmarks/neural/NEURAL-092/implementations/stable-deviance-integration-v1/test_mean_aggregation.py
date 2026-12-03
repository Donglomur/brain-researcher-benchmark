"""Generated selected-runtime controls: no fits, data or live issuer."""
from array import array
from fractions import Fraction
import importlib
import math
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

PROGRAMME = (Path(__file__).resolve().parents[1] /
             'registered-runtime-stable-deviance-v1/programme')
PACKAGE = '_n092_selected_mean'
package = types.ModuleType(PACKAGE)
package.__path__ = [str(PROGRAMME / 'gain')]
sys.modules[PACKAGE] = package
solver = importlib.import_module(PACKAGE + '.solver')
scoring = importlib.import_module(PACKAGE + '.scoring')
primitive = importlib.import_module(PACKAGE + '.poisson_deviance')


class Calls:
    def __init__(self):
        self.counts = {}

    def enter(self, name):
        self.counts[name] = self.counts.get(name, 0) + 1


class ForbiddenReads:
    def __getitem__(self, key):
        raise AssertionError('input touched before authority refusal')

    def __call__(self, key):
        raise AssertionError('input touched before authority refusal')


class MeanAggregationTests(unittest.TestCase):
    def test_query_large_terms_preserve_stride_and_accounting(self):
        huge = float(2**1022)
        calls = Calls()
        with patch.object(solver, 'require_live', return_value=None):
            result = solver.frozen_deviance([999, 0, 999, 0],
                [1.0, huge, 1.0, huge], 2, 2, 1, object(), calls)
        self.assertEqual(result, float(2**1023))
        self.assertEqual(calls.counts, {'query_deviance': 1, 'deviance_row': 2})

    def test_validation_uses_same_finite_mean(self):
        calls = Calls()
        with patch.object(solver, 'require_live', return_value=None), \
             patch.object(solver, 'predicted_mean', return_value=float(2**1022)):
            result = solver.prediction_deviance(None, 1, [7, 9], lambda i: 0,
                                                None, 0.0, object(), calls)
        self.assertEqual(result, float(2**1023))
        self.assertEqual(calls.counts['deviance_row'], 2)

    def test_extremes_against_independent_rational_oracle(self):
        top, tiny = sys.float_info.max, math.ulp(0.0)
        cases = ([top, top], [-top, -top], [top, top, -top],
                 [tiny, tiny, tiny], [top, tiny, -top],
                 [1.0, 2.0, 9.0], [-3.0, 1.0, 2.0],
                 [1.0, math.nextafter(1.0, math.inf)])
        for values in cases:
            exact = sum((Fraction.from_float(v) for v in values), Fraction())
            expected = float(exact / len(values))
            for sequence in (values, list(reversed(values))):
                with self.subTest(values=sequence):
                    self.assertEqual(scoring.mean(sequence), expected)

    def test_complete_session_score_for_admitted_candidate(self):
        ids = ['u0', 'u1']
        info = {'rows': {'QUERY': [{'id': 'q0'}, {'id': 'q1'}]},
                'unit_ids': ids, 'pupil_supported': False, 'unknown_conditions': {}}
        meta = {'session_id': 's0', 'mouse_id': 'm0', 'unit_ids': ids,
                'areas': ['VISp', 'VISp'], 'unit_metadata': [
                    {'unit_id': uid, 'area': 'VISp', 'FITbaseline': 1.0,
                     'presence_ratio': 1.0, 'isi_violations': 0.0,
                     'amplitude_cutoff': 0.0} for uid in ids]}
        reference = types.SimpleNamespace(complete=True, info=info,
            predictions={name: array('d', [1.0] * 4) for name in scoring.MODELS})
        candidate = {'session_id': 's0', 'unit_ids': ids, 'query_ids': ['q0', 'q1'],
                     'means': array('d', [float(2**1022)] * 4)}
        calls = Calls()
        with patch.object(scoring, 'require_live', return_value=None), \
             patch.object(solver, 'require_live', return_value=None):
            result = scoring.score_session(meta, reference, candidate,
                                           array('q', [0] * 4), object(), calls)
        gain = result['contrasts']['candidate_improvement']
        self.assertEqual(result['losses']['candidate'], [float(2**1023)] * 2)
        self.assertEqual(gain['unit_gains'], [-float(2**1023)] * 2)
        self.assertEqual(gain['areas']['VISp'], -float(2**1023))
        self.assertEqual(gain['session_mean'], -float(2**1023))
        self.assertIsNone(result['contrasts']['pupil_conditional_sensitivity']['session_mean'])
        self.assertEqual(calls.counts['deviance_row'], 24)

    def test_full_panel_macro_and_undefined_mouse_policy(self):
        expected = {'s' + str(i): 'm' + str(i) for i in range(32)}
        for value in (float(2**1023), -float(2**1023)):
            sessions = {sid: {'mouse_id': mouse, 'contrasts': {
                name: {'session_mean': value, 'areas': {a: value for a in scoring.AREAS}}
                for name in scoring.CONTRASTS}} for sid, mouse in expected.items()}
            panel = scoring.aggregate_panel(sessions, expected)
            self.assertEqual(panel['aggregate']['candidate_improvement']['full_panel_mean'], value)
            sessions['s0']['contrasts']['candidate_improvement']['session_mean'] = None
            panel = scoring.aggregate_panel(sessions, expected)
            row = panel['aggregate']['candidate_improvement']
            self.assertIsNone(row['full_panel_mean'])
            self.assertEqual(row['undefined_mice'], ['m0'])
            self.assertFalse(panel['qualified'])

    def test_empty_missing_nonfinite_and_true_overflow_policies(self):
        self.assertIsNone(scoring.mean([]))
        self.assertIsNone(scoring.mean([1.0, None]))
        self.assertIsNone(scoring.difference(None, 1.0))
        for value in (math.inf, -math.inf, math.nan):
            with self.assertRaises(ArithmeticError):
                scoring.mean([value])
        with self.assertRaises(ArithmeticError):
            scoring.difference(sys.float_info.max, -sys.float_info.max)
        with self.assertRaises(solver.FitFailure) as caught:
            solver.deviance_term(0, sys.float_info.max, Calls())
        self.assertIs(type(caught.exception.__cause__), ArithmeticError)

    def test_subnormal_rows_survive_averaging(self):
        tiny = math.ulp(0.0)
        with patch.object(solver, 'require_live', return_value=None):
            result = solver.frozen_deviance([0] * 4, [tiny] * 4,
                                            4, 1, 0, object(), Calls())
        self.assertEqual(result, 2 * tiny)

    def test_single_pass_and_exact_cardinality(self):
        values = iter([1.0, 2.0, 3.0])
        self.assertEqual(primitive.finite_mean(values, 3), 2.0)
        self.assertEqual(list(values), [])
        for values, count in (([1.0], 2), ([1.0, 2.0], 1), ([], 0)):
            with self.assertRaises(ValueError):
                primitive.finite_mean(iter(values), count)

    def test_real_unissued_custody_refuses_before_inputs(self):
        host_package = types.ModuleType('host092')
        host_package.__path__ = [str(PROGRAMME / 'host092')]
        with patch.dict(sys.modules, {'host092': host_package}):
            custody = importlib.import_module('host092.custody')
            try:
                class Host:
                    pass
                host, calls, forbidden = Host(), Calls(), ForbiddenReads()
                self.assertEqual(len(custody._LIVE), 0)
                with self.assertRaises(RuntimeError):
                    solver.prediction_deviance(forbidden, 1, [0], forbidden,
                                               forbidden, 0.0, host, calls)
                with self.assertRaises(RuntimeError):
                    solver.frozen_deviance(forbidden, forbidden, 1, 1, 0, host, calls)
                with self.assertRaises(RuntimeError):
                    scoring.score_session(forbidden, forbidden, forbidden,
                                          forbidden, host, calls)
                self.assertEqual(calls.counts, {})
                self.assertEqual(len(custody._LIVE), 0)
            finally:
                sys.modules.pop('host092.custody', None)


if __name__ == '__main__':
    unittest.main(verbosity=2)
