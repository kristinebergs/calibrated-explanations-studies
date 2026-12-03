"""Synthetic checks of the revision additions; never empirical results."""

import sys
import unittest
from dataclasses import asdict
from pathlib import Path

import numpy as np

STUDY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY))
sys.path.insert(0, str(STUDY / "usefulness"))
from common_ensure import EnsureRunConfig, calibration_pool_target, conjunction_kwargs  # noqa: E402
from feature_semantics import is_actionable, rule_features  # noqa: E402
from reviewer_analysis import (  # noqa: E402
    GRID_WEIGHTS, _oriented_front, argmax_set, export_policy_grid, rank_coordinates,
    scores_for, stepka_scores)
import run_reviewer_evidence as runner  # noqa: E402
import usefulness_experiment as ue  # noqa: E402


def case(points, *, normalize=False, base=0.3):
    return {"case_index": 0, "normalize": normalize, "base_prediction": base, "base_uncertainty": 0.5,
            "candidates": [{"candidate_index": i, "prediction": p, "uncertainty": u, "low": 0.0,
                            "high": u, "rule": f"x{i + 1} < 0.5", "is_conjunctive": False}
                           for i, p, u in points]}


class StepkaTests(unittest.TestCase):
    def test_front_and_l1_equals_front_normalised_article_score(self):
        rng = np.random.default_rng(3)
        for _ in range(200):
            pts = [(i, float(p), float(u)) for i, (p, u) in enumerate(rng.uniform(size=(8, 2)))]
            c = case(pts)
            ids = set(range(8))
            front = _oriented_front(rank_coordinates(c, ids))
            l1 = argmax_set(stepka_scores(c, ids, "l1"))
            # Article w=0.5 on the front, with coordinates min-max scaled on the front.
            fc = case([pt for pt in pts if pt[0] in front], normalize=True)
            article = argmax_set(scores_for(fc, 0.5, front))
            self.assertEqual(l1, article)
            self.assertTrue(l1 <= front)

    def test_metrics_can_differ(self):
        c = case([(0, 0.9, 0.5), (1, 0.6, 0.1), (2, 0.8, 0.25)])
        ids = {0, 1, 2}
        self.assertEqual(argmax_set(stepka_scores(c, ids, "linf")), {2})
        self.assertEqual(argmax_set(stepka_scores(c, set(), "l1")), set())


class ImmutableTests(unittest.TestCase):
    def test_rule_features_and_restriction(self):
        self.assertEqual(rule_features("X1 < 0.50 & \nX6 > 23.25", "diabetes"), {"X1", "X6"})
        self.assertFalse(is_actionable("X2 < 104.50 & \nX8 > 30", "diabetes"))
        self.assertTrue(is_actionable("X2 < 104.50", "diabetes"))
        self.assertFalse(is_actionable("median_income > 3 & \nlatitude < 34", "housing"))
        self.assertTrue(is_actionable("median_income > 3.10", "housing"))
        with self.assertRaises(ValueError):
            rule_features("nothing known", "housing")


class GridTests(unittest.TestCase):
    def test_grid_endpoints_and_reference(self):
        self.assertEqual(GRID_WEIGHTS[0], -1.0)
        self.assertEqual(GRID_WEIGHTS[10], 0.0)
        self.assertEqual(GRID_WEIGHTS[15], 0.5)
        self.assertEqual(GRID_WEIGHTS[-1], 1.0)
        block = {"task": "binary", "mode": "explore", "dataset": "s", "threshold": None, "seed": 42,
                 "calibration_size": 100, "model_family": "random_forest",
                 "difficulty_kind": "forest_variance",
                 "cases": [case([(0, 0.2, 0.0), (1, 0.8, 1.0)])]}
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            rows = export_policy_grid([block], Path(tmp))
        by_w = {r["weight"]: r for r in rows}
        self.assertEqual(by_w[0.5]["mean_change_vs_w05_pct"], 0.0)
        self.assertEqual(by_w[1.0]["mean_change_vs_w05_pct"], 100.0)
        self.assertEqual(by_w[1.0]["mean_mean_selected_c"], 0.8)


class RunnerTests(unittest.TestCase):
    def test_schedule_is_complete_and_reference_first(self):
        units = runner.schedule("full")
        self.assertEqual(len(units), 41 + 4 + 2 * (41 + 4) + 2 * 3 * 41)
        self.assertTrue(all(u.is_reference for u in units[:41]))
        self.assertEqual({u.dataset for u in units[:41]},
                         {d for names in runner.PAPER_DATASETS.values() for d in names})
        self.assertTrue(all(u.config().calibration_pool_size == 500 for u in units))

    def test_pool_target(self):
        self.assertEqual(calibration_pool_target(EnsureRunConfig(calibration_sizes=(100,))), 100)
        self.assertEqual(calibration_pool_target(EnsureRunConfig(calibration_sizes=(100,), calibration_pool_size=500)), 500)
        with self.assertRaises(ValueError):
            calibration_pool_target(EnsureRunConfig(calibration_sizes=(500,), calibration_pool_size=100))

    def test_validation_flags_incomplete_results(self):
        unit = runner.schedule("smoke")[0]
        versions = {"x": "1"}
        cases = [{"case_index": i, "candidates": [{"candidate_index": 0}]} for i in range(unit.test_size)]
        good = {"schema_version": runner.SCHEMA_VERSION, "task": unit.task, "unit": asdict(unit),
                "config": asdict(unit.config()), "software_versions": versions,
                "results": {unit.dataset: {"meta": {"calibration_pool_size": 500, "test_size": unit.test_size,
                                                    "split_fingerprint": {"test": "a"}},
                                           "by_calibration_size": {100: {"calibration_fingerprint": "b",
                                                                         "explore": {"cases": cases},
                                                                         "conjugate": {"cases": cases}}}}}}
        self.assertEqual(runner.validate_result(good, unit, versions), [])
        bad = {**good, "results": {unit.dataset: {"meta": {"skipped": True, "reason": "x"}}}}
        self.assertTrue(runner.validate_result(bad, unit, versions))
        short = {**good, "software_versions": {"x": "2"}}
        self.assertTrue(runner.validate_result(short, unit, versions))
        trimmed = {**good, "results": {unit.dataset: {**good["results"][unit.dataset],
                   "by_calibration_size": {100: {"calibration_fingerprint": "b",
                                                 "explore": {"cases": cases[:-1]}}}}}}
        problems = runner.validate_result(trimmed, unit, versions)
        self.assertTrue(any("case ids" in p for p in problems))
        self.assertTrue(any("conjugate" in p for p in problems))

    def test_missing_value_dataset_requires_imputation_record(self):
        unit = next(u for u in runner.schedule("full") if u.dataset == "housing")
        result = {"schema_version": runner.SCHEMA_VERSION, "task": unit.task, "unit": asdict(unit),
                  "config": asdict(unit.config()), "software_versions": {},
                  "results": {unit.dataset: {"meta": {"calibration_pool_size": 500, "test_size": 100,
                                                      "split_fingerprint": {"test": "a"}, "imputation": None}}}}
        self.assertTrue(any("imputation" in p for p in runner.validate_result(result, unit, {})))
        result["results"]["housing"]["meta"]["imputation"] = {"method": "median_proper_train"}
        self.assertFalse(any("imputation" in p for p in runner.validate_result(result, unit, {})))


class ConjunctionRankingTests(unittest.TestCase):
    def test_protocol_ranking_requested_only_where_supported(self):
        class Current:
            def add_conjunctions(self, n_top_features=5, max_rule_size=2, *, rnk_metric=None, rnk_weight=0.5):
                pass

        class Legacy:
            def add_conjunctions(self, n_top_features=5, max_rule_size=2, **kwargs):
                pass

        self.assertEqual(conjunction_kwargs(Current()), {"rnk_metric": "feature_weight"})
        self.assertEqual(conjunction_kwargs(Legacy()), {})


class OracleTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(ue.parse_rule("x1 < -0.99 & \nx6 = 0.0"), [(0, "<", -0.99), (5, "=", 0.0)])
        with self.assertRaises(ValueError):
            ue.parse_rule("x1 <= 0.5")
        with self.assertRaises(ValueError):
            ue.parse_rule("0.1 < x1 < 0.5")

    def test_oracle_matches_monte_carlo(self):
        rng = np.random.default_rng(11)
        x = np.array([0.3, -0.2, 0.7, 1.1, 0.0, 2.0])
        n = 400000
        for rule in ("x1 > 0.80", "x3 < -1.20", "x6 = 1.0", "x1 < -0.40 & \nx4 > 0.50", "x5 = 1.0 & \nx2 > 0.10"):
            X = np.tile(x, (n, 1))
            Z = np.column_stack([rng.normal(size=(n, 4)), rng.binomial(1, 0.3, n), rng.integers(0, 3, n)])
            mask = np.ones(n, bool)
            for k, op, v in ue.parse_rule(rule):
                X[:, k] = Z[:, k]
                mask &= (Z[:, k] < v) if op == "<" else (Z[:, k] > v) if op == ">" else np.isclose(Z[:, k], v)
            mc = ue.true_probability(X[mask]).mean()
            self.assertAlmostEqual(ue.oracle_value(x, rule), mc, delta=0.005, msg=rule)

    def test_regret_definition(self):
        c = case([(0, 0.9, 0.5), (1, 0.6, 0.1)], base=0.3)
        c["candidates"][0]["oracle_q"] = 0.4
        c["candidates"][1]["oracle_q"] = 0.7
        out = ue.case_outcomes(c)
        # P picks 0 (C=0.9 >= 0.5, acts, q=0.4): regret = 0.2 - (-0.1) = 0.3
        self.assertAlmostEqual(out["P_w1|regret_0.5"], 0.3)
        self.assertEqual(out["P_w1|harm_0.5"], 1.0)
        # A: S=0.5(1-U)+0.5C -> 0.7 vs 0.75 -> picks 1, acts, regret 0
        self.assertAlmostEqual(out["A_w05|regret_0.5"], 0.0)
        self.assertAlmostEqual(out["A_w05|optimism"], -0.1)
        self.assertEqual(ue.case_outcomes({**c, "base_prediction": 0.6}), None)


if __name__ == "__main__":
    unittest.main()
