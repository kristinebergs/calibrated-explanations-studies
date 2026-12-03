"""Synthetic checks of the E1-E3 follow-up logic; never empirical results."""

import sys
import unittest
from pathlib import Path

import numpy as np

STUDY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY))
sys.path.insert(0, str(STUDY / "usefulness"))
import oracle_alignment as oa  # noqa: E402
import purpose_analysis as pa  # noqa: E402


def case(c0, cands, *, u0=0.3, p0=None):
    """cands: (C, low, high[, q_cond, q_ce, label_shift])."""
    out = {"base_prediction": c0, "base_uncertainty": u0,
           "true_factual_probability": c0 if p0 is None else p0, "candidates": []}
    for i, c in enumerate(cands):
        C, lo, hi = c[:3]
        q = c[3] if len(c) > 3 else C
        out["candidates"].append({"candidate_index": i, "prediction": C, "low": lo, "high": hi,
                                  "q_cond": q, "q_ce": c[4] if len(c) > 4 else q,
                                  "label_shift": bool(c[5]) if len(c) > 5 else False})
    return out


class PurposeDefinitions(unittest.TestCase):
    def test_eligibility_both_factual_directions(self):
        pos = case(0.7, [(0.3, 0.2, 0.4), (0.8, 0.75, 0.85), (0.6, 0.45, 0.65), (0.65, 0.6, 0.7)])
        coords = pa.coordinates(pos)
        self.assertEqual(pa.purpose_eligible(pos, coords, "challenge"), {0})
        self.assertEqual(pa.purpose_eligible(pos, coords, "reinforcement"), {1})
        self.assertEqual(pa.purpose_eligible(pos, coords, "review"), {2})
        neg = case(0.3, [(0.7, 0.6, 0.8), (0.2, 0.15, 0.25), (0.35, 0.3, 0.4)])
        coords = pa.coordinates(neg)
        self.assertEqual(pa.purpose_eligible(neg, coords, "challenge"), {0})
        self.assertEqual(pa.purpose_eligible(neg, coords, "reinforcement"), {1})
        self.assertEqual(pa.factual_side(case(0.5, [])), 0)

    def test_oracle_success_and_quality(self):
        self.assertEqual(pa.purpose_success("challenge", 0.3, +1, 0.7), (True, pa.TAU - 0.3))
        self.assertFalse(pa.purpose_success("challenge", 0.6, +1, 0.7)[0])
        self.assertTrue(pa.purpose_success("challenge", 0.6, -1, 0.3)[0])
        # Reinforcement must exceed the TRUE factual probability, on the factual side.
        self.assertTrue(pa.purpose_success("reinforcement", 0.8, +1, 0.7)[0])
        self.assertFalse(pa.purpose_success("reinforcement", 0.65, +1, 0.7)[0])
        self.assertTrue(pa.purpose_success("reinforcement", 0.1, -1, 0.2)[0])
        self.assertTrue(pa.purpose_success("review", 0.58, +1, 0.7)[0])
        self.assertFalse(pa.purpose_success("review", 0.62, +1, 0.7)[0])


class Selectors(unittest.TestCase):
    def test_orientation_follows_purpose(self):
        # Factual positive: challenge must seek LOW C, reinforcement HIGH C.
        c = case(0.7, [(0.1, 0.05, 0.3), (0.4, 0.38, 0.42), (0.95, 0.9, 1.0), (0.8, 0.79, 0.81)])
        coords = pa.coordinates(c)
        allv = set(coords)
        self.assertEqual(pa.select("PO", coords, allv, "challenge", +1), 0)
        self.assertEqual(pa.select("PO", coords, allv, "reinforcement", +1), 2)
        self.assertIn(pa.select("IP", coords, allv, "challenge", +1), {0, 1})
        self.assertIn(pa.select("IP", coords, allv, "reinforcement", +1), {2, 3})
        # Factual negative mirrors it.
        self.assertEqual(pa.select("PO", coords, allv, "challenge", -1), 2)
        self.assertEqual(pa.select("PO", coords, allv, "review", +1), 1)
        self.assertEqual(pa.select("AR", coords, allv, "review", +1), 3)

    def test_empty_sets_abstain(self):
        c = case(0.7, [(0.8, 0.75, 0.85)])
        coords = pa.coordinates(c)
        for ranker in ("PO", "AR", "IP", "B0"):
            self.assertIsNone(pa.select(ranker, coords, set(), "challenge", +1))
        rows = pa.e1_case(c, "challenge", 0.5, 0.1, False)
        elig = {r["ranker"]: r for r in rows if r["condition"] == "eligible"}
        self.assertTrue(all(r["returned"] == 0 and r["success"] is None for r in elig.values()))
        allv = [r for r in rows if r["condition"] == "all_valid"]
        self.assertTrue(all(r["returned"] == 1 for r in allv))

    def test_selectors_never_read_oracle(self):
        base = [(0.2, 0.1, 0.3), (0.35, 0.3, 0.4), (0.9, 0.85, 0.95)]
        a = case(0.7, [b + (0.0, 0.0) for b in base])
        b = case(0.7, [b + (1.0, 1.0) for b in base])
        for ranker in ("PO", "AR", "IP", "B0"):
            for purpose in pa.PURPOSES:
                ca, cb = pa.coordinates(a), pa.coordinates(b)
                self.assertEqual(pa.select(ranker, ca, set(ca), purpose, +1),
                                 pa.select(ranker, cb, set(cb), purpose, +1))

    def test_fair_comparison_uses_identical_eligible_sets(self):
        c = case(0.7, [(0.3, 0.2, 0.4, 0.45), (0.2, 0.0, 0.5, 0.6), (0.8, 0.7, 0.9, 0.9)])
        rows = pa.e1_case(c, "challenge", 0.5, 0.1, False)
        eligible = [r for r in rows if r["condition"] == "eligible"]
        self.assertEqual({r["returned"] for r in eligible}, {1})
        # Candidate 2 is not counter-oriented, so no ranker may return it on the eligible set.
        coords = pa.coordinates(c)
        elig = pa.purpose_eligible(c, coords, "challenge")
        for ranker in ("PO", "AR", "IP", "B0"):
            self.assertIn(pa.select(ranker, coords, elig, "challenge", +1), elig)

    def test_l1_ideal_point_equals_front_normalised_article_score(self):
        rng = np.random.default_rng(7)
        for _ in range(300):
            pts = rng.uniform(size=(9, 2))
            c = case(0.7, [(float(p), float(p) - float(u) / 2, float(p) + float(u) / 2) for p, u in pts])
            coords = pa.coordinates(c)
            for d in (1, -1):
                ip = pa.ideal_point(coords, set(coords), "challenge", d, metric="l1")
                ar = pa.article(coords, set(coords), 0.5 * d, "front", "challenge", d)
                self.assertEqual(ip, ar)

    def test_label_shift_exclusion(self):
        c = case(0.7, [(0.3, 0.2, 0.4, 0.3, 0.3, True), (0.4, 0.35, 0.45)])
        self.assertEqual(set(pa.coordinates(c, exclude_label_shift=True)), {1})


class RandomAndRegret(unittest.TestCase):
    def test_random_is_exact_expectation(self):
        c = case(0.7, [(0.3, 0.2, 0.4, 0.3, 0.1), (0.2, 0.1, 0.25, 0.2, 0.4)], u0=0.5)
        unit = {"calibration_size": 100, "replicate": 0, "modes": {"explore": [c], "conjugate": [c]}}
        rows, _, _ = pa.e2([unit])
        r = next(r for r in rows if r["selector"] == "random" and r["setting"] == "purpose"
                 and r["purpose"] == "challenge" and r["mode"] == "explore")
        self.assertAlmostEqual(r["abs_error"], (0.2 + 0.2) / 2)
        self.assertAlmostEqual(r["signed_error"], (0.2 - 0.2) / 2)
        self.assertAlmostEqual(r["width"], (0.2 + 0.15) / 2)

    def test_regret_decomposes(self):
        c = case(0.3, [(0.9, 0.7, 1.0, 0.4), (0.6, 0.55, 0.65, 0.7)])
        unit = {"calibration_size": 100, "replicate": 0, "modes": {"explore": [c], "conjugate": [c]}}
        rows = pa.e3_regret([unit])
        p = next(r for r in rows if r["selector"] == "P_w1" and r["cost"] == 0.5 and r["mode"] == "explore")
        # P picks C=0.9 (q=0.4): acts, realised -0.1; best attainable 0.2 -> regret 0.3.
        self.assertAlmostEqual(p["regret"], 0.3)
        self.assertAlmostEqual(p["selection_loss"], 0.2)
        self.assertAlmostEqual(p["decision_loss"], 0.1)


class OracleSemantics(unittest.TestCase):
    def test_ce_category_mapping(self):
        values = np.array([0.0, 1.0, 2.0])
        self.assertEqual(oa.ce_category(values, 2.0, 0.0), 0.0)
        self.assertEqual(oa.ce_category(values, 2.0, 1.0), 1.0)
        self.assertEqual(oa.ce_category(values, 0.0, 2.0), 1.0)  # shifted label
        self.assertEqual(oa.ce_category(values, 1.0, 2.0), 1.0)
        with self.assertRaises(ValueError):
            oa.ce_category(values, 0.0, 0.0)

    def test_replacement_points(self):
        x = np.array([0.0, 0.0, 0.0, 0.0, 1.0, 0.0])
        x_cal = np.tile(np.arange(10.0)[:, None], (1, 6))
        bounds = np.array([[2.5, 6.5]] * 6)
        fv = {4: np.array([0.0, 1.0]), 5: np.array([0.0, 1.0, 2.0])}
        X, shifted = oa.replacement_points(x, "x1 < 2.50", bounds, x_cal, fv, [25, 50, 75])
        np.testing.assert_allclose(sorted(X[:, 0]), np.percentile([0, 1, 2], [25, 50, 75]))
        self.assertFalse(shifted)
        X, shifted = oa.replacement_points(x, "x2 > 6.50 & \nx6 = 2.0", bounds, x_cal, fv, [25, 50, 75])
        self.assertEqual(len(X), 3)
        self.assertTrue(np.all(X[:, 5] == 2.0))  # conjunctions use the stated category
        self.assertFalse(shifted)
        original = oa.CATEGORICAL_LABEL_SHIFT
        try:
            oa.CATEGORICAL_LABEL_SHIFT = True  # CE < 1.1.1 (issue #270)
            X, shifted = oa.replacement_points(x, "x6 = 2.0", bounds, x_cal, fv, [25, 50, 75])
            self.assertTrue(shifted)
            self.assertEqual(X[0, 5], 1.0)
            oa.CATEGORICAL_LABEL_SHIFT = False  # CE >= 1.1.1
            X, shifted = oa.replacement_points(x, "x6 = 2.0", bounds, x_cal, fv, [25, 50, 75])
            self.assertFalse(shifted)
            self.assertEqual(X[0, 5], 2.0)
        finally:
            oa.CATEGORICAL_LABEL_SHIFT = original
        with self.assertRaises(ValueError):
            oa.replacement_points(x, "x1 < 2.40", bounds, x_cal, fv, [25, 50, 75])


if __name__ == "__main__":
    unittest.main()
