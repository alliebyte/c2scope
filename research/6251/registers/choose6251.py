"""Model of register choice on 14.00.6251. Prediction takes inputs only."""
from collections import namedtuple

# _RegOrders read from the stock c2.dll.  Numbers are c2's own: r3 = 4 .. r31 = 32, fp0 = 33 ..
INT_ORDER = tuple(range(12, 3, -1)) + tuple(range(32, 14, -1))                    # r11..r3 r31..r14
FP_ORDER = (33,) + tuple(range(46, 33, -1)) + tuple(range(64, 46, -1))            # fp0 fp13..fp1 fp31..fp14
ORDERS = {0: INT_ORDER, 1: FP_ORDER}


def rname(n):
    return None if n is None else 'r%d' % (n - 1) if 1 <= n <= 32 else 'f%d' % (n - 33) if 33 <= n <= 64 else '#%d' % n


Nbr = namedtuple('Nbr', 'gr num avail ben prefs')          # avail: frozenset; prefs: {register: count}
Inputs = namedtuple('Inputs', 'cls avail prefs nbrs')      # everything ChoosePhysReg reads, and nothing it writes


def weights(x, nbr_prefs=True, own=True, last=True):
    """The keywords switch single terms off (ablation controls only)."""
    w = {}
    for n in x.nbrs:
        if n.ben <= 0:
            continue
        if nbr_prefs:
            for r, c in n.prefs.items():
                if r in n.avail:
                    w[r] = w.get(r, 0) + c
        if last and len(n.avail) == 1:
            r, = n.avail
            w[r] = w.get(r, 0) + 100 * n.ben
    if own:
        for r, c in x.prefs.items():
            w[r] = w.get(r, 0) - c
    return w


def argmin(order, avail, w):
    best = None
    for r in order:
        if r in avail and (best is None or w.get(r, 0) < w.get(best, 0)):
            best = r
    return best


def predict(x, **ablate):
    return argmin(ORDERS[x.cls], x.avail, weights(x, **ablate))


def inputs_of(step):
    """The traced pre-decision state of one ChoosePhysReg call.  Deliberately does not read step['reg'] or weights."""
    return Inputs(step['cls'], frozenset(step['avail']), dict(map(tuple, step['prefs'])),
                  [Nbr(n['gr'], n['num'], frozenset(n['avail']), n['ben'], dict(map(tuple, n['prefs'])))
                   for n in step['nbrs']])


def simulate(steps, force=None):
    """Replay a function with the model's OWN registers.

    From the trace: seeds (a web's availability when first queued), Spillcosts preference events, neighbour lists,
    benefits and pop order.  Everything that follows from a chosen register (neighbours losing it, copy partners
    preferring it) uses the register predicted here, so a wrong pick propagates.  Returns one row per ChoosePhysReg call:
    dict(step, pred, known, late).  late marks rows whose state was re-seeded by a
    Spillcosts pass that ran after some web of the same class had been coloured: those seeds contain traced colours, so the rows
    are reported apart and never counted as free-running.
    """
    webs, rows, pred, cls0, late = {}, [], None, None, False
    def web(gr):
        w = webs.get(gr)
        if w is None or w['done']:
            w = webs[gr] = dict(avail=None, prefs={}, done=False)
        return w
    coloured = 0
    for i, s in enumerate(steps):
        t = s['t']
        if t == 'pop' and s['cls'] != cls0:
            cls0, coloured, late = s['cls'], 0, False
        if t == 'pass':
            late = late or coloured > 0
        elif t == 'insert':
            w = web(s['gr'])
            if w['avail'] is None or late:
                w['avail'] = set(s['avail'])
        elif t == 'pref':
            w = web(s['gr'])
            r = pred if s['partner'] else s['reg']
            if r is not None:
                w['prefs'][r] = w['prefs'].get(r, 0) + 1
        elif t == 'choose':
            if s['cls'] not in ORDERS:
                pred = None
                continue
            me = web(s['gr'])
            nb = [(n, web(n['gr'])) for n in s['nbrs']]
            known = me['avail'] is not None and all(w['avail'] is not None for _n, w in nb)
            x = Inputs(s['cls'], frozenset(me['avail'] or ()), dict(me['prefs']),
                       [Nbr(n['gr'], n['num'], frozenset(w['avail'] or ()), n['ben'], dict(w['prefs'])) for n, w in nb])
            pred = predict(x) if not force or i not in force else force[i]    # force: a what-if, never used to score
            rows.append(dict(step=i, pred=pred, known=known, late=late))
            me['done'] = True
            coloured += 1
            for _n, w in nb:
                if w['avail'] is not None:
                    w['avail'].discard(pred)
    return rows
