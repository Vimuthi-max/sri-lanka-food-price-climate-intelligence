"""Focused unit tests for the EDA correlation methodology helpers."""
import importlib.util
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_colombo_eda.py"
spec = importlib.util.spec_from_file_location("run_colombo_eda", SCRIPT)
eda = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eda)


class TestEdaStatisticalHelpers(unittest.TestCase):
    def test_bh_fdr_known_values(self):
        actual = eda.benjamini_hochberg_fdr(np.array([0.01, 0.04, 0.03]))
        np.testing.assert_allclose(actual, np.array([0.03, 0.04, 0.04]), atol=1e-12)

    def test_circular_shift_p_value_is_bounded_and_reproducible(self):
        x = np.sin(np.arange(60) * 2 * np.pi / 12)
        y = x.copy()
        p1 = eda.circular_shift_permutation_p(x, y, method="pearson")
        p2 = eda.circular_shift_permutation_p(x, y, method="pearson")
        self.assertEqual(p1, p2)
        self.assertGreaterEqual(p1, 1 / len(x))
        self.assertLessEqual(p1, 1.0)

    def test_contiguous_pair_does_not_bridge_missing_calendar_month(self):
        idx = pd.to_datetime([
            "2020-01-01", "2020-02-01", "2020-03-01",
            "2020-05-01", "2020-06-01",
        ])
        pair = pd.DataFrame({"x": range(5), "y": range(5)}, index=idx)
        result = eda.longest_contiguous_pair(pair)
        self.assertEqual(len(result), 3)
        self.assertEqual(result.index.min(), pd.Timestamp("2020-01-01"))
        self.assertEqual(result.index.max(), pd.Timestamp("2020-03-01"))

    def test_correlation_output_has_105_tests_and_no_legacy_bootstrap_fields(self):
        df = eda.load_aligned_data()
        result = eda.compute_climate_lag_correlations(df)
        self.assertEqual(len(result), 3 * 5 * 7)
        self.assertIn("pearson_p_circular_shift", result.columns)
        self.assertIn("spearman_fdr_q_circular_shift", result.columns)
        self.assertFalse(any("block_boot" in c for c in result.columns))
        self.assertTrue((result["sample_size_n"] >= 25).all())
        self.assertTrue((result["excluded_non_contiguous_pairs"] >= 0).all())


if __name__ == "__main__":
    unittest.main(verbosity=2)
