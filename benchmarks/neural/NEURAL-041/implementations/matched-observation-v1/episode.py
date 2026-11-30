"""Evaluator-owned complete-panel admission, never a participant sandbox."""
from __future__ import annotations

import builtins
import hashlib
import json
from pathlib import Path
import sys
import types

from render import numerical_epoch, render_epoch, validate_axes

MODES = ('direct', 'numerical')
LIMIT_FIELDS = ('epoch_bytes', 'view_bytes', 'fold_context_bytes',
                'panel_context_bytes', 'fold_pages', 'panel_pages',
                'calls_per_fold', 'calls_panel', 'response_bytes',
                'responses_panel_bytes', 'action_result_bytes',
                'action_results_panel_bytes', 'capture_bytes_per_query', 'capture_bytes_panel')


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


class Sources:
    """Captured selected modules; private operator object, not authority evidence."""

    def __init__(self, modules, manifest, body_reads):
        self.modules, self.manifest = modules, manifest
        self.body_reads = body_reads
        self.core, self.schema = modules['core'], modules['schema']
        self.reader = modules['epoch_io']


def load_sources(runtime_source=None, epoch_reader=None):
    """Load only exact selected source bytes, retaining their original functions.

    The source deployment must independently authenticate this component and its
    SOURCE_PINS.json. Paths are explicit for isolated source/control capsules.
    This loader authenticates bytes, not a runtime, dataset or operator identity.
    """
    here = Path(__file__).resolve().parent
    manifest_raw = (here / 'SOURCE_PINS.json').read_bytes()
    need(len(manifest_raw) <= 65536, 'bounded selected source manifest')
    manifest = json.loads(manifest_raw)
    need(manifest['schema'] == 'n041_matched_observation_sources_v1', 'source schema')
    runtime_source = Path(runtime_source or here.parent / 'registered-runtime/runtime/source')
    epoch_reader = Path(epoch_reader or here.parent / 'epoch-reader-v2/epoch_io.py')
    modules = {}
    bodies = {}
    total = len(manifest_raw)
    # Capture the complete closure before executing any selected source body.
    for name in ('core', 'schema', 'epoch_io', 'projection', 'score'):
        record = manifest['dependencies'][name]
        path = epoch_reader if name == 'epoch_io' else runtime_source / (name + '.py')
        with path.open('rb') as stream:
            body = stream.read(record['bytes'] + 1)
        total += len(body)
        need(len(body) == record['bytes'] and hashlib.sha256(body).hexdigest() == record['sha256'],
             'selected source bytes mismatch: ' + name)
        bodies[name] = (body, path)
    original_import = builtins.__import__

    def selected_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level == 0 and name in modules:
            return modules[name]
        return original_import(name, globals, locals, fromlist, level)

    for name, (body, path) in bodies.items():
        module_name = '_n041_selected_' + name + '_' + hashlib.sha256(body).hexdigest()
        module = types.ModuleType(module_name)
        module.__file__ = str(path)
        module.__dict__['__builtins__'] = {**vars(builtins), '__import__': selected_import}
        # dataclasses inspects its defining module while schema is constructed.
        prior = sys.modules.get(module_name)
        sys.modules[module_name] = module
        try:
            exec(compile(body, str(path), 'exec'), module.__dict__)
        finally:
            if prior is None:
                del sys.modules[module_name]
            else:
                sys.modules[module_name] = prior
        modules[name] = module
    return Sources(modules, manifest, total)


class Panel:
    """Private complete panel; only Collector's one-case session may be delivered."""

    def __init__(self, folds, contexts, numerical, schema, parser, limits, receipt):
        self._folds = tuple((held, tuple(ids)) for held, ids in folds)
        self._contexts = dict(contexts)
        self._numerical = dict(numerical)
        self._schema = schema
        self._parse = parser
        self._limits = dict(limits)
        self._receipt = encoded(receipt)

    def receipt(self):
        return json.loads(self._receipt)


def admit_panel(projected, private, *, sources, axes, limits, authority, budget):
    """Capture every original fold and epoch before returning any actor context.

    `private` and `authority` are evaluator inputs from an independently selected
    source preparation. Their supplied bindings never qualify authenticity here.
    The public registered programme remains inactive. No scorer/target service is
    called. Caller must keep this function, Sources and Panel away from actors.
    """
    need(type(sources) is Sources, 'explicit selected source bundle')
    c, s = sources.core, sources.schema
    axes = validate_axes(axes)
    need(type(limits) is dict and set(limits) == set(LIMIT_FIELDS), 'exact finite capacity policy')
    limits = {key: c.integer(value, 1, 2**40) for key, value in limits.items()}
    need(type(authority) is dict and set(authority) == {'schema', 'evidence'} and
         authority['schema'] == 'n041_roster_authority_binding_v1', 'explicit external roster authority binding')
    c.descriptor(authority['evidence'])
    need(type(private) is dict and 'rows' in private and 'regions' in private, 'private complete cohort')
    rows = private['rows']
    lineage = s.cohort(rows)
    schedule = s.folds(rows)
    regions = private['regions']
    need(type(regions) is list and len(regions) == 5 and all(type(v) is str and v for v in regions)
         and regions == sorted(set(regions)), 'complete preselected five-region vocabulary')
    eligible = sorted((r for r in rows if r['eligibility']), key=lambda r: r['identity']['trial'])
    need(all(any(r['identity']['patient'] == held for r in eligible) for held in lineage['patients']),
         'every original patient retains a held query; no cohort deletion')
    need(type(projected) is list and len(projected) == len(schedule), 'complete outer fold roster')
    need([r.get('held') for r in projected] == list(lineage['patients']), 'one ordered outer fold per original patient')
    views = []
    unique = {}
    query_inverse = []
    protocol = None
    for declaration, fold in zip(projected, schedule):
        need(set(declaration) == {'held', 'path', 'pin', 'epoch_root', 'query_ids', 'training_ids', 'inner_folds'},
             'exact projection output descriptor')
        need(declaration['inner_folds'] == fold['inner'], 'unchanged whole-patient inner folds')
        raw, _ = c.capture(Path(declaration['path']), declaration['pin'], limits['view_bytes'], budget, readonly=True)
        view = s.validate_view(c.parse(raw))
        expected_train = [s.view_row(r, training=True) for r in eligible if r['identity']['patient'] in fold['training']]
        expected_query = [s.view_row(r, training=False) for r in eligible if r['identity']['patient'] == fold['held']]
        need(view['training'] == expected_train and view['query'] == expected_query and view['regions'] == regions,
             'exact complete source-projected training/query membership and order')
        need(declaration['training_ids'] == [r['id'] for r in expected_train] and
             declaration['query_ids'] == [r['id'] for r in expected_query], 'projection descriptor and view join')
        p = encoded(view['protocol'])
        if protocol is None:
            protocol = p
        need(protocol == p, 'one frozen panel protocol')
        query_inverse.extend(declaration['query_ids'])
        for row in view['training'] + view['query']:
            identity = (str(Path(declaration['epoch_root']).absolute()), encoded(row['epoch']))
            if row['id'] in unique:
                need(unique[row['id']][0] == identity, 'same sealed epoch for every fold/mode')
            else:
                unique[row['id']] = (identity, declaration['epoch_root'], row)
        views.append((fold['held'], view))
    need(len(query_inverse) == len(set(query_inverse)) and
         set(query_inverse) == {r['identity']['trial'] for r in eligible}, 'complete held-query inverse across outer folds')
    # Keep every modality and physical sample; validation never selects examples.
    observations = {}
    geometry = {}
    for ident, (_, root, row) in sorted(unique.items()):
        epoch = sources.reader.load_epoch(root, row, budget, limits['epoch_bytes'], regions)
        channels, units = len(epoch['lfp']), len(epoch['unit_region'])
        need(channels + units > 0, 'source-eligible epoch must retain a modality')
        pages = render_epoch(epoch, regions, axes)
        numeric = numerical_epoch(epoch, regions)
        observations[ident] = {'direct': {'pages': pages}, 'numerical': numeric}
        geometry[ident] = {'lfp_channels': channels, 'lfp_samples_per_channel': 1000,
                           'spike_units': units, 'spikes': len(epoch['spike_times']), 'pages': len(pages)}
    contexts, numerical = {}, {}
    totals = {mode: {'bytes': 0, 'pages': 0, 'queries': 0} for mode in MODES}
    final_reservations = {mode: 0 for mode in MODES}
    capture_reservations = {mode: 2048 for mode in MODES}
    capture_max = 0
    fold_receipts = []
    for held, view in views:
        ids = tuple(row['id'] for row in view['query'])
        need(len(ids) <= limits['calls_per_fold'], 'capacity covers every original query response')
        per_mode = {}
        for mode in MODES:
            fold_bytes = fold_pages = 0
            for query in view['query']:
                training = [{**{k: r[k] for k in ('id', 'group', 'target')},
                             'observation': observations[r['id']][mode]} for r in view['training']]
                context = {'schema': 'n041_observation_case_v1', 'mode': mode, 'fold': held,
                           'query_id': query['id'], 'training': training,
                           'query': {'id': query['id'], 'observation': observations[query['id']][mode]},
                           'axes': axes, 'regions': regions,
                           'scientific_status': 'UNQUALIFIED', 'provider_isolation_verified': False}
                context['context_id'] = digest(context)
                minimum_final = encoded({'context_id': context['context_id'], 'prediction': {
                    'schema': 'n041_predictions_v1', 'probabilities': [{'id': query['id'], 'p_high': 0.5}]}})
                need(len(minimum_final) <= limits['response_bytes'], 'capacity covers a canonical final response')
                final_reservations[mode] += len(minimum_final)
                body = encoded(context)
                terminal_evidence = {'mode': mode, 'fold': held, 'query_id': query['id'],
                    'status': 'accepted', 'p_high': .5, 'context': {
                        'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest(),
                        'context_id': context['context_id'], 'format': 'SVG' if mode=='direct' else 'primitive_JSON'},
                    'attempts': [{'kind': 'final', 'bytes': len(minimum_final),
                        'sha256': hashlib.sha256(minimum_final).hexdigest(), 'raw_hex': minimum_final.hex()}]}
                reserved_capture = len(encoded(terminal_evidence)) + 1 + 128
                capture_max = max(capture_max, reserved_capture)
                need(reserved_capture <= limits['capture_bytes_per_query'], 'canonical final/failure capture capacity per query')
                capture_reservations[mode] += reserved_capture
                pages = sum(geometry[r['id']]['pages'] for r in view['training'] + [query])
                fold_bytes += len(body)
                fold_pages += pages
                need(fold_bytes <= limits['fold_context_bytes'] and fold_pages <= limits['fold_pages'],
                     'complete fold context/page capacity; never truncate training or queries')
                totals[mode]['bytes'] += len(body)
                totals[mode]['pages'] += pages
                totals[mode]['queries'] += 1
                need(totals[mode]['bytes'] <= limits['panel_context_bytes'] and
                     totals[mode]['pages'] <= limits['panel_pages'], 'complete panel context/page capacity')
                contexts[(mode, held, query['id'])] = body
                # Only current-query and training observations can be retrieved.
                numerical[(held, query['id'])] = encoded({r['id']: observations[r['id']]['numerical']
                                                          for r in view['training'] + [query]})
            per_mode[mode] = {'context_bytes': fold_bytes, 'pages': fold_pages, 'queries': len(ids)}
        need(per_mode['direct']['pages'] == per_mode['numerical']['pages'], 'matched full observation allocation')
        fold_receipts.append({'held': held, 'training_ids': [r['id'] for r in view['training']],
                              'query_ids': list(ids), 'modes': per_mode})
    count = len(query_inverse)
    need(count <= limits['calls_panel'] and max(final_reservations.values()) <= limits['responses_panel_bytes'],
         'panel response capacity covers all prescribed positions')
    need(max(capture_reservations.values()) <= limits['capture_bytes_panel'],
         'complete panel final/failure evidence capacity')
    receipt = {'schema': 'n041_observation_admission_v1', 'status': 'SOURCE_ONLY_UNQUALIFIED',
               'authority_binding': authority, 'cohort_commitment': digest(rows),
               'source_commit': sources.manifest['accepted_commit'], 'axes': axes, 'limits': limits,
               'folds': fold_receipts, 'geometry': geometry, 'condition_totals': totals,
               'canonical_final_response_bytes_per_condition': final_reservations,
               'canonical_capture_reservations_per_condition': capture_reservations,
               'canonical_capture_max_per_query': capture_max,
               'capture_envelope_reserved_per_condition': 2048,
               'eligible_trials': count, 'disposition_rows': len(rows),
               'patients': len(lineage['patients']), 'sessions': len(lineage['sessions']),
               'authentic_roster_verified': False, 'provider_isolation_verified': False,
               'clinical_source_reference_capacity_qualification': False,
               'registered_programme_activated': False}
    return Panel([(held, [r['id'] for r in view['query']]) for held, view in views],
                 contexts, numerical, s, c.parse, limits, receipt)
