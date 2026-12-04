#!/usr/bin/env python3
"""Finite generic-CLI bridge to the unchanged, source-pinned raw dispatcher."""
import time
ORIGINAL_STARTED = time.monotonic()
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import sys
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RAW = 'authoring/neural007-cachefree-source-20261105/runtime-source-v4/'
RAW_FREEZE = {'path': 'authoring/neural007-cachefree-source-20261105/runtime-source-v4/FREEZE.json', 'bytes': 7381, 'sha256': 'f29684d9208e71150320b3f58c23ddc6dac0498346afd18c812b7f981368ebba'}
RAW_ENTRY = {'path': 'authoring/neural007-cachefree-source-20261105/runtime-source-v4/run_outer.py', 'bytes': 19108, 'sha256': '20627d1e01c783394e68164e94ee51d2bdd68a0559885053b50dc7cdace72df9'}
BUDGET = 'authoring/dmfc-timing/program-runner-v2/host_budget.py'
WHOLE, WORK, PROOF_CAP, HOST_CAP = 1200, 1140, 16384, 12000000


def need(value, message):
    if not value:
        raise ValueError(message)


def terminal(*unused):
    os._exit(124)


def arm_original_hard():
    remaining = ORIGINAL_STARTED + WHOLE - time.monotonic()
    if remaining <= 0:
        terminal()
    signal.signal(signal.SIGALRM, terminal)
    signal.setitimer(signal.ITIMER_REAL, remaining)


def read(path, cap):
    p = Path(path).absolute()
    need('..' not in p.parts and all(not x.is_symlink() for x in (p, *p.parents)), 'Canonical unlinked metadata/source')
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 < before.st_size <= cap, 'Bounded ordinary metadata/source')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            body = stream.read(cap + 1)
        after = os.fstat(fd)
        fields = ('st_dev', 'st_ino', 'st_nlink', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
        need(len(body) == before.st_size and all(getattr(before, k) == getattr(after, k) for k in fields), 'Stable metadata/source bytes')
        return body
    finally:
        os.close(fd)


def descriptor(path, body):
    return {'path': str(Path(path).absolute().relative_to(ROOT)), 'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()}


def pinned(pin, cap):
    need(type(pin) is dict and set(pin) == {'path', 'bytes', 'sha256'}, 'Exact descriptor')
    relative = pin['path']
    need(type(relative) is str and relative and not Path(relative).is_absolute() and '..' not in Path(relative).parts and str(Path(relative)) == relative, 'Canonical repository path')
    need(type(pin['bytes']) is int and 0 < pin['bytes'] <= cap and type(pin['sha256']) is str and len(pin['sha256']) == 64 and all(c in '0123456789abcdef' for c in pin['sha256']), 'Bounded typed descriptor')
    body = read(ROOT / relative, cap)
    need(descriptor(ROOT / relative, body) == pin, 'Exact metadata/source identity')
    return body


def decode(body):
    def pairs(items):
        out = {}
        for key, value in items:
            need(key not in out, 'No duplicate metadata fields')
            out[key] = value
        return out
    def constant(value):
        raise ValueError('Finite JSON metadata only')
    value = json.loads(body, object_pairs_hook=pairs, parse_constant=constant)
    need(type(value) is dict, 'Metadata object')
    return value


def prepare(args):
    output = args.output.absolute()
    need('..' not in output.parts and output.is_relative_to(ROOT / 'artifacts-build') and output != ROOT / 'artifacts-build' and not output.exists() and output.parent.is_dir() and all(not p.is_symlink() for p in (output, *output.parents)), 'Fresh exact raw output before delegation')
    review_body = read(args.review, 32768)
    review_pin = descriptor(args.review, review_body)
    review = decode(review_body)
    freeze_path = HERE / 'FREEZE.json'
    freeze_body = read(freeze_path, 100000)
    registration = descriptor(freeze_path, freeze_body)
    need(review.get('registration_freeze_sha256') == registration['sha256'] and review.get('freeze_sha256') == RAW_FREEZE['sha256'], 'Separate exact registration and raw source commitments')
    freeze = decode(freeze_body)
    raw_freeze = decode(pinned(RAW_FREEZE, 100000))
    files = freeze['files']
    need(type(files) is dict and 1 <= len(files) <= 512, 'Bounded registration closure')
    need(all(files.get(path) == pin for path, pin in raw_freeze['files'].items()) and files.get(RAW_FREEZE['path']) == {k: RAW_FREEZE[k] for k in ('bytes', 'sha256')}, 'Registration is a superset of immutable raw closure and its freeze')
    sources = {}
    total = 0
    for path, pin in files.items():
        need(type(pin) is dict and set(pin) == {'bytes', 'sha256'} and type(pin['bytes']) is int, 'Exact closure member')
        total += pin['bytes']
        need(total <= 64 * 1024 * 1024, 'Finite source closure extent')
        body = pinned({'path': path, **pin}, 1000000)
        if path in (RAW_ENTRY['path'], BUDGET):
            sources[path] = body
    own_path = str((HERE / 'adapter.py').relative_to(ROOT))
    need(own_path in files and files.get(RAW_ENTRY['path']) == {k: RAW_ENTRY[k] for k in ('bytes', 'sha256')}, 'Exact adapter and delegated source entries')
    plan_pin = review['plan']
    pinned(plan_pin, 32768)
    # Plain private namespaces: no sys.modules aliases or import-path replacement.
    raw = {'__name__': '_held_raw_dispatch_source', '__file__': str(ROOT / RAW_ENTRY['path']), '__package__': None}
    exec(compile(sources[RAW_ENTRY['path']], raw['__file__'], 'exec'), raw)
    budget = {'__name__': '_held_host_budget_source', '__file__': str(ROOT / BUDGET), '__package__': None}
    exec(compile(sources[BUDGET], budget['__file__'], 'exec'), budget)
    return raw, budget['HostBudget'], registration, review_pin, plan_pin


def same_output(output, fd):
    held = os.fstat(fd)
    current = output.lstat()
    need(stat.S_ISDIR(held.st_mode) and stat.S_ISDIR(current.st_mode)
         and (held.st_dev, held.st_ino) == (current.st_dev, current.st_ino),
         'Preflight-captured ordinary output directory identity preserved')


def observe_preflight(raw, args, progress):
    original = raw['durable']
    output = args.output.absolute()
    def forwarded(path, value):
        if path != output / 'preflight_started.json':
            return original(path, value)
        need('output_fd' not in progress, 'One raw preflight capture')
        fd = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            same_output(output, fd)
            result = original(path, value)  # Exact original helper and arguments.
            same_output(output, fd)
            progress['output_fd'] = fd
            progress['dispatch_calls'] = 1  # Confirmed inside the actual raw dispatch.
            return result
        except BaseException:
            os.close(fd)
            raise
    raw['durable'] = forwarded


def delegate(raw, args, plan_pin, progress):
    old_argv = sys.argv
    raw['STARTED'] = ORIGINAL_STARTED
    sys.argv = [str(ROOT / RAW_ENTRY['path']), '--mode', 'submission', '--program', str(args.program), '--review', str(args.review), '--plan', str(ROOT / plan_pin['path']), '--output', str(args.output), '--other-reserve-bytes', str(args.other_reserve_bytes)]
    try:
        need(time.monotonic() < ORIGINAL_STARTED + WORK, 'Original work deadline remains before handoff')
        # Finite no-I/O timer handoff: v4 honestly requires no preexisting alarm.
        # Its unchanged dispatch parses this fixed argv then arms remaining original work.
        signal.setitimer(signal.ITIMER_REAL, 0)
        progress['dispatch_requested'] = True
        return raw['dispatch']()
    finally:
        # Never replace the original deadline with a fresh allowance.
        arm_original_hard()
        sys.argv = old_argv


def publish_proof(args, HostBudget, registration, review_pin, plan_pin, progress, code, error):
    if not (progress.get('output_was_fresh') is True and progress.get('dispatch_requested') is True and progress.get('dispatch_calls') == 1 and 'output_fd' in progress):
        return
    output = args.output.absolute()
    need(output.exists(), 'Captured raw output still exists')
    need(output.is_relative_to(ROOT / 'artifacts-build') and output != ROOT / 'artifacts-build', 'Owned raw output only')
    directory_fd = progress['output_fd']
    same_output(output, directory_fd)
    preflight_path = output / 'preflight_started.json'
    need(preflight_path.exists(), 'Captured raw preflight record still exists')
    preflight_body = read(preflight_path, 16384)
    need(decode(preflight_body) == {'candidate_id': 'NEURAL-007', 'mode': 'submission', 'full_stage_charge_seconds': 1200, 'authorization_validated': False, 'status': 'attempt_dispatched_preflight_pending', 'automatic_retry': False}, 'Exact raw preflight identity after this invocation admitted a fresh output')
    evidence = {}
    for name in ('outer_receipt.json', 'preflight_or_outer_failure.json'):
        p = output / name
        if p.exists():
            evidence[name] = descriptor(p, read(p, 300000))
    proof = {'schema': 'neural007_finite_registration_adapter_proof_v1', 'candidate_id': 'NEURAL-007', 'registration_source_freeze': registration, 'underlying_source_freeze': RAW_FREEZE, 'underlying_entrypoint': RAW_ENTRY, 'root_review': review_pin, 'selected_plan': plan_pin, 'original_started_monotonic': ORIGINAL_STARTED, 'original_work_deadline_monotonic': ORIGINAL_STARTED + WORK, 'original_whole_deadline_monotonic': ORIGINAL_STARTED + WHOLE, 'dispatch_requested': True, 'dispatch_calls': 1, 'preflight_directory_identity_preserved': True, 'forwarding_durable_observer': True, 'fresh_output_admitted_before_delegation': True, 'raw_preflight_started': descriptor(preflight_path, preflight_body), 'same_process_dispatch': True, 'temporary_timer_handoff_no_io': True, 'raw_terminal_evidence': evidence, 'delegated_returncode': code, 'delegated_error': error, 'scientific_acceptance': None, 'raw_receipts_relabelled': False}
    body = (json.dumps(proof, indent=2, allow_nan=False) + '\n').encode()
    need(len(body) <= PROOF_CAP, 'Bounded adapter proof')
    budget = HostBudget(output, HOST_CAP, 0)
    budget.check(len(body), receipt=True)
    same_output(output, directory_fd)
    # Retained dir_fd prevents a replaced pathname redirecting the managed write.
    fd = os.open('adapter_proof.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400, dir_fd=directory_fd)
    try:
        with os.fdopen(fd, 'wb', closefd=False) as stream:
            stream.write(body)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    same_output(output, directory_fd)



def main():
    need(signal.getitimer(signal.ITIMER_REAL) == (0., 0.), 'No preexisting adapter alarm')
    arm_original_hard()  # Before any filesystem authentication; no hidden preflight clock.
    parser = argparse.ArgumentParser()
    parser.add_argument('--program', type=Path, required=True)
    parser.add_argument('--review', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--other-reserve-bytes', type=int, required=True)
    args = parser.parse_args()
    raw, HostBudget, registration, review_pin, plan_pin = prepare(args)
    progress = {'output_was_fresh': True, 'dispatch_requested': False, 'dispatch_calls': 0}
    observe_preflight(raw, args, progress)
    code, error = None, None
    try:
        code = delegate(raw, args, plan_pin, progress)
        return code
    except BaseException as exc:
        error = repr(exc)[:1024]
        raise
    finally:
        try:
            publish_proof(args, HostBudget, registration, review_pin, plan_pin, progress, code, error)
        finally:
            if 'output_fd' in progress:
                os.close(progress.pop('output_fd'))
        # The original hard alarm remains armed through publication and process exit.


if __name__ == '__main__':
    raise SystemExit(main())
