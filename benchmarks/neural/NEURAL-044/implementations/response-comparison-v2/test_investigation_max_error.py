"""Generated maximum-error controls; no recordings, fits or target files."""
import copy
from pathlib import Path
import sys
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'registered-runtime' / 'source'
sys.path.insert(0, str(SOURCE))
from alm.contracts import Refusal
from alm.grading import grade_investigation


def fixture():
    truth = {'task': 'NEURAL-044',
             'estimand': 'conditional_tuning_response_association',
             'source_digest': 'a' * 64, 'disposition_digest': 'b' * 64,
             'mouse_values': [{'mouse': 'generated', 'effect': 1.0, 'improvement': 2.0}],
             'controls': ['generated_control'],
             'control_results': {'generated_control': {'value': 3.0}},
             'interpretation': 'inconclusive'}
    return truth, copy.deepcopy(truth)


class InvestigationMaxErrorTests(unittest.TestCase):
    def grade(self, report, truth, absolute=0.125, relative=0):
        result = grade_investigation(report, truth,
                                     {'absolute': absolute, 'relative': relative})
        self.assertEqual(set(result), {'task', 'numerical_reproduction_pass',
                                     'max_absolute_error', 'n_mice',
                                     'interpretation_scored', 'scientific_qualification'})
        self.assertTrue(result['numerical_reproduction_pass'])
        self.assertEqual(result['n_mice'], len(truth['mouse_values']))
        self.assertFalse(result['interpretation_scored'])
        self.assertFalse(result['scientific_qualification'])
        return result['max_absolute_error']

    def test_tolerated_control_error_is_reported(self):
        truth, report = fixture()
        report['control_results']['generated_control']['value'] = 3.125
        self.assertEqual(self.grade(report, truth), 0.125)

    def test_nested_control_maximum_includes_lists_and_dicts(self):
        truth, report = fixture()
        truth['control_results']['generated_control'] = {
            'items': [3.0, {'count': 8, 'value': -2.0}],
            'dispositions': [None, False, 'unsupported']}
        report['control_results'] = copy.deepcopy(truth['control_results'])
        values = report['control_results']['generated_control']['items']
        values[0] += 0.03125
        values[1]['count'] += 0.125
        values[1]['value'] += 0.0625
        report['mouse_values'][0]['effect'] += 0.0625
        report['mouse_values'][0]['improvement'] += 0.03125
        self.assertEqual(self.grade(report, truth), 0.125)

    def test_mouse_maximum_is_preserved_for_each_field(self):
        for field in ('effect', 'improvement'):
            with self.subTest(field=field):
                truth, report = fixture()
                report['mouse_values'][0][field] += 0.125
                report['control_results']['generated_control']['value'] += 0.0625
                self.assertEqual(self.grade(report, truth), 0.125)

    def test_relative_tolerance_reports_unscaled_absolute_error(self):
        truth, report = fixture()
        report['control_results']['generated_control']['value'] = 3.125
        self.assertEqual(self.grade(report, truth, absolute=0, relative=0.125), 0.125)

    def test_control_error_with_null_mouse_values(self):
        truth, report = fixture()
        for packet in (truth, report):
            packet['mouse_values'][0].update(effect=None, improvement=None)
        report['control_results']['generated_control']['value'] = 3.125
        self.assertEqual(self.grade(report, truth), 0.125)
        self.assertIsNone(report['mouse_values'][0]['effect'])
        self.assertIsNone(report['mouse_values'][0]['improvement'])

    def test_zero_default_and_exact_numeric_controls(self):
        truth, report = fixture()
        self.assertEqual(self.grade(report, truth, absolute=0), 0)
        for packet in (truth, report):
            packet['mouse_values'][0].update(effect=None, improvement=None)
            packet['control_results']['generated_control'] = {
                'status': 'unsupported', 'value': None, 'available': False}
        self.assertEqual(self.grade(report, truth, absolute=0), 0)
        truth['mouse_values'] = []
        report['mouse_values'] = []
        self.assertEqual(self.grade(report, truth, absolute=0), 0)

    def test_control_tolerance_boundary_rejects_larger_error(self):
        truth, report = fixture()
        report['control_results']['generated_control']['value'] = 3.125
        with self.assertRaisesRegex(Refusal, 'control numerical claim differs'):
            grade_investigation(report, truth, {'absolute': 0.0625, 'relative': 0})

    def test_invalid_controls_still_refuse(self):
        for value in (float('nan'), float('inf'), True, None, '3.0'):
            with self.subTest(value=repr(value)):
                truth, report = fixture()
                report['control_results']['generated_control']['value'] = value
                with self.assertRaisesRegex(Refusal, 'invalid numerical control'):
                    grade_investigation(report, truth, {'absolute': 0.125, 'relative': 0})
        for want, got, reason in (({'value': 3.0}, {}, 'control fields'),
                                  ([3.0], [], 'control extent'),
                                  (None, 0, 'control disposition differs'),
                                  (False, 0, 'control disposition differs')):
            with self.subTest(want=want, got=got):
                truth, report = fixture()
                truth['control_results']['generated_control'] = want
                report['control_results']['generated_control'] = got
                with self.assertRaisesRegex(Refusal, reason):
                    grade_investigation(report, truth, {'absolute': 0.125, 'relative': 0})


if __name__ == '__main__':
    unittest.main(verbosity=2)
