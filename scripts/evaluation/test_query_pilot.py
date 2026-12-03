import math
import unittest
from collections import Counter
from scripts.evaluation.query_pilot import decode, metrics


class PilotTests(unittest.TestCase):
    def test_two_targets(self):
        order = ['a', 'b', 'c', 'd']
        score = metrics(order, {'b', 'd'})
        self.assertAlmostEqual(score['ndcg10'], (1/math.log2(3) + 1/math.log2(5)) / (1 + 1/math.log2(3)))
        self.assertEqual(score['recall5'], 1)

    def test_invalid_ranking(self):
        for order, relevant in [(['a'], {'b'}), (['a', 'a'], {'a'}), (['a'], set())]:
            with self.assertRaises(ValueError):
                metrics(order, relevant)

    def test_only_legal_paths_and_ties(self):
        leaves = {(1, 2, 0, 0): 'b', (0, 1, 1, 0): 'a'}
        counts = {path[:k]: Counter(hotel=1) for path in leaves for k in range(5)}
        self.assertEqual(decode(counts, leaves, {'unknown'}), ['a', 'b'])
