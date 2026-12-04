"""Campaign routes must not substitute a legacy task for a current neural target.

Generated metadata and inert wrapper files exercise command construction only.
No candidate, private label, model or scientific evaluator is executed.
"""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fixture = load('campaign_neural_boundary_fixture',
               'tests/framework/test_neural_dispatch_boundary.py')
campaign = load('campaign_neural_boundary', 'src/neurobench/campaign.py')
conditions = load('campaign_condition_neural_boundary',
                  'src/neurobench/campaign_conditions.py')
cli, TASK = fixture.cli, fixture.TASK
ROUTES = ('score', 'run', 'condition')


class CampaignNeuralBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.bound = fixture.NeuralDispatchBoundaryTests()
        self.addCleanup(self.bound.doCleanups)
        self.bound.setUp()
        self.root = self.bound.root
        self.bound.runtime_doc['program_conditions'] = {'full21': 'default'}
        registry = self.bound.bound.registry()
        row = self.bound.bound.row(registry, TASK)
        row['runtime_manifest'] = fixture.fixture.put(
            self.root, self.bound.manifest.relative_to(self.root).as_posix(),
            self.bound.runtime_doc)
        self.bound.bound.save_registry(registry)
        helper = self.root / 'src/neurobench/campaign_gate.py'
        helper.parent.mkdir(parents=True)
        helper.write_bytes((ROOT / 'src/neurobench/campaign_gate.py').read_bytes())
        # Both dispatchers use the same real role guard and pinned-contract
        # reader as the existing public-CLI fixture, not a mocked role decision.
        for module in (campaign, conditions.base):
            patcher = patch.object(module, 'current_cli', return_value=cli)
            patcher.start()
            self.addCleanup(patcher.stop)

    def invoke(self, route, *, missing=False):
        supplied = self.root / 'missing-input' if missing else (
            self.bound.submission if route == 'score' else self.bound.program)
        if route == 'condition':
            return conditions.run_command(TASK, 'full21', supplied,
                                          self.bound.output, root=self.root)
        return getattr(campaign, route + '_command')(
            TASK, supplied, self.bound.output, root=self.root)

    def test_mismatch_refuses_before_legacy_runtime_candidate_or_private_reads(self):
        for fidelity in ('different_target', 'no_target_evaluator', 'unresolved'):
            self.bound.set_fidelity(fidelity)
            for route in ROUTES:
                module = conditions.base if route == 'condition' else campaign
                with self.subTest(route=route, fidelity=fidelity), \
                        patch.object(module, 'runtime_manifests',
                                     side_effect=AssertionError('runtime/private read')) as runtime, \
                        patch.object(module, 'verified_runtime', return_value=True) as scorer, \
                        patch.object(module, 'verified_program_runtime', return_value=True) as runner, \
                        self.assertRaisesRegex(ValueError, 'source fidelity'):
                    self.invoke(route, missing=True)
                runtime.assert_not_called()
                scorer.assert_not_called()
                runner.assert_not_called()
        self.assertFalse(self.bound.output.exists())

    def test_full_and_scoped_targets_keep_existing_command_construction(self):
        for fidelity in ('full_target', 'scoped_target'):
            self.bound.set_fidelity(fidelity)
            for route in ROUTES:
                module = conditions.base if route == 'condition' else campaign
                with self.subTest(route=route, fidelity=fidelity), \
                        patch.object(module, 'verified_runtime', return_value=True), \
                        patch.object(module, 'verified_program_runtime', return_value=True), \
                        patch.object(module.subprocess, 'run',
                                     side_effect=AssertionError('candidate execution')):
                    argv, cwd = self.invoke(route)
                self.assertEqual(argv[1], str(self.bound.wrapper))
                self.assertEqual(cwd, self.root)
                operand = self.bound.submission if route == 'score' else self.bound.program
                self.assertIn(str(operand), argv)
        self.assertFalse(self.bound.output.exists())

    def test_faithful_target_still_requires_separate_runtime_qualification(self):
        self.bound.set_fidelity('full_target')
        for route in ROUTES:
            module = conditions.base if route == 'condition' else campaign
            verifier = 'verified_runtime' if route == 'score' else 'verified_program_runtime'
            with self.subTest(route=route), patch.object(module, verifier, return_value=False) as check, \
                    self.assertRaisesRegex(ValueError, 'reference/negative checks|passing qualification'):
                self.invoke(route, missing=True)
            check.assert_called_once()
        self.assertFalse(self.bound.output.exists())

    def test_changed_current_contract_refuses_before_runtime(self):
        registry = self.bound.bound.registry()
        row = self.bound.bound.row(registry, TASK)
        contract = self.root / row['specification_revision']['understanding_contract']['path']
        contract.write_bytes(contract.read_bytes() + b' ')
        for route in ROUTES:
            module = conditions.base if route == 'condition' else campaign
            with self.subTest(route=route), \
                    patch.object(module, 'runtime_manifests',
                                 side_effect=AssertionError('runtime/private read')), \
                    self.assertRaisesRegex(ValueError, 'pin mismatch'):
                self.invoke(route, missing=True)

    def test_existing_paper_role_refusal_is_preserved(self):
        for route in ROUTES:
            module = conditions.base if route == 'condition' else campaign
            with self.subTest(route=route), \
                    patch.object(module, 'specifications',
                                 return_value=({}, {TASK: {'id': TASK, 'track': 'paper'}})), \
                    patch.object(module, 'runtime_manifests',
                                 side_effect=AssertionError('runtime/private read')), \
                    self.assertRaisesRegex(ValueError, 'calibration only'):
                self.invoke(route, missing=True)

    def test_unrevised_neural_route_keeps_existing_admission_behavior(self):
        for route in ROUTES:
            module = conditions.base if route == 'condition' else campaign
            with self.subTest(route=route), \
                    patch.object(module, 'specifications',
                                 return_value=({}, {TASK: {'id': TASK, 'track': 'neural'}})), \
                    patch.object(cli, 'neural_contract',
                                 side_effect=AssertionError('unbound contract read')), \
                    patch.object(module, 'runtime_manifests', return_value={}), \
                    self.assertRaisesRegex(ValueError, 'No local scoring adapter|No local program runner'):
                self.invoke(route, missing=True)


if __name__ == '__main__':
    unittest.main()
