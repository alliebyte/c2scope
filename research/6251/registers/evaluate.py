"""Offline scoring on synthetic register-choice records."""
import json, random, re, sys
from collections import Counter
from pathlib import Path
import choose6251 as m

HERE = Path(__file__).resolve().parent
SETS = {'fixtures': HERE / 'fixtures'}
CLS = {0: 'int', 1: 'fp'}
X86_LIKE = tuple(range(4, 33))                             # control: lowest number first instead of _RegOrders


def load(which):
    for p in sorted(SETS[which].glob('*.json')):
        yield p.name.split('.json')[0], json.loads(p.read_text())


def chooses(rec):
    return [(i, s) for i, s in enumerate(rec['steps']) if s['t'] == 'choose']


def prediction(recs):
    """Counts per register class.  Every accuracy has its own denominator, and the traced register is read only to score."""
    out = {}
    rng = random.Random(6251)
    for _name, rec in recs:
        sim = {r['step']: r for r in m.simulate(rec['steps'])}
        for i, s in chooses(rec):
            c = out.setdefault(CLS.get(s['cls'], 'class%s' % s['cls']), Counter())
            c['calls'] += 1
            if s['cls'] not in m.ORDERS:
                c['unsupported class'] += 1
                continue
            order = m.ORDERS[s['cls']]
            if s['reg'] is None or s['avail'] is None:
                c['no traced answer'] += 1
                continue
            x = m.inputs_of(s)
            truth = s['reg']
            w = m.weights(x)
            logged = dict(map(tuple, s['weights']))
            # 1. c2's own weight for every register against the one recomputed from the logged inputs
            c['weights'] += len(logged)
            c['weights equal'] += sum(w.get(r, 0) == v for r, v in logged.items())
            c['weights nonzero'] += sum(v != 0 for v in logged.values())
            c['weights with a last-register part'] += sum(
                1 for r in logged if w.get(r, 0) != m.weights(x, last=False).get(r, 0))
            c['order equal'] += [r for r, _ in s['weights']] == list(order)
            # 2. one step from the traced state
            p = m.predict(x)
            c['one-step'] += 1
            c['one-step ok'] += p == truth
            # calls whose answer takes more than "the first free register in order"
            free = [r for r in order if r in x.avail]
            first = free[0] if free else None
            c['single candidate'] += len(free) == 1
            if first != truth:
                c['weight decides'] += 1
                c['weight decides ok'] += p == truth
            # 3. the model's own registers fed forward
            r = sim[i]
            k = 'free, late' if r['late'] else 'free'
            if r['known']:
                c[k] += 1
                c[k + ' ok'] += r['pred'] == truth
                if not r['late'] and first != truth:
                    c['free, weight decides'] += 1
                    c['free, weight decides ok'] += r['pred'] == truth
            else:
                c['free: no seed'] += 1
            # 4. baselines and ablations, all on the one-step denominator
            c['base: most common (first in order)'] += order[0] == truth
            c['base: first free'] += first == truth
            c['base: min weight, ignoring availability'] += m.argmin(order, order, w) == truth
            c['base: lowest number order'] += m.argmin(sorted(order), x.avail, w) == truth
            c['base: random free'] += bool(free) and rng.choice(free) == truth
            c['ablate: no neighbour prefs'] += m.predict(x, nbr_prefs=False) == truth
            c['ablate: no own prefs'] += m.predict(x, own=False) == truth
            c['ablate: no last-register term'] += m.predict(x, last=False) == truth
            c['ablate: +100*ben sign flipped'] += m.argmin(order, x.avail, {
                q: v - 2 * (v - m.weights(x, last=False).get(q, 0)) for q, v in w.items()}) == truth
    return {k: dict(v) for k, v in out.items()}


def per_function(recs):
    """How many functions are predicted right from end to end (int class, free-running)."""
    c = Counter()
    for _n, rec in recs:
        sim = {r['step']: r for r in m.simulate(rec['steps'])}
        rows = [(sim[i], s) for i, s in chooses(rec) if s['cls'] == 0 and s['reg'] is not None]
        c['functions'] += 1
        c['with int choices'] += bool(rows)
        c['all int one-step right'] += bool(rows) and all(m.predict(m.inputs_of(s)) == s['reg'] for _r, s in rows)
        c['fully free-running'] += bool(rows) and not any(r['late'] or not r['known'] for r, _s in rows)
        c['fully free-running, all right'] += bool(rows) and all(
            r['known'] and not r['late'] and r['pred'] == s['reg'] for r, s in rows)
    return dict(c)


def outcome(recs):
    """Independent of the hook on the chosen register: the registers printed in the final IL at EncEmitFunc."""
    c = Counter()
    for _n, rec in recs:
        seen = {k:set(v) for k,v in rec['observed'].items()}
        webs = {}
        for _i, s in chooses(rec):
            if s['cls'] in CLS and s['name']:
                webs.setdefault(s['name'], []).append(s)
        for name, ss in webs.items():
            if len(ss) > 1:
                c['webs sharing a name (split or reused), skipped'] += len(ss)
            elif name not in seen:
                c['web not printed in the final IL'] += 1
            else:
                c['webs compared'] += 1
                c['predicted register is in the final IL'] += m.rname(m.predict(m.inputs_of(ss[0]))) in seen[name]
                if len(seen[name]) == 1:
                    c['printed in exactly one register'] += 1
                    c['... and it is the predicted one'] += seen[name] == {m.rname(m.predict(m.inputs_of(ss[0])))}
    return dict(c)


def show(name, d, ind=0):
    print('  ' * ind + name)
    for k, v in d.items():
        if isinstance(v, dict):
            show(k, v, ind + 1)
        else:
            base = 'one-step' if k.startswith(('base:', 'ablate:')) else k[:-3] if k.endswith(' ok') else None
            n = d.get(base) if base else None
            print('  ' * (ind + 1) + '%-52s %s%s' % (k, v, ' / %d = %.2f%%' % (n, 100 * v / n) if n else ''))


def main(argv):
    if argv not in ([], ['fixtures']):
        sys.exit('usage: python evaluate.py [fixtures]')
    recs = list(load('fixtures'))
    p = prediction(recs)
    if not p.get('int', {}).get('one-step'):
        sys.exit('No integer choices evaluated')
    show('fixtures', dict(records=len(recs), prediction=p, functions=per_function(recs), outcome=outcome(recs)))


if __name__ == '__main__':
    main(sys.argv[1:])
