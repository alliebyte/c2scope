"""Self-contained PowerPC examples. No compiler or image required."""
import unittest
import random
import benchmark
import aligner as A
import truth

LISTING = """demo PROC
  00000\t7c642a14\tadd r3,r4,r5
  00004\t7ce64278\txor r6,r7,r8
demo ENDP"""
NODES = {1: A.Node(1, None, 'add | r3:1004 <- r4:1004 r5:1004'),
         2: A.Node(2, 0x314, None),
         3: A.Node(3, None, 'xor | r6:1004 <- r7:1004 r8:1004')}
REGION = A.Region(0, NODES, [1, 2, 3], [])
CODE = A.listing(LISTING, 'demo')
WORDS = tuple(i.word for i in CODE)


def example(region=REGION, original=WORDS[::-1]):
    case = A.Case('demo', [region], CODE, WORDS, {}, original, 0)
    return A.align(case)[0]


class Alignment(unittest.TestCase):
    def test_swap(self):
        place, result = example()
        self.assertEqual(place.lines, {1: 0, 3: 1})
        self.assertEqual(result.status, 'reordered')
        self.assertEqual(result.wanted, [3, 2, 1])
        self.assertEqual(result.pairs, [(1, 3)])

    def test_same(self):
        self.assertEqual(example(original=WORDS)[1].status, 'same')

    def test_unknown(self):
        r = REGION._replace(nodes={**NODES, 2: A.Node(2, None, None)})
        self.assertIsNone(example(r)[0].lines)

    def test_dependency(self):
        r = REGION._replace(edges=[(1, 3, 1)])
        self.assertEqual(example(r)[1].status, 'abstain')

    def test_repeated_code(self):
        self.assertIsNone(A.place([REGION], CODE + CODE)[0].lines)

    def test_missing_or_repeated_node(self):
        for order in ([1, 2], [1, 2, 4], [1, 1, 3]):
            self.assertIsNone(example(REGION._replace(order=order))[0].lines)

    def test_bad_listing(self):
        with self.assertRaises(ValueError):
            A.listing(LISTING.replace('00004', '00008'), 'demo')

    def test_unrelated_original(self):
        for words in (WORDS[:1], (WORDS[0], 0)):
            self.assertEqual(example(original=words)[1].status, 'abstain')

    def test_benchmark_controls(self):
        case = A.Case('demo', [REGION], CODE, WORDS, {}, WORDS[::-1], 0)
        spots = {0: {1: 0, 2: None, 3: 1}}
        rows = [(True, 'add', 'xor'), (True, 'xor', 'add')]
        place, order, _ = benchmark.evaluate([REGION], spots, rows, case)
        self.assertEqual(place['correct, unique'], 1)
        self.assertEqual(order['reordered: correct'], 1)
        counts = benchmark.controls(case, spots, random.Random(6251))
        self.assertEqual(counts['neighbours exchanged: correct'], 1)
        self.assertEqual(counts['code doubled: abstain'], 1)
        self.assertFalse(any('WRONG' in name for name in counts))

    def test_stream_counts(self):
        counts = truth.check_stream('E 0 0 6\nT I a add\nT I c xor', WORDS, {})
        self.assertEqual(counts['tuples'], counts['words'])
        rows = [(True, 'add', 'xor'), (True, 'xor', 'add')]
        self.assertEqual(truth.reversed_pairs({1: 0, 2: None, 3: 1}, rows), {(1, 3)})

    def test_emission_control(self):
        self.assertEqual(truth.emission('E 0 0 6\nT I a add\nT P b marker\nT I c xor')[0], ['a','c'])


if __name__ == '__main__':
    unittest.main()
