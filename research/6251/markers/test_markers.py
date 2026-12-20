"""Tests of the probes. Needs results/*.json (survey.py scan, random, trace). Recompiles and retraces a sample.

  uv run python -B -m unittest discover -s research/6251/markers -p "test_*.py" -v
"""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab as L, sources as S, survey as V                     # noqa: E402

load = lambda n: json.loads((V.OUT / n).read_text())
NOP, ADD, LI, BLR = 0x60000000, 0x7c632214, 0x38600001, 0x4e800020
BEQ8 = 0x41820008


class Classify(unittest.TestCase):
    def test_kinds(self):
        k = lambda a, b: L.classify((tuple(a), {}), (tuple(b), {}))
        self.assertEqual(k([ADD, LI, BLR], [ADD, LI, BLR]), 'same')
        self.assertEqual(k([ADD, LI, BLR], [LI, ADD, BLR]), 'order')
        self.assertEqual(k([ADD, LI, BLR], [ADD, LI + 1, BLR]), 'operands')
        self.assertEqual(k([ADD, LI, BLR], [ADD, LI, NOP, BLR]), 'ops')
        self.assertEqual(k([ADD, BEQ8, LI, BLR], [BEQ8, ADD, LI, BLR]), 'order-cross')
        self.assertEqual(k([ADD, BLR], [ADD, BEQ8, NOP, BLR]), 'flow')

    def test_relocation_is_part_of_the_word(self):
        self.assertNotEqual(L.classify(((ADD,), {0: 6}), ((ADD,), {})), 'same')


class Catalog(unittest.TestCase):
    def test_complete(self):
        got = {(x['construct'], x['host'], x['slot']) for x in load('scan.json')}
        self.assertEqual(got, {(c, h, s) for c in S.CONSTRUCTS for h in S.HOSTS for s in range(S.slots(h))})
        self.assertFalse([x for x in load('scan.json') + load('random.json') if x['effect'] == 'no-compile'])

    def test_controls_are_inert(self):
        for f in ('scan.json', 'random.json'):
            for x in load(f):
                if S.CONSTRUCTS[x['construct']][0] == 'control':
                    self.assertEqual(x['effect'], 'same', x)
                if x['construct'] != 'try_label':              # its control is an empty __try, which does emit
                    self.assertEqual(x['control'], 'same', x)

    def test_positive_controls_change_code(self):
        for x in load('scan.json'):
            if S.CONSTRUCTS[x['construct']][0] == 'emits':
                self.assertIn(x['effect'], ('ops', 'flow'), x)

    @unittest.skipUnless(L.CL.is_file(), "local XDK required")
    def test_sample_recompiles_the_same(self):
        for x in load('scan.json')[::97]:
            self.assertEqual(V.compare(x['host'], x['slot'], x['construct']), x)


class Traces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load('trace.json') + load('random_trace.json')

    def test_no_errors_and_tracing_changes_nothing(self):
        self.assertFalse([r for r in self.rows if 'error' in r or not r['traced_is_stock']])

    def test_encoder_count(self):
        """Every `I` tuple at the encoder is one word and nothing else is: pragmas and labels emit nothing"""
        for r in self.rows:
            self.assertEqual(r['encoder']['instructions'], r['encoder']['words'], (r['construct'], r['host'], r['slot']))

    def test_count_does_see_an_unnamed_emitting_opcode(self):
        r = next(r for r in self.rows if r['construct'] == 'emit_nop')
        self.assertIn('op28e', r['encoder']['unnamed'])
        self.assertEqual(r['words'][1], r['words'][0] + 1)

    def test_label_and_annotation_reach_the_encoder_as_pragmas(self):
        for r in self.rows:
            if r['construct'] in ('label', 'annotation'):
                self.assertEqual(set(r['encoder']['pragmas']), {'op314'})   # a duplicated block duplicates its marker
                self.assertEqual(r['encoder']['unnamed'], [])

    def test_barrier_node_is_deleted_before_the_encoder(self):
        for r in self.rows:
            if r['construct'] == 'barrier_rw':
                self.assertEqual(r['extra_tuples']['I:op2f5'][-1][1], 'MscClean')
                self.assertEqual(r['encoder']['unnamed'], [])

    def test_model_replays_every_listed_region(self):
        for r in self.rows:
            for run in ('run_first', 'run_last'):
                for e in r.get(run, {}).get('changed', []):
                    self.assertTrue(e['replay_ok'] and e['control_replay_ok'], (r['construct'], r['host'], r['slot'], run))

    def test_taking_the_label_out_restores_the_control_order(self):
        n = 0
        for r in self.rows:
            if r['construct'] in ('label', 'label2', 'label3', 'label_goto'):
                for run in ('run_first', 'run_last'):
                    for e in r[run]['changed'] if r[run]['comparable'] else []:
                        self.assertTrue(e['dag_rest_equal'] and e['dropped_restores'], (r['host'], r['slot'], run))
                        self.assertTrue(all(not x['preds'] and len(x['succs']) <= 1 for x in e['nodes']))
                        n += e['moved']
        self.assertGreater(n, 50)

    @unittest.skipUnless(L.CL.is_file(), "local XDK required")
    def test_retrace(self):
        for c in ('label', 'barrier_rw', 'annotation'):
            old = next(r for r in self.rows if (r['construct'], r['host'], r['slot']) == (c, 'object', 2))
            self.assertEqual(json.loads(json.dumps(V.traced('object', 2, c))), old)


class Environment(unittest.TestCase):
    def test_local_only(self):
        import os
        self.assertEqual((os.environ['C2TRACE_REMOTE'], os.environ['CCACHE']), ('0', '0'))

if __name__ == '__main__':
    unittest.main()
