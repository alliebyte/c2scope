"""The survey. Writes results/scan.json, results/trace.json, results/flags.json.

  survey.py scan            every construct in every slot of every host, stock compiler, against its matched control
  survey.py trace           per construct: the two fixed probes, plus one changed probe of each other host,
                            or every changed probe for the constructs in FULL (needs scan)
  survey.py flags           label / barrier / annotation under other compiler switches
  survey.py random          the main markers at one slot of each of 400 generated bodies -> results/random.json
  survey.py show HOST SLOT CONSTRUCT     control and probe code side by side, one probe
Common options: --only a,b   --jobs N
"""
import argparse, collections, functools, itertools, json, random
from concurrent.futures import ThreadPoolExecutor
import lab as L, sources as S

OUT = L.HERE / 'results'
FIXED = [('object', 2), ('leaf', 3)]
FULL = ['label', 'label2', 'label3', 'label_dowhile0', 'barrier_rw', 'annotation', 'memset0', 'memcpy0']   # trace every changed probe of these
FRAME = {'op307', 'op308', 'op30a', 'op30c'}                 # function entry/exit, prolog end, epilog start: always there
MARKERS = {'op2e8', 'op2f5', 'op302'}                       # intrinsic call, side-effect marker, assume


@functools.lru_cache(None)
def build(text, flags):
    o, msg = L.stock(text, flags)
    return (L.code(o), tuple(sorted({n for n, *_ in L.symbols(o)}))) if o else (None, msg[-300:])


def control(host, slot, c):
    return S.source(host, slot, 'empty', c)


def compare(host, slot, c, flags=None):
    f = S.CONSTRUCTS[c][3] if flags is None else flags
    (b, bs), (a, as_), (n, _) = (build(t, f) for t in (S.source(host, slot, c), control(host, slot, c), S.source(host)))
    if b is None or a is None:
        return dict(host=host, slot=slot, construct=c, effect='no-compile', message=str(bs if b is None else as_))
    return dict(host=host, slot=slot, construct=c, effect=L.classify(a, b), control=L.classify(n, a),
                words=[len(a[0]), len(b[0])], new_symbols=sorted(set(bs) - set(as_)))


def pmap(f, items, jobs):
    with ThreadPoolExecutor(jobs) as ex:
        return list(ex.map(lambda x: f(*x), items))


def save(name, data):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(data, indent=1, sort_keys=True) + '\n', newline='\n')


def scan(names, jobs):
    rows = pmap(compare, [(h, s, c) for c in names for h in S.HOSTS for s in range(S.slots(h))], jobs)
    save('scan.json', rows)
    for c in names:
        r = [x for x in rows if x['construct'] == c]
        print('%-17s %-9s %s%s' % (c, S.CONSTRUCTS[c][0], dict(collections.Counter(x['effect'] for x in r)),
                                   '' if all(x.get('control') == 'same' for x in r) else '   CONTROL DIFFERS'))


# ---------------------------------------------------------------- traced probes
def pseudo(il):
    """Counter of the tuples that are labels, pragmas or have no machine-opcode name in c2scope's dump"""
    q = [L.opcode(x) for x in il]
    return collections.Counter('%s:%s' % (k, o) for k, _, o in q if (k in 'PL' or k == 'I' and o.startswith('op')) and o not in FRAME)


def permutation(reg, seq, drop):
    """seq (tuples in issue order) as ranks in the region's input order, without `drop`"""
    keep = sorted((t for t in reg.N if t not in drop), key=lambda t: reg.N[t]['lex'])
    rank = {t: i for i, t in enumerate(keep)}
    return [rank[t] for t in seq if t in rank]


def edge_ranks(reg, drop):
    """The region's inner edges as (producer rank, consumer rank, latency, type), without those of `drop`"""
    keep = sorted((t for t in reg.N if t not in drop), key=lambda t: reg.N[t]['lex'])
    rank = {t: i for i, t in enumerate(keep)}
    return {(rank[a], rank[b], lat, typ) for a, b, lat, typ in reg.edges if a in rank and b in rank}


def marker_nodes(reg, ref):
    """The nodes of reg that the control's region lacks: the pseudo nodes whose removal leaves the control's opcode list.
    None when no choice does (the two regions hold different instructions)."""
    seq = sorted(reg.N, key=lambda t: reg.N[t]['lex'])
    want = [ref.N[t]['op'] for t in sorted(ref.N, key=lambda t: ref.N[t]['lex'])]
    if len(seq) < len(want):
        return None
    cand = [t for t in seq if reg.N[t]['op'] >= 0x293]
    for d in itertools.combinations(cand, len(seq) - len(want)):
        if [reg.N[t]['op'] for t in seq if t not in d] == want:
            return d
    return None


def schedule(tr, ctl, run):
    """Marker nodes and the model ablation of one Schedule run, region by region"""
    a, b = L.regions(ctl, run), L.regions(tr, run)
    if len(a) != len(b):
        return dict(regions=[len(a), len(b)], comparable=False)
    out = []
    for i, (x, y) in enumerate(zip(a, b)):
        d = marker_nodes(y, x)
        e = dict(region=i, replay_ok=L.replay(y) == y.order, control_replay_ok=L.replay(x) == x.order, comparable=d is not None)
        if d is not None:
            ref = permutation(x, x.order, ())
            ea, eb = edge_ranks(x, ()), edge_ranks(y, d)
            e.update(dag_rest_equal=ea == eb, edges_missing=['%d>%d %x/%d' % (p, q, t, l) for p, q, l, t in sorted(ea - eb)],
                     edges_added=['%d>%d %x/%d' % (p, q, t, l) for p, q, l, t in sorted(eb - ea)])
            e.update(moved=permutation(y, y.order, d) != ref, dropped_restores=permutation(y, L.replay(y, d), d) == ref)
            if d:
                e['nodes'] = [dict(op='0x%x' % y.N[t]['op'], lex=y.N[t]['lex'],
                                   preds=['%x/%d' % (q[3], q[2]) for q in y.edges if q[1] == t and q[0] in y.N],
                                   succs=['%x/%d' % (q[3], q[2]) for q in y.edges if q[0] == t and q[1] in y.N]) for t in d]
        if d is None or d or e['moved'] or not e['replay_ok']:
            out.append(e)
    return dict(regions=[len(a), len(b)], comparable=all(e['comparable'] for e in out), changed=out)


def traced(host, slot, c):
    f = S.CONSTRUCTS[c][3]
    row = compare(host, slot, c)
    if row['effect'] == 'no-compile':
        return row
    try:
        tr, ctl = L.trace(S.source(host, slot, c), flags=f), L.trace(control(host, slot, c), flags=f)
    except Exception as e:
        return dict(row, error='%s: %s' % (type(e).__name__, str(e)[-300:]))
    words, _ = L.code(tr['obj'])
    row['traced_is_stock'] = (words, _) == build(S.source(host, slot, c), f)[0]
    life, first = {}, None
    short = lambda p: p.replace('dop2_', '')
    ref = dict(ctl['passes'])
    same = [p for p, _ in tr['passes']] == [p for p, _ in ctl['passes']]
    # the first pass whose machine or IL instructions differ, marker opcodes aside: where the optimiser reacted
    real = lambda il: collections.Counter(o for q, _, o in map(L.opcode, il) if q == 'I' and o not in MARKERS)
    for p, il in tr['passes']:                               # inline assembly skips passes: compare by name
        if p in ref:
            for op, n in (pseudo(il) - pseudo(ref[p])).items():
                life.setdefault(op, []).append([L.PASSES.index(p), short(p), n])
            if first is None and real(il) != real(ref[p]):
                first = short(p)
    row['first_diff'] = first
    row.update(passes_match=same, extra_tuples=life, runs=[len(ctl['funcs']), len(tr['funcs'])])
    last = [il for p, il in tr['passes'] if p == 'EncEmitFunc']
    if len(last) == 1:                                       # what the encoder is given, against what it wrote
        q = [L.opcode(x) for x in last[0]]
        row['encoder'] = dict(instructions=sum(k == 'I' for k, _, _ in q), words=len(words) + L.lead_words(tr['obj']),
                              unnamed=sorted(o for k, _, o in q if k == 'I' and o.startswith('op')),
                              pragmas=sorted(o for k, _, o in q if k == 'P' and o not in FRAME))
    if tr['funcs'] and len(tr['funcs']) == len(ctl['funcs']):
        row['run_first'] = schedule(tr, ctl, 0)
        if len(tr['funcs']) > 1:
            row['run_last'] = schedule(tr, ctl, -1)
    return row


def trace(names, jobs):
    rows = json.loads((OUT / 'scan.json').read_text())
    todo = []
    for c in names:
        hit = [(x['host'], x['slot']) for x in rows if x['construct'] == c and x['effect'] not in ('same', 'no-compile')]
        if c not in FULL:
            hit = [next((p for p in hit if p[0] == h), None) for h in S.HOSTS if h not in ('object', 'leaf')]
        todo += [(h, s, c) for h, s in dict.fromkeys(FIXED + [p for p in hit if p])]
    out = pmap(traced, todo, jobs)
    save('trace.json', out)
    for r in out:
        print('%-17s %-8s%d %-11s' % (r['construct'], r['host'], r['slot'], r['effect']), r.get('error') or '%s enc=%s runs=%s %s' % (
            'stock' if r.get('traced_is_stock') else 'TRACED!=STOCK', r.get('encoder') and (r['encoder']['instructions'], r['encoder']['words']), r.get('runs'),
            {k: '%d-%d' % (v[0][0], v[-1][0]) for k, v in r.get('extra_tuples', {}).items()}))
        for run in ('run_first', 'run_last'):
            for e in r.get(run, {}).get('changed', []):
                print('      %s %s' % (run, {k: v for k, v in e.items() if k != 'nodes'}), [(n['op'], len(n['preds']), len(n['succs'])) for n in e.get('nodes', [])])


# ---------------------------------------------------------------- generated hosts
def generated(seed):
    """A random straight-line or if/else body (original, from the seed only) -> (source with @N@ slots, number of slots)"""
    r, n, out = random.Random(seed), 0, []
    ints = ['x', 'y']

    def expr():
        a, b = r.choice(ints), r.choice(ints)
        return r.choice(['%s + %s' % (a, b), '%s ^ %s' % (a, b), '%s * %s' % (a, b), '%s - %d' % (a, r.randint(1, 99)),
                         'p[%d]' % r.randrange(8), '%s << %d' % (a, r.randint(1, 7)), 's.%s' % r.choice('abcd')])

    def stmt(deep):
        k = r.randrange(10)
        if k < 3:
            return 'p[%d] = %s;' % (r.randrange(8), expr())
        if k < 5:
            return 's.%s = %s;' % (r.choice('abcd'), expr())
        if k == 5:
            return 's.f = s.g * q[%d];' % r.randrange(4)
        if k == 6:
            return 'q[%d] = s.f + s.g;' % r.randrange(4)
        if k == 7:
            return 'note(%s);' % r.choice(ints)
        if k == 8:
            return 'sink(&s, %s);' % r.choice(ints)
        return None if deep else 'if'

    def block(count, ind, deep):
        nonlocal n
        for _ in range(count):
            out.append('%s@%d@' % (ind, n))
            n += 1
            t = stmt(deep)
            if t == 'if':
                out.append('%sif (%s > %s) {' % (ind, *r.sample(ints, 2)))
                block(r.randint(1, 3), ind + '    ', True)
                if r.random() < .5:
                    out.append(ind + '} else {')
                    block(r.randint(1, 3), ind + '    ', True)
                out.append(ind + '}')
            elif t:
                out.append(ind + t)
            if not deep and r.random() < .4:
                v = 'v%d' % len(ints)
                out.append('%sint %s = %s;' % (ind, v, expr()))
                ints.append(v)
    block(r.randint(4, 9), '    ', False)
    return 'int probe(int x, int y, int* p)\n{\n    R s;\n    float* q = (float*)(p + 8);\n    s.a = x; s.b = y; s.c = p[0]; ' \
           's.d = 3; s.f = q[0]; s.g = q[1];\n%s\n    sink(&s, %s);\n    return %s;\n}\n' % ('\n'.join(out), ints[-1], ' + '.join(ints)), n


def rand(names, jobs, seeds):
    def one(seed, c):
        host, n = generated(seed)
        S.HOSTS['g%d' % seed] = host
        return compare('g%d' % seed, random.Random(seed * 7919).randrange(n), c, ())
    rows = pmap(one, [(s, c) for s in range(seeds) for c in names], jobs)
    save('random.json', rows)
    for c in names:
        r = [x for x in rows if x['construct'] == c]
        print('%-12s %s  words changed: %d  control differs: %d' % (c, dict(collections.Counter(x['effect'] for x in r)),
              sum(x['words'][0] != x['words'][1] for x in r if 'words' in x), sum(x.get('control') != 'same' for x in r)))
    out = pmap(traced, [(x['host'], x['slot'], x['construct']) for x in rows if x['effect'] not in ('same', 'no-compile')], jobs)
    save('random_trace.json', out)
    print('traced the changed ones: %d, errors %d, traced != stock %d, instructions != words %d' % (
        len(out), sum('error' in r for r in out), sum(not r.get('traced_is_stock') for r in out if 'error' not in r),
        sum(r['encoder']['instructions'] != r['encoder']['words'] for r in out if 'encoder' in r)))
    for c in names:
        for eff in ('order', 'order-cross', 'operands', 'ops', 'flow'):
            r = [x for x in out if x['construct'] == c and x['effect'] == eff]
            if r:
                mv = [any(e.get('moved') for e in x.get('run_first', {}).get('changed', [])) for x in r]
                print('   %-12s %-9s %3d  first schedule moved in %d; first instruction difference at %s' % (
                    c, eff, len(r), sum(mv), dict(collections.Counter(x.get('first_diff') for x in r))))


FLAGS = [(), ('/O1',), ('/Ox',), ('/Od',), ('/Z7',), ('/Oi-',), ('/Ob0',), ('/GS-',), ('/fp:fast',)]


def flags(names, jobs):
    items = [(h, s, c, f) for f in FLAGS for c in names for h in S.HOSTS for s in range(S.slots(h))]
    rows = [dict(r, flags=list(i[3])) for r, i in zip(pmap(compare, items, jobs), items)]
    save('flags.json', rows)
    for f in FLAGS:
        for c in names:
            print('%-12s %-12s %s' % (' '.join(f) or '(/O2)', c, dict(collections.Counter(
                r['effect'] for r in rows if r['flags'] == list(f) and r['construct'] == c))))


def show(host, slot, c):
    f = S.CONSTRUCTS[c][3]
    (a, _), (b, _) = build(control(host, int(slot), c), f), build(S.source(host, int(slot), c), f)
    print('%s slot %s: %s -> %s' % (host, slot, S.CONSTRUCTS[c][2], L.classify(a, b)))
    for x, y in itertools.zip_longest(L.disasm(*a), L.disasm(*b), fillvalue=''):
        print('  %-40s %s %s' % (x, ' ' if x == y else '|', y))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['scan', 'trace', 'flags', 'random', 'show'])
    ap.add_argument('args', nargs='*')
    ap.add_argument('--only')
    ap.add_argument('--jobs', type=int, default=12)
    ap.add_argument('--seeds', type=int, default=400)
    a = ap.parse_args()
    names = a.only.split(',') if a.only else list(S.CONSTRUCTS)
    if a.cmd == 'show':
        show(*a.args)
    elif a.cmd == 'random':
        rand(a.only.split(',') if a.only else ['empty', 'void0', 'label', 'label_goto', 'label2', 'barrier_rw', 'barrier_w',
                                               'annotation', 'assume_x', 'use_x', 'if1', 'inl_empty'], a.jobs, a.seeds)
    elif a.cmd == 'flags':
        flags(a.only.split(',') if a.only else ['empty', 'label', 'barrier_rw', 'annotation'], a.jobs)
    else:
        (scan if a.cmd == 'scan' else trace)(names, a.jobs)
