"""Offline regression tests: python -m unittest -v test_choose6251   (standard library only, no compiler).

The fixtures are synthetic.
"""
import copy, random, unittest
import choose6251 as m
import evaluate as e

FIX = list(e.load('fixtures'))
def calls(recs):
    return [s for _n, r in recs for _i, s in e.chooses(r) if s['cls'] in m.ORDERS]


def accuracy(recs, f):
    cs = calls(recs)
    return sum(f(s) == s['reg'] for s in cs) / len(cs)


class Rule(unittest.TestCase):
    """The rule on hand-made inputs: expected values worked out from the disassembly, not from a trace."""
    def x(self, avail, prefs={}, nbrs=()):
        return m.Inputs(0, frozenset(avail), prefs, [m.Nbr(0, 0, frozenset(a), b, p) for a, b, p in nbrs])

    def test_order_breaks_ties(self):
        self.assertEqual(m.rname(m.predict(self.x(m.INT_ORDER))), 'r11')
        self.assertEqual(m.rname(m.predict(self.x(range(15, 33)))), 'r31')

    def test_own_preference(self):
        self.assertEqual(m.predict(self.x(m.INT_ORDER, {4: 1})), 4)

    def test_preference_for_a_taken_register_is_ignored(self):
        self.assertEqual(m.predict(self.x(range(15, 33), {4: 5})), 32)

    def test_neighbour_preference_avoided(self):
        self.assertEqual(m.predict(self.x([12, 11], nbrs=[([12, 11], 1, {12: 1})])), 11)

    def test_neighbour_without_benefit_or_availability_does_not_count(self):
        self.assertEqual(m.predict(self.x([12, 11], nbrs=[([12, 11], 0, {12: 1})])), 12)
        self.assertEqual(m.predict(self.x([12, 11], nbrs=[([11, 10], 1, {12: 1})])), 12)

    def test_last_register_of_a_neighbour(self):
        self.assertEqual(m.predict(self.x([12, 11], {12: 99}, [([12], 1, {})])), 11)     # 100 - 99 > 0
        self.assertEqual(m.predict(self.x([12, 11], {12: 101}, [([12], 1, {})])), 12)

    def test_nothing_free(self):
        self.assertIsNone(m.predict(self.x([])))


class Fixtures(unittest.TestCase):
    def test_counts_and_accuracy(self):
        p = e.prediction(FIX)
        self.assertEqual((p['int']['one-step'], p['int']['one-step ok']), (230, 230))
        self.assertEqual((p['int']['free'], p['int']['free ok']), (174, 174))
        self.assertEqual((p['int']['weight decides'], p['int']['weight decides ok']), (33, 33))
        self.assertEqual((p['fp']['one-step'], p['fp']['one-step ok']), (30, 30))
        self.assertEqual(p['int']['weights'], p['int']['weights equal'])

    def test_outcome_in_final_il(self):
        o = e.outcome(FIX)
        self.assertEqual(o['webs compared'], 236)
        self.assertEqual(o['... and it is the predicted one'], 236)

    def test_probes_do_not_change_the_code(self):
        self.assertTrue(all(r['inert'] for _n, r in FIX))

    def test_empty_comparison_fails(self):
        old = e.SETS
        e.SETS = dict(old, fixtures=e.HERE / 'no such folder')
        try:
            with self.assertRaises(SystemExit):
                e.main(['fixtures'])
        finally:
            e.SETS = old


class NotCircular(unittest.TestCase):
    """The answer, and everything c2 computed from it, can be destroyed without changing a prediction."""
    def scrambled(self, rec, inputs_too):
        rec, rng = copy.deepcopy(rec), random.Random(1)
        for s in rec['steps']:
            if s['t'] == 'choose':
                s['reg'], s['weights'] = rng.randint(1, 64), [[rng.randint(1, 64), rng.randint(-9, 9)]]
                if inputs_too:                             # the free-running replay must not look at these either
                    s['avail'], s['prefs'] = [rng.randint(1, 64)], [[rng.randint(1, 64), 9]]
                    for n in s['nbrs']:
                        n['avail'], n['prefs'] = [rng.randint(1, 64)], [[rng.randint(1, 64), 9]]
            elif s['t'] == 'pref' and s['partner']:        # c2's chosen register, seen again through a copy partner
                s['reg'] = rng.randint(1, 64)
        return rec

    def test_one_step_ignores_the_answer(self):
        for _n, r in FIX:
            a = [m.predict(m.inputs_of(s)) for s in calls([('', r)])]
            b = [m.predict(m.inputs_of(s)) for s in calls([('', self.scrambled(r, False))])]
            self.assertEqual(a, b)

    def test_free_run_ignores_the_answer_and_the_traced_state(self):
        for _n, r in FIX:
            self.assertEqual(m.simulate(r['steps']), m.simulate(self.scrambled(r, True)['steps']))

    def test_inputs_have_no_answer_field(self):
        self.assertEqual(m.Inputs._fields, ('cls', 'avail', 'prefs', 'nbrs'))

    def test_scoring_notices_wrong_answers(self):
        self.assertLess(accuracy([('', self.scrambled(r, False)) for _n, r in FIX], lambda s: m.predict(m.inputs_of(s))), .2)

    def test_wrong_inputs_give_wrong_registers(self):
        cs = calls(FIX)
        other = cs[1:] + cs[:1]
        ok = sum(m.predict(m.inputs_of(dict(s, avail=o['avail'], prefs=o['prefs'], nbrs=o['nbrs'], cls=o['cls']))) == s['reg']
                 for s, o in zip(cs, other))
        self.assertLess(ok / len(cs), .6)

    def test_an_error_propagates(self):
        """Force one wrong pick in the replay: later predictions must change, so it really uses its own registers."""
        r = dict(FIX)['basic.crossing.O2']
        base = m.simulate(r['steps'])
        bent = m.simulate(r['steps'], {base[0]['step']: 20})
        self.assertNotEqual([q['pred'] for q in base[1:]], [q['pred'] for q in bent[1:]])


class Controls(unittest.TestCase):
    """Simpler rules must do worse, or the fixtures would not test the rule."""
    def test_baselines_and_ablations(self):
        p = e.prediction(FIX)['int']
        for k in ('base: first free', 'base: min weight, ignoring availability', 'base: lowest number order',
                  'ablate: no neighbour prefs', 'ablate: no own prefs'):
            self.assertLess(p[k], p['one-step'], k)
        # known gap: the 100*benefit term is seen in weights only, it never changes a register in any set
        self.assertEqual(p['weights with a last-register part'], 2)
        self.assertEqual(p['ablate: no last-register term'], p['one-step'])


if __name__ == '__main__':
    unittest.main()
