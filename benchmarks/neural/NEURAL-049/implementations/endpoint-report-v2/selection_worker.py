"""Complete projected inner SSE selection on other-day labels only."""
import math
from fractions import Fraction
from core import need, publish, encoded, integer, finite
from contracts import CONFIGS, FAMILIES
from array_io import load
from worker_common import start, finish, failure


class InnerSSE:
    """Keep ordinary day reductions; recover lost squares across the full support."""
    def __init__(self):
        self.days = []
        self.underflow = Fraction(0)

    def add(self, pairs):
        def terms():
            for target, prediction in pairs:
                residual = float(target) - float(prediction)
                square = residual ** 2
                if square == 0. and residual != 0.:
                    exact = Fraction.from_float(residual)
                    self.underflow += exact * exact
                yield square
        try:
            value = math.fsum(terms())
        except (OverflowError, ValueError) as error:
            raise ValueError('finite representable complete inner SSE required') from error
        need(math.isfinite(value), 'finite complete inner SSE')
        self.days.append(value)

    def total(self):
        try:
            value = math.fsum(self.days)
            if self.underflow:
                value = float(Fraction.from_float(value) + self.underflow)
        except (OverflowError, ValueError) as error:
            raise ValueError('finite representable complete inner SSE required') from error
        need(math.isfinite(value) and (not self.underflow or value > 0.),
             'finite representable complete inner SSE required')
        return value


def choose(scores):
    """Compare total SSE directly; division can turn distinct totals into ties."""
    need(type(scores) is dict and set(scores) == set(CONFIGS),
         'all 25 configurations, no dropped failures')
    counts = set()
    for row in scores.values():
        need(type(row) is dict and set(row) == {'sse', 'n'}, 'exact complete inner score')
        counts.add(integer(row['n'], 1))
        finite(row['sse'])
        need(row['sse'] >= 0, 'nonnegative complete inner SSE')
    need(len(counts) == 1, 'identical complete inner support across configurations')
    selected = {}
    for family in FAMILIES:
        options = [c for c in CONFIGS if c[0] == family]
        selected[family] = min(options, key=lambda c: (scores[c]['sse'], CONFIGS.index(c)))
    strongest = min(FAMILIES, key=lambda f: (scores[selected[f]]['sse'], FAMILIES.index(f)))
    return selected, strongest


def run(config):
    request, budget, limits, output = start(config)
    try:
        days = request['validation_days']; held = request['held_day']
        need(days == sorted(set(days)) and held not in days and len(days) >= 2, 'all other-day validation, never outer target')
        rows = request['rows']; expected = {(c,d) for c in CONFIGS for d in days}
        need(len(rows) == len(expected) and {(r['configuration'],r['day']) for r in rows} == expected,
             'every configuration/ordered validation consumer')
        limits.reserve('allocation_bytes', len(CONFIGS)*4096)
        targets = {}; support = {}; sums = {c: InnerSSE() for c in CONFIGS}; counts = {c: 0 for c in CONFIGS}
        for day in days:
            target = request['targets'][str(day)]
            y = load(target['array'], ['/inputs/labels'], limits)
            need(y.dtype.str == '<f8' and y.shape == (len(target['ids']),), 'full actual permitted validation target')
            targets[day] = y; support[day] = target['ids']
        for row in rows:
            ids = support[row['day']]; need(row['ids'] == ids, 'exact full source validation order')
            pred = load(row['projected'], ['/artifacts'], limits)
            need(pred.shape == (len(ids),) and pred.dtype.str == '<f8', 'full scalar projected validation prediction')
            y = targets[row['day']]
            limits.reserve('work', len(ids)*16); limits.reserve('allocation_bytes', len(ids)*16)
            sums[row['configuration']].add(zip(y,pred)); counts[row['configuration']] += len(ids)
        scores = {c: {'sse': sums[c].total(), 'n': counts[c]} for c in CONFIGS}
        need(all(x['n'] > 0 and math.isfinite(x['sse']) for x in scores.values()), 'nonempty total inner support; empty days alone allowed')
        selected, strongest = choose(scores)
        result = {'schema': 'neural049_reference_selection_v1', 'scope': request['scope'], 'held_day': held,
                  'validation_days': days, 'scores': scores, 'selected': selected, 'strongest': strongest,
                  'consumer_rows': rows, 'targets': request['targets'], 'target_scope': 'other-days-only'}
        d = publish(output/'SELECTION.json', encoded(result), budget, readonly=True)
        return finish(output, request, budget, limits, {'SELECTION.json': d})
    except BaseException as error:
        failure(output, error, budget, limits); raise
