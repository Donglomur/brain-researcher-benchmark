"""Original DMFC count-view policy for the existing injected base Bridge.

This imports source definitions only. It never constructs a Packet or Sources,
loads neural arrays or targets, contacts a provider, or issues a collection or
scientific completion certificate. The original viewer Session owns answers.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
MODE = 'restricted_count_viewer/v1'
TASK = 'NEURAL-095'
PREFIX = 'benchmarks/neural/'
DEPENDENCIES = (
    PREFIX + 'NEURAL-007/implementations/viewer-provider-v1/provider.py',
    PREFIX + 'NEURAL-007/implementations/viewer-provider-v1/policy.py',
    PREFIX + 'NEURAL-095/implementations/participant-transport-v1/transport.py',
    PREFIX + 'NEURAL-095/implementations/participant-transport-v1/SOURCE_BINDINGS.json',
    PREFIX + 'NEURAL-095/implementations/count-viewer-v1/viewer.py',
    PREFIX + 'NEURAL-095/implementations/count-viewer-v1/SOURCE.json',
)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def decode(body):
    def pairs(items):
        result = {}
        for key, value in items:
            need(key not in result, 'Duplicate source JSON key')
            result[key] = value
        return result
    return json.loads(body, object_pairs_hook=pairs,
                      parse_constant=lambda _: need(False, 'Nonfinite source JSON'))


def pin(body):
    return {'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()}


def identity(info):
    return tuple(getattr(info, key) for key in
                 ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_nlink'))


def capture(path, cap):
    path = Path(path).absolute()
    need(all(not p.is_symlink() for p in (path, *path.parents)), 'Unlinked source path required')
    with path.open('rb', buffering=0) as stream:
        before = os.fstat(stream.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
             and 0 < before.st_size <= cap, 'Bounded ordinary source required')
        body = stream.read(before.st_size + 1)
        need(len(body) == before.st_size
             and identity(before) == identity(os.fstat(stream.fileno())) == identity(path.stat()),
             'Source changed during capture')
    return body


def dependencies():
    """Authenticate the exact import-time closure before executing definitions."""
    body = capture(HERE / 'SOURCE_BINDINGS.json', 65536)
    manifest = decode(body)
    need(type(manifest) is dict and set(manifest) == {'schema', 'members'}
         and manifest['schema'] == 'neural095-provider-policy-dependencies/v1'
         and type(manifest['members']) is dict
         and set(manifest['members']) == set(DEPENDENCIES), 'Exact policy source closure required')
    bodies = {}
    for relative in DEPENDENCIES:
        expected = manifest['members'][relative]
        need(type(expected) is dict and set(expected) == {'bytes', 'sha256'}
             and type(expected['bytes']) is int and 0 < expected['bytes'] <= 262144
             and type(expected['sha256']) is str
             and re.fullmatch('[0-9a-f]{64}', expected['sha256']), 'Source identity shape')
        source = capture(ROOT / relative, expected['bytes'])
        need(pin(source) == expected, 'Policy dependency identity changed')
        bodies[relative] = source
    module = _transport_from_captured(bodies)
    need(module.v.MODE == MODE and module.v.VIEWS == ('cue_only', 'neural'), 'Original viewer modes')
    return module, {'manifest': pin(body), 'members': manifest['members']}


def _transport_from_captured(bodies):
    """Use authenticated captured definitions, never hash then reopen code.

    Only the exact original transport bootstrap is replaced by its captured
    viewer module. No transport/viewer function body or global module is patched.
    The caller supplies the exact closure already authenticated by dependencies.
    """
    binding = decode(bodies[DEPENDENCIES[3]])
    need(type(binding) is dict and set(binding) == {'schema', 'members'}
         and binding['schema'] == 'neural095-participant-transport-dependencies/v1'
         and binding['members'] == {'viewer.py': pin(bodies[DEPENDENCIES[4]]),
                                    'SOURCE.json': pin(bodies[DEPENDENCIES[5]])},
         'Captured original viewer binding required')
    source = bodies[DEPENDENCIES[2]]
    path = ROOT / DEPENDENCIES[2]
    tree = ast.parse(source, filename=str(path))
    candidates = [node for node in tree.body if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == 'v' for target in node.targets)]
    expected = ast.parse('v=load_viewer()').body[0]
    need(len(candidates) == 1 and ast.dump(candidates[0], include_attributes=False)
         == ast.dump(expected, include_attributes=False), 'Exact original transport bootstrap required')
    tree.body.remove(candidates[0])

    def captured_module(relative, name, body, injected=None):
        spec = importlib.util.spec_from_loader(name, loader=None)
        result = importlib.util.module_from_spec(spec)
        result.__file__ = str(ROOT / relative)
        result.__dict__.update(injected or {})
        sys.modules[name] = result
        exec(compile(body, result.__file__, 'exec'), result.__dict__)
        return result

    viewer = captured_module(DEPENDENCIES[4], '_neural095_policy_captured_viewer', bodies[DEPENDENCIES[4]])
    # Viewer definitions import NumPy but do not instantiate Sources or Packet.
    # Transport definitions retain load_viewer itself; the startup call alone
    # is replaced, so no mutable binding/viewer path is reopened for execution.
    module = captured_module(DEPENDENCIES[2], '_neural095_policy_captured_transport', tree, {'v': viewer})
    need(module.v is viewer, 'Captured viewer identity changed')
    return module


def object_schema(properties):
    return {'type': 'object', 'properties': properties,
            'required': list(properties), 'additionalProperties': False}


def finite(value):
    need(type(value) in (int, float), 'Finite scalar required')
    try:
        value = float(value)
    except (ValueError, OverflowError):
        raise ValueError('Finite scalar required') from None
    need(math.isfinite(value), 'Finite scalar required')
    return value


def case_id(value):
    return type(value) is str and re.fullmatch(r'dmfc-[0-9]{6}', value) is not None


class Policy:
    """One source-bound view; pending answers advance only on original ACKs.

    Supply this callable only as the trusted operator's ``policy_factory``.
    Participant actions cannot choose it. This is the base visible-output Bridge
    profile, not an admission of the separate current-turn reasoning profile.
    """
    def __init__(self, task, condition, *, budget):
        need(task == TASK and condition == MODE, 'Original N095 task and condition required')
        need(type(budget.max_turns) is int and budget.max_turns >= 1265
             and type(budget.max_images) is int and budget.max_images >= 1006,
             'Provider capacity must offer all training/query views and answers')
        self.t, self.source_identity = dependencies()
        self.task, self.condition, self.budget = task, condition, budget
        self.started, self.terminal, self.episode = False, False, None
        self.pending, self.accepted, self.sequence = None, 0, 0
        self.seen, self.observations = set(), {}
        self.images, self.outbound = 0, 0

    def schema(self):
        fields = {
            'show_train': {'index': {'type': 'integer', 'minimum': 0, 'maximum': 747}},
            'show_query': {'index': {'type': 'integer', 'minimum': 0, 'maximum': 257}},
            'answer': {'case_id': {'type': 'string'}, 'prediction_ms': {'type': 'number'}},
            'finish': {},
        }
        return object_schema({'viewer_action': {'anyOf': [
            object_schema(dict(op={'type': 'string', 'enum': [name]}, **props))
            for name, props in fields.items()]}})

    def ready(self, header, png):
        need(not self.started and type(header) is dict and png == b'', 'One fresh instruction frame')
        episode, view = header.get('episode_id'), header.get('view')
        need(type(episode) is str and re.fullmatch('[0-9a-f]{32}', episode), 'Episode identity')
        need(view in ('cue_only', 'neural'), 'Original view required')
        need(type(header.get('train_n')) is int and type(header.get('query_n')) is int
             and header.get('query_feedback') is False and header.get('full_query_browsing') is True
             and header.get('query_preprocessing_fit_allowed') is False, 'Original typed population and access flags')
        ids, units = header.get('query_ids'), header.get('unit_ids')
        need(type(ids) is list and len(ids) == 258 and all(case_id(x) for x in ids)
             and len(set(ids)) == 258, 'Complete ordered original query roster')
        need(type(units) is list and len(units) == 40
             and all(type(x) is int and 0 <= x <= 9999999999 for x in units)
             and len(set(units)) == 40, 'All forty held-in unit IDs required')
        limits = header.get('limits')
        need(type(limits) is dict and set(limits) ==
             {'max_actions', 'max_images', 'max_output_bytes', 'wall_seconds'}, 'Original transport limits')
        declared = self.t.Limits(**limits)
        declared.validate()
        # Call the unchanged source header on metadata only. No Packet/Sources
        # constructor or data loader is used to validate participant instructions.
        packet = SimpleNamespace(view=view, ids=ids, units=units, pins={}, common={},
                                 sources=SimpleNamespace(identity={}, runtime={}))
        packet.header = lambda: self.t.v.Packet.header(packet)
        need(header == self.t.ready_header(packet, declared, episode), 'Exact original instruction projection')
        frame = self.t.wire(header)
        need(len(frame) <= declared.max_output_bytes, 'Instruction wire budget')
        self.view, self.ids, self.units, self.limits = view, tuple(ids), tuple(units), declared
        self.started, self.episode, self.outbound = True, episode, len(frame)

    def action(self, action):
        need(self.started and not self.terminal and self.pending is None, 'Action state')
        need(type(action) is dict and type(action.get('op')) is str, 'Typed original action required')
        op = action['op']
        if op in ('show_train', 'show_query'):
            need(set(action) == {'op', 'index'} and type(action['index']) is int
                 and 0 <= action['index'] < (748 if op == 'show_train' else 258), 'Original observation index')
            need(self.images < self.limits.max_images
                 and self.outbound + self.t.PNG_MAX + self.t.HEADER_MAX + 4096 <= self.limits.max_output_bytes,
                 'Original next-image wire budget')
        elif op == 'answer':
            need(set(action) == {'op', 'case_id', 'prediction_ms'} and self.accepted < 258,
                 'Original answer fields')
            need(action['case_id'] == self.ids[self.accepted] and self.accepted in self.seen,
                 'Expected viewed next query in original order')
            finite(action['prediction_ms'])  # Negative finite predictions remain valid.
        elif op == 'finish':
            need(set(action) == {'op'} and self.accepted == 258, 'All 258 immutable answers required')
        else:
            raise ValueError('Unsupported original action')
        need(self.sequence < self.limits.max_actions, 'Original viewer action budget')
        raw = self.t.wire(action)
        self.t.unpack(raw, True)
        self.sequence += 1
        self.pending = dict(action)
        return raw

    def observation(self, observation, png, action):
        need(type(observation) is dict and set(observation) ==
             {'metadata', 'unit_ids', 'representation', 'bin_edges_ms_relative_to_Set',
              'bin_convention', 'image', 'pixels', 'width', 'height', 'mode'}, 'Original observation fields')
        split, index = action['op'][5:], action['index']
        metadata = observation['metadata']
        fields = {'view', 'split', 'index', 'case_id', 'condition', 'context', 'nominal_ts_ms', 'clock_seconds'}
        if split == 'train':
            fields |= {'tp_ms', 'fold'}
        need(type(metadata) is dict and set(metadata) == fields
             and metadata['view'] == self.view and metadata['split'] == split
             and type(metadata['index']) is int and metadata['index'] == index,
             'Only original requested scalar metadata')
        need(case_id(metadata['case_id']), 'Original case identity')
        if split == 'query':
            need(metadata['case_id'] == self.ids[index], 'Requested query identity')
        else:
            need(metadata['case_id'] not in self.ids, 'Disjoint original training case')
            need(finite(metadata['tp_ms']) > 0 and type(metadata['fold']) is int
                 and 0 <= metadata['fold'] < 5, 'Original positive training target/fold')
        condition = metadata['condition']
        need(type(condition) is int and 0 <= condition < 40
             and type(metadata['context']) is int and metadata['context'] == condition // 5,
             'Original condition/context')
        nominal = ([800, 900, 1000, 1100, 1200] * 4 + [480, 560, 640, 720, 800] * 4)[condition]
        need(finite(metadata['nominal_ts_ms']) == nominal and finite(metadata['clock_seconds']) >= 0,
             'Original finite nominal cue and elapsed clock')
        need(observation['unit_ids'] == list(self.units)
             and all(type(x) is int for x in observation['unit_ids'])
             and observation['representation'] == ('four_by_forty_uint32_count_table' if self.view == 'neural' else 'cues_only')
             and observation['bin_edges_ms_relative_to_Set'] == [-200, -150, -100, -50, 0]
             and all(type(x) is int for x in observation['bin_edges_ms_relative_to_Set'])
             and observation['bin_convention'] == '[left,right)'
             and type(observation['width']) is int and observation['width'] == 1400
             and type(observation['height']) is int and observation['height'] == 820
             and observation['mode'] == 'RGB', 'Original complete representation')
        need(type(png) is bytes and 33 <= len(png) <= self.t.PNG_MAX
             and png[:16] == b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
             and struct.unpack('!IIBBBBB', png[16:29]) == (1400, 820, 8, 2, 0, 0, 0)
             and observation['image'] == pin(png), 'Exact original RGB PNG bytes and image commitment')
        pixels = observation['pixels']
        need(type(pixels) is dict and set(pixels) == {'bytes', 'sha256'}
             and type(pixels['bytes']) is int and pixels['bytes'] == 1400 * 820 * 3
             and type(pixels['sha256']) is str and re.fullmatch('[0-9a-f]{64}', pixels['sha256']),
             'Original pixel commitment')
        key = (split, index)
        commitment = pin(self.t.encode(observation))
        need(key not in self.observations or self.observations[key] == commitment,
             'Revisited original observation changed')
        return key, commitment

    def observe(self, header, png):
        need(type(header) is dict and self.pending is not None and not self.terminal, 'Reply state')
        action = self.pending
        op = action['op']
        raw = self.t.wire(header, png)
        need(self.outbound + len(raw) <= self.limits.max_output_bytes, 'Original cumulative wire budget')
        if op in ('show_train', 'show_query'):
            need(set(header) == {'kind', 'observation'} and header['kind'] == 'observation',
                 'Original observation response')
            key, commitment = self.observation(header['observation'], png, action)
            self.observations[key] = commitment
            if key[0] == 'query':
                self.seen.add(key[1])
            self.images += 1
        elif op == 'answer':
            need(header == {'kind': 'accepted', 'accepted': self.ids[self.accepted], 'answered': self.accepted + 1}
                 and type(header.get('answered')) is int and png == b'', 'Exact original answer acknowledgment')
            self.accepted += 1
        else:
            need(header == {'kind': 'complete', 'view': self.view, 'answers': 258}
                 and type(header.get('answers')) is int and png == b'', 'Exact original full-view terminal acknowledgment')
            self.terminal = True
        self.pending = None
        self.outbound += len(raw)
        return self.terminal
