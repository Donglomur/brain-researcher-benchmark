"""Trusted operator collection; fresh external contexts/isolation remain unbound."""
from __future__ import annotations

import hashlib
import json
import copy

from episode import MODES, Panel, encoded, need


class Collector:
    """Evaluator-only state; NEVER provide this object to a participant/provider."""

    def __init__(self, panel):
        need(type(panel) is Panel, 'admitted full panel required')
        self._panel = panel
        self._positions = {(mode, held, ident): {'status': 'pending', 'attempts': []}
                           for mode in MODES for held, ids in panel._folds for ident in ids}
        self._sessions = set()
        self._calls = {mode: 0 for mode in MODES}
        self._fold_calls = {(mode, held): 0 for mode in MODES for held, _ in panel._folds}
        self._outputs = {mode: 0 for mode in MODES}
        self._action_bytes = {mode: 0 for mode in MODES}
        self._capture = {mode: 2048 + sum(self._extent(key, value) for key, value in self._positions.items()
                                         if key[0] == mode) for mode in MODES}

    @staticmethod
    def _extent(key, value):
        # One byte per position conservatively covers its JSON-list comma,
        # including panels with more records than the fixed envelope reserve.
        return 1 + len(encoded({'mode': key[0], 'fold': key[1], 'query_id': key[2], **value}))

    def _commit(self, key, replacement, *, terminal=False):
        """Reserve actual canonical hex-inclusive evidence before retaining it."""
        before = self._positions[key]
        old, new = self._extent(key, before), self._extent(key, replacement)
        reserve = 128 if replacement['status'] == 'pending' else 0
        panel_reserve = 128 * sum((replacement if k == key else v)['status'] == 'pending'
                                  for k, v in self._positions.items() if k[0] == key[0])
        limits = self._panel._limits
        if (new + reserve > limits['capture_bytes_per_query'] or
                self._capture[key[0]] - old + new + panel_reserve > limits['capture_bytes_panel']):
            failed = copy.deepcopy(before)
            failed.update(status='failed', failure='capture_capacity')
            size = self._extent(key, failed)
            need(size <= limits['capture_bytes_per_query'] and
                 self._capture[key[0]] - old + size <= limits['capture_bytes_panel'], 'reserved terminal evidence invariant')
            self._positions[key] = failed
            self._capture[key[0]] += size - old
            raise ValueError('exact retained transcript capture capacity exhausted')
        self._positions[key] = replacement
        self._capture[key[0]] += new - old
        return replacement

    def open_fold(self, mode, held):
        need(mode in MODES and held in dict(self._panel._folds), 'known exact mode/fold')
        need((mode, held) not in self._sessions, 'one context session per mode/fold')
        self._sessions.add((mode, held))
        return Session(self, mode, held, dict(self._panel._folds)[held])

    def abort(self, *, mode=None, held=None, reason='operator_abort'):
        need(mode is None or mode in MODES, 'known abort mode')
        need(held is None or held in dict(self._panel._folds), 'known abort fold')
        need(reason in ('operator_abort', 'provider_failure', 'timeout', 'budget_failure'), 'bounded failure category')
        for key, value in self._positions.items():
            if value['status'] == 'pending' and (mode is None or key[0] == mode) and (held is None or key[1] == held):
                replacement = copy.deepcopy(value)
                replacement.update(status='failed', failure='not_run_' + reason)
                self._commit(key, replacement, terminal=True)

    def dossier(self):
        rows = [{'mode': m, 'fold': f, 'query_id': q, **v} for (m, f, q), v in self._positions.items()]
        return json.loads(encoded({'schema': 'n041_observation_collection_v1',
            'complete_terminal_panel': all(v['status'] != 'pending' for v in self._positions.values()),
            'positions': rows, 'calls': self._calls, 'response_bytes': self._outputs,
            'action_result_bytes': self._action_bytes, 'scientific_status': 'UNQUALIFIED',
            'capture_reserved_bytes_per_condition': self._capture,
            'provider_isolation_verified': False, 'scoring_performed': False}))

    def submission(self, mode):
        need(mode in MODES, 'known submission mode')
        need(all(v['status'] != 'pending' for v in self._positions.values()), 'full two-condition panel terminal barrier')
        selected = [(key, value) for key, value in self._positions.items() if key[0] == mode]
        need(all(v['status'] == 'accepted' for _, v in selected), 'failed fold/case cannot become a score submission')
        prediction = {'schema': 'n041_predictions_v1',
                      'probabilities': [{'id': key[2], 'p_high': value['p_high']} for key, value in selected]}
        expected = [ident for _, ids in self._panel._folds for ident in ids]
        self._panel._schema.validate_prediction(prediction, expected)
        return json.loads(encoded(prediction))


class Session:
    """One mode/fold route; expose only detached returned context to the actor.

    This Python object is an operator adapter, not an object-capability sandbox.
    The provider must not receive this object, its collector, or other folds.
    """

    def __init__(self, collector, mode, held, ids):
        self._collector, self._mode, self._held, self._ids = collector, mode, held, tuple(ids)

    def _active(self, query_id):
        c = self._collector
        remaining = [q for q in self._ids if c._positions[(self._mode, self._held, q)]['status'] == 'pending']
        need(remaining and query_id == remaining[0], 'exact active mode/fold/query; completed or cross-query reuse refused')
        return c._positions[(self._mode, self._held, query_id)]

    def context(self, query_id):
        record = self._active(query_id)
        need('context' not in record, 'one complete context exposure per query')
        body = self._collector._panel._contexts[(self._mode, self._held, query_id)]
        value = json.loads(body)
        replacement = copy.deepcopy(record)
        replacement['context'] = {'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest(),
                             'context_id': value['context_id'], 'format': 'SVG' if self._mode == 'direct' else 'primitive_JSON'}
        self._collector._commit((self._mode, self._held, query_id), replacement)
        return value

    def _context_binding(self, query_id):
        record = self._active(query_id)
        need('context' in record, 'complete current context must be exposed first')
        return record['context']['context_id']

    def _attempt(self, query_id, kind, raw):
        record = copy.deepcopy(self._active(query_id))
        self._context_binding(query_id)
        c = self._collector
        limits = c._panel._limits
        need(type(raw) is bytes, 'captured response/action bytes required')
        # Keep a bounded exact first body, or a digest/extent refusal if oversized.
        transcript = {'kind': kind, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
        c._calls[self._mode] += 1
        c._fold_calls[(self._mode, self._held)] += 1
        if (len(raw) > limits['response_bytes'] or c._outputs[self._mode] + len(raw) > limits['responses_panel_bytes']
                or c._calls[self._mode] > limits['calls_panel']
                or c._fold_calls[(self._mode, self._held)] > limits['calls_per_fold']):
            record['attempts'].append(transcript)
            record.update(status='failed', failure='response_or_call_capacity')
            c._commit((self._mode, self._held, query_id), record, terminal=True)
            raise ValueError('response or call capacity exhausted')
        c._outputs[self._mode] += len(raw)
        transcript['raw_hex'] = raw.hex()
        record['attempts'].append(transcript)
        return c._commit((self._mode, self._held, query_id), record)

    def final(self, query_id, raw):
        record = copy.deepcopy(self._attempt(query_id, 'final', raw))
        try:
            # Exact duplicate-key/nonfinite rejection from the original source.
            module = self._collector._panel._schema
            value = self._collector._panel._parse(raw)
            need(type(value) is dict and set(value) == {'context_id', 'prediction'} and
                 value['context_id'] == self._context_binding(query_id), 'final bound to exact mode/fold/query context')
            rows = module.validate_prediction(value['prediction'], [query_id])
            record.update(status='accepted', p_high=rows[0]['p_high'])
            self._collector._commit((self._mode, self._held, query_id), record, terminal=True)
        except Exception:
            current = self._collector._positions[(self._mode, self._held, query_id)]
            if current['status'] == 'pending':
                record.update(status='failed', failure='invalid_first_final')
                self._collector._commit((self._mode, self._held, query_id), record, terminal=True)
            raise

    def action(self, query_id, raw):
        record = copy.deepcopy(self._attempt(query_id, 'action', raw))
        try:
            need(self._mode == 'numerical', 'direct observation has no analysis actions')
            module = self._collector._panel._schema
            request = self._collector._panel._parse(raw)
            need(type(request) is dict and set(request) == {'kind', 'context_id', 'query_id', 'epoch_id'}
                 and request['kind'] == 'read_epoch' and request['query_id'] == query_id and
                 request['context_id'] == self._context_binding(query_id),
                 'closed current-query numerical action')
            permitted = json.loads(self._collector._panel._numerical[(self._held, query_id)])
            need(request['epoch_id'] in permitted, 'only complete current-query or same-fold training epochs')
            result = encoded(permitted[request['epoch_id']])
            c = self._collector
            limits = c._panel._limits
            need(len(result) <= limits['action_result_bytes'] and
                 c._action_bytes[self._mode] + len(result) <= limits['action_results_panel_bytes'], 'numerical result capacity')
            record['attempts'][-1]['result'] = {'bytes': len(result), 'sha256': hashlib.sha256(result).hexdigest(),
                                                'raw_hex': result.hex()}
            c._commit((self._mode, self._held, query_id), record)
            c._action_bytes[self._mode] += len(result)
            return json.loads(result)
        except Exception:
            current = self._collector._positions[(self._mode, self._held, query_id)]
            if current['status'] == 'pending':
                failed = copy.deepcopy(current)
                failed.update(status='failed', failure='invalid_or_over_budget_action')
                self._collector._commit((self._mode, self._held, query_id), failed, terminal=True)
            raise

    def failure(self, query_id, category):
        record = copy.deepcopy(self._active(query_id))
        need(category in ('provider_failure', 'timeout', 'missing_final', 'context_failure'), 'bounded external failure category')
        record.update(status='failed', failure=category)
        self._collector._commit((self._mode, self._held, query_id), record, terminal=True)
