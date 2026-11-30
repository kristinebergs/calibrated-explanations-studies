"""Small synthetic checks of reviewer calculations, never empirical results."""

import csv
import pickle
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common_ensure import selection_score  # noqa: E402
from export_ensure_tables_latex import collect_policy_ranking_validations  # noqa: E402
from reviewer_analysis import (  # noqa: E402
    argmax_set,
    blocks_from_result,
    eligible_indexes,
    export_table7,
    load_blocks,
    policy_disagreement,
    policy_pareto_indexes,
    purposes_for,
    scores_for,
    select_one,
    select_policy,
)


def case(points, *, normalize=False):
    return {"case_index": 0, "normalize": normalize, "base_prediction": 0.5,
            "base_uncertainty": 0.5,
            "candidates": [{"candidate_index": i, "prediction": p, "uncertainty": u,
                            "low": 0.0, "high": u, "rule": str(i), "is_conjunctive": False}
                           for i, p, u in points]}


def result_for(task, dataset, settings):
    return {"task": task, "config": {"random_state": 42, "model_family": "random_forest",
                                      "difficulty_kind": "forest_variance"},
            "results": {dataset: settings}}


class ReviewerAnalysisTests(unittest.TestCase):
    def test_article_score_boundaries(self):
        p = np.array([0.2, 0.8])
        u = np.array([0.1, 0.4])
        np.testing.assert_allclose(selection_score(p, u, -1), 1 - p)
        np.testing.assert_allclose(selection_score(p, u, 0), 1 - u)
        np.testing.assert_allclose(selection_score(p, u, 1), p)
        np.testing.assert_allclose(selection_score(p, u, 0.5), 0.5 * (1 - u + p))

    def test_tie_aware_disagreement_and_order(self):
        tied = case([(0, 0.5, 0.1), (1, 0.7, 0.3)])
        self.assertEqual(argmax_set(scores_for(tied, 0.5)), {0, 1})
        self.assertEqual(argmax_set(scores_for(tied, 1.0)), {1})
        self.assertEqual(policy_disagreement(tied)["disagreement"], 0)
        self.assertEqual(policy_disagreement(tied)["tie_left"], 1)
        tied["candidates"].reverse()
        self.assertEqual(policy_disagreement(tied)["disagreement"], 0)
        unique = case([(0, 0.2, 0.0), (1, 0.8, 1.0)])
        self.assertEqual(policy_disagreement(unique)["disagreement"], 1)
        self.assertEqual(policy_disagreement(unique)["tie_either"], 0)

    def test_nonfinite_and_missing(self):
        mixed = case([(0, None, 0.1), (1, float("inf"), 0.2), (2, 0.4, 0.3)])
        self.assertEqual(select_one(scores_for(mixed, 0.5)), 2)
        self.assertEqual(policy_disagreement(mixed)["valid"], 1)
        empty = case([(0, None, 0.1), (1, float("nan"), 0.2)])
        self.assertEqual(policy_disagreement(empty)["valid"], 0)

    def test_screening_preserves_an_optimum(self):
        example = case([(0, 0.2, 0.1), (1, 0.8, 0.5), (2, 0.8, 0.2), (3, 0.4, 0.3)])
        all_ids = {0, 1, 2, 3}
        for weight in (-1.0, 0.0, 0.5, 1.0):
            direct = argmax_set(scores_for(example, weight, all_ids))
            screened = policy_pareto_indexes(example, weight, all_ids)
            after = argmax_set(scores_for(example, weight, screened))
            self.assertTrue(direct & after)
        self.assertEqual(policy_pareto_indexes(example, 0, all_ids),
                         policy_pareto_indexes(example, 1, all_ids))
        middle_dominated = case([(0, 0.8, 0.1), (1, 0.5, 0.2), (2, 0.2, 0.1)])
        self.assertEqual(policy_pareto_indexes(middle_dominated, 0.5, {0, 1, 2}), {0, 2})
        for weight in (-1.0, 0.0, 0.5, 1.0):
            self.assertIn(select_policy(middle_dominated, weight, {0, 1, 2}, screen=True),
                          argmax_set(scores_for(middle_dominated, weight)))
        plain = case([(0, -2.0, 0.3), (1, 1.0, 0.5), (2, 0.0, 0.1)], normalize=True)
        direct = argmax_set(scores_for(plain, 0.5, {0, 1, 2}))
        kept = policy_pareto_indexes(plain, 0.5, {0, 1, 2})
        self.assertTrue(direct & kept)

    def test_within_set_normalization_can_change_choice(self):
        plain = case([(0, -0.3254228369, 1.3148660298),
                      (1, 0.7738065867, 1.1245313256),
                      (2, 0.2812106698, 0.3001245266)], normalize=True)
        self.assertEqual(select_policy(plain, 0.5, {0, 1, 2}), 2)
        self.assertEqual(select_policy(plain, 0.5, {1, 2}), 1)

    def test_type_eligibility_precedes_screening_and_empty_is_explicit(self):
        sample = case([(0, 0.2, 0.2), (1, 0.8, 0.8)])
        sample["base_prediction"] = 0.8
        block = {"task": "binary"}
        allowed = eligible_indexes(block, sample, "uncertainty_reducing")
        self.assertEqual(allowed, {0})
        self.assertEqual(select_policy(sample, 0.5, allowed, screen=True), 0)
        self.assertIsNone(select_policy(sample, 0.5, set(), screen=True))
        self.assertNotIn("potential", purposes_for("multiclass"))
        self.assertNotIn("counter_oriented", purposes_for("multiclass"))
        self.assertEqual(eligible_indexes(block, sample, "counter_oriented"), {0})
        same_side = case([(0, 0.2, 0.2), (1, 0.4, 0.1)])
        same_side["base_prediction"] = 0.1
        self.assertEqual(eligible_indexes(block, same_side, "counter_oriented"), set())

    def test_duplicate_result_keys_and_case_ids(self):
        one = case([(0, 0.4, 0.1)])
        r = result_for("binary", "synthetic", {"by_calibration_size": {100: {"explore": {"cases": [one]}}}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "one.pkl"
            path.write_bytes(pickle.dumps(r))
            with self.assertRaisesRegex(ValueError, "Duplicate result key"):
                load_blocks([path, path])
        r["results"]["synthetic"]["by_calibration_size"][100]["explore"]["cases"] = [one, one]
        with self.assertRaisesRegex(ValueError, "Duplicate case index"):
            blocks_from_result(r)

    def test_legacy_exporter_collects_each_block_once(self):
        validation = {"policy_disagreement": {"w05_vs_w1": {"n_valid": 1}}}
        result = {"config": {"calibration_sizes": (100,)}, "results": {
            "synthetic": {"by_calibration_size": {100: {
                "explore": {"ranking_validation": validation},
                "conjugate": {"ranking_validation": validation}}}}}}
        self.assertEqual(len(collect_policy_ranking_validations([("binary", result)])), 2)
        with self.assertRaisesRegex(ValueError, "Duplicate policy result key"):
            collect_policy_ranking_validations([("binary", result), ("binary", result)])

    def test_thresholds_are_one_dataset_and_export_is_valid(self):
        changed = case([(0, 0.2, 0.0), (1, 0.8, 1.0)])
        unchanged = case([(0, 0.8, 0.1), (1, 0.2, 0.9)])
        prob = {name: {"threshold": float(i), "by_calibration_size": {100: {"explore": {"cases": [record]}}}}
                for i, (name, record) in enumerate(zip(("p25", "p50", "p75"),
                                                        (changed, unchanged, changed)), 1)}
        r = result_for("regression", "synthetic", {"meta": {}, "plain": {}, "probabilistic": prob})
        blocks = blocks_from_result(r)
        with tempfile.TemporaryDirectory() as tmp:
            rows = export_table7(blocks, Path(tmp))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["n_datasets"], 1)
            self.assertEqual(rows[0]["n_valid"], 3)
            self.assertAlmostEqual(rows[0]["disagreement_pct"], 200 / 3)
            with (Path(tmp) / "table7.csv").open(newline="", encoding="utf-8") as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 1)
            tex = (Path(tmp) / "table7.tex").read_text(encoding="utf-8")
            self.assertIn(r"\begin{tabular}", tex)
            self.assertIn("Task-specific policy sensitivity", tex)


if __name__ == "__main__":
    unittest.main()
