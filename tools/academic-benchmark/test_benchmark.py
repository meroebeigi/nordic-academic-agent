"""Metric regression tests with hand-calculated values."""
import math
import unittest
from benchmark import retrieval_metric, summarize, percentile

class Metrics(unittest.TestCase):
    def test_exact_metrics(self):
        value=retrieval_metric(["irrelevant","a","a","b"],["a","b","c"],3)
        self.assertAlmostEqual(value["precision_at_k"],2/3)
        self.assertAlmostEqual(value["recall_at_k"],2/3)
        self.assertEqual(value["mrr_at_k"],.5)
        self.assertAlmostEqual(value["ndcg_at_k"],(1/math.log2(3)+1/math.log2(4))/(1+1/math.log2(3)+1/math.log2(4)))
    def test_missing_ranks_and_negative(self):
        value=retrieval_metric(["a"],["a"],3)
        self.assertEqual(value["precision_at_k"],1/3)
        self.assertEqual(value["recall_at_k"],1)
        self.assertEqual(value["mrr_at_k"],1)
        self.assertTrue(retrieval_metric([],[],3)["negative_no_hit"])
        self.assertFalse(retrieval_metric(["a"],[],3)["negative_no_hit"])
        self.assertEqual(retrieval_metric([],["a"],3)["mrr_at_k"],0)
    def test_percentile(self):
        self.assertEqual(percentile([1,2,3,4],.95),4)
        self.assertIsNone(percentile([],.95))
    def test_failed_queries_not_silent(self):
        rows=[{"group":"retrieval","passed":False,"elapsed_ms":1}]
        groups,m=summarize(rows)
        self.assertEqual(groups["retrieval"]["passed"],0)
        self.assertIsNone(m["recall_at_k"])

if __name__=="__main__":
    unittest.main()
