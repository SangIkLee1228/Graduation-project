import unittest

import numpy as np

from scripts.analysis.semantic_ids.controlled_comparison import (
    cosine_matrix, encode_kmeans, group_similarity, neighbors, prefix_diagnostics, reconstruction_metrics,
)


class MetricTests(unittest.TestCase):
    def test_group_mean_matches_explicit_pairs(self):
        x = np.array([[1., 0], [0., 1], [1., 0], [-1., 0]])
        labels = np.array([0, 0, 0, 1])
        self.assertAlmostEqual(group_similarity(x, labels), 1 / 3)
        codes = np.repeat(labels[:, None], 3, axis=1)
        result = prefix_diagnostics(x, codes, [np.arange(4)])
        self.assertEqual(result[0]['pairs'], 3)
        self.assertEqual(result[0]['hotels_with_peer'], 3)
        self.assertEqual(result[0]['delta'], 0)

    def test_all_singletons_have_no_pair_mean(self):
        self.assertIsNone(group_similarity(np.eye(3), np.arange(3)))

    def test_self_exclusion_and_stable_ties(self):
        similarity = np.ones((4, 4))
        np.testing.assert_array_equal(neighbors(similarity, np.array([0, 2]), 2), [[1, 2], [0, 1]])

    def test_identity_reconstruction_preserves_all_neighbors(self):
        x = np.random.default_rng(5).normal(size=(16, 4))
        queries = np.array([2, 3])
        reference = neighbors(cosine_matrix(x), queries, 10)
        result = reconstruction_metrics(x, x.copy(), queries, reference)
        self.assertEqual(result['neighbor_overlap10'], 1)
        self.assertEqual(result['mse'], 0)
        self.assertAlmostEqual(result['cosine_loss'], 0)

    def test_residual_reconstruction(self):
        centers = np.array([[[0., 0.], [2., 0.]], [[0., 0.], [0., 1.]]])
        codes, reconstructed = encode_kmeans(np.array([[2., 1.], [0., 0.]]), centers)
        np.testing.assert_array_equal(codes, [[1, 1], [0, 0]])
        np.testing.assert_array_equal(reconstructed, [[2, 1], [0, 0]])


if __name__ == '__main__':
    unittest.main()
