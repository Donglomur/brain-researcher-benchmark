"""Generated report metadata; no predictions, native runs or scientific outcomes.

The primary-module projection retains all 93 source-defined cases. It does not
claim admission of a complete 17-module campaign or authenticity of assessments.
"""
import copy
from pathlib import Path
import sys
import unittest

RUNTIME = (Path(__file__).resolve().parents[1] / 'paper-method-011' /
           'full-motormint-v1' / 'runtime')
sys.path.insert(0, str(RUNTIME))
from mintbench import bindings, catalog, report

SCOPE = catalog.scope()
DIMENSIONS = {
    dataset['id']: [f'{name}:{j}' for group in dataset['behavior']['groups']
                    for name, width in [group.rsplit(':', 1)] for j in range(int(width))]
    for dataset in SCOPE['datasets'] if dataset['behavior']
}
FAILED_CASE = 'Area2_Bump:MINT:0'
OTHER_CASE = 'MC_Cycle:MINT:0'


def fixture(first_status='unscorable', second_status='complete'):
    cases, assessed = [], {}
    for slot in catalog.primary_slots():
        dimensions = list(DIMENSIONS[slot['dataset']])
        if slot['method'] == 'Kalman_filter':
            dimensions = [d for d in dimensions if d.startswith(('position:', 'velocity:'))]
        improve = slot['id'] in (FAILED_CASE, OTHER_CASE)
        requirement = {'id': 'paired_gain', 'target': slot['id'],
                       'kind': 'prospective_paired_gain', 'policy_sha256': 'a' * 64}
        case = {
            'id': slot['id'], 'module': 'primary_behavior', 'dataset': slot['dataset'],
            'mode': 'behavior_causal', 'purpose': 'improve' if improve else 'reproduce',
            'method': slot['method'], 'repeat': slot['repeat'], 'outputs': [slot['id']],
            'factors': {}, 'output_dimensions': dimensions,
            'output_identities': [{'key': slot['id'], 'estimand': 'behavior_R2',
                'kind': 'behavior', 'selector': [], 'dimensions': dimensions,
                'source_support_sha256': 'a' * 64}],
            'uncertainty_requirements': [requirement] if improve else [],
            **{key: 'a' * 64 for key in ('source_recipe_sha256', 'reference_source_sha256',
                'config_sha256', 'metric_recipe_sha256', 'input_index_sha256')},
        }
        cases.append(case)
        status = first_status if slot['id'] == FAILED_CASE else second_status
        assessed[case['id']] = {
            'case': case['id'], 'module': case['module'],
            'outputs': [{'key': slot['id'], 'kind': 'behavior',
                         'status': 'numerically_assessed', 'absolute_deviation': 0.0}],
            'uncertainty': [dict(requirement, status=status)] if improve else [],
            'scope_complete_for_case': not improve or status == 'complete',
        }
    plan = {'cases': cases, 'module_support': [
        {'module': module, 'required_keys': [c['outputs'][0] for c in cases]
         if module == 'primary_behavior' else []} for module in catalog.MODULES]}
    return plan, assessed


def primary(plan, assessed):
    return next(row for row in report.module_rows(plan, assessed)
                if row['module'] == 'primary_behavior')


class CaseUncertaintyCoverage(unittest.TestCase):
    def test_all_93_original_cases_admit_local_label_reuse(self):
        plan, assessed = fixture('complete', 'complete')
        self.assertEqual(len(plan['cases']), 93)
        self.assertEqual({c['outputs'][0] for c in plan['cases']},
                         {s['id'] for s in catalog.primary_slots()})
        for case in plan['cases']:
            bindings.validate_case(case)
        result = primary(plan, assessed)
        self.assertTrue(result['complete_assessment'])
        self.assertEqual(result['required_uncertainty'], ['paired_gain', 'paired_gain'])
        self.assertEqual(result['incomplete_uncertainty'], [])
        self.assertEqual({r['case'] for r in result['required_uncertainty_requirements']},
                         {FAILED_CASE, OTHER_CASE})

    def test_failed_case_cannot_borrow_another_cases_complete_result(self):
        result = primary(*fixture())
        self.assertFalse(result['complete_assessment'])
        self.assertEqual(result['incomplete_uncertainty'], ['paired_gain'])
        self.assertEqual(result['incomplete_uncertainty_requirements'], [
            {'case': FAILED_CASE, 'id': 'paired_gain', 'target': FAILED_CASE}])
        self.assertEqual([r['case'] for r in result['uncertainty']], [FAILED_CASE, OTHER_CASE])

    def test_case_order_cannot_change_completeness_or_failed_identity(self):
        plan, assessed = fixture()
        forward = primary(plan, assessed)
        reverse = primary(dict(plan, cases=list(reversed(plan['cases']))), assessed)
        self.assertFalse(forward['complete_assessment'])
        self.assertEqual(forward['complete_assessment'], reverse['complete_assessment'])
        self.assertEqual(forward['incomplete_uncertainty_requirements'],
                         reverse['incomplete_uncertainty_requirements'])

    def test_missing_uncertainty_cannot_borrow_a_different_case(self):
        plan, assessed = fixture('complete', 'complete')
        del assessed[FAILED_CASE]['uncertainty']
        result = primary(plan, assessed)
        self.assertFalse(result['complete_assessment'])
        self.assertEqual(result['incomplete_uncertainty_requirements'][0]['case'], FAILED_CASE)

    def test_complete_result_must_match_target_kind_and_policy(self):
        for key, value in (('target', OTHER_CASE),
                           ('kind', 'historical_absolute_trial_bootstrap'),
                           ('policy_sha256', 'b' * 64)):
            with self.subTest(field=key):
                plan, assessed = fixture('complete', 'complete')
                assessed[FAILED_CASE]['uncertainty'][0][key] = value
                result = primary(plan, assessed)
                self.assertFalse(result['complete_assessment'])
                self.assertEqual(result['incomplete_uncertainty_requirements'][0]['case'], FAILED_CASE)

    def test_duplicate_assessed_local_ids_do_not_choose_the_last_row(self):
        plan, assessed = fixture()
        row = assessed[FAILED_CASE]['uncertainty'][0]
        assessed[FAILED_CASE]['uncertainty'].append(dict(row, status='complete'))
        with self.assertRaisesRegex(ValueError, 'duplicate uncertainty result within case'):
            primary(plan, assessed)

    def test_duplicate_requirement_ids_within_one_case_are_rejected(self):
        plan, assessed = fixture()
        case = next(c for c in plan['cases'] if c['id'] == FAILED_CASE)
        case['uncertainty_requirements'].append(copy.deepcopy(case['uncertainty_requirements'][0]))
        with self.assertRaisesRegex(ValueError, 'unique uncertainty requirement IDs within each case'):
            bindings.validate_case(case)
        with self.assertRaisesRegex(ValueError, 'unique uncertainty requirement IDs within each case'):
            primary(plan, assessed)

    def test_unknown_local_result_is_rejected_and_failure_fallback_stays_incomplete(self):
        plan, assessed = fixture()
        assessed[FAILED_CASE]['uncertainty'] = [{'id': 'paired_gain', 'status': 'unscorable'}]
        self.assertFalse(primary(plan, assessed)['complete_assessment'])
        assessed[FAILED_CASE]['uncertainty'][0]['id'] = 'unplanned'
        with self.assertRaisesRegex(ValueError, 'belongs to this case'):
            primary(plan, assessed)

    def test_report_does_not_mutate_plan_or_assessment_metadata(self):
        plan, assessed = fixture()
        before = copy.deepcopy((plan, assessed))
        primary(plan, assessed)
        self.assertEqual((plan, assessed), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
