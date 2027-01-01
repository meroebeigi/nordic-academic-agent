"""Offline tests using fictional alignment values only."""
import unittest
from score_candidates import score, WEIGHTS

class PostdocScoringTest(unittest.TestCase):
    def test_exact_approved_weights(self):
        self.assertEqual(WEIGHTS, {'research':25,'technical':20,'outputs':35,'doctoral':10,'other':10})
        self.assertEqual(sum(WEIGHTS.values()),100)

    def test_definitive_and_provisional(self):
        self.assertEqual(score({'research': .8, 'technical': 1, 'outputs': .6, 'doctoral': 1}),
                         {'score': 78.89, 'provisional_score': None, 'coverage': 90})
        self.assertEqual(score({'research': 1}),
                         {'score': None, 'provisional_score': 100, 'coverage': 25})
        self.assertEqual(score({}), {'score': None, 'provisional_score': None, 'coverage': 0})

    def test_invalid_and_zero_are_distinct(self):
        for value in (True, -0.01, 1.01, '1'):
            with self.assertRaises(ValueError):
                score({'research': value})
        self.assertEqual(score({'research': 0})['coverage'], 25)
        self.assertEqual(score({'research': None})['coverage'], 0)

if __name__ == '__main__':
    unittest.main()
