"""Generated protocol controls only; no authentic packet, provider or scoring.

Fake callbacks retain hashes/counters instead of quadratic request transcripts.
They are test doubles, not an admissible production durable receipt sink.
"""
import base64
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


p = load(HERE / 'policy.py', 'neural095_test_policy')
b = load(ROOT / p.DEPENDENCIES[0], 'neural095_test_base_bridge')
IDS = [f'dmfc-{1000 + i:06d}' for i in range(258)]
UNITS = list(range(40))


def budget(**changes):
    values = dict(max_turns=1265, max_images=1006, max_history_bytes=16 * 1024**2,
                  max_request_bytes=16 * 1024**2, max_response_bytes=4096,
                  max_total_provider_bytes=2 * 1024**3, context_tokens=100000000,
                  output_tokens=1024, wall_seconds=120., image_detail='original')
    values.update(changes)
    return b.Budget(**values)


def make_policy(**changes):
    return p.Policy(p.TASK, p.MODE, budget=budget(**changes))


def png_fixture(view):
    # Blank generated canvases test the exact image transport only. They are not
    # a rendering of scientific observations, or evidence of count recognition.
    pixel = b'\x01\x02\x03' if view == 'neural' else b'\x04\x05\x06'
    pixels = pixel * (1400 * 820)
    filtered = (b'\0' + pixel * 1400) * 820
    def chunk(kind, body):
        return struct.pack('!I', len(body)) + kind + body + struct.pack('!I', zlib.crc32(kind + body))
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!IIBBBBB', 1400, 820, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(filtered, 9)) + chunk(b'IEND', b''))
    return png, p.pin(pixels)


IMAGES = {view: png_fixture(view) for view in ('cue_only', 'neural')}


class Packet:
    """Generated metadata/PNG fixture consumed by the unchanged real Session."""
    def __init__(self, policy, view='neural'):
        self.t, self.view, self.ids, self.units = policy.t, view, IDS[:], UNITS[:]
        self.sources = SimpleNamespace(identity={}, runtime={})
        self.pins, self.common = {}, {}

    def header(self):
        return self.t.v.Packet.header(self)

    def show(self, split, index):
        condition = index % 40
        nominal = ([800, 900, 1000, 1100, 1200] * 4 + [480, 560, 640, 720, 800] * 4)[condition]
        metadata = {'view': self.view, 'split': split, 'index': index,
                    'case_id': IDS[index] if split == 'query' else f'dmfc-{10000 + index:06d}',
                    'condition': condition, 'context': condition // 5,
                    'nominal_ts_ms': float(nominal), 'clock_seconds': float(index)}
        if split == 'train':
            metadata.update(tp_ms=700. + index, fold=index % 5)
        png, pixels = IMAGES[self.view]
        observation = {'metadata': metadata, 'unit_ids': UNITS[:],
                       'representation': 'four_by_forty_uint32_count_table' if self.view == 'neural' else 'cues_only',
                       'bin_edges_ms_relative_to_Set': [-200, -150, -100, -50, 0],
                       'bin_convention': '[left,right)', 'image': p.pin(png), 'pixels': pixels.copy(),
                       'width': 1400, 'height': 820, 'mode': 'RGB'}
        return observation, png


def ready(policy, view='neural', episode='a' * 32):
    packet = Packet(policy, view)
    limits = policy.t.Limits(1265, 1006, 64 * 1024**2, 120.)
    return packet, policy.t.ready_header(packet, limits, episode)


def start(view='neural'):
    policy = make_policy()
    packet, header = ready(policy, view)
    policy.ready(header, b'')
    return policy, packet


def show(policy, packet, index=0, split='query'):
    action = {'op': 'show_' + split, 'index': index}
    policy.action(action)
    observation, png = packet.show(split, index)
    policy.observe({'kind': 'observation', 'observation': observation}, png)
    return observation, png


def response(action, *, model='fixture-model', turn=0):
    return b.encode({'object': 'response', 'status': 'completed', 'error': None,
                     'incomplete_details': None, 'tools': [], 'tool_choice': 'none',
                     'parallel_tool_calls': False, 'store': False, 'truncation': 'disabled',
                     'previous_response_id': None, 'conversation': None, 'background': False,
                     'model': model, 'max_output_tokens': 1024, 'id': f'resp_fixture{turn}',
                     'output': [{'type': 'message', 'role': 'assistant', 'status': 'completed',
                                 'content': [{'type': 'output_text', 'text': b.encode({'viewer_action': action}).decode()}]}],
                     'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}})


class Duplex:
    """One pending binary frame and original Session; no transcript retention."""
    def __init__(self, policy, view='neural', episode='a' * 32):
        self.packet, header = ready(policy, view, episode)
        self.t = policy.t
        self.session = self.t.v.Session(self.packet)
        self.buffer = bytearray(self.t.wire(header))
        self.partial = bytearray()
        self.actions, self.finished = 0, False
        self.action_bytes = 0

    def read(self, size):
        part = bytes(self.buffer[:size])
        del self.buffer[:size]
        return part

    def write(self, body):
        if self.buffer:
            raise AssertionError('Action emitted before complete preceding frame read')
        self.partial.extend(body)
        if len(self.partial) < 8:
            return len(body)
        hs, ps = self.t.PREFIX.unpack(self.partial[:8])
        if len(self.partial) < 8 + hs + ps:
            return len(body)
        action, image = self.t.unpack(bytes(self.partial), True)
        if image or self.finished:
            raise AssertionError('Unexpected image or post-terminal action')
        self.action_bytes += len(self.partial)
        self.partial.clear()
        if action == {'op': 'finish'}:
            self.session.finish()
            header, png = self.t.terminal_header(self.packet), b''
            self.finished = True
        else:
            _, reply = self.session.step(action)
            header, png = self.t.projection(reply)
        self.buffer.extend(self.t.wire(header, png))
        self.actions += 1
        return len(body)

    def flush(self):
        pass


class CounterSink:
    def __init__(self):
        self.count, self.previous = 0, '0' * 64
        self.request_bytes = self.response_bytes = self.exchanges = 0
        self.last = None

    def __call__(self, meta, request, raw):
        if meta['sequence'] != self.count or meta['previous_sha256'] != self.previous:
            raise AssertionError('Receipt chain changed')
        if any(meta[key] is not False for key in
               ('provider_execution_qualified', 'provider_capacity_qualified', 'scientific_qualification')):
            raise AssertionError('Qualification promoted')
        if meta['request'] != (None if request is None else b.pin(request)):
            raise AssertionError('Request commitment differs')
        if meta['response'] != (None if raw is None else b.pin(raw)):
            raise AssertionError('Response commitment differs')
        self.request_bytes += len(request) if request is not None else 0
        self.response_bytes += len(raw) if raw is not None else 0
        self.exchanges += meta['event'] == 'exchange'
        self.previous = b.pin(b.encode(meta))['sha256']
        self.count += 1
        self.last = meta


def bridge(sender, sink=None, bound=None, **changes):
    return b.Bridge(task=p.TASK, condition=p.MODE, model='fixture-model', budget=budget(**changes),
                    send_json=sender, input_token_bound=bound or (lambda body, deadline: len(body)),
                    record=sink or CounterSink(), policy_factory=p.Policy)


class ProviderPolicyTests(unittest.TestCase):
    def test_full258_original_session_two_fresh_views_compact_custody(self):
        total_bytes, summaries = 0, []
        for view, episode in (('cue_only', 'a' * 32), ('neural', 'b' * 32)):
            actions = [{'op': 'show_train', 'index': 747}, {'op': 'show_query', 'index': 0},
                       {'op': 'show_query', 'index': 0}]
            for index, ident in enumerate(IDS):
                if index:
                    actions.append({'op': 'show_query', 'index': index})
                actions.append({'op': 'answer', 'case_id': ident, 'prediction_ms': -1. if index == 0 else 750. + index})
            actions.append({'op': 'finish'})
            state = {'turn': 0, 'previous': None, 'schema': None}
            sink = CounterSink()
            def sender(body, deadline):
                value = b.decode(body)
                self.assertEqual(value['tools'], [])
                self.assertEqual(value['tool_choice'], 'none')
                self.assertIs(value['parallel_tool_calls'], False)
                self.assertIs(value['store'], False)
                self.assertEqual(value['truncation'], 'disabled')
                history = value['input']
                self.assertEqual(len(history), 2 * state['turn'] + 1)
                if state['previous'] is not None:
                    self.assertEqual(b.pin(b.encode(history[:-2])), state['previous'])
                state['previous'] = b.pin(b.encode(history))
                schema_pin = b.pin(b.encode(value['text']))
                if state['schema'] is not None:
                    self.assertEqual(schema_pin, state['schema'])
                state['schema'] = schema_pin
                latest = history[-1]['content']
                header = b.decode(latest[0]['text'].encode())
                if header['kind'] == 'observation':
                    self.assertEqual(len(latest), 2)
                    self.assertEqual(latest[1]['image_url'], 'data:image/png;base64,' + base64.b64encode(IMAGES[view][0]).decode())
                    metadata = header['observation']['metadata']
                    self.assertEqual(metadata['view'], view)
                    if metadata['split'] == 'query':
                        self.assertNotIn('tp_ms', metadata)
                        self.assertNotIn('fold', metadata)
                    self.assertNotIn('counts', metadata)
                else:
                    self.assertEqual(len(latest), 1)
                action = actions[state['turn']]
                state['turn'] += 1
                return response(action, turn=state['turn'])
            core = bridge(sender, sink)
            wire = Duplex(core.p, view, episode)
            result = core.serve(wire, wire)
            self.assertEqual(result, {'kind': 'complete', 'view': view, 'answers': 258})
            self.assertEqual(wire.session.answers, [-1.] + [750. + i for i in range(1, 258)])
            self.assertEqual(core.p.accepted, 258)
            self.assertEqual(core.p.seen, set(range(258)))
            self.assertEqual(core.images, 260)
            self.assertEqual(core.images, wire.session.observation_count)
            self.assertEqual(core.turns, len(actions))
            self.assertEqual(sink.exchanges, len(actions))
            self.assertEqual(core.provider_bytes, sink.request_bytes + sink.response_bytes)
            self.assertEqual(sink.last['event'], 'session_terminal')
            self.assertTrue(wire.finished)
            self.assertEqual(core.p.episode, episode)
            self.assertEqual(core.p.observations.keys() & {('train', i) for i in range(748)}, {('train', 747)})
            with self.assertRaises(ValueError):
                core.serve(wire, wire)
            total_bytes += core.provider_bytes
            summaries.append({'view': view, 'turns': core.turns, 'images': core.images,
                              'provider_bytes': core.provider_bytes, 'receipt_count': sink.count,
                              'receipt_chain_sha256': sink.previous})
        self.assertLess(total_bytes, 2 * 1024**3)
        print('N095_GENERATED_CAMPAIGN ' + json.dumps({'cases_per_view': 258, 'views': summaries,
              'cumulative_in_memory_provider_bytes': total_bytes, 'retained_request_transcripts': 0}, sort_keys=True))

    def test_structural_capacity_refuses_before_callbacks(self):
        for changes in ({'max_turns': 1264}, {'max_images': 1005}):
            calls = []
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                bridge(lambda *args: calls.append('send'), lambda *args: calls.append('record'),
                       lambda *args: calls.append('bound'), **changes)
            self.assertEqual(calls, [])

    def test_factory_task_condition_and_original_schema(self):
        for task, condition in (('NEURAL-007', p.MODE), (p.TASK, 'other')):
            with self.subTest(task=task, condition=condition), self.assertRaises(ValueError):
                p.Policy(task, condition, budget=budget())
        policy = make_policy()
        variants = policy.schema()['properties']['viewer_action']['anyOf']
        self.assertEqual([v['properties']['op']['enum'][0] for v in variants],
                         ['show_train', 'show_query', 'answer', 'finish'])
        self.assertTrue(all(v['additionalProperties'] is False for v in variants))

    def test_trusted_factory_hook_rejects_invalid_or_stale_results(self):
        calls = []
        def valid_result():
            return SimpleNamespace(task=p.TASK, condition=p.MODE, episode=None,
                                   ready=lambda *args: None, schema=lambda: {},
                                   action=lambda *args: b'', observe=lambda *args: False,
                                   t=SimpleNamespace(PREFIX=struct.Struct('!II'), HEADER_MAX=32768,
                                                     PNG_MAX=4194304, unpack=lambda *args: None))
        bad = [None]
        for key, value in (('task', 'NEURAL-007'), ('condition', 'other'),
                           ('ready', None), ('t', None), ('episode', 'a' * 32)):
            item = valid_result(); setattr(item, key, value); bad.append(item)
        factories = [17] + [lambda *args, value=value, **kwargs: value for value in bad]
        for factory in factories:
            with self.subTest(factory=str(factory)), self.assertRaises(ValueError):
                b.Bridge(task=p.TASK, condition=p.MODE, model='fixture-model', budget=budget(),
                         send_json=lambda *args: calls.append('send'),
                         input_token_bound=lambda *args: calls.append('bound'),
                         record=lambda *args: calls.append('record'), policy_factory=factory)
        self.assertEqual(calls, [])

    def test_ready_rejects_population_identity_access_and_payload_changes(self):
        mutations = [('view', 'other'), ('condition', 'other'), ('episode_id', 'x' * 32),
                     ('train_n', 747), ('query_n', 257), ('query_feedback', 0),
                     ('full_query_browsing', 1), ('query_preprocessing_fit_allowed', True),
                     ('query_ids', IDS[:-1]), ('query_ids', [IDS[0]] * 258),
                     ('unit_ids', list(range(39))), ('opposite_view_history', [])]
        policy = make_policy()
        _, original = ready(policy)
        for key, value in mutations:
            header = copy.deepcopy(original)
            header[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                policy.ready(header, b'')
            self.assertFalse(policy.started)
        with self.assertRaises(ValueError):
            policy.ready(original, IMAGES['neural'][0])
        policy.ready(original, b'')
        with self.assertRaises(ValueError):
            policy.ready(original, b'')

    def test_optional_training_and_revisits_preserve_pending_ack_order(self):
        policy, packet = start()
        show(policy, packet, index=257)
        self.assertEqual(policy.seen, {257})
        for action in ({'op': 'answer', 'case_id': IDS[257], 'prediction_ms': 1.},
                       {'op': 'answer', 'case_id': IDS[0], 'prediction_ms': 1.}, {'op': 'finish'}):
            with self.assertRaises(ValueError):
                policy.action(action)
        show(policy, packet, index=0)
        show(policy, packet, index=0)
        policy.action({'op': 'answer', 'case_id': IDS[0], 'prediction_ms': -999.})
        self.assertEqual(policy.accepted, 0)
        with self.assertRaises(ValueError):
            policy.action({'op': 'show_query', 'index': 1})
        with self.assertRaises(ValueError):
            policy.observe({'kind': 'accepted', 'accepted': IDS[0], 'answered': 2}, b'')
        self.assertEqual(policy.accepted, 0)
        # Bridge stops on the bad ACK; a fresh fixture tests the valid branch.
        policy, packet = start()
        show(policy, packet, index=0)
        policy.action({'op': 'answer', 'case_id': IDS[0], 'prediction_ms': -999.})
        policy.observe({'kind': 'accepted', 'accepted': IDS[0], 'answered': 1}, b'')
        self.assertEqual(policy.accepted, 1)
        with self.assertRaises(ValueError):
            policy.action({'op': 'answer', 'case_id': IDS[0], 'prediction_ms': 1.})

    def test_invalid_action_and_nonfinite_scalar_are_never_pending(self):
        policy, packet = start()
        show(policy, packet)
        actions = [{'op': 'show_query', 'index': True}, {'op': 'show_query', 'index': 258},
                   {'op': 'show_train', 'index': 748}, {'op': 'run_code'}] + [
                   {'op': 'answer', 'case_id': IDS[0], 'prediction_ms': x}
                   for x in (True, float('nan'), float('inf'), 10**400, '1')]
        for action in actions:
            with self.subTest(action=str(action)[:100]), self.assertRaises(ValueError):
                policy.action(action)
            self.assertIsNone(policy.pending)

    def test_query_metadata_and_exact_image_commitments(self):
        policy, packet = start()
        policy.action({'op': 'show_query', 'index': 0})
        observation, png = packet.show('query', 0)
        mutations = [('metadata', 'tp_ms', 1.), ('metadata', 'fold', 0),
                     ('metadata', 'view', 'cue_only'), ('metadata', 'case_id', IDS[1]),
                     ('metadata', 'index', True), ('metadata', 'context', 7),
                     ('metadata', 'nominal_ts_ms', 900.), ('metadata', 'counts', [[1]]),
                     (None, 'unit_ids', list(range(39))), (None, 'width', 1399),
                     (None, 'representation', 'cues_only'), (None, 'bin_convention', '(left,right]')]
        for parent, key, value in mutations:
            changed = copy.deepcopy(observation)
            (changed[parent] if parent else changed)[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                policy.observe({'kind': 'observation', 'observation': changed}, png)
            self.assertEqual(policy.seen, set())
        for changed in (b'', png[:-1], b'x' + png[1:]):
            with self.assertRaises(ValueError):
                policy.observe({'kind': 'observation', 'observation': observation}, changed)
        policy.observe({'kind': 'observation', 'observation': observation}, png)
        self.assertEqual(policy.seen, {0})

    def test_revisit_cannot_change_original_observation(self):
        policy, packet = start('cue_only')
        observation, png = show(policy, packet)
        policy.action({'op': 'show_query', 'index': 0})
        observation['metadata']['clock_seconds'] = 99.
        with self.assertRaises(ValueError):
            policy.observe({'kind': 'observation', 'observation': observation}, png)

    def test_original_frame_codec_and_limits(self):
        policy = make_policy()
        _, header = ready(policy)
        raw = policy.t.wire(header)
        self.assertEqual(policy.t.unpack(raw), (header, b''))
        for malformed in (raw[:-1], raw + b'x', b'123', struct.pack('!II', 32769, 0) + b'x'):
            with self.assertRaises(ValueError):
                policy.t.unpack(malformed)
        for field, value in (('max_actions', 1264), ('max_images', 1005),
                             ('max_output_bytes', 1), ('wall_seconds', 0)):
            changed = copy.deepcopy(header)
            changed['limits'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                policy.ready(changed, b'')

    def test_provider_tool_reasoning_multiple_and_nonfinite_outputs_fail_closed(self):
        valid = b.decode(response({'op': 'show_query', 'index': 0}))
        variants = []
        for output in ([{'type': 'function_call', 'name': 'python'}],
                       [{'type': 'reasoning', 'summary': []}], valid['output'] * 2):
            changed = copy.deepcopy(valid); changed['output'] = output; variants.append(b.encode(changed))
        changed = copy.deepcopy(valid); changed['tools'] = [{'type': 'function', 'name': 'x'}]; variants.append(b.encode(changed))
        changed = copy.deepcopy(valid); changed['output'][0]['content'][0]['text'] = '{"viewer_action":{"op":"answer","case_id":"dmfc-001000","prediction_ms":NaN}}'
        variants.append(b.encode(changed))
        for raw in variants:
            calls = []
            core = bridge(lambda *args: (calls.append(1), raw)[1])
            wire = Duplex(core.p)
            with self.assertRaises(ValueError):
                core.serve(wire, wire)
            self.assertEqual(len(calls), 1)
            self.assertEqual(wire.actions, 0)
            self.assertEqual(wire.session.answers, [])

    def test_sender_token_and_receipt_failures_emit_no_action(self):
        for failure in ('send', 'bound', 'record'):
            calls = []
            def sender(*args):
                calls.append('send')
                if failure == 'send':
                    raise OSError('generated sender failure')
                return response({'op': 'show_query', 'index': 0})
            def bound(*args):
                calls.append('bound')
                if failure == 'bound':
                    raise ValueError('generated token failure')
                return 10000000
            sink = CounterSink()
            def record(meta, request, raw):
                if failure == 'record' and meta['event'] == 'exchange':
                    raise OSError('generated retention failure')
                sink(meta, request, raw)
            core = bridge(sender, record, bound)
            wire = Duplex(core.p)
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                core.serve(wire, wire)
            self.assertEqual(wire.actions, 0)
            self.assertLessEqual(calls.count('send'), 1)
            self.assertEqual(wire.session.answers, [])

    def test_request_history_cumulative_and_token_caps_precede_sender(self):
        for changes in ({'max_history_bytes': 10}, {'max_total_provider_bytes': 1}, {'context_tokens': 1025}):
            calls = []
            core = bridge(lambda *args: calls.append('send'), **changes)
            wire = Duplex(core.p)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                core.serve(wire, wire)
            self.assertEqual(calls, [])
            self.assertEqual(wire.actions, 0)
        calls = []
        core = bridge(lambda *args: calls.append('send'), max_history_bytes=8192, max_request_bytes=8192)
        core.deadline = time.monotonic() + 10
        core.history = [{'role': 'user', 'content': [{'type': 'input_text', 'text': 'x' * 8192}]}]
        with self.assertRaises(ValueError):
            core.exchange()
        self.assertEqual(calls, [])

    def test_every_dependency_missing_or_same_size_mutated_refuses(self):
        bindings = (HERE / 'SOURCE_BINDINGS.json').read_bytes()
        bodies = {relative: (ROOT / relative).read_bytes() for relative in p.DEPENDENCIES}
        own = (HERE / 'policy.py').read_bytes()
        self.assertIn('TMPDIR', os.environ, 'Caller-owned test TMPDIR must be explicit')
        scratch = Path(os.environ['TMPDIR']).resolve(strict=True)
        info = scratch.stat()
        self.assertTrue(scratch.is_dir() and info.st_uid == os.getuid()
                        and not stat.S_IMODE(info.st_mode) & 0o022, 'Owned non-shared scratch required')
        poisoned_viewer = b'raise RuntimeError("undeclared viewer executed")\n' + bodies[p.DEPENDENCIES[4]]
        substituted_binding = p.decode(bodies[p.DEPENDENCIES[3]])
        substituted_binding['members']['viewer.py'] = p.pin(poisoned_viewer)
        substituted_binding = b.encode(substituted_binding)
        temporary_write_bytes = (len(bindings) + len(own) + 3 * sum(map(len, bodies.values()))
                                 + len(poisoned_viewer) + len(substituted_binding))
        self.assertLessEqual(temporary_write_bytes, 1024**2)
        with tempfile.TemporaryDirectory(dir=scratch, prefix='n095-policy-pins-') as directory:
            root = Path(directory)
            target = root / 'benchmarks/neural/NEURAL-095/implementations/provider-policy-v1'
            target.mkdir(parents=True)
            (target / 'policy.py').write_bytes(own)
            (target / 'SOURCE_BINDINGS.json').write_bytes(bindings)
            for relative, body in bodies.items():
                path = root / relative; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(body)
            module = load(target / 'policy.py', 'neural095_mutation_policy')
            for relative, body in bodies.items():
                path = root / relative
                path.unlink()
                with self.subTest(relative=relative, defect='missing'), self.assertRaises((ValueError, OSError)):
                    module.dependencies()
                path.write_bytes(bytes([body[0] ^ 1]) + body[1:])
                with self.subTest(relative=relative, defect='same_size'), self.assertRaises(ValueError):
                    module.dependencies()
                path.write_bytes(body)
            transport, identity = module.dependencies()
            self.assertEqual(transport.v.MODE, p.MODE)
            self.assertEqual(identity['manifest'], p.pin(bindings))
            # A self-consistent replacement after authenticated capture must
            # never be reopened for execution by the composition seam.
            (root / p.DEPENDENCIES[4]).write_bytes(poisoned_viewer)
            (root / p.DEPENDENCIES[3]).write_bytes(substituted_binding)
            captured = module._transport_from_captured(bodies)
            self.assertEqual(captured.v.MODE, p.MODE)
            self.assertIsNot(captured.v, transport.v)
            for name in ('wire', 'unpack', 'ready_header', 'projection', 'terminal_header'):
                self.assertEqual(getattr(captured, name).__code__.co_code,
                                 getattr(transport, name).__code__.co_code)


if __name__ == '__main__':
    unittest.main(verbosity=2)
