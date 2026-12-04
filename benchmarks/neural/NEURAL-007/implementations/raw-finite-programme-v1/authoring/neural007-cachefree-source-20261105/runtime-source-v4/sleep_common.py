"""Raw observation profile over the unchanged qualified transport and scorer."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SHARED = ROOT / 'authoring/shared-program-runner-v2'
sys.path.insert(0, str(SHARED))
sys.path.insert(0, str(HERE))
from qualified_core import BaseEngine, HostBudget, digest, DOCKER, ENV
from engine_profile import ProfileEngine
import contract_profile
from profile import runtime
sys.path.insert(0, str(HERE))
from raw_unit import run_unit
sys.path.insert(0, str(HERE))
import process_owner as owner


def need(ok, message):
    if not ok:
        raise ValueError(message)


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


summary_common = load_module(HERE / 'summary_common.py', '_sleep_raw_summary_common')
ordinary, save = summary_common.ordinary, summary_common.save
recovery_core = load_module(ROOT / 'authoring/paper-language-project/phase1-numerical-v1/recovery_guard.py', '_sleep_raw_recovery_primitives')


def descriptor(path):
    body = ordinary(path, 262144)
    return {'path': str(path.relative_to(ROOT)), 'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()}


def pinned_json(pin, cap=300000):
    need(type(pin) is dict and set(pin) == {'path','bytes','sha256'}, 'Exact metadata pin')
    path = Path(pin['path'])
    need(not path.is_absolute() and '..' not in path.parts, 'Relative pinned metadata')
    body = ordinary(ROOT / path, cap)
    need(len(body) == pin['bytes'] and hashlib.sha256(body).hexdigest() == pin['sha256'], 'Exact accepted metadata bytes')
    return json.loads(body)


def profile():
    value = json.loads(ordinary(HERE / 'profile.json', 65536))
    need(value['candidate_id'] == 'NEURAL-007' and value['observation_condition'] == 'cachefree_raw'
         and [(u['unit_id'],u['epochs']) for u in value['units']] == [('development-001',2780),('development-002',2670)]
         and len(value['training']) == 24 and len(value['helpers']) == 3, 'Exact raw training/development roster')
    source_inputs=json.loads(ordinary(HERE.parent/'INPUTS.source.json',32768))
    source_record=json.loads(ordinary(HERE.parent/'SOURCE_RECORD.json',32768))
    need(value['training']==source_inputs['training'] and value['helpers']==[dict(x,role='source_helper') for x in source_record['runtime_helper_mounts']], 'Exact cache-free SOURCE role roster')
    need({x['mount_destination'] for x in value['helpers']}=={'/public/tools/packet_io.py','/public/tools/schema_features.py','/public/tools/fixed_rf.py'}, 'Only three public source helpers')
    training = value['accepted_training']
    receipt = pinned_json(training['outer_receipt'])
    review = pinned_json(training['completion_review'])
    public = pinned_json(training['public_manifest'])
    need(receipt['status'] == 'six_person_raw_training_export_and_receiver_verified'
         and receipt['all_owned_absent'] is True and receipt['all_attach_clis_reaped'] is True
         and receipt['public_manifest_promoted'] is True and receipt['training_cases'] == 6 and receipt['epochs'] == 16290,
         'Actual six-person raw export and cleanup prerequisite')
    need(review['status'] == 'passed' and review['findings'] == [] and review['outer_receipt'] == training['outer_receipt'],
         'Independent completion acceptance')
    expected_cases = [(f'train-{i:03d}',n) for i,n in enumerate((2630,2740,2690,2740,2740,2750),1)]
    need([(x['case_id'],x['epochs']) for x in public['cases']] == expected_cases, 'Accepted anonymous training roster')
    for case in public['cases']:
        rows = [x for x in value['training'] if x['case_id'] == case['case_id']]
        need(len(rows) == 4 and {x['role'] for x in rows} == {'training_raw_signals','training_raw_clock','training_raw_manifest','training_labels'}, 'Exact four raw/label public roles per person')
        for row in rows:
            expected = case['raw'][Path(row['path']).name] if row['role'].startswith('training_raw_') else case['labels']
            need({k:row[k] for k in ('bytes','sha256')} == expected and row['epochs']==case['epochs'] and row['read_only'] is True, 'Accepted unchanged training pins')
    binding = value['development_binding']
    need(type(binding) is dict and set(binding) == {'outer_receipt','completion_review','packets'},
         'Two durable development packets are a pending prerequisite, not the old deleted tmpfs packets')
    completed = pinned_json(binding['outer_receipt'])
    accepted = pinned_json(binding['completion_review'])
    need(completed['status'] == 'two_person_raw_development_export_and_receiver_verified'
         and completed['all_owned_absent'] is True and completed['all_attach_clis_reaped'] is True
         and completed['public_manifest_promoted'] is True and completed['development_cases'] == 2
         and completed['epochs'] == 5450 and completed['reserved_person_reads'] == 0,
         'Actual two-case durable export with complete cleanup')
    need(accepted['status'] == 'passed' and accepted['findings'] == [] and accepted['outer_receipt'] == binding['outer_receipt'],
         'Independent two-case materialization acceptance')
    need(set(binding['packets']) == {'development-001','development-002'}, 'Exactly two exposed packets')
    for unit in value['units']:
        files = binding['packets'][unit['unit_id']]
        need(set(files) == {'signals.npy','manifest.json','clock.npz'}, 'Exact raw packet names')
        for name,pin in files.items():
            need(set(pin) == {'path','bytes','sha256'} and {k:pin[k] for k in ('bytes','sha256')} == unit['historical_ephemeral_packet'][name],
                 'New physical file preserves the previously qualified packet bytes')
            path=Path(pin['path'])
            need(not path.is_absolute() and '..' not in path.parts and path.is_relative_to('artifacts-build') and path.name == name,
                 'Literal active raw path only')
    return value


def units():
    value = profile()
    common = [dict(x) for x in value['training'] + value['helpers']]
    result=[]
    for unit in value['units']:
        active=[]
        for name,pin in value['development_binding']['packets'][unit['unit_id']].items():
            active.append(pin | {'mount_destination':'/input/raw/'+name,'read_only':True,
                                 **({'admission':'sealed_signal_stat_only'} if name=='signals.npy' else {})})
        case=descriptor(HERE.parent/(unit['unit_id']+'.case.json')) | {'mount_destination':'/input/case.json','read_only':True}
        result.append({k:unit[k] for k in ('unit_id','output_filename','max_output_bytes')} | {'public_inputs':common+active+[case]})
    need(all(len(u['public_inputs'])==31 for u in result), 'Exactly31 cache-free public file binds per fresh person')
    return result


def opaque(body, unit):
    need(type(body) is bytes and 0 < len(body) <= unit['max_output_bytes'], 'Bounded opaque single-case bytes')
