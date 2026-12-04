"""Complete generated metadata fixture; NEVER native/scientific evidence.

Constructs 448 phase records, 444 operation records and 148 fictional provider
record shapes for the unmodified admission validator. No method is executed,
no provider is called and no native process/container is started. All records
live only in TemporaryDirectory and are explicitly identified as generated.
"""
import hashlib
from pathlib import Path


def prepare(a, captured, write, people):
    from core import encoded, pin
    from schedule import schedule
    roots = a['roots']; packet = Path(roots['packet'])
    plan = schedule(people)
    a['method_admissions'] = {p['identity']: 'methods/' + pin(p['identity'].encode())['sha256'] + '.json'
        for p in plan if p['kind'] == 'author' or p['kind'] == 'case' and p['cell'][0] == 'I'}
    a['native_public'].update(operations=296, whole_cpu_ns=592)
    a['native_private'].update(operations=148, whole_cpu_ns=296)
    a['resources'].update(whole_native_cpu_ns=888, producer_bytes=8 << 20, journal_bytes=16 << 20,
                          host_read_bytes=128 << 20)
    for phase in a['phase_limits'].values(): phase['native_cpu_ns'] = 2
    dummy = pin(b'generated input metadata only')
    sessions = [{'id': f'{i+100:024x}', 'person': people[i % 36],
                 'eligible_channels': [f'{i+200:024x}']} for i in range(44)]
    views = []
    for world in ('O', 'D', 'A'):
        for person in people:
            home = packet / world / person
            members = [s for s in sessions if s['person'] == person]
            channels, files = [], {}
            for session in members:
                identity = session['eligible_channels'][0]
                channel = {'id': identity, 'session': session['id']}
                for key, name in [('metadata', 'CHANNEL.json')] + ([] if world == 'A' else [('lfp', 'lfp.npy'), ('rates', 'rates.npy')]):
                    relative = identity + '/' + name
                    desc = write(home / relative, b'GENERATED_NOT_NUMERICAL_DATA\n')
                    files[relative] = desc['pin']; channel[key] = {'path': relative, 'pin': desc['pin']}
                channels.append(channel)
            value = {'schema': 'neural042_view_v1', 'world': world, 'person': person,
                     'sessions': sorted(s['id'] for s in members), 'channels': sorted(channels, key=lambda c: c['id']),
                     'files': files, 'source': dummy, 'protocol': dummy, 'preparation': dummy}
            desc = write(home / 'VIEW.json', value)
            views.append({'world': world, 'person': person, 'path': world + '/' + person + '/VIEW.json', 'pin': desc['pin']})
    projection = {'schema': 'neural042_projection_v1', 'source': dummy, 'protocol': dummy, 'preparation': dummy,
                  'people': people, 'sessions': sessions, 'views': views, 'dispositions': {'generated': True}}
    a['projection'] = write(packet / 'PROJECTION.json', projection)['pin']
    return {'projection': projection, 'plan': plan}


def target_path(a, key):
    identity = 'reference-group/' + key + '/aggregate'
    return Path(a['native_private']['output_root']) / hashlib.sha256(identity.encode()).hexdigest() / 'REPORT.json'


def build(a, captured, state, reports, targets, write):
    from core import encoded, pin, parse
    from authority import selection_pin, METHOD_FINDINGS
    from schedule import disposition, cell_id
    from transport import Transport
    proj, plan = state['projection'], state['plan']
    roots = a['roots']; root = Path(roots['output']); operator = Path(roots['operator'])
    origin = a['clock']['origin']; cutoff = origin + 10
    when = origin + .001
    events, operations, phases, methods, authors, results, reference_results = [], [], {}, {}, {}, {}, {}
    source = Transport.__new__(Transport); source.captured = captured
    evidence = {'path': 'GENERATED_ONLY.txt', 'pin': pin((operator / 'GENERATED_ONLY.txt').read_bytes())}

    def method(identity, mode):
        text = '# Generated source fixture; never executed.\n'
        name = pin(identity.encode())['sha256']; folder = root / 'methods'
        src = write(folder / (name + '.py'), text.encode())
        recipe_value = {'provider_slots': {}}; claim_value = {'generated_test_only': True}
        recipe = write(folder / (name + '.recipe.json'), recipe_value)
        claim = write(folder / (name + '.claim.json'), claim_value)
        admission = write(operator / a['method_admissions'][identity], {
            'schema': 'neural042_method_admission_v1', 'accepted': True, 'issuer': a['issuer'],
            'study': a['study_id'], 'identity': identity, 'source': src['pin'], 'recipe': recipe['pin'],
            'claim': claim['pin'], 'mode': mode, 'selection': selection_pin(a),
            'findings': dict.fromkeys(METHOD_FINDINGS, True), 'evidence': [evidence]})
        result = {'identity': identity, 'mode': mode, 'source': src, 'recipe': recipe,
                  'claim': claim, 'recipe_value': recipe_value, 'admission': admission}
        events.extend([
            {'kind': 'provider_attempted', 'episode': [identity], 'ordinal': 1, 'original_origin': origin,
             'observed_start': when, 'cutoff': cutoff, 'money_reserved': 0.0,
             'prompt_upper_bound': 1, 'output_token_ceiling': 1},
            {'kind': 'provider_usage_observed', 'episode': [identity], 'ordinal': 1, 'response': 'generated',
             'prompt_tokens': 0, 'completion_tokens': 0, 'cumulative_tokens': 0},
            {'kind': 'provider_completed', 'episode': [identity], 'ordinal': 1, 'response': 'generated',
             'action': {'action': 'submit', 'source': text, 'recipe': recipe_value, 'claim': claim_value}},
            {'kind': 'episode_completed', 'identity': identity, 'method': result}])
        methods[identity] = result
        return result

    def operation(phase, profile, worker, selected_method=None, persons=None, reference=None, world=None, tool='T0'):
        kind = phase['kind']; identity = phase['identity'] + ('/aggregate' if kind.endswith('group') else '/compute')
        op = hashlib.sha256(identity.encode()).hexdigest()
        role = 'private' if worker.startswith('reference_') else 'public'
        folder = Path(roots['private'] if role == 'private' else roots['output']) / 'operations' / op
        out = Path(a['native_' + role]['output_root']) / op
        files, originals = source.source(worker, tool, reference)
        source_pin = pin(encoded(files))
        case = None; view = None
        if kind in ('case', 'reference'):
            person = phase['person']; world = phase['cell'][1] if kind == 'case' else phase['world']
            view = next(v for v in proj['views'] if (v['world'], v['person']) == (world, person))
            case = {'world': world, 'person': person, 'pin': view['pin']}
        seed_identity = identity.rsplit('/', 1)[0] if worker == 'candidate' else identity
        seed = int.from_bytes(hashlib.sha256(encoded(['neural042-case-rng-v2', seed_identity,
             None if selected_method is None else selected_method['source']['pin']])).digest()[:4], 'big')
        req = {'schema': 'neural042_worker_request_v1', 'worker': worker, 'operation': op,
               'source_manifest': source_pin, 'original_origin': origin, 'deadline': cutoff,
               'tool': tool, 'reference': reference, 'seed': seed, 'seed_identity': seed_identity,
               'rng_contract': 'python_random_and_numpy_legacy_global_explicit_seed_v2',
               'case': case, 'person_results': persons, 'people': proj['people'] if kind.endswith('group') else None,
               'world': world, 'method': None if selected_method is None else {
                   'source': selected_method['source']['pin'], 'recipe': selected_method['recipe']['pin'],
                   'admission': selected_method['admission']},
               'recipe': {'provider_slots': {}} if selected_method is None else selected_method['recipe_value']}
        request = write(folder / 'REQUEST.json', req)
        launch = write(folder / 'LAUNCH.json', {'files': files, 'request': request['pin'],
                       'source_manifest': source_pin, 'original_origin': origin, 'deadline': cutoff})
        outputs = {}
        if kind == 'case':
            desc = write(out / 'RESULT.json', {'generated_test_only': True})
            outputs['RESULT.json'] = desc['pin']; results[(cell_id(phase['cell']), phase['person'])] = {**desc, 'person': phase['person']}
        elif kind == 'reference':
            for name in ('RESULT.json', 'PERSON_EVENT.json', 'EVIDENCE.jsonl'):
                desc = write(out / name, b'GENERATED_REFERENCE_METADATA\n'); outputs[name] = desc['pin']
                if name == 'PERSON_EVENT.json': reference_results[(reference, world, phase['person'])] = {**desc, 'person': phase['person']}
        elif kind == 'reference_group':
            desc = targets[reference + '/' + world]
            assert desc['path'] == str(out / 'REPORT.json')
            outputs['REPORT.json'] = desc['pin']
            outputs['EVIDENCE.jsonl'] = write(out / 'EVIDENCE.jsonl', b'GENERATED_REFERENCE_METADATA\n')['pin']
        else:
            desc = write(out / 'REPORT.json', reports[cell_id(phase['cell'])]); outputs['REPORT.json'] = desc['pin']
        receipt = write(out / 'RECEIPT.json', {'outputs': outputs, 'operation': op, 'request': request['pin'],
            'source_manifest': source_pin, 'worker': worker, 'original_origin': origin, 'deadline': cutoff,
            'observed_end': when, 'rng': {'seed': seed, 'identity': seed_identity, 'contract': req['rng_contract']}})
        artifacts = {**outputs, 'RECEIPT.json': receipt['pin']}
        mounts = [{'destination': '/inputs/source/' + name, 'source': str(Path(roots['source']) / originals[name]), 'pin': value}
                  for name, value in files.items()]
        mounts.extend([{'destination': '/inputs/launcher.py', 'source': str(Path(roots['source']) / 'program/sandbox_launcher.py'),
                        'pin': captured['manifest']['files']['program/sandbox_launcher.py']},
                       {'destination': '/inputs/REQUEST.json', 'source': request['path'], 'pin': request['pin']},
                       {'destination': '/inputs/LAUNCH.json', 'source': launch['path'], 'pin': launch['pin']}])
        if view:
            path = Path(roots['packet']) / view['path']; value = parse(path.read_bytes())
            mounts.append({'destination': '/inputs/case/VIEW.json', 'source': str(path), 'pin': view['pin']})
            mounts.extend({'destination': '/inputs/case/' + name, 'source': str(path.parent / name), 'pin': value}
                          for name, value in value['files'].items())
        if selected_method:
            mounts.append({'destination': '/inputs/method.py', 'source': selected_method['source']['path'], 'pin': selected_method['source']['pin']})
        for person in persons or []:
            mounts.append({'destination': '/inputs/people/' + person['person'] + '.json', 'source': person['path'], 'pin': person['pin']})
        config = pin(encoded({'generated_operation': op})); limits = a['phase_limits'][profile]
        intent = {'kind': 'native_intent', 'operation': op, 'original_origin': origin, 'started': when,
                  'cutoff': cutoff, 'config': config, 'source': source_pin, 'output': str(out),
                  'expected_artifacts': list(artifacts), 'candidate_scope': phase['identity'], 'limits': limits,
                  'cpu_reservation_including_enforcement_lag_ns': 2, 'gpu_device_seconds_reservation': 0, 'mounts': mounts}
        native = {'kind': 'native_completed', 'operation': op, 'config': config, 'container': 'generated-' + op,
                  'source': source_pin, 'output': str(out), 'original_origin': origin, 'cutoff': cutoff,
                  'observed_end': when, 'natural_exit': True, 'exit_code': 0, 'artifacts': artifacts,
                  'cpu_ns': 0, 'retired_at': when, 'retirement': {'cutoff': cutoff + limits['retirement_seconds'],
                    'removed': True, 'absence_confirmed': True, 'successful_clock_custody': True, 'unknown_state': False},
                  'last_state': {'Status': 'exited', 'Running': False, 'Pid': 0, 'ExitCode': 0, 'OOMKilled': False, 'Error': ''}}
        row = {'identity': identity, 'operation': op, 'worker': worker, 'request': request, 'launch': launch,
               'source': source_pin, 'native': native, 'receipt': receipt, 'role': role}
        descriptor = write(folder / 'OPERATION.json', row); row['descriptor'] = descriptor; operations.append(row)
        events.extend([intent, {'kind': 'native_created', 'operation': op, 'config': config, 'container': native['container']},
            {'kind': 'native_started', 'operation': op, 'config': config, 'container': native['container']}, native,
            {'kind': 'operation_consumed', 'operation': op, 'descriptor': descriptor}])
        return row, desc

    for phase in plan:
        identity, kind = phase['identity'], phase['kind']
        profile = ('author' if kind == 'author' else 'reference' if kind == 'reference'
                   else 'group' if kind.endswith('group') else 'f_case' if phase['cell'][0] == 'F' else 'i_case')
        events.extend([{'kind': 'phase_entered', 'identity': identity, 'phase_kind': kind, 'profile': profile,
                        'entered_at': when, 'cutoff': cutoff},
                       {'kind': 'scope_started', 'identity': identity, 'original_origin': origin, 'cutoff': cutoff, 'cpu_cap': 2}])
        ops = []
        if kind == 'author':
            selected_method = method(identity, phase['mode']); authors[(phase['mode'], phase['tool'])] = selected_method
            value = {'method': selected_method}
        elif kind == 'case':
            mode, world, tool = phase['cell']
            selected_method = authors[(mode, tool)] if mode == 'F' else method(identity, mode)
            row, desc = operation(phase, profile, 'candidate', selected_method, tool=tool)
            ops = [row['operation']]; value = {'method': selected_method, 'result': {**desc, 'person': phase['person']}}
        elif kind == 'reference':
            row, desc = operation(phase, profile, 'reference_person', reference=phase['reference'])
            ops = [row['operation']]; value = {'person_event': reference_results[(phase['reference'], phase['world'], phase['person'])]}
        elif kind == 'reference_group':
            persons = [reference_results[(phase['reference'], phase['world'], p)] for p in proj['people']]
            row, desc = operation(phase, profile, 'reference_group', persons=persons, reference=phase['reference'], world=phase['world'])
            ops = [row['operation']]; value = {'target': targets[phase['reference'] + '/' + phase['world']]}
        else:
            persons = [results[(cell_id(phase['cell']), p)] for p in proj['people']]
            row, desc = operation(phase, profile, 'aggregate', persons=persons)
            ops = [row['operation']]; value = {'report': desc}
        scope = {'identity': identity, 'cpu_reserved': 2 if ops else 0, 'gpu_reserved': 0}
        result = {'phase': phase, 'cutoff': cutoff, 'value': value, 'operations': ops, 'scope': scope}
        phases[identity] = result
        events.extend([{'kind': 'scope_completed', **scope, 'observed_end': when},
                       {'kind': 'phase_completed', 'identity': identity, 'result': result}])
    chain = '0' * 64; journal = bytearray()
    for i, event in enumerate(events):
        raw = encoded({'sequence': i, 'previous': chain, 'event': event}); chain = pin(raw)['sha256']; journal.extend(raw + b'\n')
    journal_desc = write(root / 'JOURNAL.jsonl', bytes(journal))
    disposition_value = disposition(plan, events)
    producer = {'schema': 'neural042_full_producer_v1', 'source': captured['pin'], 'authority': captured['authority_pin'],
        'projection': a['projection'], 'original_origin': origin, 'people': proj['people'], 'phases': phases,
        'operations': operations, 'reports': {cell_id(p['cell']): phases[p['identity']]['value']['report'] for p in plan if p['kind'] == 'group'},
        'reference_targets': targets, 'journal': journal_desc, 'disposition': disposition_value,
        'provider_costs': {'limits': {'calls': a['resources']['whole_provider_calls'], 'tokens': a['resources']['whole_provider_tokens'],
                                    'money': a['resources']['whole_provider_money']},
                           'calls_reserved': 148, 'tokens_reserved': 296, 'money_reserved': 0.0, 'tokens_observed': 0,
                           'unknown_failed_request_usage_not_zero': True}}
    return write(root / 'PRODUCER.json', producer), disposition_value
