"""Generated constant-map regressions; full scoring admission, no fitted programme."""
import dataclasses
import hashlib
import os
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
IMPLEMENTATIONS = Path(os.environ.get('N074_IMPLEMENTATIONS', str(HERE.parent)))
sys.path.insert(0, str(IMPLEMENTATIONS / 'agent-operator' / 'source'))
sys.path.insert(0, str(IMPLEMENTATIONS / 'primary-score-v1'))
import numpy as np
import primary_score
from n074.catalogue import DECLARED_ENDPOINTS, DECLARED_PEOPLE
from n074.contracts import Case, ContractError, Endpoint, Population, SelectedEvaluationSupport
from n074.evaluation import result_digest
from n074.maps import MapValue
from n074.metrics import map_quantities, tuning_loss
from n074.models import ARMS
from n074.programme import Prediction, ProgrammeResult

MAP_LENGTH = 46448
SUPPORT = 'generated-constant-map-support'
PROTOCOL = 'generated-constant-map-protocol'

def population():
    endpoints = tuple(Endpoint(identity, task, contrast, 'small' if i == 0 else 'large', identity)
                      for i, (identity, task, contrast) in enumerate(DECLARED_ENDPOINTS))
    cases = tuple(Case(person, endpoint.identity, 'present', 'generated only',
                       'generated:' + person + ':' + endpoint.identity)
                  for person in DECLARED_PEOPLE for endpoint in endpoints)
    return Population(DECLARED_PEOPLE, endpoints, cases, 'generated-declaration',
                      'generated-taxonomy', 'generated-eligibility').validate()

def envelope(source, raw):
    return MapValue(source, SUPPORT, raw, MAP_LENGTH, hashlib.sha256(raw).hexdigest())

def fixture(candidate, target):
    pop = population()
    # Share immutable generated buffers across envelopes. Never write map payloads.
    candidate_raw = np.asarray(candidate, dtype='<f8').tobytes()
    target_raw = np.asarray(target, dtype='<f8').tobytes()
    predictions = tuple(Prediction(person, endpoint.family, endpoint.identity, arm, 'predicted',
        envelope('P1:' + person + ':' + endpoint.identity + ':' + arm,
                 candidate_raw if arm == 'shared_components' else target_raw), None)
        for person in pop.people for endpoint in pop.endpoints for arm in ARMS)
    result = ProgrammeResult(PROTOCOL, pop.taxonomy_pin, pop.eligibility_pin, SUPPORT,
                             predictions, (), (), 'generated only; no native execution', (),
                             'complete_source_attempt')
    return pop, result, Reader(target_raw), Authority(pop)

class Reader:
    def __init__(self, raw): self.raw, self.calls = raw, []
    def read_protected_target(self, person, endpoint, source):
        self.calls.append((person, endpoint))
        return envelope(source, self.raw)

class Authority:
    def __init__(self, pop): self.pop, self.calls = pop, 0
    def authenticate_selected_support(self):
        self.calls += 1
        return SelectedEvaluationSupport('generated-only', PROTOCOL, self.pop.taxonomy_pin,
            self.pop.eligibility_pin, SUPPORT, MAP_LENGTH, '<f8')

def score(pop, result, reader, authority):
    return primary_score.evaluate_primary(result, result_digest(result), pop, reader,
        8 * MAP_LENGTH, expected_support_identity=SUPPORT,
        expected_map_length=MAP_LENGTH, support_authority=authority)

class ConstantMapControls(unittest.TestCase):
    def test_exact_constants_on_either_side(self):
        for length in (3, MAP_LENGTH):
            target = np.arange(length, dtype=float)
            for value in (.1, -.1, .3, 0., 1.):
                constant = np.full(length, value)
                for p, y in ((constant, target), (target, constant), (constant, constant)):
                    with self.subTest(length=length, value=value):
                        result = map_quantities(p, y)
                        self.assertIsNone(result['map_correlation'])
                        self.assertEqual(result['correlation_status'], 'undefined_constant_map')
                        self.assertTrue(np.isfinite(result['mean_squared_error']))
                        self.assertTrue(np.isfinite(result['mean_absolute_error']))

    def test_representably_distinct_values_remain_defined(self):
        values = np.tile([.1, np.nextafter(.1, np.inf)], MAP_LENGTH // 2)
        self.assertFalse(np.all(values == values[0]))
        result = map_quantities(values, values)
        self.assertEqual(result['correlation_status'], 'defined')
        self.assertAlmostEqual(result['map_correlation'], 1.)

    def test_ordinary_correlations_and_error_quantities_unchanged(self):
        y = np.arange(MAP_LENGTH, dtype=float)
        for p in (y, -y, np.sin(y)):
            pc, yc = p - p.mean(), y - y.mean()
            expected = max(-1., min(1., float(np.dot(pc, yc) /
                (np.linalg.norm(pc) * np.linalg.norm(yc)))))
            result = map_quantities(p, y)
            self.assertEqual(result['map_correlation'], expected)
            self.assertEqual(result['mean_squared_error'], float(np.mean((p-y)**2)))
            self.assertEqual(result['mean_absolute_error'], float(np.mean(np.abs(p-y))))

    def test_validation_keeps_undefined_correlation_and_finite_mse(self):
        p, y = np.full(MAP_LENGTH, .1), np.arange(MAP_LENGTH, dtype=float)
        with self.assertRaisesRegex(ContractError, 'Undefined validation metric'):
            tuning_loss([p], [y], 'map_correlation')
        self.assertTrue(np.isfinite(tuning_loss([p], [y], 'mean_squared_error')))

    def test_nonfinite_and_geometry_checks_remain(self):
        for p, y in (([0., np.nan], [0., 1.]), ([0., 1.], [0., np.inf]),
                     ([[1., 1.]], [[0., 1.]]), ([1.], [1.])):
            with self.assertRaises(ContractError): map_quantities(p, y)

class CompletePanelControls(unittest.TestCase):
    def assert_panel(self, rows, report, reader, authority):
        self.assertEqual((len(rows), len(reader.calls), authority.calls), (663, 663, 1))
        self.assertEqual(len(set(reader.calls)), 663)
        self.assertEqual(len(report['case_dispositions']), 663)
        effect = next(e for e in report['effects'] if e['reference'] == 'rank_matched_ridge'
                      and e['metric'] == 'map_correlation')
        self.assertEqual((len(effect['cells']), len(effect['person_effects'])), (26, 13))
        self.assertFalse(report['scientifically_qualified'])

    def test_constant_prediction_is_admitted_but_primary_is_undefined(self):
        pop, result, reader, authority = fixture(np.full(MAP_LENGTH, .1), np.arange(MAP_LENGTH))
        rows, report = score(pop, result, reader, authority)
        self.assert_panel(rows, report, reader, authority)
        self.assertTrue(all(row.status == 'paired' for row in rows))
        self.assertIsNone(report['primary_effect'])
        self.assertEqual(report['primary_status'], 'incomplete_no_pooled_effect')
        for row in rows:
            values = dict(dict(row.metrics)['shared_components'])
            self.assertIsNone(values['map_correlation'])
            self.assertEqual(values['correlation_status'], 'undefined_constant_map')
        mse = next(e for e in report['effects'] if e['reference'] == 'rank_matched_ridge'
                   and e['metric'] == 'mean_squared_error')
        self.assertEqual(mse['status'], 'complete_descriptive')
        self.assertLess(mse['balanced_effect'], 0)

    def test_constant_target_is_admitted_but_primary_is_undefined(self):
        pop, result, reader, authority = fixture(np.arange(MAP_LENGTH), np.full(MAP_LENGTH, .1))
        rows, report = score(pop, result, reader, authority)
        self.assert_panel(rows, report, reader, authority)
        self.assertTrue(all(row.status == 'paired' for row in rows))
        self.assertIsNone(report['primary_effect'])
        self.assertTrue(all(dict(values)['map_correlation'] is None
                            for row in rows for _, values in row.metrics))

    def test_complete_negative_gain_keeps_its_sign(self):
        target = np.arange(MAP_LENGTH, dtype=float)
        pop, result, reader, authority = fixture(-target, target)
        rows, report = score(pop, result, reader, authority)
        self.assert_panel(rows, report, reader, authority)
        self.assertAlmostEqual(report['primary_effect'], -2.)
        self.assertEqual(report['primary_status'], 'complete_descriptive')

    def test_missing_case_keeps_complete_dispositions_without_pooled_effect(self):
        target = np.arange(MAP_LENGTH, dtype=float)
        pop, result, reader, authority = fixture(target, target)
        predictions = list(result.predictions)
        predictions[0] = dataclasses.replace(predictions[0], status='final_prediction_failed',
                                             value=None, reason='generated failure')
        result = dataclasses.replace(result, predictions=tuple(predictions))
        rows, report = score(pop, result, reader, authority)
        self.assertEqual((len(rows), len(reader.calls)), (663, 662))
        self.assertEqual(rows[0].status, 'unpaired_support')
        self.assertIsNone(report['primary_effect'])
        self.assertEqual(report['primary_status'], 'incomplete_no_pooled_effect')

    def test_late_nonfinite_prediction_prevents_all_target_reads(self):
        target = np.arange(MAP_LENGTH, dtype=float)
        pop, result, reader, authority = fixture(target, target)
        predictions = list(result.predictions)
        target[-1] = np.nan
        predictions[-1] = dataclasses.replace(predictions[-1], value=envelope(
            predictions[-1].value.source_identity, target.astype('<f8').tobytes()))
        result = dataclasses.replace(result, predictions=tuple(predictions))
        with self.assertRaisesRegex(ContractError, 'Nonfinite map values'):
            score(pop, result, reader, authority)
        self.assertEqual(reader.calls, [])

if __name__ == '__main__':
    unittest.main()
