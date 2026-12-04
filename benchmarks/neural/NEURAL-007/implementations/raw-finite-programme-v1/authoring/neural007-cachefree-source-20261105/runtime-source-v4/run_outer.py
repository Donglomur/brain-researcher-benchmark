#!/usr/bin/env python3
"""Raw profile: reviewed bounded submission/qualification, with durable ownership recovery."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import resource
import signal
import sys
import time
sys.dont_write_bytecode = True
STARTED = time.monotonic()
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DEADLINE = None
FAILED_RAW_BASELINE = {'path': 'artifacts-build/neural007-raw-reference-001/outer_receipt.json', 'bytes': 1719, 'sha256': 'e729d4603ff715182bc90b4bcb150b44ca620b26e1ede0310a99c6a8fe094f28'}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def terminal(*unused):
    try:
        pass
    finally:
        os._exit(124)


def cleanup_alarm():
    signal.signal(signal.SIGALRM, terminal)
    signal.setitimer(signal.ITIMER_REAL, max(.001, DEADLINE - time.monotonic()))


def work_alarm(*unused):
    cleanup_alarm()
    raise TimeoutError('Work interval ended; only owned cleanup remains')


def read(path, cap):
    # Pre-import source guard. All task data reads happen after reviewed closure.
    import stat
    p = Path(path).absolute()
    need('..' not in p.parts and all(not x.is_symlink() for x in (p, *p.parents)), 'Canonical unlinked file')
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 < before.st_size <= cap, 'Bounded ordinary file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            body = stream.read(cap + 1)
        after = os.fstat(fd)
        fields = ('st_dev', 'st_ino', 'st_nlink', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
        need(len(body) == before.st_size and all(getattr(before, k) == getattr(after, k) for k in fields), 'Stable exact bytes')
        return body
    finally:
        os.close(fd)


def bind_endpoint(review):
    """Select the reviewed local daemon before any transport import."""
    endpoint = review['docker_host']
    need(type(endpoint) is str and endpoint.startswith('unix://'),
         'Explicit reviewed local Docker endpoint')
    socket_path = endpoint[7:]
    need(socket_path.startswith('/') and Path(socket_path).as_posix() == socket_path
         and '..' not in Path(socket_path).parts
         and not any(c in socket_path for c in ('\0', '\n', '\r', ',')),
         'Literal absolute local Docker socket path')
    os.environ['NEURAL007_DOCKER_HOST'] = endpoint


def durable(path, value):
    body = (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()
    need(len(body) <= 300_000 and not path.exists(), 'Fresh bounded receipt')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())


def storage(plan, reserve, other, end):
    import shutil
    import subprocess
    need(type(other) is int and 0 <= other <= 2000000000, 'Explicit aggregate pending reservations')
    amendment=plan['capacity_amendment']
    need(type(amendment) is dict and set(amendment)=={'path','bytes','sha256'}, 'Prospective capacity amendment must be bound')
    need(not Path(amendment['path']).is_absolute() and '..' not in Path(amendment['path']).parts, 'Relative capacity evidence path')
    body=read(ROOT/amendment['path'],32768)
    need(len(body)==amendment['bytes'] and hashlib.sha256(body).hexdigest()==amendment['sha256'], 'Exact reviewed capacity amendment')
    proc=subprocess.run(['/usr/bin/du','-sk',str(ROOT)],capture_output=True,text=True,
                        timeout=min(20,max(.001,end-time.monotonic())),check=True)
    need(len(proc.stdout)<=1024 and len(proc.stderr)<=1024, 'Bounded storage metadata')
    allocated=int(proc.stdout.split()[0])*1024
    free=shutil.disk_usage(ROOT).free;images=plan['existing_images_bytes']
    need(free-reserve-other>=15000000000, 'Fifteen GB free after reservations')
    need(allocated+images+reserve+other<=plan['project_ceiling_bytes'], 'Root-selected aggregate planning ceiling')
    return {'project_allocated_bytes':allocated,'free_bytes':free,'existing_images_bytes':images,
            'own_reserve_bytes':reserve,'other_reserve_bytes':other,'capacity_amendment':amendment,
            'project_ceiling_bytes':plan['project_ceiling_bytes'],'free_floor_bytes':15000000000,'new_downloads':0}


def execute(args, freeze, review, plan):
    sys.path.insert(0, str(HERE))
    from sleep_common import BaseEngine, HostBudget, owner, ordinary, save, load_module, profile
    recovery = load_module(HERE / 'recovery.py', '_sleep_outer_recovery')
    # Reuse the qualified generic wait/storage helpers, not another task's dispatch.
    helpers = load_module(ROOT / 'authoring/paper-language-project/phase1-numerical-v1/run_outer.py', '_sleep_outer_helpers')
    run = args.output.absolute()
    budget = HostBudget(run, 12_000_000, 5_000_000)
    stage = plan['modes'][args.mode]
    work_end = STARTED + stage['work_seconds']
    result = {'candidate_id': 'NEURAL-007', 'observation_condition':'cachefree_raw', 'mode': args.mode, 'status': 'started',
              'allocation_seconds': stage['whole_seconds'], 'prior_known_wall_seconds': review['prior_known_wall_seconds'],
              'source_freeze_sha256': hashlib.sha256(read(HERE / 'FREEZE.json', 100_000)).hexdigest(),
              'all_owned_absent': False, 'all_activated_groups_absent': False,
              'external_model_service_calls': 0,
              'new_fits_in_qualification': None, 'reserved_person_reads': 0}
    processes = {}
    old_handlers = {}
    try:
        # Export and current-cost acceptance are metadata-only prerequisites.
        active_profile = profile()
        prior_pin = review['prior_receipt']
        need(type(prior_pin) is dict and set(prior_pin) == {'path','bytes','sha256'}
             and not Path(prior_pin['path']).is_absolute() and '..' not in Path(prior_pin['path']).parts,
             'Exact reviewed latest cost receipt')
        prior_body = read(ROOT / prior_pin['path'], 300000)
        need(len(prior_body)==prior_pin['bytes'] and hashlib.sha256(prior_body).hexdigest()==prior_pin['sha256'], 'Latest cost byte identity')
        prior = json.loads(prior_body)
        need(prior.get('candidate_id')=='NEURAL-007' and prior.get('all_owned_absent') is True
             and prior.get('all_activated_groups_absent') is True, 'Completed latest family ownership accounting')
        if prior_pin == FAILED_RAW_BASELINE:
            need(prior.get('status')=='failed' and prior.get('observation_condition')=='cachefree_raw'
                 and prior.get('mode')=='submission' and prior.get('lifetime_cost_complete') is False
                 and prior.get('source_freeze_sha256')=='5b37a8f2e294ef28d82ed32298368e1e706f62700f3e24db8a90a9f96deff0d8',
                 'Exact closed failed001 from preserved executed source')
            prior_charge = prior['known_wall_seconds_after']
            need(prior['prior_known_wall_seconds']==4340.025864832016 and prior['allocation_seconds']==1200
                 and prior['charged_seconds']==1200 and prior_charge==5540.025864832016
                 and prior_charge==prior['prior_known_wall_seconds']+prior['charged_seconds'],
                 'Preserve full failed1200 charge; no fallback to earlier shared-family baseline')
        elif prior.get('status') == 'two_person_raw_development_export_and_receiver_verified':
            need(prior_pin == active_profile['development_binding']['outer_receipt'] and prior.get('all_attach_clis_reaped') is True,
                 'Accepted actual two-case materialization cost')
            prior_charge = prior['after_known_seconds']
            need(prior_charge == prior['prior_known_seconds'] + prior['charged_seconds'], 'Additive materialization charge')
        else:
            need(prior.get('observation_condition') in ('raw_plus_common_outputs','cachefree_raw') and prior.get('mode') in ('qualify','submission')
                 and prior.get('charged_seconds',0)>0, 'Later raw-runner charged attempt, including retained failures')
            prior_charge = prior['known_wall_seconds_after']
            need(prior_charge == prior['prior_known_wall_seconds'] + prior['charged_seconds'], 'Additive runner charge')
        need(prior_charge == review['prior_known_wall_seconds'] and prior_charge >= 5540.025864832016,
             'Shared sleep history retained, not a fresh budget')
        result['storage'] = storage(plan, 16777216, args.other_reserve_bytes, work_end)
        for sig in (signal.SIGINT, signal.SIGTERM):
            old_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, lambda unused, frame: (_ for _ in ()).throw(InterruptedError('Outer interrupted')))
        descriptor = lambda rel: {'path': rel, **freeze['files'][rel]}
        controller = descriptor('authoring/neural007-cachefree-source-20261105/runtime-source-v4/driver.py')
        command = [sys.executable, str(ROOT / controller['path']), '--mode', args.mode, '--run', str(run),
                   '--work-deadline', str(work_end), '--whole-deadline', str(DEADLINE)]
        if args.mode == 'submission':
            # Copy before the owned controller opens any case; all later reads use this sealed source.
            body = ordinary(args.program, 200_000)
            body.decode('utf-8', errors='strict')
            budget.write(run / 'submitted_program.py', body, mode=0o444)
            result['submitted_program_sha256'] = hashlib.sha256(body).hexdigest()
            command += ['--program', str(run / 'submitted_program.py')]
        folder = run / 'controller'
        folder.mkdir(mode=0o700)
        need(work_end > time.monotonic() + 2, 'Whole-stage work remains')
        processes['controller'] = owner.launch(command, folder, work_end - time.monotonic() + 1, controller)
        done = helpers.completed(folder, work_end, owner)
        stopped = owner.stop(folder, min(DEADLINE - 5, time.monotonic() + 2), processes.pop('controller'))
        need(stopped['absence_verified'], 'Stop owned group before outer Docker recovery')
        value = json.loads(ordinary(run / 'result.json', 100_000))
        need(done['returncode'] == 0, 'Completed task controller')
        result.update(status=value['status'], result_sha256=hashlib.sha256(ordinary(run / 'result.json', 100_000)).hexdigest())
    except BaseException as error:
        result.update(status='failed', error=repr(error)[:1024])
    finally:
        cleanup_alarm()
        groups = []
        for label in ('controller',):
            folder = run / label
            if folder.exists():
                try:
                    value = owner.stop(folder, min(DEADLINE - 2, time.monotonic() + 2), processes.pop(label, None))
                    value['owner_folder'] = label
                except BaseException as error:
                    value = {'owner_folder': label, 'absence_verified': False, 'error': repr(error)[:512]}
                groups.append(value)
        result['owned_process_groups'] = groups
        result['all_activated_groups_absent'] = all(x['absence_verified'] for x in groups)
        cleanup = []
        try:
            need(result['all_activated_groups_absent'], 'All activated groups absent before any Docker recovery')
            labels = ('submission',)
            owned = [(run / label, folder, item) for label in labels if (run / label).exists()
                     for folder, item in recovery.inventory(run / label)]
            need(len(owned) <= 7 and
                 len({item['name'] for attempt, folder, item in owned}) == len(owned), 'Exact bounded owned inventory')
            engine = BaseEngine(DEADLINE - .5, run, budget)
            for attempt, folder, item in reversed(owned):
                try:
                    value = recovery.recover(attempt, folder, item, engine, budget)
                except BaseException as error:
                    value = {'name': item['name'], 'kind': item['kind'], 'absence_verified': False, 'error': repr(error)[:512]}
                cleanup.append(value)
            result['all_owned_absent'] = len(cleanup) == len(owned) and all(x['absence_verified'] for x in cleanup)
        except BaseException as error:
            result['cleanup_error'] = repr(error)[:1024]
            result['all_owned_absent'] = False
        result['cleanup'] = cleanup
        for sig, handler in old_handlers.items():
            signal.signal(sig, handler)
        elapsed = time.monotonic() - STARTED
        result.update(wall_seconds=elapsed, charged_seconds=max(stage['whole_seconds'], elapsed),
                      known_wall_seconds_after=review['prior_known_wall_seconds'] + max(stage['whole_seconds'], elapsed),
                      outer_process_cpu_seconds=time.process_time(),
                      outer_process_maxrss_macos_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      retained_bytes_before_final_receipt=budget.used(), lifetime_cost_complete=False,
                      cpu_is_separate_from_wall=True)
        if not result['all_owned_absent'] or not result['all_activated_groups_absent']:
            result['status'] = 'cleanup_unverified'
        if elapsed >= stage['whole_seconds']:
            result['status'] = 'deadline_exceeded'
        save(run / 'outer_receipt.json', result, budget, cap=300_000)
    print(json.dumps({'status': result['status'], 'charged_seconds': result['charged_seconds']}))
    return int(result['status'] not in ('passed', 'scored', 'invalid_submission', 'output_boundary_rejected', 'candidate_program_failed'))


def dispatch():
    global DEADLINE
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=('submission',), required=True)
    parser.add_argument('--program', type=Path)
    parser.add_argument('--review', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--other-reserve-bytes', type=int, required=True)
    args = parser.parse_args()
    seconds, work = 1200, 1140
    DEADLINE = STARTED + seconds
    need(signal.getitimer(signal.ITIMER_REAL) == (0., 0.), 'No preexisting alarm')
    previous = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, work_alarm)
    signal.setitimer(signal.ITIMER_REAL, max(.001, STARTED + work - time.monotonic()))
    run = args.output.absolute()
    started = False
    error_text = None
    try:
        need('..' not in run.parts and run.is_relative_to(ROOT / 'artifacts-build') and run != ROOT / 'artifacts-build' and
             not run.exists() and run.parent.is_dir() and all(not p.is_symlink() for p in (run, *run.parents)), 'Fresh exact attempt folder')
        run.mkdir(mode=0o700)
        durable(run / 'preflight_started.json', {'candidate_id': 'NEURAL-007', 'mode': args.mode,
            'full_stage_charge_seconds': seconds, 'authorization_validated': False,
            'status': 'attempt_dispatched_preflight_pending', 'automatic_retry': False})
        started = True
        review = json.loads(read(args.review, 32_768))
        freeze_body = read(HERE / 'FREEZE.json', 100_000)
        freeze_sha = hashlib.sha256(freeze_body).hexdigest()
        need(review['decision'] == 'authorize_one_neural007_cachefree_submission' and review['freeze_sha256'] == freeze_sha and
             review['root_current_family_confirmation'] is True and review['whole_seconds'] == seconds and review['artifact_reserve_bytes'] == 16_777_216 and
             review['other_reserve_bytes'] == args.other_reserve_bytes and review['output_path'] == str(run.relative_to(ROOT)),
             'Explicit exact root review before source imports or data reads')
        bind_endpoint(review)
        freeze = json.loads(freeze_body)
        for relative, pin in freeze['files'].items():
            need(not Path(relative).is_absolute() and '..' not in Path(relative).parts, 'Canonical frozen source path')
            body = read(ROOT / relative, 1_000_000)
            need(len(body) == pin['bytes'] and hashlib.sha256(body).hexdigest() == pin['sha256'], 'Exact source freeze: ' + relative)
        plan_pin=review['plan']
        need(type(plan_pin) is dict and set(plan_pin)=={'path','bytes','sha256'} and str(args.plan.absolute().relative_to(ROOT))==plan_pin['path'],'Exact root-bound actual plan operand')
        plan_body=read(args.plan,32768)
        need(len(plan_body)==plan_pin['bytes'] and hashlib.sha256(plan_body).hexdigest()==plan_pin['sha256'],'Actual selected plan identity')
        plan=json.loads(plan_body)
        need(plan['execution_authority'] is True and plan['capacity_amendment'] is not None and plan['resource_selection']=={'candidate_memory_bytes':2147483648,'candidate_nanocpus':2000000000,'holder_memory_bytes':134217728,'holder_nanocpus':250000000,'volume_bytes':8388608,'grader_memory_bytes':2147483648,'grader_nanocpus':2000000000,'host_ram_reserve_bytes':268435456,'total_peak_reserved_bytes':2558525440,'peak_nanocpus':2250000000}, 'Exact fresh root selection includes concurrent holder/volume and separate host')
        need(plan['candidate_seconds']==480 and plan['grade_seconds']==60 and plan['cleanup_seconds']==60 and plan['artifact_reserve_bytes']==16777216,'Full raw-compute stage selection; cached20s does not qualify it')
        program_pin=review['program'];program_body=read(args.program,200000)
        need(program_pin['path']==str(args.program.absolute().relative_to(ROOT)) and program_pin['bytes']==len(program_body) and program_pin['sha256']==hashlib.sha256(program_body).hexdigest(),'Root-bound committed submitted source')
        need(plan['modes'][args.mode] == {'whole_seconds': seconds, 'work_seconds': work} and
             review['prospective_known_wall_seconds_after'] == review['prior_known_wall_seconds'] + seconds and
             review['prospective_known_wall_seconds_after'] <= review['candidate_cumulative_ceiling_seconds'], 'Explicit prospective cumulative allocation')
        need((args.mode == 'submission') == (args.program is not None), 'Program only in submission mode')
        return execute(args, freeze, review, plan)
    except BaseException as error:
        error_text = repr(error)[:1024]
        raise
    finally:
        cleanup_alarm()
        if started and not (run / 'outer_receipt.json').exists():
            durable(run / 'preflight_or_outer_failure.json', {'status': 'failed_attempt_preserved', 'mode': args.mode,
                'full_stage_charge_seconds': seconds, 'charged_seconds': max(seconds, time.monotonic() - STARTED),
                'wall_seconds': time.monotonic() - STARTED, 'error': error_text,
                'cleanup_claim': 'Incomplete outer receipt; inspect exact ownership journals, never infer absence.', 'automatic_retry': False})
        # Original hard deadline remains armed through final process exit.


if __name__ == '__main__':
    raise SystemExit(dispatch())
