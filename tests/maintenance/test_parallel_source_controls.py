"""Generated launcher controls; never import a benchmark implementation."""
import ast
import hashlib
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import sys
import signal
import subprocess
from unittest.mock import patch
import urllib.error
import tempfile
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[2]
SPEC=importlib.util.spec_from_file_location('parallel_controls',ROOT/'scripts/maintenance/run_parallel_source_controls.py')
launcher=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)


class SummaryControls(unittest.TestCase):
    def test_exact_json_controls_and_boolean_types(self):
        expected={'controls':[{'fixture':0,'equal':True}],'authentic_data_reads':0}
        self.assertEqual(launcher.result_summary(json.dumps(expected),'json-controls',1,expected)['tests'],1)
        for actual in ({**expected,'authentic_data_reads':False},
                       {**expected,'controls':[{'fixture':0,'equal':False}]},
                       {**expected,'controls':[]}, {**expected,'extra':'unreviewed'}):
            with self.subTest(actual=actual),self.assertRaises(ValueError):
                launcher.result_summary(json.dumps(actual),'json-controls',1,expected)

    def test_unittest_exact_count(self):
        self.assertEqual(launcher.result_summary('Ran 2 tests in 0.001s\n\nOK\n','unittest',2)['tests'],2)

    def test_zero_missing_and_changed_counts_refused(self):
        for text in ('OK\n','Ran 0 tests in 0s\nOK\n','Ran 3 tests in 0s\nOK\n'):
            with self.subTest(text=text),self.assertRaises(ValueError):
                launcher.result_summary(text,'unittest',2)

    def test_unittest_skips_and_failures_refused(self):
        for status in ('OK (skipped=1)','FAILED (failures=1)','OK\nOK'):
            with self.subTest(status=status),self.assertRaises(ValueError):
                launcher.result_summary('Ran 2 tests in 0s\n'+status+'\n','unittest',2)

    def test_expected_mutant_failure_does_not_replace_final_suite(self):
        text='Ran 1 test in 0s\nFAILED (failures=1)\nRan 2 tests in 0s\nOK\n'
        self.assertEqual(launcher.result_summary(text,'unittest',2)['tests'],2)

    def test_pytest_exact_summary_and_warnings(self):
        self.assertEqual(launcher.result_summary('=== 3 passed, 1 warning in 0.1s ===\n','pytest',3)['tests'],3)

    def test_pytest_skips_xfails_deselection_refused(self):
        for detail in ('1 skipped','1 xfailed','1 xpassed','1 deselected','1 failed','1 error'):
            with self.subTest(detail=detail),self.assertRaises(ValueError):
                launcher.result_summary('3 passed, '+detail+' in 0.1s\n','pytest',3)

    def test_pytest_later_skip_only_summary_cannot_reuse_prior_pass(self):
        for ending in ('3 skipped in 0.1s','1 error in 0.1s','no tests ran in 0.1s'):
            with self.subTest(ending=ending),self.assertRaises(ValueError):
                launcher.result_summary('3 passed in 0.1s\n'+ending+'\n','pytest',3)
        self.assertEqual(launcher.result_summary('1 failed in 0.1s\n3 passed in 0.1s\n','pytest',3)['tests'],3)


class ProcessControls(unittest.TestCase):
    def test_process_exit_is_required_despite_passing_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'process exit 4'):
                launcher.run_command([sys.executable,'-I','-S','-c',
                    'print("Ran 1 test in 0s\\nOK"); raise SystemExit(4)'],Path(tmp),dict(os.environ),Path(tmp)/'log',5)

    def test_timeout_stops_only_owned_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'wall timeout'):
                launcher.run_command([sys.executable,'-I','-S','-c','import time; time.sleep(10)'],
                    Path(tmp),dict(os.environ),Path(tmp)/'log',1)

    def test_log_limit_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            original=launcher.MAX_LOG_BYTES;launcher.MAX_LOG_BYTES=64
            try:
                with self.assertRaisesRegex(ValueError,'log byte limit'):
                    launcher.run_command([sys.executable,'-I','-S','-c','print("x"*1024)'],
                        Path(tmp),dict(os.environ),Path(tmp)/'log',5)
            finally: launcher.MAX_LOG_BYTES=original


class ManifestControls(unittest.TestCase):
    def test_command_capacity_767_accepts_and_768_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);_,_,document=self.fixture(root)
            template=document['commands'][0]
            document['commands']=[{**template,'id':'control%d'%index} for index in range(767)]
            _,selected=launcher.validate_document(document,'stdlib')
            self.assertEqual(selected,document['commands'])
            self.assertEqual(len(selected),767)
            document['commands'].append({**template,'id':'control767','group':'other'})
            with self.assertRaisesRegex(ValueError,'bounded command list required'):
                launcher.validate_document(document,'stdlib')

    def test_exact_fixture_directory_membership(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);directory=root/'author';directory.mkdir()
            (directory/'one.py').write_bytes(b'one')
            document={'fixtures':{'one':{'filename':'author/one.py','bytes':3,
                'sha256':hashlib.sha256(b'one').hexdigest()}},
                'fixture_directories':{'author':{'path':'author','members':['one']}}}
            rows=[{'argv':['${PYTHON}','${FIXTURE_DIR:author}'],'fixtures':['one']}]
            self.assertEqual(launcher.bind_fixtures(document,rows,root)['${FIXTURE_DIR:author}'],str(directory.resolve()))
            (directory/'extra.py').write_bytes(b'not authorized')
            with self.assertRaisesRegex(ValueError,'membership mismatch'):
                launcher.bind_fixtures(document,rows,root)

    def test_read_time_change_does_not_imply_content_change(self):
        raw=b'{"key": 1}'
        class GeneratedPath:
            read=False
            def stat(self):
                return SimpleNamespace(st_dev=1,st_ino=2,st_mode=0o100644,st_nlink=1,
                    st_size=len(raw),st_mtime_ns=100,st_ctime_ns=100,st_atime_ns=200 if self.read else 100)
            def open(self,mode):self.read=True;return io.BytesIO(raw)
        self.assertEqual(launcher.bounded_json(GeneratedPath()),{'key':1})
        self.assertEqual(launcher.pinned_read(GeneratedPath(),{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}),raw)

    def test_growth_during_read_is_bounded_before_refusal(self):
        requested=[]
        class BoundedStream(io.BytesIO):
            def read(self,size=-1):requested.append(size);return super().read(size)
        class GeneratedPath:
            def stat(self):
                return SimpleNamespace(st_dev=1,st_ino=2,st_mode=0o100644,st_nlink=1,
                    st_size=10,st_mtime_ns=100,st_ctime_ns=100)
            def open(self,mode):return BoundedStream(b'x'*10000)
        with self.assertRaises(ValueError):launcher.bounded_json(GeneratedPath())
        with self.assertRaises(ValueError):launcher.pinned_read(GeneratedPath(),{'bytes':10,'sha256':'0'*64})
        self.assertEqual(requested,[11,11])

    def fixture(self,root):
        source=root/'benchmarks/neural/TEST/implementations/control/test_control.py'
        source.parent.mkdir(parents=True)
        source.write_text('import unittest\nclass Checks(unittest.TestCase):\n def test_one(self): self.assertEqual(1+1,2)\nif __name__=="__main__": unittest.main()\n')
        path=source.relative_to(root).as_posix();raw=source.read_bytes()
        inventory=root/'benchmarks/integrity/source-ownership.json';inventory.parent.mkdir()
        inventory.write_text(json.dumps({'files':[{'path':path,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}]}))
        document={'schema':'parallel-source-controls/v1','groups':{'stdlib':{'python':sys.version.split()[0],'packages':{}}},
          'fixtures':{},'commands':[{'id':'one','task_id':'TEST','group':'stdlib','runner':'unittest',
          'expected_tests':1,'expected_skips':0,'argv':['${PYTHON}','-I','-B',path],
          'cwd':'.','test_paths':[path],'timeout_seconds':5}]}
        manifest=root/'manifest.json';manifest.write_text(json.dumps(document))
        return source,manifest,document

    def test_current_command_paths_have_artifact_ownership(self):
        document=json.loads((ROOT/'benchmarks/integrity/parallel-source-controls.v1.json').read_text())
        inventory=json.loads((ROOT/'benchmarks/integrity/source-ownership.json').read_text())
        owned={record['path'] for record in inventory['files']}
        invalid={row['id']:sorted(set(row['test_paths'])-owned) for row in document['commands']
                 if set(row['test_paths'])-owned}
        self.assertEqual(invalid,{})

    def test_framework_selection_inputs_are_not_artifact_paths(self):
        # Real top-level dispatcher, tiny stdlib-only source fixture. The registry
        # has its own inventory pin; trusted framework code is not artifact source.
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            source,manifest,document=self.fixture(root)
            registry=root/'benchmarks/registry.json';registry.write_text('{"selected":"v2"}\n')
            framework=root/'src/neurobench/cli.py';framework.parent.mkdir(parents=True)
            framework.write_text('import json\nfrom pathlib import Path\n'
                'def selected(root): return json.loads((root/"benchmarks/registry.json").read_text())["selected"]\n')
            source.write_text('import importlib.util,unittest\nfrom pathlib import Path\n'
                'root=Path.cwd()\n'
                'spec=importlib.util.spec_from_file_location("generated_framework",root/"src/neurobench/cli.py")\n'
                'framework=importlib.util.module_from_spec(spec);spec.loader.exec_module(framework)\n'
                'class Checks(unittest.TestCase):\n'
                ' def test_selected(self): self.assertEqual(framework.selected(root),"v2")\n'
                'if __name__=="__main__": unittest.main()\n')
            name=source.relative_to(root).as_posix();raw=source.read_bytes();registry_raw=registry.read_bytes()
            inventory={'registry':{'path':'benchmarks/registry.json','bytes':len(registry_raw),
                'sha256':hashlib.sha256(registry_raw).hexdigest()},'files':[
                {'path':name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}]}
            inventory_path=root/'benchmarks/integrity/source-ownership.json'
            inventory_path.write_text(json.dumps(inventory))
            command=document['commands'][0]
            def dispatch(label):
                manifest.write_text(json.dumps(document));out=base/label
                run=subprocess.run([sys.executable,'-I','-S','-B',str(ROOT/'scripts/maintenance/run_parallel_source_controls.py'),
                    '--root',str(root),'--manifest',str(manifest),'--group','stdlib','--output',str(out)],
                    capture_output=True,text=True,timeout=10)
                return run,out
            run,out=dispatch('positive')
            self.assertEqual(run.returncode,0,run.stderr)
            result=json.loads((out/'results.json').read_text())
            self.assertEqual(result['status'],'passed')
            self.assertEqual([(r['tests'],r['skips']) for r in result['completed']],[(1,0)])
            for index,framework_path in enumerate(('benchmarks/registry.json','src/neurobench/cli.py')):
                command['test_paths']=[name,framework_path]
                run,out=dispatch('unowned%d'%index)
                self.assertNotEqual(run.returncode,0)
                self.assertIn('test lacks current source ownership: '+framework_path,run.stderr)
                self.assertFalse(out.exists())  # No command log/process-output root was created.
            command['test_paths']=[name]
            inventory_path.write_text(json.dumps({**inventory,'files':[]}))
            run,out=dispatch('missing-owned')
            self.assertNotEqual(run.returncode,0)
            self.assertIn('test lacks current source ownership: '+name,run.stderr)
            self.assertFalse(out.exists())
            inventory_path.write_text(json.dumps(inventory))
            source.write_bytes(raw.replace(b'"v2"',b'"v3"'))
            run,out=dispatch('changed-owned')
            self.assertNotEqual(run.returncode,0)
            self.assertIn('source pin mismatch',run.stderr)
            self.assertFalse(out.exists())

    def test_complete_owned_source_control(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            _,manifest,_=self.fixture(root)
            result=launcher.run(root,manifest,'stdlib',base/'results')
            self.assertEqual((result[0]['tests'],result[0]['skips']),(1,0))

    def test_python_token_binds_nested_argument_and_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            source,manifest,document=self.fixture(root)
            source.write_text('import argparse, os, sys, unittest\nfrom pathlib import Path\n'
                'parser=argparse.ArgumentParser()\nparser.add_argument("--python",required=True)\n'
                'args=parser.parse_args()\nclass Checks(unittest.TestCase):\n'
                ' def test_selected_interpreter(self):\n'
                '  selected=Path(args.python).resolve(strict=True)\n'
                '  self.assertEqual(selected,Path(sys.executable).resolve(strict=True))\n'
                '  self.assertEqual(os.environ["CONTROL_PYTHON"],args.python)\n'
                'if __name__=="__main__": unittest.main(argv=[sys.argv[0]])\n')
            raw=source.read_bytes();path=source.relative_to(root).as_posix()
            (root/'benchmarks/integrity/source-ownership.json').write_text(json.dumps({'files':[
                {'path':path,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}]}))
            document['commands'][0]['argv'] += ['--python','${PYTHON}']
            document['commands'][0]['environment']={'CONTROL_PYTHON':'${PYTHON}'}
            manifest.write_text(json.dumps(document))
            result=launcher.run(root,manifest,'stdlib',base/'results')
            self.assertEqual((result[0]['tests'],result[0]['skips']),(1,0))
            document['commands'][0]['argv'][-1]='prefix-${PYTHON}'
            manifest.write_text(json.dumps(document))
            with patch.object(launcher,'run_command') as execute,self.assertRaisesRegex(
                    ValueError,'unresolved command placeholder'):
                launcher.run(root,manifest,'stdlib',base/'refused-results')
            execute.assert_not_called()
            self.assertFalse((base/'refused-results').exists())

    def test_meg_whole_artifact_token_materializes_owned_nested_output_and_logs(self):
        # Exercise the actual maintained runtime handler and the actual manifest
        # bootstrap. A tiny generated unittest driver replaces scientific work.
        public=json.loads((ROOT/'benchmarks/integrity/parallel-source-controls.v1.json').read_text())
        production=next(row for row in public['commands']
                        if row['id']=='PAPER-paper-method-add-010.command-09')
        self.assertEqual(production['argv'][-1],'${ARTIFACT_DIR}')
        self.assertEqual(production['argv'][4],'-c')
        driver_path=production['argv'][-2]
        self.assertTrue(driver_path.endswith('/tests_generic_classification/run_controls.py'))
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            _,manifest,document=self.fixture(root)
            source=root/driver_path;source.parent.mkdir(parents=True)
            source.write_text('import argparse,json,stat,sys,unittest\nfrom pathlib import Path\n'
                'p=argparse.ArgumentParser();p.add_argument("--output",required=True)\n'
                'args=p.parse_args();out=Path(args.output).resolve()\n'
                'if out.exists() or not out.parent.is_dir(): raise ValueError("fresh nested output required")\n'
                'with out.with_suffix(".log").open("x") as f: f.write("GENERATED DRIVER LOG\\n")\n'
                'out.mkdir(mode=0o700)\n'
                '(out/"CONTROL_RESULT.json").write_text(json.dumps({"generated_artifact_abi_only":True}))\n'
                'class GeneratedPathCheck(unittest.TestCase):\n'
                ' def test_owned_paths(self):\n'
                '  self.assertEqual(out.name,"meg-generic-classification")\n'
                '  self.assertEqual(out.parent.name,"PAPER-paper-method-add-010.command-09.artifacts")\n'
                '  self.assertEqual(stat.S_IMODE(out.parent.stat().st_mode),0o700)\n'
                'if __name__=="__main__": unittest.main(argv=[sys.argv[0]])\n')
            raw=source.read_bytes()
            (root/'benchmarks/integrity/source-ownership.json').write_text(json.dumps({'files':[
                {'path':driver_path,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}]}))
            selected={**production,'group':'stdlib','expected_tests':1,'timeout_seconds':5,
                      'test_paths':[driver_path]}
            document['commands']=[selected]
            manifest.write_text(json.dumps(document))
            result=launcher.run(root,manifest,'stdlib',base/'results')
            artifact=base/'results'/(selected['id']+'.artifacts')
            nested=artifact/'meg-generic-classification'
            outer_log=base/'results'/(selected['id']+'.log')
            self.assertEqual(result[0]['artifact_directory'],artifact.name)
            self.assertEqual((result[0]['tests'],result[0]['skips']),(1,0))
            self.assertEqual(json.loads((nested/'CONTROL_RESULT.json').read_text()),
                             {'generated_artifact_abi_only':True})
            self.assertEqual((artifact/'meg-generic-classification.log').read_text(),
                             'GENERATED DRIVER LOG\n')
            self.assertIn('Ran 1 test',outer_log.read_text())
            self.assertNotEqual(outer_log,(artifact/'meg-generic-classification.log'))
            with patch.object(launcher,'run_command') as execute,self.assertRaisesRegex(
                    ValueError,'fresh output directory required'):
                launcher.run(root,manifest,'stdlib',base/'results')
            execute.assert_not_called()
            selected['argv']=['${PYTHON}','-I','-S','-B',driver_path,'--output',
                              '${ARTIFACT_DIR}/meg-generic-classification']
            manifest.write_text(json.dumps(document))
            with patch.object(launcher,'run_command') as execute,self.assertRaisesRegex(
                    ValueError,'unresolved command placeholder'):
                launcher.run(root,manifest,'stdlib',base/'legacy-refused')
            execute.assert_not_called()
            self.assertFalse((base/'legacy-refused').exists())

    def test_mixed_stream_mutant_summary_keeps_actual_order_under_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            source,manifest,_=self.fixture(root)
            source.write_text('print("Ran 2 tests in 0s\\nFAILED (failures=1)")\n'+source.read_text())
            raw=source.read_bytes();path=source.relative_to(root).as_posix()
            (root/'benchmarks/integrity/source-ownership.json').write_text(json.dumps({'files':[
                {'path':path,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}]}))
            result=launcher.run(root,manifest,'stdlib',base/'results')
            self.assertEqual(result[0]['tests'],1)

    def test_changed_source_fails_before_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            source,manifest,_=self.fixture(root);source.write_text('raise AssertionError("must not execute")')
            with self.assertRaisesRegex(ValueError,'source (size|pin) mismatch'):
                launcher.run(root,manifest,'stdlib',base/'results')
            self.assertFalse((base/'results').exists())

        # N001's projection suite executes a predecessor packet/metric closure.
        # Authenticate those runtime members before any command can start.
        prefix='benchmarks/neural/NEURAL-001/implementations/'
        expected_paths=[prefix+suffix for suffix in (
            'opaque-delivery-v1/test_delivery_projection.py',
            'opaque-delivery-v1/delivery_projection.py',
            'programme-source/implementation-v1/correction-v3/package/support/__init__.py',
            'programme-source/implementation-v1/correction-v3/package/support/packets.py',
            'programme-source/implementation-v1/correction-v3/package/support/score_core.py',
            'programme-source/implementation-v1/correction-v3/package/support/store-v1/packet_store.py')]
        current=json.loads((ROOT/'benchmarks/integrity/parallel-source-controls.v1.json').read_text())
        rows=[row for row in current['commands'] if row['id']=='NEURAL-001.command-01']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['test_paths'],expected_paths)
        generated=b'# generated dependent source\n'
        cases=[(None,None)]+[(path,defect) for path in expected_paths for defect in ('changed','missing')]
        for affected,defect in cases:
            with self.subTest(path=affected,defect=defect), tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp).resolve();root=base/'repo';root.mkdir()
                files=[]
                for name in expected_paths:
                    member=root/name;member.parent.mkdir(parents=True,exist_ok=True)
                    member.write_bytes(generated)
                    files.append({'path':name,'bytes':len(generated),
                                  'sha256':hashlib.sha256(generated).hexdigest()})
                inventory=root/'benchmarks/integrity/source-ownership.json'
                inventory.parent.mkdir(parents=True)
                inventory.write_text(json.dumps({'files':files}))
                # This synthetic admission probe never imports benchmark code or NumPy.
                # The actual command's interpreter/package profile is unchanged.
                document={'schema':'parallel-source-controls/v1',
                    'groups':{'numpy':{'python':sys.version.split()[0],'packages':{}}},
                    'fixtures':{},'commands':rows}
                manifest=root/'manifest.json';manifest.write_text(json.dumps(document))
                if defect=='changed':
                    (root/affected).write_bytes(generated.replace(b'generated',b'Generated'))
                elif defect=='missing':
                    (root/affected).unlink()
                output=base/'results'
                with patch.object(launcher,'run_command',return_value=('Ran 7 tests in 0.001s\n\nOK\n',0.001)) as execute:
                    if defect is None:
                        result=launcher.run(root,manifest,'numpy',output)
                        execute.assert_called_once()
                        self.assertEqual((result[0]['tests'],result[0]['skips']),(7,0))
                    else:
                        with self.assertRaises((ValueError,OSError)):
                            launcher.run(root,manifest,'numpy',output)
                        execute.assert_not_called()
                        self.assertFalse(output.exists())

    def test_missing_fixture_fails_before_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            _,manifest,document=self.fixture(root)
            document['commands'][0]['fixtures']=['author-source'];manifest.write_text(json.dumps(document))
            with self.assertRaisesRegex(ValueError,'required source fixture unavailable'):
                launcher.run(root,manifest,'stdlib',base/'results')

    def test_path_escape_and_link_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'outside').write_text('x');(root/'linked').symlink_to(root/'outside')
            for value in ('../outside','/tmp/file','a/../outside','linked'):
                with self.subTest(value=value),self.assertRaises(ValueError):launcher.local(root,value)

    def test_zero_skips_required_in_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);_,_,document=self.fixture(root)
            document['commands'][0]['expected_skips']=1
            with self.assertRaisesRegex(ValueError,'may not skip'):launcher.validate_document(document,'stdlib')

    def test_duplicate_ids_and_empty_groups_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);_,_,document=self.fixture(root)
            document['commands']*=2
            with self.assertRaisesRegex(ValueError,'unique command'):launcher.validate_document(document,'stdlib')
            document['commands']=document['commands'][:1]
            document['commands'][0]['group']='other'
            with self.assertRaisesRegex(ValueError,'empty environment'):launcher.validate_document(document,'stdlib')

    def test_environment_cannot_override_thread_or_import_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);_,_,document=self.fixture(root)
            for name in ('OPENBLAS_NUM_THREADS','PYTHONPATH','PYTEST_ADDOPTS'):
                document['commands'][0]['environment']={name:'unsafe'}
                with self.subTest(name=name),self.assertRaisesRegex(ValueError,'enforced invariant'):
                    launcher.validate_document(document,'stdlib')


    def test_neural002_runtime_dependencies_gate_complete_group(self):
        # Exercise source admission for the complete real group, never task code.
        prefix = 'benchmarks/neural/NEURAL-002/implementations/'
        paths = [prefix + suffix for suffix in (
            'content-identity-v1/test_content_identity.py',
            'content-identity-v1/content_identity.py',
            'registered-runtime/SOURCES.json')]
        current_body = (ROOT / 'benchmarks/integrity/parallel-source-controls.v1.json').read_bytes()
        current = json.loads(current_body)
        selected = [row for row in current['commands'] if row['group'] == 'stdlib-a']
        target = [row for row in selected if row['id'] == 'NEURAL-002.command-01']
        self.assertEqual(len(target), 1)
        expected = {
            'argv': ['${PYTHON}', '-I', '-B', paths[0]], 'cwd': '.',
            'expected_tests': 8, 'expected_skips': 0, 'runner': 'unittest',
            'timeout_seconds': 180, 'id': 'NEURAL-002.command-01',
            'task_id': 'NEURAL-002', 'group': 'stdlib-a',
            'test_paths': paths, 'fixtures': []}
        self.assertEqual(target[0], expected)
        self.assertEqual(current['groups']['stdlib-a']['python'], '3.11.18')
        self.assertEqual(current['groups']['stdlib-a']['packages'], {})
        before_rows = json.loads(json.dumps(selected))
        next(row for row in before_rows if row['id'] == expected['id'])['test_paths'] = paths[:1]
        original_union = {name for row in before_rows for name in row['test_paths']}
        self.assertIn(paths[0], original_union)
        uncovered_before = set(paths) - original_union
        self.assertEqual([row['id'] for row in before_rows], [row['id'] for row in selected])
        restored = json.loads(json.dumps(before_rows))
        next(row for row in restored if row['id'] == expected['id'])['test_paths'] = paths
        self.assertEqual(restored, selected)

        # Only generated file bodies, fixture pins and the synthetic interpreter
        # profile differ. Every command, argument, path and fixture ID is retained.
        generated = b'# generated source dependency\n'
        fixture_body = b'generated source fixture\n'
        names = sorted(original_union | set(paths))
        self.assertNotIn('benchmarks/integrity/source-ownership.json', names)
        fixture_ids = sorted({name for row in selected for name in row.get('fixtures', [])})
        fixture_specs = {name: dict(current['fixtures'][name],
            bytes=len(fixture_body), sha256=hashlib.sha256(fixture_body).hexdigest())
            for name in fixture_ids}
        profile = {'python': sys.version.split()[0], 'packages': {},
                   'scope': 'Synthetic source-admission probe; no benchmark execution.'}
        common = {'schema': 'parallel-source-controls/v1',
                  'groups': {'stdlib-a': profile}, 'fixtures': fixture_specs,
                  'fixture_directories': current.get('fixture_directories', {})}
        documents = {'before': dict(common, commands=before_rows),
                     'after': dict(common, commands=selected)}
        bodies = {state: json.dumps(document, sort_keys=True).encode()
                  for state, document in documents.items()}
        inventory_body = json.dumps({'files': [
            {'path': name, 'bytes': len(generated),
             'sha256': hashlib.sha256(generated).hexdigest()} for name in names]},
            sort_keys=True).encode()
        conditions = [(None, 'healthy')] + [
            (name, defect) for name in paths for defect in ('changed', 'missing')]
        # One fixture construction, two reusable manifests, three mutations and
        # six restorations. File metadata and empty directories contain no bodies.
        write_bound = (sum(map(len, bodies.values())) + len(inventory_body)
                       + (len(names) + 9) * len(generated)
                       + len(fixture_ids) * len(fixture_body))
        occurrences = max(sum(len(row['test_paths']) for row in rows)
                          for rows in (before_rows, selected))
        read_bound = len(current_body) + 14 * (
            max(map(len, bodies.values())) + len(inventory_body)
            + occurrences * len(generated) + len(fixture_ids) * len(fixture_body))
        self.assertLessEqual(write_bound, 1024 * 1024)
        self.assertLessEqual(read_bound, 12 * 1024 * 1024)
        print(json.dumps({'control': 'neural002-source-admission', 'phase': 'prospective',
            'group_commands': len(selected), 'generated_source_files': len(names),
            'fixture_ids': fixture_ids, 'conditions': 7, 'launcher_calls': 14,
            'uncovered_before': sorted(uncovered_before),
            'write_bytes_upper_bound': write_bound,
            'read_bytes_upper_bound': read_bound,
            'scientific_qualification': False}), flush=True)

        class ReachedGeneratedLaunch(RuntimeError):
            pass

        observed = []
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base / 'repo'
            root.mkdir()
            fixtures = base / 'fixtures'
            fixtures.mkdir()
            for name in names:
                member = root / name
                member.parent.mkdir(parents=True, exist_ok=True)
                member.write_bytes(generated)
            for row in selected:
                (root / row['cwd']).mkdir(parents=True, exist_ok=True)
            inventory = root / 'benchmarks/integrity/source-ownership.json'
            inventory.parent.mkdir(parents=True, exist_ok=True)
            inventory.write_bytes(inventory_body)
            for spec in fixture_specs.values():
                member = fixtures / spec['filename']
                member.parent.mkdir(parents=True, exist_ok=True)
                member.write_bytes(fixture_body)
            manifests = {}
            for state, body in bodies.items():
                manifests[state] = root / ('generated-' + state + '.json')
                manifests[state].write_bytes(body)
            for index, (affected, defect) in enumerate(conditions):
                if defect == 'changed':
                    (root / affected).write_bytes(generated.replace(b'generated', b'Generated'))
                elif defect == 'missing':
                    (root / affected).unlink()
                try:
                    for state in ('before', 'after'):
                        with self.subTest(path=affected, defect=defect, state=state):
                            reaches_launch = (defect == 'healthy'
                                or (state == 'before' and affected in uncovered_before))
                            output = base / ('output-%s-%s' % (index, state))
                            with patch.object(launcher, 'run_command',
                                    side_effect=ReachedGeneratedLaunch('No task is executed')) as execute:
                                if reaches_launch:
                                    with self.assertRaises(ReachedGeneratedLaunch):
                                        launcher.run(root, manifests[state], 'stdlib-a',
                                                     output, fixtures)
                                    execute.assert_called_once()
                                    self.assertTrue(output.is_dir())
                                    self.assertEqual(list(output.iterdir()), [])
                                    outcome = 'mocked_first_launch'
                                else:
                                    reason = ('source pin mismatch' if defect == 'changed'
                                              else 'missing control path: ' + re.escape(affected))
                                    with self.assertRaisesRegex(ValueError, reason):
                                        launcher.run(root, manifests[state], 'stdlib-a',
                                                     output, fixtures)
                                    execute.assert_not_called()
                                    self.assertFalse(output.exists())
                                    outcome = 'refused_before_launch'
                            record = {'control': 'neural002-source-admission',
                                'phase': 'observed', 'condition': index, 'path': affected,
                                'defect': defect, 'state': state, 'outcome': outcome,
                                'command_launches': execute.call_count,
                                'output_created': output.exists(), 'task_execution': False}
                            observed.append(record)
                            print(json.dumps(record, sort_keys=True), flush=True)
                finally:
                    if affected is not None:
                        (root / affected).write_bytes(generated)
        self.assertEqual(len(observed), 14)
        self.assertEqual(sum(row['command_launches'] for row in observed),
                         2 + 2 * len(uncovered_before))

    def test_neural003_runtime_dependencies_gate_complete_group(self):
        """Generated group admission only; never import or launch task implementations."""
        group = 'stdlib-b'
        identifier = 'NEURAL-003.command-01'
        prefix = 'benchmarks/neural/NEURAL-003/implementations/'
        source_paths = [prefix + suffix for suffix in (
            'original-identity-v2/test_identity.py',
            'original-identity-v2/neural003_identity/__init__.py',
            'original-identity-v2/neural003_identity/partition.py',
            'original-identity-v2/neural003_identity/reference.py',
            'causal-reaction-time/neural003/partition.py',
            'causal-reaction-time/neural003/prediction_schema.py',
            'causal-reaction-time/neural003/reference.py')]
        current = json.loads((ROOT / 'benchmarks/integrity/parallel-source-controls.v1.json').read_text())
        rows = [row for row in current['commands'] if row['group'] == group]
        targets = [row for row in rows if row['id'] == identifier]
        self.assertEqual(len(targets), 1)
        expected = {
            'argv': ['${PYTHON}', '-I', '-B', source_paths[0], '-v'],
            'cwd': '.', 'expected_tests': 9, 'expected_skips': 0,
            'runner': 'unittest', 'timeout_seconds': 180, 'id': identifier,
            'task_id': 'NEURAL-003', 'group': group, 'test_paths': source_paths,
            'fixtures': []}
        self.assertEqual(targets[0], expected)
        before_rows = json.loads(json.dumps(rows))
        next(row for row in before_rows if row['id'] == identifier)['test_paths'] = source_paths[:1]
        before_members = {name for row in before_rows for name in row['test_paths']}
        after_members = {name for row in rows for name in row['test_paths']}
        self.assertEqual(after_members, before_members | set(source_paths))
        required_fixtures = {name for row in rows for name in row.get('fixtures', [])}
        generated = b'# generated N003 admission source\n'
        changed = generated.replace(b'generated', b'Generated', 1)
        self.assertEqual(len(generated), len(changed))
        self.assertNotEqual(generated, changed)
        fixture_bodies = {name: ('generated fixture: ' + name + '\n').encode()
                          for name in required_fixtures}
        documents = {}
        encoded = {}
        for version, selected_rows in (('before', before_rows), ('after', rows)):
            document = json.loads(json.dumps(current))
            document['commands'] = selected_rows
            # Only this generated admission fixture uses the local interpreter.
            # The production document and all command descriptors remain unchanged.
            document['groups'][group]['python'] = sys.version.split()[0]
            document['groups'][group]['packages'] = {}
            for name, body in fixture_bodies.items():
                document['fixtures'][name]['bytes'] = len(body)
                document['fixtures'][name]['sha256'] = hashlib.sha256(body).hexdigest()
            documents[version] = document
            encoded[version] = json.dumps(document).encode()
        before_comparison = json.loads(encoded['before'])
        next(row for row in before_comparison['commands'] if row['id'] == identifier)['test_paths'] = source_paths
        self.assertEqual(before_comparison, documents['after'])
        inventory_rows = [{'path': name, 'bytes': len(generated),
                           'sha256': hashlib.sha256(generated).hexdigest()}
                          for name in sorted(after_members)]
        inventory_body = json.dumps({'files': inventory_rows}).encode()
        self.assertNotIn('benchmarks/integrity/source-ownership.json', after_members)
        conditions = [(None, 'healthy')] + [
            (name, defect) for name in source_paths for defect in ('changed', 'missing')]
        source_read_bounds = {
            version: sum(len(generated) for row in document['commands'] for _ in row['test_paths'])
            for version, document in documents.items()}
        fixture_read_bound = sum(map(len, fixture_bodies.values()))
        logical_read_bound = sum(
            len(encoded[version]) + len(inventory_body) + source_read_bounds[version] + fixture_read_bound
            for _ in conditions for version in ('before', 'after'))
        cumulative_write_bound = (sum(map(len, encoded.values())) + len(inventory_body)
                                  + len(after_members) * len(generated) + fixture_read_bound
                                  + 3 * len(source_paths) * len(generated))
        self.neural003_admission_evidence = {
            'scope': 'generated complete-group source admission only',
            'group': group, 'group_command_ids': [row['id'] for row in rows],
            'group_commands': len(rows), 'before_source_members': len(before_members),
            'after_source_members': len(after_members),
            'fixture_ids': sorted(required_fixtures),
            'uncovered_before': [name for name in source_paths if name not in before_members],
            'fixture_logical_read_bound': logical_read_bound,
            'fixture_cumulative_write_bound': cumulative_write_bound,
            'cases': [], 'task_commands_executed': 0, 'scientific_qualification': False}

        class FirstLaunchReached(Exception):
            pass

        with tempfile.TemporaryDirectory(prefix='neural003-group-admission-') as temporary:
            base = Path(temporary).resolve()
            root, fixtures, outputs = (base / name for name in ('repo', 'fixtures', 'outputs'))
            root.mkdir(); fixtures.mkdir(); outputs.mkdir()
            for name in sorted(after_members):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(generated)
            for row in rows:
                (root / row['cwd']).mkdir(parents=True, exist_ok=True)
            inventory = root / 'benchmarks/integrity/source-ownership.json'
            inventory.parent.mkdir(parents=True, exist_ok=True)
            inventory.write_bytes(inventory_body)
            for name, body in fixture_bodies.items():
                path = fixtures / current['fixtures'][name]['filename']
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
            manifests = {}
            for version, body in encoded.items():
                manifests[version] = base / (version + '.json')
                manifests[version].write_bytes(body)
            for index, (affected, defect) in enumerate(conditions):
                try:
                    if defect == 'changed':
                        (root / affected).write_bytes(changed)
                    elif defect == 'missing':
                        (root / affected).unlink()
                    for version in ('before', 'after'):
                        output = outputs / ('%02d-%s' % (index, version))
                        expected_launch = (defect == 'healthy' or
                                           (version == 'before' and affected not in before_members))
                        sentinel = FirstLaunchReached('N003 first mocked command reached')
                        with self.subTest(path=affected, defect=defect, version=version):
                            observed = None
                            reason = None
                            with patch.object(launcher, 'run_command', side_effect=sentinel) as execute:
                                try:
                                    launcher.run(root, manifests[version], group, output, fixtures)
                                except FirstLaunchReached as error:
                                    self.assertIs(error, sentinel)
                                    observed = 'first_mocked_launch'
                                except ValueError as error:
                                    observed = 'source_refused'
                                    reason = str(error)
                                else:
                                    self.fail('The generated probe must stop at admission or mocked first launch')
                                record = {'condition': index, 'path': affected, 'defect': defect,
                                          'version': version, 'expected_launch': expected_launch,
                                          'observed': observed, 'reason': reason,
                                          'mock_calls': execute.call_count, 'output_exists': output.exists()}
                                self.neural003_admission_evidence['cases'].append(record)
                                self.assertEqual(observed, 'first_mocked_launch' if expected_launch else 'source_refused')
                                self.assertEqual(execute.call_count, 1 if expected_launch else 0)
                                self.assertEqual(output.exists(), expected_launch)
                                if expected_launch:
                                    self.assertEqual(execute.call_args.args[3].stem, rows[0]['id'])
                                    self.assertEqual(list(output.iterdir()), [])
                                else:
                                    expected_reason = ('source pin mismatch' if defect == 'changed'
                                                       else 'missing control path: ' + affected)
                                    self.assertEqual(reason, expected_reason)
                finally:
                    if affected is not None:
                        (root / affected).write_bytes(generated)
        self.assertEqual(len(self.neural003_admission_evidence['cases']), 2 * len(conditions))

    def test_neural004_runtime_dependencies_gate_complete_group(self):
        first='benchmarks/neural/NEURAL-004/implementations/paired-contrasts-v1/'
        parent=('benchmarks/neural/NEURAL-004/implementations/programme-source/'
                'implementation-v1/central-integration/successor-v3/effective-parent/')
        expected_paths=[first+'test_paired_contrasts.py',first+'paired_contrasts.py']+[
            parent+name for name in ('__init__.py','grading.py','common.py','investigator.py',
                'physical/__init__.py','physical/wire.py','policies.py','execution.py',
                'physical/investigator_wire.py','failures.py','physical/transport.py',
                'authority.py','physical/store.py')]
        raw=(ROOT/'benchmarks/integrity/parallel-source-controls.v1.json').read_bytes()
        production=json.loads(raw)
        group='stdlib-a';identifier='NEURAL-004.command-01'
        complete_rows=[row for row in production['commands'] if row['group']==group]
        target_rows=[row for row in complete_rows if row['id']==identifier]
        self.assertEqual(len(target_rows),1)
        self.assertEqual(target_rows[0]['test_paths'],expected_paths)
        expected_row={'argv':['${PYTHON}','-I','-B',expected_paths[0],'-v'],
            'cwd':'.','expected_tests':8,'expected_skips':0,'runner':'unittest',
            'timeout_seconds':180,'id':identifier,'task_id':'NEURAL-004','group':group,
            'test_paths':expected_paths,'fixtures':[]}
        self.assertEqual(target_rows[0],expected_row)
        # Preserve the whole current group, including unrelated commands and fixtures.
        # Only these generated admission fixtures use the actual local interpreter.
        after=json.loads(json.dumps(production))
        after['commands']=json.loads(json.dumps(complete_rows))
        after['groups'][group]={'python':sys.version.split()[0],'packages':{},
            'scope':'Generated admission fixture only; production profile unchanged.'}
        generated=b'# generated N004 source\n'
        generated_pin={'bytes':len(generated),'sha256':hashlib.sha256(generated).hexdigest()}
        required=sorted({name for row in complete_rows for name in row.get('fixtures', [])})
        for name in required:
            after['fixtures'][name].update(generated_pin)
        before=json.loads(json.dumps(after))
        next(row for row in before['commands'] if row['id']==identifier)['test_paths']=expected_paths[:1]
        before_paths={name for row in before['commands'] for name in row['test_paths']}
        after_paths={name for row in after['commands'] for name in row['test_paths']}
        self.assertEqual([row['id'] for row in before['commands']],
                         [row['id'] for row in complete_rows])
        compare=json.loads(json.dumps(before))
        next(row for row in compare['commands'] if row['id']==identifier)['test_paths']=expected_paths
        self.assertEqual(compare,after)
        manifest_bodies={name:json.dumps(value,sort_keys=True).encode()
                         for name,value in (('before',before),('after',after))}
        inventory_body=json.dumps({'files':[dict(path=name,**generated_pin)
                                           for name in sorted(after_paths)]},sort_keys=True).encode()
        conditions=[(None,'healthy')]+[(name,defect) for name in expected_paths
                                      for defect in ('changed','missing')]
        # Upper bounds include repeated real admission reads, not only fixture sizes.
        per_variant_reads={name:len(manifest_bodies[name])+1+len(inventory_body)+1+
            (sum(len(row['test_paths']) for row in value['commands'])+len(required))*(len(generated)+1)
            for name,value in (('before',before),('after',after))}
        write_bound=(sum(map(len,manifest_bodies.values()))+len(inventory_body)+
                     (len(after_paths)+len(required)+3*len(expected_paths))*len(generated))
        evidence={'schema':'neural004-complete-group-admission/v1',
            'production_manifest':{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()},
            'group':group,'command_ids':[row['id'] for row in complete_rows],
            'before_source_paths':len(before_paths),'after_source_paths':len(after_paths),
            'fixture_ids':required,'production_profile':production['groups'][group],
            'generated_profile':after['groups'][group],
            'conditions':len(conditions),'planned_launcher_calls':2*len(conditions),
            'generated_fixture_write_bound':write_bound,
            'generated_admission_read_bound':len(raw)+len(conditions)*sum(per_variant_reads.values()),
            'before_runtime_coverage':{name:name in before_paths for name in expected_paths[1:]},
            'mocked_function':'launcher.run_command','benchmark_calls':0,'cases':[]}
        self._neural004_runtime_admission_evidence=evidence
        class Neural004FirstLaunchReached(RuntimeError):
            pass
        with tempfile.TemporaryDirectory(prefix='neural004-complete-group-') as tmp:
            base=Path(tmp).resolve();root=base/'repo';root.mkdir()
            fixture_root=base/'fixtures';fixture_root.mkdir()
            for name in sorted(after_paths):
                member=root/name;member.parent.mkdir(parents=True,exist_ok=True)
                member.write_bytes(generated)
            for row in complete_rows:
                (root/row['cwd']).mkdir(parents=True,exist_ok=True)
            for name in required:
                member=fixture_root/after['fixtures'][name]['filename']
                member.parent.mkdir(parents=True,exist_ok=True);member.write_bytes(generated)
            inventory=root/'benchmarks/integrity/source-ownership.json'
            inventory.parent.mkdir(parents=True,exist_ok=True);inventory.write_bytes(inventory_body)
            manifests={}
            for name,body in manifest_bodies.items():
                path=base/(name+'.json');path.write_bytes(body);manifests[name]=path
            for index,(affected,defect) in enumerate(conditions):
                member=root/affected if affected is not None else None
                try:
                    if defect=='changed':
                        member.write_bytes(generated.replace(b'generated',b'Generated'))
                    elif defect=='missing':
                        member.unlink()
                    for variant in ('before','after'):
                        with self.subTest(source=affected,defect=defect,variant=variant):
                            # Future independent coverage may make the old group refuse too.
                            expect_launch=(affected is None or
                                           (variant=='before' and affected not in before_paths))
                            output=base/('output-%d-%s'%(index,variant));calls=[]
                            def reached(argv,cwd,environment,log,seconds):
                                calls.append(log.stem)
                                raise Neural004FirstLaunchReached('generated first-launch sentinel')
                            with patch.object(launcher,'run_command',side_effect=reached) as execute:
                                if expect_launch:
                                    with self.assertRaises(Neural004FirstLaunchReached):
                                        launcher.run(root,manifests[variant],group,output,fixture_root)
                                    execute.assert_called_once()
                                    self.assertEqual(calls,[complete_rows[0]['id']])
                                    self.assertTrue(output.is_dir())
                                    self.assertEqual(list(output.iterdir()),[])
                                    output.rmdir();outcome='first_launch_sentinel'
                                else:
                                    with self.assertRaises((ValueError,OSError)) as refusal:
                                        launcher.run(root,manifests[variant],group,output,fixture_root)
                                    if defect=='changed':
                                        self.assertIn('source pin mismatch',str(refusal.exception))
                                    execute.assert_not_called();self.assertEqual(calls,[])
                                    self.assertFalse(output.exists());outcome='refused_before_output'
                            evidence['cases'].append({'source':affected,'defect':defect,
                                'variant':variant,'expected_launch':expect_launch,'outcome':outcome})
                finally:
                    if member is not None:
                        member.write_bytes(generated)
        self.assertEqual(len(evidence['cases']),2*len(conditions))

    def test_neural008_paired_program_dependencies_gate_complete_group(self):
        """Generated admission comparison; no benchmark command is executed."""
        group='numpy226'
        identifier='NEURAL-008.command-02'
        expected_paths=[
            'benchmarks/neural/NEURAL-008/implementations/paired-program-v1/tests/test_program.py',
            'benchmarks/neural/NEURAL-008/implementations/paired-program-v1/SOURCE.json',
            'benchmarks/neural/NEURAL-008/implementations/paired-program-v1/common.py',
            'benchmarks/neural/NEURAL-008/implementations/paired-program-v1/prepare.py',
            'benchmarks/neural/NEURAL-008/implementations/paired-program-v1/run.py',
            'benchmarks/neural/NEURAL-008/implementations/paired-program-v1/worker.py',
            'benchmarks/neural/NEURAL-008/implementations/paired-program-v1/INPUTS.json',
            'benchmarks/neural/NEURAL-007/implementations/whole-night-programme/program/vendor_transport/__init__.py',
            'benchmarks/neural/NEURAL-007/implementations/whole-night-programme/program/vendor_transport/engine.py',
            'benchmarks/neural/NEURAL-007/implementations/whole-night-programme/program/vendor_transport/bounds.py',
            'benchmarks/neural/NEURAL-007/implementations/whole-night-programme/program/vendor_transport/contract.py',
            'benchmarks/neural/NEURAL-007/implementations/whole-night-programme/program/vendor_transport/archive.py',
            'benchmarks/neural/NEURAL-007/implementations/whole-night-programme/program/vendor_transport/holder.py',
            'benchmarks/neural/NEURAL-007/implementations/whole-night-programme/program/vendor_transport/provider.py',
            'benchmarks/neural/NEURAL-007/implementations/whole-night-programme/program/vendor_transport/SOURCE_MANIFEST.json',
            'benchmarks/neural/NEURAL-008/implementations/finite-paired-scorer/score.py',
            'benchmarks/neural/NEURAL-008/implementations/finite-paired-scorer/target_identity.json',
            'benchmarks/neural/NEURAL-008/implementations/finite-paired-scorer/neural008_vendor/__init__.py',
            'benchmarks/neural/NEURAL-008/implementations/finite-paired-scorer/neural008_vendor/candidate_adapter.py',
            'benchmarks/neural/NEURAL-008/implementations/finite-paired-scorer/neural008_vendor/paired_core.py',
        ]
        production=launcher.bounded_json(ROOT/'benchmarks/integrity/parallel-source-controls.v1.json')
        rows=[row for row in production['commands'] if row['group']==group]
        targets=[row for row in rows if row['id']==identifier]
        self.assertEqual(len(targets),1)
        self.assertEqual(targets[0]['test_paths'],expected_paths)
        self.assertEqual(targets[0]['expected_tests'],8)
        self.assertEqual(targets[0]['timeout_seconds'],120)
        self.assertEqual(targets[0]['argv'],['${PYTHON}','-I','-B',expected_paths[0]])
        self.assertLessEqual(len(rows),128)
        before_rows=json.loads(json.dumps(rows))
        next(row for row in before_rows if row['id']==identifier)['test_paths']=expected_paths[:1]
        before_paths={name for row in before_rows for name in row['test_paths']}
        source_names=sorted({name for row in rows for name in row['test_paths']})
        self.assertLessEqual(len(source_names),256)
        fixture_ids=sorted({name for row in rows for name in row.get('fixtures', [])})
        self.assertLessEqual(len(fixture_ids),64)
        generated=b'# generated neural008 admission source\n'
        changed=generated.replace(b'generated',b'Generated')
        self.assertEqual(len(generated),len(changed))
        source_pin={'bytes':len(generated),'sha256':hashlib.sha256(generated).hexdigest()}
        fixture_specs={name:dict(production['fixtures'][name],**source_pin) for name in fixture_ids}
        # Production package/interpreter settings remain untouched. Only these
        # generated, never-executed fixture groups use the current interpreter.
        fixture_profile={'python':sys.version.split()[0],'packages':{}}
        documents={label:{'schema':production['schema'],'groups':{group:fixture_profile},
            'commands':members,'fixtures':fixture_specs,
            'fixture_directories':production.get('fixture_directories',{})}
            for label,members in [('before',before_rows),('after',rows)]}
        bodies={label:json.dumps(value,sort_keys=True).encode() for label,value in documents.items()}
        inventory_body=json.dumps({'files':[dict(path=name,**source_pin) for name in source_names]},sort_keys=True).encode()
        self.assertLessEqual(max(map(len,bodies.values())),65536)
        self.assertLessEqual(len(inventory_body),65536)
        conditions=[(None,'healthy')]+[(name,defect) for name in expected_paths for defect in ('changed','missing')]
        calls=2*len(conditions)
        # Count cumulative writes, including every replacement/restoration, and
        # bound real reader bodies before creating any fixture payload.
        payload_write_bound=(sum(map(len,bodies.values()))+len(inventory_body)
            +(len(source_names)+len(fixture_ids)+3*len(expected_paths))*len(generated))
        source_read_declarations = max(
            sum(len(row['test_paths']) for row in members)
            for members in (before_rows, rows)
        )
        reader_body_bound = (launcher.MAX_MANIFEST_BYTES + calls * (
            max(map(len, bodies.values())) + len(inventory_body)
            + (source_read_declarations + len(fixture_ids)) * (len(generated) + 1)
        ))
        self.assertLessEqual(payload_write_bound,262144)
        self.assertLessEqual(reader_body_bound,16*1024*1024)
        evidence=[]
        class FirstLaunchReached(RuntimeError):
            pass
        with tempfile.TemporaryDirectory(prefix='neural008-admission-') as tmp:
            base=Path(tmp).resolve();root=base/'repo';root.mkdir()
            fixtures=base/'fixtures';fixtures.mkdir()
            for name in source_names:
                launcher.relative(name)
                member=root/name;member.parent.mkdir(parents=True,exist_ok=True)
                member.write_bytes(generated)
            for row in rows:
                launcher.relative(row['cwd'])
                (root/row['cwd']).mkdir(parents=True,exist_ok=True)
            for spec in fixture_specs.values():
                launcher.relative(spec['filename'])
                member=fixtures/spec['filename'];member.parent.mkdir(parents=True,exist_ok=True)
                member.write_bytes(generated)
            inventory=root/'benchmarks/integrity/source-ownership.json'
            inventory.parent.mkdir(parents=True,exist_ok=True);inventory.write_bytes(inventory_body)
            manifests={label:base/(label+'.json') for label in documents}
            for label,path in manifests.items():path.write_bytes(bodies[label])
            for condition_index,(affected,defect) in enumerate(conditions):
                if defect=='changed':(root/affected).write_bytes(changed)
                elif defect=='missing':(root/affected).unlink()
                try:
                    for label in ('before','after'):
                        output=base/('result-%02d-%s' % (condition_index,label))
                        expected=('launch' if defect=='healthy' or
                                  (label=='before' and affected not in before_paths) else 'refused')
                        observed='returned';error_type=None;error_text=None
                        with self.subTest(condition=condition_index,variant=label,path=affected,defect=defect):
                            with patch.object(launcher,'run_command',
                                    side_effect=FirstLaunchReached('NEURAL008_GENERATED_FIRST_LAUNCH_ONLY')) as launch:
                                try:
                                    launcher.run(root,manifests[label],group,output,fixtures)
                                except FirstLaunchReached as error:
                                    observed='launch';error_type=type(error).__name__;error_text=str(error)
                                except (ValueError,OSError) as error:
                                    observed='refused';error_type=type(error).__name__;error_text=str(error)
                                record={'condition':condition_index,'variant':label,'path':affected,'defect':defect,
                                    'expected':expected,'observed':observed,'launch_calls':launch.call_count,
                                    'output_created':output.exists(),'error_type':error_type,
                                    'error':None if error_text is None else error_text[:256]}
                                evidence.append(record)
                                self.assertEqual(observed,expected)
                                self.assertEqual(launch.call_count,1 if expected=='launch' else 0)
                                self.assertEqual(output.exists(),expected=='launch')
                finally:
                    if affected is not None:(root/affected).write_bytes(generated)
        self.assertEqual(len(evidence),calls)
        report={'schema':'neural008_complete_group_source_admission/v1','group':group,
            'command_id':identifier,'complete_group_ids':[row['id'] for row in rows],
            'complete_group_commands':len(rows),'complete_source_files':len(source_names),
            'fixture_ids':fixture_ids,'conditions':len(conditions),'launcher_calls':calls,
            'new_runtime_paths_missing_from_before_group':sorted(set(expected_paths[1:])-before_paths),
            'production_profile':production['groups'][group],'fixture_profile':fixture_profile,
            'prospective_payload_write_bound':payload_write_bound,'prospective_reader_body_bound':reader_body_bound,
            'cases':evidence,'benchmark_commands_executed':0,'task_tests_executed':0,
            'provider_calls':0,'authentic_data_reads':0,'scientific_qualification':False}
        encoded=json.dumps(report,sort_keys=True)
        self.assertLessEqual(len(encoded.encode()),131072)
        print(encoded)

class AggregateControls(unittest.TestCase):
    PASS='import unittest\nclass Checks(unittest.TestCase):\n def test_one(self): self.assertTrue(True)\nif __name__=="__main__": unittest.main()\n'
    SKIP='import unittest\nclass Checks(unittest.TestCase):\n @unittest.skip("generated skipped control")\n def test_one(self): pass\nif __name__=="__main__": unittest.main()\n'

    def fixture(self,root,programs,counts=None):
        source,manifest,document=ManifestControls.fixture(self,root)
        template=document['commands'][0]
        commands=[];pins=[]
        for index,program in enumerate(programs):
            path=source.with_name('control%d.py'%index);path.write_text(program)
            relative=path.relative_to(root).as_posix();raw=path.read_bytes()
            pins.append({'path':relative,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
            commands.append({**template,'id':'control%d'%index,'test_paths':[relative],
                'argv':['${PYTHON}','-I','-S','-B',relative],
                'expected_tests':counts[index] if counts else 1})
        document['commands']=commands
        manifest.write_text(json.dumps(document))
        inventory=root/'benchmarks/integrity/source-ownership.json'
        inventory.write_text(json.dumps({'files':pins}))
        return manifest,document,inventory

    def test_failed_then_passed_then_skipped_are_all_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            manifest,_,_=self.fixture(root,['raise SystemExit(4)\n',self.PASS,self.SKIP])
            output=base/'results'
            with self.assertRaisesRegex(ValueError,'2 of 3 authenticated commands failed'):
                launcher.run(root,manifest,'stdlib',output)
            result=json.loads((output/'results.json').read_text())
            self.assertEqual((result['status'],result['attempted']),('failed',3))
            self.assertEqual([r['id'] for r in result['completed']],['control1'])
            self.assertEqual([r['id'] for r in result['failed']],['control0','control2'])
            self.assertIn('process exit 4',result['failed'][0]['error'])
            self.assertIn('skipped',result['failed'][1]['error'])
            self.assertEqual(len(list(output.glob('*.log'))),3)

    def test_count_mismatch_is_retained_and_later_control_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            manifest,_,_=self.fixture(root,[self.PASS,self.PASS],[2,1])
            output=base/'results'
            with self.assertRaisesRegex(ValueError,'1 of 2 authenticated commands failed'):
                launcher.run(root,manifest,'stdlib',output)
            result=json.loads((output/'results.json').read_text())
            self.assertEqual(result['attempted'],2)
            self.assertIn('test count mismatch',result['failed'][0]['error'])
            self.assertEqual(result['completed'][0]['id'],'control1')

    def test_later_bad_pin_prevents_every_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            manifest,_,inventory=self.fixture(root,[self.PASS,self.PASS])
            pins=json.loads(inventory.read_text());pins['files'][1]['sha256']='0'*64
            inventory.write_text(json.dumps(pins));output=base/'results'
            with patch.object(launcher,'run_command') as execute,self.assertRaisesRegex(ValueError,'source pin mismatch'):
                launcher.run(root,manifest,'stdlib',output)
            execute.assert_not_called();self.assertFalse(output.exists())

    def test_later_missing_cwd_prevents_every_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'repo';root.mkdir()
            manifest,document,_=self.fixture(root,[self.PASS,self.PASS])
            document['commands'][1]['cwd']='missing';manifest.write_text(json.dumps(document))
            output=base/'results'
            with patch.object(launcher,'run_command') as execute,self.assertRaisesRegex(ValueError,'missing control path'):
                launcher.run(root,manifest,'stdlib',output)
            execute.assert_not_called();self.assertFalse(output.exists())

    def test_unexpected_run_or_cleanup_errors_stay_fatal(self):
        for error in (OSError('generated infrastructure failure'),ValueError('generated cleanup failure')):
            with self.subTest(error=type(error).__name__),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);root=base/'repo';root.mkdir()
                manifest,_,_=self.fixture(root,[self.PASS,self.PASS]);output=base/'results'
                with patch.object(launcher,'run_command',side_effect=error) as execute,self.assertRaises(type(error)):
                    launcher.run(root,manifest,'stdlib',output)
                self.assertEqual(execute.call_count,1)
                self.assertFalse((output/'results.json').exists())


class ShardControls(unittest.TestCase):
    """Static inventory checks and generated controls with inert command execution."""

    def fixture(self, root):
        directory = root/'benchmarks/integrity'
        directory.mkdir(parents=True)
        rows, pins = [], []
        for index, task in enumerate(('task-a', 'task-a', 'task-b', 'task-c', None, None)):
            name = 'control%d.py' % index
            raw = b'raise AssertionError("generated command must be mocked")\n'
            (root/name).write_bytes(raw)
            pins.append({'path':name, 'bytes':len(raw), 'sha256':hashlib.sha256(raw).hexdigest()})
            rows.append({'id':'control%d' % index, 'task_id':task, 'group':'stdlib',
                         'runner':'unittest', 'expected_tests':1, 'expected_skips':0,
                         'argv':['${PYTHON}', '-I', '-S', '-B', name], 'cwd':'.',
                         'test_paths':[name], 'fixtures':[], 'timeout_seconds':5})
        document = {'schema':'parallel-source-controls/v1',
                    'groups':{'stdlib':{'python':sys.version.split()[0], 'packages':{}}},
                    'commands':rows, 'fixtures':{}}
        manifest = directory/'commands.json'
        manifest.write_text(json.dumps(document))
        (directory/'source-ownership.json').write_text(json.dumps({'files':pins}))
        return manifest, document

    def execute(self, argv, cwd, environment, log, timeout):
        # No benchmark or generated command is imported or spawned by this class.
        text = 'Ran 1 test in 0.001s\n\nOK\n'
        log.write_text(text)
        return text, 0.001

    def test_default_selection_is_complete_and_does_not_mutate_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); root=base/'repo'; root.mkdir()
            manifest, document=self.fixture(root)
            before=json.dumps(document, sort_keys=True)
            self.assertEqual(launcher.shard_commands(document['commands']), document['commands'])
            with patch.object(launcher,'run_command',side_effect=self.execute) as execute:
                completed=launcher.run(root,manifest,'stdlib',base/'results')
            self.assertEqual(execute.call_count,6)
            self.assertEqual([r['id'] for r in completed],[r['id'] for r in document['commands']])
            self.assertEqual(json.dumps(document,sort_keys=True),before)
            receipt=json.loads((base/'results/results.json').read_text())
            self.assertEqual(receipt['shard']['index'],0)
            self.assertEqual(receipt['shard']['count'],1)
            self.assertEqual(receipt['shard']['assigned_ids'],[r['id'] for r in completed])

    def test_task_units_null_tasks_and_original_order_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); _,document=self.fixture(root); rows=document['commands']
            left=launcher.shard_commands(rows,0,2); right=launcher.shard_commands(rows,1,2)
            self.assertEqual([r['id'] for r in left],['control0','control1','control4'])
            self.assertEqual([r['id'] for r in right],['control2','control3','control5'])
            for index in range(2):
                self.assertEqual(launcher.shard_commands(rows,index,2),
                                 launcher.shard_commands(json.loads(json.dumps(rows)),index,2))

    def test_current_matrix_is_exhaustive_disjoint_and_uses_exact_interpreters(self):
        manifest_path='benchmarks/integrity/parallel-source-controls.v1.json'
        document,identity=launcher.bounded_json(ROOT/manifest_path,with_identity=True)
        workflow=(ROOT/'.github/workflows/parallel-source-controls.yml').read_text()
        marker='      - name: Authenticate launcher, controls, and manifest before execution\n'
        self.assertEqual(workflow.count(marker),1)
        authentication=workflow.split(marker,1)[1].split('      - uses:',1)[0]
        pin_lines=[line.strip()[len('pins = '):] for line in authentication.splitlines()
                   if line.strip().startswith('pins = ')]
        self.assertEqual(len(pin_lines),1)
        declared=[pin for pin in ast.literal_eval(pin_lines[0]) if pin['path']==manifest_path]
        self.assertEqual(declared,[{'path':manifest_path,**identity}])
        # Validate the exact source used by CI, not an older overlay manifest.
        self.assertEqual(launcher.MAX_COMMANDS,767)
        self.assertEqual(len(document['commands']),launcher.MAX_COMMANDS)
        self.assertEqual(len(document['groups']),15)
        selected=[row for row in document['commands'] if row['id']=='PAPER-paper-method-029.command-04']
        self.assertEqual(len(selected),1)
        row=selected[0]
        self.assertEqual((row['task_id'],row['group'],row['runner'],row['cwd']),
                         ('PAPER-paper-method-029','numpy','unittest','.'))
        self.assertEqual((row['expected_tests'],row['expected_skips'],row['timeout_seconds']),(28,0,180))
        self.assertEqual(row['fixtures'],[])
        self.assertEqual(row['test_paths'],['benchmarks/paper/PAPER-paper-method-029/implementations/published-bootstrap-companions-v1/tests/test_bootstrap_companions.py', 'benchmarks/paper/PAPER-paper-method-029/implementations/published-bootstrap-companions-v1/bootstrap_companions.py', 'benchmarks/paper/PAPER-paper-method-029/implementations/published-bootstrap-companions-v1/SOURCE_BINDINGS.json', 'benchmarks/paper/PAPER-paper-method-029/implementations/published-reference-v1/published_reference.py', 'benchmarks/paper/PAPER-paper-method-029/implementations/published-reference-continuous-v1/continuous.py', 'benchmarks/paper/PAPER-paper-method-029/implementations/initial-evaluator-v1/ncc_evaluator.py'])
        self.assertEqual(document['groups']['numpy']['python'],'3.11.18')
        self.assertEqual(document['groups']['numpy']['packages']['numpy'],'2.4.6')
        self.assertEqual(row['argv'][:4],['${PYTHON}','-I','-B','-c'])
        self.assertEqual(len(row['argv']),5)
        wrapper=ast.parse(row['argv'][4])
        rosters=[node.value for node in wrapper.body if isinstance(node,ast.Assign)
                 and len(node.targets)==1 and isinstance(node.targets[0],ast.Name)
                 and node.targets[0].id=='EXPECTED']
        self.assertEqual(len(rosters),1)
        expected=['paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_asymmetric_fixture_discriminates_rng_and_both_first_occurrence_orders', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_caller_cannot_change_bootstrap_seed_or_replicate_count', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_cancelling_late_pair_changes_remain_visible_in_full_support', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_complete_480_inputs_24_groups_and_72_unique_companions', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_empty_or_undefined_late_feature_support_is_not_omitted', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_every_companion_matches_independent_index_sampler_and_linear_quantiles', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_extra_or_relabelled_reference_support_is_refused_before_math', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_generated_arithmetic_cannot_promote_reference_or_scientific_status', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_global_numpy_rng_is_not_changed', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_identity_replay_has_480_and_72_exact_zero_differences', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_input_order_does_not_change_original_group_or_pair_correspondence', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_invalid_late_normalized_values_are_not_dropped_or_clipped', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_missing_late_reference_member_and_group_are_refused_before_math', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_replacement_self_rejection_and_bootstrap_mean_are_distinct', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_replay_cannot_omit_duplicate_or_replace_the_late_member', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_replay_provenance_and_population_declarations_are_required', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_runtime_records_exact_source_recipe_and_distinct_reduction_claims', 'paper029_bootstrap_companions_ci.BootstrapCompanionTests.test_summary_only_replay_cannot_replace_the_480_pair_values', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_all_three_exact_dependency_bodies_load_from_relocated_root', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_captured_inputs_are_parsed_without_reopening_mutated_paths', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_cli_rejects_bad_source_and_caller_bootstrap_options_without_child_processes', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_existing_output_is_never_replaced_even_on_failed_admission', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_late_invalid_replay_cannot_publish_a_partial_report', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_serialization_and_size_refusal_leave_no_output', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_strict_replay_json_fails_before_dependencies_or_output', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_tampering_each_dependency_body_is_refused', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_unauthenticated_source_csv_cannot_produce_an_output', 'paper029_bootstrap_companions_ci.DependencyAndBoundaryTests.test_unavailable_dependency_is_refused']
        self.assertEqual(ast.literal_eval(rosters[0]),expected)
        source=ast.parse((ROOT/row['test_paths'][0]).read_text())
        declared=sorted('paper029_bootstrap_companions_ci.'+case.name+'.'+method.name
                        for case in source.body if isinstance(case,ast.ClassDef)
                        for method in case.body if isinstance(method,ast.FunctionDef)
                        and method.name.startswith('test_'))
        self.assertEqual(declared,expected)
        self.assertEqual(len(expected),28)
        # Preserve the accepted DeepCaImX source row and its real success-report operands.
        selected = [item for item in document['commands'] if item['id'] == 'PAPER-paper-method-013.command-03']
        self.assertEqual(len(selected), 1)
        selected_row = selected[0]
        self.assertEqual({key: value for key, value in selected_row.items() if key != 'argv'}, {'id': 'PAPER-paper-method-013.command-03', 'task_id': 'PAPER-paper-method-013', 'group': 'scientific', 'runner': 'unittest', 'cwd': '.', 'expected_tests': 27, 'expected_skips': 0, 'timeout_seconds': 180, 'test_paths': ['benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/compare.py', 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/SOURCE_BINDINGS.json', 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/README.md', 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/tests/test_comparison.py', 'benchmarks/paper/PAPER-paper-method-013/implementations/source-panel-v1/source_panel.py', 'benchmarks/paper/PAPER-paper-method-013/implementations/source-panel-v1/roi_sources.json', 'benchmarks/paper/PAPER-paper-method-013/implementations/initial-evaluator-v1/evaluator.py'], 'fixtures': []})
        self.assertEqual(selected_row['argv'][:4], ['${PYTHON}', '-I', '-B', '-c'])
        self.assertEqual(selected_row['argv'][5:], ['${ARTIFACT_DIR}'])
        self.assertEqual(len(selected_row['argv']), 6)
        wrapper = ast.parse(selected_row['argv'][4])
        literals = {node.targets[0].id: node.value for node in wrapper.body
                    if isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)}
        expected = ['deepcaimx_comparison_ci.ComparisonTests.test_actual_prediction_loader_rejects_hash_mismatch_for_either_role', 'deepcaimx_comparison_ci.ComparisonTests.test_ambiguous_shared_detection_remains_fail_closed', 'deepcaimx_comparison_ci.ComparisonTests.test_author_label_and_successful_arithmetic_cannot_promote_scientific_status', 'deepcaimx_comparison_ci.ComparisonTests.test_complete_roster_and_late_depth_are_required_before_targets', 'deepcaimx_comparison_ci.ComparisonTests.test_complete_serialization_precedes_fresh_output_and_respects_byte_bound', 'deepcaimx_comparison_ci.ComparisonTests.test_empty_detections_keep_all_failed_videos_and_original_denominators', 'deepcaimx_comparison_ci.ComparisonTests.test_fixture_resource_admission_is_explicit_and_within_selected_caps', 'deepcaimx_comparison_ci.ComparisonTests.test_frame_shape_coordinate_policy_and_reference_changes_are_refused', 'deepcaimx_comparison_ci.ComparisonTests.test_fresh_output_and_cli_rejection_do_not_run_a_child_or_replace_report', 'deepcaimx_comparison_ci.ComparisonTests.test_identity_swap_and_shuffled_manifests_preserve_key_pairing', 'deepcaimx_comparison_ci.ComparisonTests.test_late_empty_reference_or_invalid_prediction_cannot_drop_a_video', 'deepcaimx_comparison_ci.ComparisonTests.test_late_source_failure_never_writes_partial_output', 'deepcaimx_comparison_ci.ComparisonTests.test_manifest_replacement_after_capture_cannot_change_pairing', 'deepcaimx_comparison_ci.ComparisonTests.test_mask_inputs_and_common_reference_are_not_mutated', 'deepcaimx_comparison_ci.ComparisonTests.test_mask_path_replacement_after_capture_does_not_change_scored_snapshot', 'deepcaimx_comparison_ci.ComparisonTests.test_method_identity_and_mask_submission_cannot_be_replaced_by_summaries', 'deepcaimx_comparison_ci.ComparisonTests.test_npy_parser_rejects_wrong_geometry_nonbinary_nonfinite_and_empty_roi', 'deepcaimx_comparison_ci.ComparisonTests.test_opposite_changes_survive_macro_cancellation_and_differ_from_roi_pooling', 'deepcaimx_comparison_ci.ComparisonTests.test_real_pair_is_identical_to_both_unchanged_single_method_scores', 'deepcaimx_comparison_ci.ComparisonTests.test_segmentation_requires_no_fake_traces_or_runtime', 'deepcaimx_comparison_ci.ComparisonTests.test_self_declared_changed_cache_hash_cannot_replace_original_target', 'deepcaimx_comparison_ci.ComparisonTests.test_source_injection_and_eight_donor_dependence_remain_explicit', 'deepcaimx_comparison_ci.ComparisonTests.test_source_mat_tamper_is_rejected_before_decode', 'deepcaimx_comparison_ci.ComparisonTests.test_strict_half_threshold_and_above_half_use_real_metric', 'deepcaimx_comparison_ci.ComparisonTests.test_strict_manifest_json_refuses_duplicate_and_nonfinite_before_target_read', 'deepcaimx_comparison_ci.DependencyTests.test_each_dependency_pin_refuses_tamper', 'deepcaimx_comparison_ci.DependencyTests.test_missing_dependency_is_not_a_partial_admission']
        self.assertEqual(ast.literal_eval(literals['EXPECTED']), expected)
        self.assertEqual(ast.literal_eval(literals['PINS']), [{'path': 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/compare.py', 'bytes': 12980, 'sha256': 'b5695b0cd8246bc036a06944d0c37997cc79bba1248968818c6e8bfed28c75ea'}, {'path': 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/SOURCE_BINDINGS.json', 'bytes': 2449, 'sha256': '1a87c438d5e156002aa804967de1d8ffac14a2d9bb3e80af314cc8730d11925e'}, {'path': 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/README.md', 'bytes': 4311, 'sha256': '9471a79a91f60a44174ffffdd54872a7bc296d11435e254021bd6d3abf57729a'}, {'path': 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/tests/test_comparison.py', 'bytes': 33073, 'sha256': '342ed117147602ae7df3a4f2e9bad77944f3fe1cc4ee153a62c7f76c78eec6ab'}, {'path': 'benchmarks/paper/PAPER-paper-method-013/implementations/source-panel-v1/source_panel.py', 'bytes': 13387, 'sha256': '44af5fc21105d956806fa57746a4ce9b3d0fbca505af4d770a95aceca27aac6b'}, {'path': 'benchmarks/paper/PAPER-paper-method-013/implementations/source-panel-v1/roi_sources.json', 'bytes': 3255, 'sha256': '1be99b9055a9dac1c7be20380aac204fe815e7be796c8cf6569e992f2e93499c'}, {'path': 'benchmarks/paper/PAPER-paper-method-013/implementations/initial-evaluator-v1/evaluator.py', 'bytes': 19913, 'sha256': 'd4c42871688a1e8f72a77db824ca16652840ddbb484b3bef0902d95172339c1c'}])
        self.assertEqual(ast.literal_eval(literals['MODULE_NAME']), 'deepcaimx_comparison_ci')
        self.assertEqual(ast.literal_eval(literals['TEST_PATH']), 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/tests/test_comparison.py')
        declared_source = ast.parse((ROOT / 'benchmarks/paper/PAPER-paper-method-013/implementations/segmentation-comparison-v1/tests/test_comparison.py').read_text())
        declared = sorted('deepcaimx_comparison_ci' + '.' + case.name + '.' + method.name
                          for case in declared_source.body if isinstance(case, ast.ClassDef)
                          for method in case.body if isinstance(method, ast.FunctionDef)
                          and method.name.startswith('test_'))
        self.assertEqual(declared, expected)
        self.assertEqual(len(expected), 27)
        self.assertEqual(document['groups']['scientific']['python'], '3.11.18')
        self.assertEqual(document['groups']['scientific']['packages']['numpy'], '2.4.6')
        self.assertEqual(document['groups']['scientific']['packages']['scipy'], '1.17.1')
        final = wrapper.body[-1]
        self.assertIsInstance(final, ast.Expr)
        self.assertIsInstance(final.value, ast.Call)
        self.assertIsInstance(final.value.func, ast.Name)
        self.assertEqual(final.value.func.id, 'print')
        self.assertEqual(len(final.value.args), 1)
        serialization = final.value.args[0]
        self.assertIsInstance(serialization, ast.Call)
        self.assertIsInstance(serialization.func, ast.Attribute)
        self.assertEqual(ast.dump(serialization.func, include_attributes=False),
                         ast.dump(ast.parse('json.dumps', mode='eval').body, include_attributes=False))
        self.assertIsInstance(serialization.args[0], ast.Dict)
        fields = {ast.literal_eval(key): value for key, value in zip(
            serialization.args[0].keys, serialization.args[0].values)}
        for key, expression in {'strict_methods': 'observed', 'started': 'result.started_ids',
                                'stopped': 'result.stopped_ids', 'succeeded': 'result.successful_ids'}.items():
            self.assertIn(key, fields)
            self.assertEqual(ast.dump(fields[key], include_attributes=False),
                             ast.dump(ast.parse(expression, mode='eval').body, include_attributes=False))
        self.assertIs(ast.literal_eval(fields['scientific_qualification']), False)
        # Preserve the accepted N043 source row and its real success-report operands.
        selected = [item for item in document['commands'] if item['id'] == 'NEURAL-043.command-02']
        self.assertEqual(len(selected), 1)
        selected_row = selected[0]
        self.assertEqual({key: value for key, value in selected_row.items() if key != 'argv'}, {'id': 'NEURAL-043.command-02', 'task_id': 'NEURAL-043', 'group': 'scientific', 'runner': 'unittest', 'cwd': '.', 'expected_tests': 20, 'expected_skips': 0, 'timeout_seconds': 120, 'test_paths': ['benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/matched_packets.py', 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/test_matched_packets.py', 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/SOURCE_PINS.json', 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/README.md', 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/__init__.py', 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/contracts.py', 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/splits.py', 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/prediction.py', 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/packets.py', 'benchmarks/neural/NEURAL-043/implementations/direction-scoring-v2/direction_scorer.py'], 'fixtures': []})
        self.assertEqual(selected_row['argv'][:3], ['${PYTHON}', '-B', '-c'])
        self.assertEqual(selected_row['argv'][4:], ['${ARTIFACT_DIR}'])
        self.assertEqual(len(selected_row['argv']), 5)
        wrapper = ast.parse(selected_row['argv'][3])
        literals = {node.targets[0].id: node.value for node in wrapper.body
                    if isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)}
        expected = ['test_matched_packets.MatchedPacketTests.test_class_order_drift', 'test_matched_packets.MatchedPacketTests.test_closed_public_bundle', 'test_matched_packets.MatchedPacketTests.test_complete_fold_roster_required', 'test_matched_packets.MatchedPacketTests.test_consistent_source_reordering', 'test_matched_packets.MatchedPacketTests.test_declared_grid_drift', 'test_matched_packets.MatchedPacketTests.test_duplicate_training_source_identity', 'test_matched_packets.MatchedPacketTests.test_failed_construction_preserves_inputs', 'test_matched_packets.MatchedPacketTests.test_feature_axis_drift', 'test_matched_packets.MatchedPacketTests.test_missing_family_or_case', 'test_matched_packets.MatchedPacketTests.test_original_matrix_parity_16_and_25', 'test_matched_packets.MatchedPacketTests.test_packet_numeric_drift', 'test_matched_packets.MatchedPacketTests.test_private_canaries_absent', 'test_matched_packets.MatchedPacketTests.test_private_key_validation', 'test_matched_packets.MatchedPacketTests.test_query_family_order_drift', 'test_matched_packets.MatchedPacketTests.test_shared_non_estimable_disposition', 'test_matched_packets.MatchedPacketTests.test_source_identity_overlap_distinct_indices', 'test_matched_packets.MatchedPacketTests.test_source_pin_drift', 'test_matched_packets.MatchedPacketTests.test_training_family_order_drift', 'test_matched_packets.MatchedPacketTests.test_training_target_drift', 'test_matched_packets.MatchedPacketTests.test_unchanged_scorer_outputs']
        self.assertEqual(ast.literal_eval(literals['EXPECTED']), expected)
        self.assertEqual(ast.literal_eval(literals['PINS']), [{'path': 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/matched_packets.py', 'bytes': 18386, 'sha256': '2f4952295bf1e2cc99c32c9e29ebbc39243b0c767810966cb1df5c0de9b053f4'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/test_matched_packets.py', 'bytes': 17282, 'sha256': 'e69bd35746f9c0f0003718488f5377f0a68469305781af7e3a3e28eef885b07d'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/SOURCE_PINS.json', 'bytes': 2297, 'sha256': '1dfa031ac92cf40dc87f18d57d4ebcbc7a6557a09aa9065f625378c04616bf29'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/README.md', 'bytes': 8166, 'sha256': '2a31c34d21235107b116cc35e88ec723600e5ab4b9906b91f4d72fd55c7362e0'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/__init__.py', 'bytes': 83, 'sha256': '736dab1ccf4032d1b08ea5ee1d8d5fe13a9a3aecaf24e63546564734407464a3'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/contracts.py', 'bytes': 3578, 'sha256': '168858c7ce4e42e163b6378cfa7bb6b5db7ee1c88c1273ebf7f8ccee64525b45'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/splits.py', 'bytes': 2685, 'sha256': '0ed8a4cdb96b278e830f3505d9130988b5668a1936fc3ebf95c9fb069cc885f8'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/prediction.py', 'bytes': 3220, 'sha256': '2c5ebeedf1d9aa34d1e903f5cadb249250baea5d490686eda607ca01568ac74e'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/registered-runtime/source/alm/packets.py', 'bytes': 3309, 'sha256': '22e907ccda941622525e8f79cbefda6eeccf37c41612ec829d9aa87fb158f70e'}, {'path': 'benchmarks/neural/NEURAL-043/implementations/direction-scoring-v2/direction_scorer.py', 'bytes': 14684, 'sha256': '366c064e5d2018c37f64fff5af0e736c38e556d2301f04b1c33fb5157241aed0'}])
        self.assertEqual(ast.literal_eval(literals['MODULE_NAME']), 'test_matched_packets')
        self.assertEqual(ast.literal_eval(literals['TEST_PATH']), 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/test_matched_packets.py')
        declared_source = ast.parse((ROOT / 'benchmarks/neural/NEURAL-043/implementations/matched-packet-admission-v1/test_matched_packets.py').read_text())
        declared = sorted('test_matched_packets' + '.' + case.name + '.' + method.name
                          for case in declared_source.body if isinstance(case, ast.ClassDef)
                          for method in case.body if isinstance(method, ast.FunctionDef)
                          and method.name.startswith('test_'))
        self.assertEqual(declared, expected)
        self.assertEqual(len(expected), 20)
        self.assertEqual(document['groups']['scientific']['python'], '3.11.18')
        self.assertEqual(document['groups']['scientific']['packages']['numpy'], '2.4.6')
        self.assertEqual(document['groups']['scientific']['packages']['scipy'], '1.17.1')
        final = wrapper.body[-1]
        self.assertIsInstance(final, ast.Expr)
        self.assertIsInstance(final.value, ast.Call)
        self.assertIsInstance(final.value.func, ast.Name)
        self.assertEqual(final.value.func.id, 'print')
        self.assertEqual(len(final.value.args), 1)
        serialization = final.value.args[0]
        self.assertIsInstance(serialization, ast.Call)
        self.assertIsInstance(serialization.func, ast.Attribute)
        self.assertEqual(ast.dump(serialization.func, include_attributes=False),
                         ast.dump(ast.parse('json.dumps', mode='eval').body, include_attributes=False))
        self.assertIsInstance(serialization.args[0], ast.Dict)
        fields = {ast.literal_eval(key): value for key, value in zip(
            serialization.args[0].keys, serialization.args[0].values)}
        for key, expression in {'strict_methods': 'observed', 'started': 'result.started_ids',
                                'stopped': 'result.stopped_ids', 'succeeded': 'result.successful_ids'}.items():
            self.assertIn(key, fields)
            self.assertEqual(ast.dump(fields[key], include_attributes=False),
                             ast.dump(ast.parse(expression, mode='eval').body, include_attributes=False))
        self.assertIs(ast.literal_eval(fields['scientific_qualification']), False)
        # Preserve the N062 complete direct numerical source companion enrollment.
        selected = [item for item in document['commands'] if item['id'] == 'NEURAL-062.command-02']
        self.assertEqual(len(selected), 1)
        selected_row = selected[0]
        self.assertEqual({key: value for key, value in selected_row.items() if key != 'argv'}, {'id': 'NEURAL-062.command-02', 'task_id': 'NEURAL-062', 'group': 'stdlib-a', 'runner': 'unittest', 'cwd': '.', 'test_paths': ['benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/direct_response.py', 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/test_direct_response.py', 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/SOURCE_PINS.json', 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/README.md', 'benchmarks/neural/NEURAL-062/implementations/phase-access-v1/phase_input.py', 'benchmarks/neural/NEURAL-062/implementations/registered-runtime/source/public/protocol.py', 'benchmarks/neural/NEURAL-062/implementations/registered-runtime/source/public/delivery_io.py'], 'expected_tests': 24, 'expected_skips': 0, 'timeout_seconds': 120, 'fixtures': []})
        self.assertEqual(selected_row['argv'][:5], ['${PYTHON}', '-I', '-S', '-B', '-c'])
        self.assertEqual(selected_row['argv'][6:], ['${ARTIFACT_DIR}'])
        self.assertEqual(len(selected_row['argv']), 7)
        wrapper = ast.parse(selected_row['argv'][5])
        literals = {node.targets[0].id: node.value for node in wrapper.body
                    if isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)}
        expected = ['n062_direct_controls.DirectResponseTests.test_captured_participant_state_only', 'n062_direct_controls.DirectResponseTests.test_complete_census_544_outputs', 'n062_direct_controls.DirectResponseTests.test_cross_panel_query_support_required', 'n062_direct_controls.DirectResponseTests.test_detached_projection_and_state_integrity', 'n062_direct_controls.DirectResponseTests.test_duplicate_final_refused', 'n062_direct_controls.DirectResponseTests.test_empty_infer_cells_retained', 'n062_direct_controls.DirectResponseTests.test_fit_classes_weights_group_runs', 'n062_direct_controls.DirectResponseTests.test_fit_excludes_queries', 'n062_direct_controls.DirectResponseTests.test_fit_failure_blocks_infer_and_replacement', 'n062_direct_controls.DirectResponseTests.test_float32_missing_signed_zero_lossless', 'n062_direct_controls.DirectResponseTests.test_full_panel_completion_required', 'n062_direct_controls.DirectResponseTests.test_full_phase_rows_match_original_helper', 'n062_direct_controls.DirectResponseTests.test_infer_excludes_fit_transcripts', 'n062_direct_controls.DirectResponseTests.test_infer_failure_retains_first_response', 'n062_direct_controls.DirectResponseTests.test_missing_duplicate_or_extra_cells', 'n062_direct_controls.DirectResponseTests.test_no_implicit_context_carryover', 'n062_direct_controls.DirectResponseTests.test_original_probability_grammar_preflight', 'n062_direct_controls.DirectResponseTests.test_source_pin_drift', 'n062_direct_controls.DirectResponseTests.test_state_byte_boundary_and_one_over', 'n062_direct_controls.DirectResponseTests.test_state_case_panel_binding', 'n062_direct_controls.DirectResponseTests.test_state_serialization_capacity_worst_case', 'n062_direct_controls.DirectResponseTests.test_status_preserves_scientific_holds', 'n062_direct_controls.DirectResponseTests.test_whole_condition_capacity_before_exposure', 'n062_direct_controls.DirectResponseTests.test_wrong_feature_width_or_phase_binding']
        self.assertEqual(ast.literal_eval(literals['EXPECTED']), expected)
        self.assertEqual(ast.literal_eval(literals['PINS']), [{'path': 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/direct_response.py', 'bytes': 17260, 'sha256': '8c0abeba4ee4abef221e3650cbdeb136f235b8903255304d74bbcb041e8e03ad'}, {'path': 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/test_direct_response.py', 'bytes': 20089, 'sha256': '8cf7cf07dc0de18923d2e0ad161770024c85deda2f129c19f4c01f1116510d0d'}, {'path': 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/SOURCE_PINS.json', 'bytes': 1069, 'sha256': '21bbc78e155e89352f2aa3c5db6ca4de44a8db45ae5ee75ea36191198e85e358'}, {'path': 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/README.md', 'bytes': 8065, 'sha256': '2ce6370462fb5bb289630f164f6f4e4707d7344964de02cf34d25d69197a3bfe'}, {'path': 'benchmarks/neural/NEURAL-062/implementations/phase-access-v1/phase_input.py', 'bytes': 11013, 'sha256': 'ea34fe7eeaff8a36ee52533975ca748f3de0e19ad62380ddcaa49581fba95184'}, {'path': 'benchmarks/neural/NEURAL-062/implementations/registered-runtime/source/public/protocol.py', 'bytes': 2282, 'sha256': 'e02a6c6b93e2c4f2c8bfd4792ee7d1318a41fc5cf83092f1011dc67ea9234ea4'}, {'path': 'benchmarks/neural/NEURAL-062/implementations/registered-runtime/source/public/delivery_io.py', 'bytes': 7332, 'sha256': '1c6171e9abc8f732fe8ab190af040251a6ad0253e74bbecbb4c046ec967c375b'}])
        self.assertEqual(ast.literal_eval(literals['MODULE_NAME']), 'n062_direct_controls')
        self.assertEqual(ast.literal_eval(literals['TEST_PATH']), 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/test_direct_response.py')
        declared_source = ast.parse((ROOT / 'benchmarks/neural/NEURAL-062/implementations/direct-numeric-response-v1/test_direct_response.py').read_text())
        declared = sorted('n062_direct_controls' + '.' + case.name + '.' + method.name
                          for case in declared_source.body if isinstance(case, ast.ClassDef)
                          for method in case.body if isinstance(method, ast.FunctionDef)
                          and method.name.startswith('test_'))
        self.assertEqual(declared, expected)
        self.assertEqual(len(expected), 24)
        self.assertEqual(document['groups']['stdlib-a']['python'], '3.11.18')
        self.assertEqual(document['groups']['stdlib-a']['packages'], {})
        self.assertEqual(hashlib.sha256(selected_row['argv'][5].encode()).hexdigest(), 'a0a81016ccbc6e32cc621262b83d973822319029b61d02c377347ef00854fe73')
        before=json.dumps(document,sort_keys=True)
        workflow=(ROOT/'.github/workflows/parallel-source-controls.yml').read_text()
        section=workflow.split('        include:\n',1)[1].split('    env:\n',1)[0]
        pattern=(r"          - group: ([a-z0-9-]+)\n"
                 r"            python: '([0-9.]+)'\n"
                 r"            shard: ([0-9]+)\n"
                 r"            shards: ([0-9]+)\n")
        matches=list(re.finditer(pattern,section))
        self.assertEqual(''.join(m.group(0) for m in matches),section)
        matrix=[(m[1],m[2],int(m[3]),int(m[4])) for m in matches]
        self.assertEqual(len(matrix),20)
        self.assertEqual({g for g,_,_,_ in matrix},set(document['groups']))
        all_ids=[]; total_tests=0
        for group,profile in document['groups'].items():
            admitted_profile,rows=launcher.validate_document(document,group)
            self.assertEqual(admitted_profile,profile)
            # Exercise the real fixture-declaration guard for this exact manifest.
            # Stop at transport construction after all declarations are validated.
            with tempfile.TemporaryDirectory(prefix='parallel-declaration-') as tmp:
                destination=Path(tmp).resolve()/'fixtures'
                with patch.object(launcher.urllib.request,'build_opener',
                        side_effect=RuntimeError('declarations admitted; transport disabled')) as builder:
                    with self.assertRaisesRegex(RuntimeError,'declarations admitted; transport disabled'):
                        launcher.prepare_fixtures(ROOT,document,group,destination)
                builder.assert_called_once()
                receipt=json.loads((destination/'acquisition-receipt.json').read_text())
                self.assertEqual(receipt['response_bytes_read'],0)
                self.assertEqual(receipt['responses'],[])
                self.assertEqual(receipt['files'],[])
                self.assertEqual(signal.getitimer(signal.ITIMER_REAL),(0.0,0.0))
            count={'stdlib-a':2,'stdlib-b':2,'numpy':4}.get(group,1)
            group_matrix=[(python,index,n) for g,python,index,n in matrix if g==group]
            self.assertEqual(group_matrix,[(profile['python'],index,count) for index in range(count)])
            seen=[]; tasks={}
            for index in range(count):
                selected=launcher.shard_commands(rows,index,count)
                self.assertTrue(selected)
                ids=[r['id'] for r in selected]
                self.assertEqual(ids,[r['id'] for r in rows if r['id'] in ids])
                for row in selected:
                    key=('task',row['task_id']) if row.get('task_id') is not None else ('command',row['id'])
                    self.assertEqual(tasks.setdefault(key,index),index)
                seen.extend(ids)
                total_tests+=sum(r['expected_tests'] for r in selected)
            self.assertEqual(len(seen),len(set(seen)))
            self.assertEqual(set(seen),{r['id'] for r in rows})
            all_ids.extend(seen)
        self.assertEqual(len(all_ids),len(set(all_ids)))
        self.assertEqual(set(all_ids),{r['id'] for r in document['commands']})
        self.assertEqual(total_tests,sum(r['expected_tests'] for r in document['commands']))
        self.assertEqual(json.dumps(document,sort_keys=True),before)

    def assert_standalone_shard_contract(self, workflow):
        blocks=re.split(r'(?=^      - (?:name:|uses:))',workflow,flags=re.M)
        direct=[b for b in blocks if re.match(r'      - name: [\" ]*(?:Check |Verify launcher)',b)]
        self.assertGreater(len(direct),100)
        nomad='      - name: Check NoMAD candidate-role generated comparisons'
        self.assertEqual(sum(block.splitlines()[0]==nomad for block in direct),1)
        n085='      - name: "Check NEURAL-085 complete numeric observation controls"'
        self.assertEqual(sum(block.splitlines()[0]==n085 for block in direct),1)
        self.assertEqual(workflow.count('benchmarks/neural/NEURAL-085/implementations/'
                                        'released-summary-response-v1/test_response.py'),1)
        for block in direct:
            name=block.splitlines()[0]
            conditions=[line for line in block.splitlines() if line.startswith('        if:')]
            self.assertEqual(len(conditions),1,name)
            if name==nomad:
                self.assertEqual(conditions[0],"        if: (matrix.group == 'numpy') && matrix.shard == 2")
            elif name==n085:
                self.assertEqual(conditions[0],"        if: (matrix.group == 'stdlib-b') && matrix.shard == 1")
                self.assertIn('          timeout --signal=TERM --kill-after=5s 420s python -I -S -B '
                              'benchmarks/neural/NEURAL-085/implementations/released-summary-response-v1/'
                              'test_response.py --control-timeout-seconds 360',block.splitlines())
            else:
                self.assertTrue(conditions[0].endswith(' && matrix.shard == 0'),name)
        return direct

    def test_standalone_checks_use_reviewed_shards_and_artifacts_have_unique_names(self):
        workflow=(ROOT/'.github/workflows/parallel-source-controls.yml').read_text()
        self.assert_standalone_shard_contract(workflow)
        self.assertIn('name: parallel-source-${{ matrix.group }}-${{ matrix.shard }}-',workflow)
        self.assertIn('name: alpha-public-modes-${{ matrix.shard }}-',workflow)
        self.assertIn('if: always() && matrix.group == \'stdlib-b\'',workflow)
        self.assertIn('parallel-source-${{ matrix.group }}-${{ matrix.shard }}-',workflow)
        self.assertIn('parallel-fixtures-${{ matrix.group }}-${{ matrix.shard }}-',workflow)

    def test_n085_shard_contract_refuses_missing_duplicate_and_misrouted_step(self):
        workflow=(ROOT/'.github/workflows/parallel-source-controls.yml').read_text()
        direct=self.assert_standalone_shard_contract(workflow)
        n085=next(block for block in direct if block.splitlines()[0]==
                  '      - name: "Check NEURAL-085 complete numeric observation controls"')
        condition="        if: (matrix.group == 'stdlib-b') && matrix.shard == 1"
        defects=[('missing',workflow.replace(n085,'')),
                 ('duplicate',workflow.replace(n085,n085+n085)),
                 ('renamed',workflow.replace(n085,n085.replace(
                     'Check NEURAL-085 complete numeric observation controls','Run renamed N085 controls',1))),
                 ('duplicate-renamed',workflow.replace(n085,n085+n085.replace(
                     'Check NEURAL-085 complete numeric observation controls','Run duplicate N085 controls',1))),
                 ('wrong-group',workflow.replace(n085,n085.replace("matrix.group == 'stdlib-b'","matrix.group == 'stdlib-a'",1)))]
        n085_path='benchmarks/neural/NEURAL-085/implementations/released-summary-response-v1/test_response.py'
        n075_path='benchmarks/neural/NEURAL-075/implementations/numeric-observation-v1/test_numeric_observation.py'
        self.assertEqual(workflow.count(n075_path),1)
        defects.append(('swapped-invocation',workflow.replace(n085_path,'N085_SWAP_PLACEHOLDER').replace(
            n075_path,n085_path).replace('N085_SWAP_PLACEHOLDER',n075_path)))
        defects.extend(('wrong-shard-'+str(shard),workflow.replace(n085,n085.replace(
            condition,condition[:-1]+str(shard),1))) for shard in (0,2,3))
        for defect,mutated in defects:
            with self.subTest(defect=defect),self.assertRaises(AssertionError):
                self.assert_standalone_shard_contract(mutated)

    def test_standalone_shard_contract_refuses_missing_duplicate_and_misrouted_steps(self):
        workflow=(ROOT/'.github/workflows/parallel-source-controls.yml').read_text()
        direct=self.assert_standalone_shard_contract(workflow)
        nomad=next(block for block in direct if block.splitlines()[0]==
                   '      - name: Check NoMAD candidate-role generated comparisons')
        condition="        if: (matrix.group == 'numpy') && matrix.shard == 2"
        other=next(block for block in direct if block is not nomad)
        defects=[('missing',workflow.replace(nomad,'')),
                 ('duplicate',workflow.replace(nomad,nomad+nomad)),
                 ('wrong-group',workflow.replace(nomad,nomad.replace("matrix.group == 'numpy'","matrix.group == 'stdlib-a'",1))),
                 ('other-step-shard',workflow.replace(other,other.replace(' && matrix.shard == 0',' && matrix.shard == 2',1)))]
        defects.extend(('wrong-shard-'+str(shard),workflow.replace(nomad,nomad.replace(
            condition,condition[:-1]+str(shard),1))) for shard in (0,1,3))
        for defect,mutated in defects:
            with self.subTest(defect=defect),self.assertRaises(AssertionError):
                self.assert_standalone_shard_contract(mutated)

    def test_invalid_shard_coordinates_refuse_before_launch_or_output(self):
        bad=((0,0),(0,5),(-1,2),(2,2),(True,2),(0,True),(0,2.0),('0',2))
        for index,count in bad:
            with self.subTest(index=index,count=count), tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp); root=base/'repo'; root.mkdir(); manifest,_=self.fixture(root)
                with patch.object(launcher,'run_command') as execute, self.assertRaises(ValueError):
                    launcher.run(root,manifest,'stdlib',base/'results',shard_index=index,shard_count=count)
                execute.assert_not_called(); self.assertFalse((base/'results').exists())

    def test_empty_shard_refuses_every_index_before_launch(self):
        for index in (0,1):
            with self.subTest(index=index), tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp); root=base/'repo'; root.mkdir(); manifest,document=self.fixture(root)
                for row in document['commands']: row['task_id']='one-indivisible-task'
                manifest.write_text(json.dumps(document))
                with patch.object(launcher,'run_command') as execute, self.assertRaisesRegex(ValueError,'empty command shard'):
                    launcher.run(root,manifest,'stdlib',base/'results',shard_index=index,shard_count=2)
                execute.assert_not_called(); self.assertFalse((base/'results').exists())

    def test_bad_unassigned_source_pin_refuses_every_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); root=base/'repo'; root.mkdir(); manifest,document=self.fixture(root)
            self.assertNotIn('control2',[r['id'] for r in launcher.shard_commands(document['commands'],0,2)])
            (root/'control2.py').write_text('changed source')
            with patch.object(launcher,'run_command') as execute, self.assertRaisesRegex(ValueError,'source (size|pin) mismatch'):
                launcher.run(root,manifest,'stdlib',base/'results',shard_index=0,shard_count=2)
            execute.assert_not_called(); self.assertFalse((base/'results').exists())

    def test_unassigned_validation_cwd_and_placeholder_still_refuse(self):
        for defect in ('skip','environment','cwd','placeholder'):
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp); root=base/'repo'; root.mkdir(); manifest,document=self.fixture(root)
                row=document['commands'][2]
                if defect=='skip': row['expected_skips']=1
                elif defect=='environment': row['environment']={'OPENBLAS_NUM_THREADS':'2'}
                elif defect=='cwd': row['cwd']='absent'
                else: row['argv'].append('${UNDECLARED}')
                manifest.write_text(json.dumps(document))
                with patch.object(launcher,'run_command') as execute, self.assertRaises(ValueError):
                    launcher.run(root,manifest,'stdlib',base/'results',shard_index=0,shard_count=2)
                execute.assert_not_called(); self.assertFalse((base/'results').exists())

    def test_unassigned_fixture_remains_authenticated(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); root=base/'repo'; root.mkdir(); manifest,document=self.fixture(root)
            document['fixtures']['source']={'filename':'source.py','bytes':4,'sha256':hashlib.sha256(b'good').hexdigest()}
            document['commands'][2]['fixtures']=['source']
            document['commands'][2]['argv'].append('${FIXTURE:source}')
            manifest.write_text(json.dumps(document)); fixtures=base/'fixtures'; fixtures.mkdir()
            (fixtures/'source.py').write_bytes(b'evil')
            with patch.object(launcher,'run_command') as execute, self.assertRaisesRegex(ValueError,'source pin mismatch'):
                launcher.run(root,manifest,'stdlib',base/'results',fixtures,shard_index=0,shard_count=2)
            execute.assert_not_called(); self.assertFalse((base/'results').exists())
            (fixtures/'source.py').write_bytes(b'good')
            with patch.object(launcher,'run_command',side_effect=self.execute) as execute:
                launcher.run(root,manifest,'stdlib',base/'valid',fixtures,shard_index=0,shard_count=2)
            self.assertEqual(execute.call_count,3)

    def test_failed_skipped_and_wrong_count_commands_keep_later_results(self):
        failures=(launcher.ControlFailure('process exit 4'),
                  'Ran 1 test in 0s\nOK (skipped=1)\n', 'Ran 2 tests in 0s\nOK\n')
        for problem in failures:
            with self.subTest(problem=str(problem)), tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp); root=base/'repo'; root.mkdir(); manifest,document=self.fixture(root)
                calls=[]
                def execute(argv,cwd,environment,log,timeout):
                    calls.append(log.stem)
                    if log.stem=='control0':
                        log.write_text(str(problem))
                        if isinstance(problem,Exception): raise problem
                        return problem,0.001
                    return self.execute(argv,cwd,environment,log,timeout)
                with patch.object(launcher,'run_command',side_effect=execute), self.assertRaisesRegex(ValueError,'1 of 3'):
                    launcher.run(root,manifest,'stdlib',base/'results',shard_index=0,shard_count=2)
                receipt=json.loads((base/'results/results.json').read_text())
                self.assertEqual(calls,['control0','control1','control4'])
                self.assertEqual(receipt['attempted'],3); self.assertEqual(receipt['status'],'failed')
                self.assertEqual([r['id'] for r in receipt['failed']],['control0'])
                self.assertEqual([r['id'] for r in receipt['completed']],['control1','control4'])
                self.assertEqual(sorted(r['id'] for r in receipt['failed']+receipt['completed']),sorted(calls))
                self.assertEqual(len(list((base/'results').glob('*.log'))),3)

    def test_shard_receipts_bind_consumed_manifest_and_artifact_substitution(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); root=base/'repo'; root.mkdir(); manifest,document=self.fixture(root)
            document['commands'][4]['argv'].append('${ARTIFACT_DIR}')
            document['commands'][4]['environment']={'CONTROL_OUTPUT':'${ARTIFACT_DIR}'}
            manifest.write_text(json.dumps(document)); raw=manifest.read_bytes(); seen=[]
            def execute(argv,cwd,environment,log,timeout):
                if log.stem=='control4':
                    expected=str((log.parent/'control4.artifacts').resolve())
                    self.assertEqual(argv[-1],expected); self.assertEqual(environment['CONTROL_OUTPUT'],expected)
                    Path(expected).mkdir()
                seen.append(log.stem)
                return self.execute(argv,cwd,environment,log,timeout)
            for index in range(2):
                output=base/('results-%d' % index)
                with patch.object(launcher,'run_command',side_effect=execute):
                    launcher.run(root,manifest,'stdlib',output,shard_index=index,shard_count=2)
                receipt=json.loads((output/'results.json').read_text())
                self.assertEqual(receipt['manifest'],{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
                self.assertEqual(receipt['shard']['index'],index); self.assertEqual(receipt['shard']['count'],2)
                self.assertEqual(receipt['shard']['group_commands'],6)
                self.assertEqual(receipt['shard']['expected_tests'],3)
                self.assertEqual(receipt['shard']['assigned_ids'],[r['id'] for r in receipt['completed']])
                self.assertEqual(receipt['failed'],[])
            self.assertEqual(len(seen),len(set(seen))); self.assertEqual(set(seen),{r['id'] for r in document['commands']})

    def test_invalid_prepare_coordinates_refuse_before_acquisition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); manifest,_=self.fixture(root)
            args=['launcher','--root',str(root),'--manifest',str(manifest),'--group','stdlib',
                  '--prepare-fixtures','--fixtures',str(root.parent/'unused'),'--shard-count','0']
            with patch.object(sys,'argv',args), patch.object(launcher,'prepare_fixtures') as acquire, patch.object(sys,'stderr',io.StringIO()):
                self.assertEqual(launcher.main(),1)
            acquire.assert_not_called()


class Response:
    def __init__(self,body=b'code',url='https://raw.githubusercontent.com/a/b/abc/source.py',code=200,headers=None):
        self.stream=io.BytesIO(body)
        self.code=code
        self.url=url
        self.headers=headers or {}
        self.read_sizes=[]
        self.closed=False
    def read1(self,amount):
        self.read_sizes.append(amount)
        return self.stream.read(amount)
    def geturl(self):return self.url
    def close(self):self.closed=True


class Opener:
    def __init__(self,responses):self.responses=list(responses);self.requests=[]
    def open(self,request,timeout):
        self.requests.append((request,timeout))
        response=self.responses.pop(0)
        if isinstance(response,BaseException):raise response
        return response


class FixtureControls(unittest.TestCase):
    def test_command_capacity_767_without_fixtures_and_768_refuses(self):
        self.document={'fixtures':{},'commands':[{'group':'stdlib','fixtures':[]} for _ in range(767)]}
        result,opener,_=self.run_fetch([])
        self.assertEqual(result['status'],'succeeded')
        self.assertEqual(result['response_bytes_read'],0)
        self.assertEqual(result['files'],[])
        self.assertEqual(opener.requests,[])
        self.assertEqual(self.receipt(),result)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL),(0.0,0.0))
        self.dest=self.base/'excess'
        self.document['commands'].append({'group':'other','fixtures':[]})
        with patch.object(launcher.urllib.request,'build_opener') as builder:
            with self.assertRaisesRegex(ValueError,'bounded fixture commands required'):
                launcher.prepare_fixtures(self.root,self.document,'stdlib',self.dest)
        builder.assert_not_called()
        self.assertFalse(self.dest.exists())

    def test_exact_physionet_object_address_only(self):
        address='https://physionet-open.s3.amazonaws.com/chbmit/1.0.0/RECORDS'
        self.document['fixtures']['source']['url']=address
        result,opener,_=self.run_fetch([Response(url=address)])
        self.assertEqual(result['files'][0]['fetched_url'],address)
        self.assertEqual(len(opener.requests),1)
        for refused in (address+'?download=1',address+'#fragment',address+'/',
                        address.replace('RECORDS','OTHER'),address.replace('/1.0.0/','/1.0.1/'),
                        address.replace('https://','http://'),
                        address.replace('https://','https://user:secret@'),
                        address.replace('.com/','.com:443/'),
                        address.replace('physionet-open.','another-bucket.')):
            with self.subTest(url=refused),self.assertRaises(ValueError):
                launcher._url(refused)

    def test_physionet_cross_host_redirect_still_refused(self):
        origin='https://physionet.org/files/chbmit/1.0.0/RECORDS'
        address='https://physionet-open.s3.amazonaws.com/chbmit/1.0.0/RECORDS'
        self.document['fixtures']['source']['url']=origin
        response=Response(b'',url=origin,code=302,headers={'Location':address})
        with self.assertRaisesRegex(ValueError,'cross-host fixture redirect refused'):
            self.run_fetch([response])
        self.assertEqual(self.receipt()['response_bytes_read'],0)
        self.assertFalse((self.dest/'author/source.py').exists())

    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory()
        self.base=Path(self.temporary.name).resolve()
        self.root=self.base/'checkout';self.root.mkdir()
        self.dest=self.base/'fixtures'
        self.document={'fixtures':{'source':{'url':'https://raw.githubusercontent.com/a/b/abc/source.py',
            'filename':'author/source.py','bytes':4,'sha256':hashlib.sha256(b'code').hexdigest()}},
            'commands':[{'group':'stdlib','fixtures':['source']}]}
    def tearDown(self):self.temporary.cleanup()
    def run_fetch(self,responses):
        opener=Opener(responses)
        with patch.object(launcher.urllib.request,'build_opener',return_value=opener) as builder:
            result=launcher.prepare_fixtures(self.root,self.document,'stdlib',self.dest)
        return result,opener,builder
    def receipt(self):return json.loads((self.dest/'acquisition-receipt.json').read_text())
    def test_exact_public_source_and_no_proxy_credentials(self):
        response=Response()
        result,opener,builder=self.run_fetch([response])
        self.assertEqual((self.dest/'author/source.py').read_bytes(),b'code')
        self.assertEqual(result['response_bytes_read'],4)
        self.assertEqual(result['status'],'succeeded')
        self.assertFalse(result['scientific_qualification'])
        self.assertEqual(builder.call_args.args[0].proxies,{})
        self.assertEqual(len(opener.requests),1)
        self.assertLessEqual(opener.requests[0][1],20)
        self.assertTrue(response.closed)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL),(0.0,0.0))
    def test_digest_mismatch_preserves_failed_response_accounting(self):
        response=Response(b'evil')
        with self.assertRaisesRegex(ValueError,'digest mismatch'):self.run_fetch([response])
        receipt=self.receipt()
        self.assertEqual(receipt['status'],'failed')
        self.assertEqual(receipt['response_bytes_read'],4)
        self.assertEqual(receipt['responses'][0]['body_sha256'],hashlib.sha256(b'evil').hexdigest())
        self.assertFalse((self.dest/'author/source.py').exists())
    def test_overlength_read_stops_at_one_byte_sentinel(self):
        response=Response(b'codeMORE')
        with self.assertRaisesRegex(ValueError,'digest mismatch'):self.run_fetch([response])
        self.assertEqual(self.receipt()['response_bytes_read'],5)
        self.assertEqual(response.read_sizes,[5])
        self.assertFalse((self.dest/'author/source.py').exists())
    def test_http_error_body_is_counted_and_no_retry(self):
        fp=Response(b'bad')
        error=urllib.error.HTTPError(self.document['fixtures']['source']['url'],404,'missing',{},fp)
        with self.assertRaisesRegex(ValueError,'HTTP response failed'):self.run_fetch([error])
        record=self.receipt()['responses'][0]
        self.assertEqual(record['status'],404)
        self.assertEqual(record['bytes_read'],3)
        self.assertEqual(record['body_sha256'],hashlib.sha256(b'bad').hexdigest())
    def test_same_host_redirect_is_bound_and_charged(self):
        first=Response(b'go',code=302,headers={'Location':'/a/b/def/source.py'})
        final=Response(url='https://raw.githubusercontent.com/a/b/def/source.py')
        result,opener,_=self.run_fetch([first,final])
        self.assertEqual(result['response_bytes_read'],6)
        self.assertEqual(len(opener.requests),2)
        self.assertEqual(result['files'][0]['fetched_url'],final.url)
    def test_cross_host_redirect_fails_without_following(self):
        first=Response(b'go',code=302,headers={'Location':'https://physionet.org/files/other'})
        with self.assertRaisesRegex(ValueError,'cross-host'):self.run_fetch([first])
        self.assertEqual(len(self.receipt()['responses']),1)
        self.assertEqual(self.receipt()['response_bytes_read'],2)
    def test_implicit_redirect_is_refused(self):
        with self.assertRaisesRegex(ValueError,'implicit redirect'):
            self.run_fetch([Response(url='https://raw.githubusercontent.com/a/b/def/source.py')])
        self.assertEqual(self.receipt()['response_bytes_read'],0)
    def test_redirect_loop_is_bounded(self):
        responses=[Response(b'x',code=302,headers={'Location':'/a/b/abc/source.py'}) for _ in range(4)]
        with self.assertRaisesRegex(ValueError,'redirect limit'):self.run_fetch(responses)
        self.assertEqual(len(self.receipt()['responses']),4)
        self.assertEqual(self.receipt()['response_bytes_read'],4)
    def test_bad_urls_are_rejected_before_network(self):
        for url in ('http://raw.githubusercontent.com/a','https://user:secret@raw.githubusercontent.com/a',
                    'https://raw.githubusercontent.com.evil.test/a','https://127.0.0.1/a',
                    'https://raw.githubusercontent.com:443/a','https://raw.githubusercontent.com/a#b'):
            with self.subTest(url=url):
                self.document['fixtures']['source']['url']=url
                with patch.object(launcher.urllib.request,'build_opener') as builder:
                    with self.assertRaises(ValueError):launcher.prepare_fixtures(self.root,self.document,'stdlib',self.dest)
                builder.assert_not_called()
                self.assertFalse(self.dest.exists())
    def test_bad_paths_and_symlink_destination_are_rejected(self):
        for name in ('../escape','/absolute','a//b','a/./b','a\\b','.'):
            self.document['fixtures']['source']['filename']=name
            with self.assertRaises(ValueError):self.run_fetch([])
        self.document['fixtures']['source']['filename']='author/source.py'
        self.dest.symlink_to(self.base/'other')
        with self.assertRaisesRegex(ValueError,'fresh'):self.run_fetch([])
    def test_checkout_or_existing_destination_is_rejected(self):
        self.dest=self.root/'fixtures'
        with self.assertRaisesRegex(ValueError,'outside'):self.run_fetch([])
        self.dest=self.base/'fixtures';self.dest.mkdir()
        with self.assertRaisesRegex(ValueError,'fresh'):self.run_fetch([])
    def test_selected_group_only_fetches_required_files(self):
        self.document['fixtures']['other']={'url':'https://physionet.org/files/a',
            'filename':'other','bytes':3,'sha256':hashlib.sha256(b'xyz').hexdigest()}
        self.document['commands'].append({'group':'other','fixtures':['other']})
        result,opener,_=self.run_fetch([Response()])
        self.assertEqual(len(opener.requests),1)
        self.assertEqual([r['id'] for r in result['files']],['source'])
    def test_count_and_byte_limits_refuse_before_network(self):
        self.document['fixtures']['source']['bytes']=launcher.MAX_FIXTURE_BYTES
        with self.assertRaisesRegex(ValueError,'byte limit'):self.run_fetch([])
        self.document['fixtures']['source']['bytes']=4
        self.document['fixtures'].update({str(i):{} for i in range(64)})
        with self.assertRaisesRegex(ValueError,'file limit'):self.run_fetch([])
    def test_receipt_namespace_cannot_be_used_as_directory(self):
        self.document['fixtures']['source']['filename']='acquisition-receipt.json/source.py'
        with self.assertRaisesRegex(ValueError,'reserved'):self.run_fetch([])
        self.assertFalse(self.dest.exists())
    def test_timeout_restores_alarm_and_records_failure(self):
        with patch.object(launcher,'_read_response',side_effect=TimeoutError('wall deadline')):
            with self.assertRaisesRegex(TimeoutError,'wall deadline'):self.run_fetch([Response()])
        self.assertEqual(self.receipt()['status'],'failed')
        self.assertEqual(self.receipt()['response_bytes_read'],0)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL),(0.0,0.0))
    def test_partial_read_before_error_is_counted(self):
        response=Response()
        calls=iter([b'co',TimeoutError('read stopped')])
        def read1(amount):
            value=next(calls)
            if isinstance(value,BaseException):raise value
            return value
        response.read1=read1
        with self.assertRaises(TimeoutError):self.run_fetch([response])
        record=self.receipt()['responses'][0]
        self.assertEqual(record['bytes_read'],2)
        self.assertEqual(record['body_sha256'],hashlib.sha256(b'co').hexdigest())
    def test_global_acquisition_cap_includes_redirect_body(self):
        with patch.object(launcher,'MAX_FIXTURE_BYTES',6):
            with self.assertRaisesRegex(ValueError,'sentinel headroom'):
                self.run_fetch([Response(b'go',code=302,headers={'Location':'/a/b/def/source.py'}),
                                Response(url='https://raw.githubusercontent.com/a/b/def/source.py')])
        self.assertEqual(self.receipt()['response_bytes_read'],6)



if __name__=='__main__':unittest.main()
