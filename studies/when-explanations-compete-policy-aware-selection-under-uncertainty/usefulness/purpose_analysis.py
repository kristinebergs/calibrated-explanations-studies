"""Exploratory follow-up analyses E1-E3 (see PROTOCOL_FOLLOWUP.md).

Reads only the aligned unit records written by ``oracle_alignment.py`` and
writes ``evidence/usefulness_followup``. Selectors receive candidate
coordinates (C, l, h, U) and the factual C_0 only. Oracle fields (q_cond,
q_ce, true factual probability) are used exclusively by outcome functions.

    python usefulness/purpose_analysis.py
"""

from __future__ import annotations

import csv
import math
import pickle
import sys
from collections import defaultdict
from pathlib import Path
from typing import Iterable

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
for path in (str(STUDY), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

import usefulness_experiment as ue  # noqa: E402
from common_ensure import _min_max_scale, selection_score  # noqa: E402
from oracle_alignment import aligned_path  # noqa: E402

OUT = STUDY / "evidence" / "usefulness_followup"
PURPOSES = ("challenge", "reinforcement", "review")
TAU = 0.5
REVIEW_RADIUS = 0.1
RANKERS = ("PO", "AR", "IP")
MODES = ("explore", "conjugate")


# ---------------------------------------------------------------------------
# Selector-side information (no oracle fields)


def coordinates(case: dict, exclude_label_shift: bool = False) -> dict[int, dict]:
    """Valid candidates: index -> {C, U, l, h}. Never exposes oracle values."""
    out = {}
    for c in case["candidates"]:
        if exclude_label_shift and c.get("label_shift"):
            continue
        p, lo, hi = c.get("prediction"), c.get("low"), c.get("high")
        if p is None or lo is None or hi is None:
            continue
        if not all(math.isfinite(float(v)) for v in (p, lo, hi)) or hi < lo:
            continue
        out[int(c["candidate_index"])] = {"C": float(p), "U": float(hi) - float(lo), "l": float(lo), "h": float(hi)}
    return out


def factual_side(case: dict, tau: float = TAU) -> int:
    c0 = float(case["base_prediction"])
    return 0 if c0 == tau else (1 if c0 > tau else -1)


def direction(purpose: str, side: int) -> int:
    return {"challenge": -side, "reinforcement": side, "review": 0}[purpose]


def purpose_eligible(case: dict, coords: dict[int, dict], purpose: str, tau: float = TAU) -> set[int]:
    """Manuscript type eligibility; never uses oracle information."""
    c0 = float(case["base_prediction"])
    s = factual_side(case, tau)
    chosen = set()
    for i, v in coords.items():
        if purpose == "challenge" and (v["C"] - tau) * (c0 - tau) < 0:
            chosen.add(i)
        elif purpose == "reinforcement" and s * (v["C"] - tau) > 0 and abs(v["C"] - tau) > abs(c0 - tau):
            chosen.add(i)
        elif purpose == "review" and v["l"] <= tau <= v["h"]:
            chosen.add(i)
    return chosen


def ensured(case: dict, coords: dict[int, dict]) -> set[int]:
    u0 = case.get("base_uncertainty")
    if u0 is None or not math.isfinite(float(u0)):
        return set()
    return {i for i, v in coords.items() if v["U"] < float(u0)}


def _argmax(scores: dict[int, float]) -> int | None:
    finite = {i: s for i, s in scores.items() if math.isfinite(s)}
    if not finite:
        return None
    best = max(finite.values())
    tol = 1e-12 + 1e-9 * abs(best)
    return min(i for i, s in finite.items() if s >= best - tol)


def _criteria(coords: dict[int, dict], ids: Iterable[int], purpose: str, d: int, tau: float):
    """Purpose coordinate g (maximised) and U (minimised)."""
    ids = sorted(ids)
    if purpose == "review":
        g = [-abs(coords[i]["C"] - tau) for i in ids]
    else:
        g = [d * coords[i]["C"] for i in ids]
    return ids, np.asarray(g, float), np.asarray([coords[i]["U"] for i in ids], float)


def _front(g: np.ndarray, u: np.ndarray) -> np.ndarray:
    keep = []
    for a in range(len(g)):
        dominated = np.any((g >= g[a]) & (u <= u[a]) & ((g > g[a]) | (u < u[a])))
        keep.append(not dominated)
    return np.asarray(keep, bool)


def ideal_point(coords, ids, purpose, d, tau=TAU, metric="l1", normalisation="front") -> int | None:
    """Stępka-style selection on (g, U), oriented by purpose."""
    ids, g, u = _criteria(coords, ids, purpose, d, tau)
    if not ids:
        return None
    on_front = _front(g, u)
    ref = on_front if normalisation == "front" else np.ones_like(on_front)
    if normalisation == "raw":
        gn, un = g, u
        best_g, best_u = g[on_front].max(), u[on_front].min()
    else:
        def scale(v):
            lo, hi = v[ref].min(), v[ref].max()
            return np.zeros_like(v) if hi == lo else (v - lo) / (hi - lo)
        gn, un = scale(g), scale(u)
        best_g, best_u = gn[on_front].max(), un[on_front].min()
    gap_g, gap_u = best_g - gn, un - best_u
    dist = {"l1": gap_g + gap_u, "l2": np.sqrt(gap_g ** 2 + gap_u ** 2),
            "linf": np.maximum(gap_g, gap_u)}[metric]
    return _argmax({i: -float(dist[k]) for k, i in enumerate(ids) if on_front[k]})


def article(coords, ids, weight: float, normalisation: str = "raw", purpose: str | None = None,
            d: int = 0, tau: float = TAU) -> int | None:
    """Article score S_w on (C, U); weight already signed by direction."""
    ids = sorted(ids)
    if not ids:
        return None
    c = np.asarray([coords[i]["C"] for i in ids], float)
    u = np.asarray([coords[i]["U"] for i in ids], float)
    members = np.ones(len(ids), bool)
    if normalisation == "eligible":
        c, u = _min_max_scale(c), _min_max_scale(u)
    elif normalisation == "front":
        # The front of the purpose criteria; with d = +/-1 it is the front of (d*C, U).
        _, g, uu = _criteria(coords, ids, purpose or "challenge", d if d else 1, tau)
        members = _front(g, uu)
        def scale(v):
            lo, hi = v[members].min(), v[members].max()
            return np.zeros_like(v) if hi == lo else (v - lo) / (hi - lo)
        c, u = scale(c), scale(u)
    s = selection_score(c, u, weight)
    return _argmax({i: float(s[k]) for k, i in enumerate(ids) if members[k]})


def select(ranker: str, coords: dict, ids: set[int], purpose: str, side: int, tau: float = TAU,
           weight: float = 0.5, metric: str = "l1") -> int | None:
    """Purpose-oriented selectors of PROTOCOL_FOLLOWUP.md section 2."""
    if not ids:
        return None
    d = direction(purpose, side)
    if ranker == "B0":
        return article(coords, ids, 0.0)
    if ranker == "PO":
        if purpose == "review":
            return _argmax({i: -abs(coords[i]["C"] - tau) for i in ids})
        return article(coords, ids, float(d))
    if ranker == "AR":
        return article(coords, ids, 0.0 if purpose == "review" else weight * d)
    if ranker == "IP":
        return ideal_point(coords, ids, purpose, d, tau, metric)
    raise ValueError(ranker)


# ---------------------------------------------------------------------------
# Oracle-side outcomes


def oracle(case: dict) -> dict[int, dict]:
    return {int(c["candidate_index"]): {"q_cond": c["q_cond"], "q_ce": c["q_ce"]} for c in case["candidates"]}


def purpose_success(purpose: str, q: float, side: int, p0: float, tau: float = TAU,
                    radius: float = REVIEW_RADIUS) -> tuple[bool, float]:
    """(success, quality) of a stated condition with oracle probability q."""
    if purpose == "challenge":
        return side * (q - tau) < 0, -side * (q - tau)
    if purpose == "reinforcement":
        return side * (q - tau) > 0 and side * (q - p0) > 0, side * (q - p0)
    if purpose == "review":
        return abs(q - tau) <= radius, -abs(q - tau)
    raise ValueError(purpose)


# ---------------------------------------------------------------------------
# Loading and statistics


def load_units(replicates=None, cal_sizes=None) -> list[dict]:
    units = []
    for cal in (cal_sizes or ue.CAL_SIZES):
        for rep in (replicates if replicates is not None else range(ue.N_REPLICATES)):
            path = aligned_path(rep, cal)
            if not path.exists():
                raise SystemExit(f"Missing aligned unit {path}; run oracle_alignment.py")
            with path.open("rb") as stream:
                unit = pickle.load(stream)
            if unit.get("alignment", {}).get("max_abs_reconstruction_error", 1) > 1e-9:
                raise SystemExit(f"Unaligned unit {path}")
            units.append(unit)
    return units


def bootstrap(values: np.ndarray, draws: int = 10000, seed: int = 2027) -> tuple[float, float]:
    values = np.asarray(values, float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    means = values[rng.integers(0, len(values), size=(draws, len(values)))].mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def write(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _mean(values: list) -> float:
    values = [v for v in values if v is not None and math.isfinite(v)]
    return float(np.mean(values)) if values else float("nan")


def summarise(rows: list[dict], keys: tuple[str, ...], metrics: tuple[str, ...]) -> list[dict]:
    """Replicate-level rows -> mean and bootstrap interval per group."""
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    out = []
    for key, group in sorted(groups.items(), key=lambda kv: tuple(map(str, kv[0]))):
        row = dict(zip(keys, key))
        row["n_replicates"] = len(group)
        for m in metrics:
            v = np.asarray([g[m] for g in group], float)
            lo, hi = bootstrap(v)
            row[m] = float(np.nanmean(v)) if np.isfinite(v).any() else float("nan")
            row[f"{m}_ci_low"], row[f"{m}_ci_high"] = lo, hi
        out.append(row)
    return out


def contrasts(rows: list[dict], keys: tuple[str, ...], arm_field: str, pairs, metrics) -> list[dict]:
    """Paired replicate-level differences between arms."""
    index = {}
    for r in rows:
        index[tuple(r[k] for k in keys) + (r[arm_field], r["replicate"])] = r
    groups = {tuple(r[k] for k in keys) for r in rows}
    out = []
    for key in sorted(groups, key=lambda k: tuple(map(str, k))):
        for a, b in pairs:
            for m in metrics:
                diffs = []
                for rep in sorted({r["replicate"] for r in rows}):
                    ra, rb = index.get(key + (a, rep)), index.get(key + (b, rep))
                    if ra is None or rb is None:
                        continue
                    if math.isfinite(ra[m]) and math.isfinite(rb[m]):
                        diffs.append(ra[m] - rb[m])
                if not diffs:
                    continue
                d = np.asarray(diffs)
                lo, hi = bootstrap(d)
                out.append({**dict(zip(keys, key)), "contrast": f"{a} - {b}", "metric": m,
                            "n_replicates": len(d), "mean_difference": float(d.mean()),
                            "ci_low": lo, "ci_high": hi, "n_lower": int((d < -1e-12).sum()),
                            "n_higher": int((d > 1e-12).sum())})
    return out


# ---------------------------------------------------------------------------
# E1: purpose-conditioned suitability


def e1_case(case: dict, purpose: str, tau: float, radius: float, exclude_shift: bool,
            rankers=RANKERS, weight: float = 0.5, metric: str = "l1") -> list[dict] | None:
    side = factual_side(case, tau)
    if side == 0:
        return None
    coords = coordinates(case, exclude_shift)
    truth = oracle(case)
    p0 = float(case["true_factual_probability"])
    eligible = purpose_eligible(case, coords, purpose, tau)
    rows = []
    for condition, ids in (("eligible", eligible), ("all_valid", set(coords))):
        for ranker in rankers + (("B0",) if condition == "eligible" else ()):
            chosen = select(ranker, coords, ids, purpose, side, tau, weight, metric)
            if chosen is None:
                rows.append({"condition": condition, "ranker": ranker, "returned": 0,
                             "success": None, "quality": None})
                continue
            ok, quality = purpose_success(purpose, truth[chosen]["q_cond"], side, p0, tau, radius)
            rows.append({"condition": condition, "ranker": ranker, "returned": 1,
                         "success": int(ok), "quality": quality})
    return rows


def e1(units: list[dict], *, tau: float = TAU, radius: float = REVIEW_RADIUS, exclude_shift: bool = False,
       purposes=PURPOSES, rankers=RANKERS, modes=MODES) -> list[dict]:
    """Replicate-level E1 rows."""
    rows = []
    for unit in units:
        for mode in modes:
            for purpose in purposes:
                acc = defaultdict(lambda: {"n": 0, "returned": 0, "success": 0, "quality": []})
                for case in unit["modes"][mode]:
                    result = e1_case(case, purpose, tau, radius, exclude_shift, rankers)
                    if result is None:
                        continue
                    for r in result:
                        a = acc[(r["condition"], r["ranker"])]
                        a["n"] += 1
                        a["returned"] += r["returned"]
                        if r["returned"]:
                            a["success"] += r["success"]
                            a["quality"].append(r["quality"])
                for (condition, ranker), a in acc.items():
                    rows.append({"calibration_size": unit["calibration_size"], "mode": mode,
                                 "purpose": purpose, "condition": condition, "ranker": ranker,
                                 "replicate": unit["replicate"], "n_cases": a["n"],
                                 "empty_rate": 1 - a["returned"] / a["n"],
                                 "conditional_success": a["success"] / a["returned"] if a["returned"] else float("nan"),
                                 "overall_success": a["success"] / a["n"],
                                 "oracle_quality": _mean(a["quality"])})
    return rows


# ---------------------------------------------------------------------------
# E2: post-selection reliability


E2_SELECTORS = ("random", "PO", "minwidth", "AR", "IP")


def e2_select(name: str, coords, ids, purpose, side):
    if name == "minwidth":
        return article(coords, ids, 0.0)
    return select(name, coords, ids, purpose, side)


def e2(units: list[dict], exclude_shift: bool = False) -> tuple[list[dict], list[dict], list[dict]]:
    rows, reliability, association = [], [], []
    bins = defaultdict(lambda: [0, 0.0, 0.0])
    for unit in units:
        for mode in MODES:
            assoc = defaultdict(list)
            for purpose in ("challenge", "reinforcement"):
                acc = defaultdict(lambda: defaultdict(list))
                for case in unit["modes"][mode]:
                    side = factual_side(case)
                    if side == 0:
                        continue
                    coords = coordinates(case, exclude_shift)
                    truth = oracle(case)
                    elig = purpose_eligible(case, coords, purpose)
                    ens = elig & ensured(case, coords)
                    if not ens:
                        continue  # identical case set for both eligibility variants
                    for setting, ids in (("purpose", elig), ("purpose_ensured", ens)):
                        for name in E2_SELECTORS:
                            if name == "random":
                                errs = [coords[i]["C"] - truth[i]["q_ce"] for i in ids]
                                values = {"abs_error": np.mean(np.abs(errs)), "sq_error": np.mean(np.square(errs)),
                                          "signed_error": np.mean(errs),
                                          "width": np.mean([coords[i]["U"] for i in ids])}
                            else:
                                j = e2_select(name, coords, ids, purpose, side)
                                err = coords[j]["C"] - truth[j]["q_ce"]
                                values = {"abs_error": abs(err), "sq_error": err ** 2, "signed_error": err,
                                          "width": coords[j]["U"]}
                                if setting == "purpose":
                                    b = min(int(coords[j]["C"] * 10), 9)
                                    cell = bins[(unit["calibration_size"], mode, purpose, name, b)]
                                    cell[0] += 1
                                    cell[1] += coords[j]["C"]
                                    cell[2] += truth[j]["q_ce"]
                            for k, v in values.items():
                                acc[(setting, name)][k].append(float(v))
                for (setting, name), metrics in acc.items():
                    rows.append({"calibration_size": unit["calibration_size"], "mode": mode,
                                 "purpose": purpose, "setting": setting, "selector": name,
                                 "replicate": unit["replicate"], "n_cases": len(metrics["abs_error"]),
                                 **{k: float(np.mean(v)) for k, v in metrics.items()}})
            # Within-set association between width and estimation error (all valid candidates).
            from scipy.stats import spearmanr
            for case in unit["modes"][mode]:
                coords = coordinates(case, exclude_shift)
                truth = oracle(case)
                if len(coords) < 3:
                    continue
                ids = sorted(coords)
                u = np.asarray([coords[i]["U"] for i in ids])
                e = np.asarray([abs(coords[i]["C"] - truth[i]["q_ce"]) for i in ids])
                if np.ptp(u) > 0 and np.ptp(e) > 0:
                    assoc["spearman"].append(float(spearmanr(u, e).statistic))
                median = np.median(u)
                if (u < median).any() and (u >= median).any():
                    assoc["narrow_minus_wide_abs_error"].append(float(e[u < median].mean() - e[u >= median].mean()))
            association.append({"calibration_size": unit["calibration_size"], "mode": mode,
                                "replicate": unit["replicate"],
                                "mean_spearman_width_abs_error": _mean(assoc["spearman"]),
                                "n_cases_spearman": len(assoc["spearman"]),
                                "narrow_minus_wide_abs_error": _mean(assoc["narrow_minus_wide_abs_error"])})
    for (cal, mode, purpose, name, b), (n, sc, sq) in sorted(bins.items()):
        reliability.append({"calibration_size": cal, "mode": mode, "purpose": purpose, "selector": name,
                            "bin": f"[{b / 10:.1f},{(b + 1) / 10:.1f})", "n": n,
                            "mean_C": sc / n, "mean_q_ce": sq / n})
    return rows, reliability, association


# ---------------------------------------------------------------------------
# E3: sensitivity and mechanism


def e3_weights(units) -> list[dict]:
    rows = []
    for unit in units:
        for mode in MODES:
            for purpose in ("challenge", "reinforcement"):
                acc = defaultdict(lambda: defaultdict(list))
                for case in unit["modes"][mode]:
                    side = factual_side(case)
                    if side == 0:
                        continue
                    coords = coordinates(case)
                    truth = oracle(case)
                    p0 = float(case["true_factual_probability"])
                    elig = purpose_eligible(case, coords, purpose)
                    if not elig:
                        continue
                    d = direction(purpose, side)
                    for w in [round(0.1 * k, 1) for k in range(11)]:
                        j = article(coords, elig, w * d)
                        ok, quality = purpose_success(purpose, truth[j]["q_cond"], side, p0)
                        acc[w]["success"].append(int(ok))
                        acc[w]["quality"].append(quality)
                        acc[w]["abs_error"].append(abs(coords[j]["C"] - truth[j]["q_ce"]))
                for w, m in acc.items():
                    rows.append({"calibration_size": unit["calibration_size"], "mode": mode, "purpose": purpose,
                                 "abs_weight": w, "replicate": unit["replicate"],
                                 "conditional_success": _mean(m["success"]), "oracle_quality": _mean(m["quality"]),
                                 "abs_error_q_ce": _mean(m["abs_error"])})
    return rows


def e3_normalisation(units) -> tuple[list[dict], dict]:
    rows = []
    agree = [0, 0]
    variants = [("AR", n, None) for n in ("raw", "eligible", "front")] + \
               [("IP", n, m) for n in ("raw", "eligible", "front") for m in ("l1", "l2", "linf")]
    for unit in units:
        for mode in MODES:
            for purpose in ("challenge", "reinforcement"):
                acc = defaultdict(lambda: defaultdict(list))
                for case in unit["modes"][mode]:
                    side = factual_side(case)
                    if side == 0:
                        continue
                    coords = coordinates(case)
                    truth = oracle(case)
                    p0 = float(case["true_factual_probability"])
                    elig = purpose_eligible(case, coords, purpose)
                    if not elig:
                        continue
                    d = direction(purpose, side)
                    picks = {}
                    for ranker, norm, metric in variants:
                        if ranker == "AR":
                            j = article(coords, elig, 0.5 * d, norm, purpose, d)
                        else:
                            j = ideal_point(coords, elig, purpose, d, TAU, metric, norm)
                        picks[(ranker, norm, metric)] = j
                        ok, quality = purpose_success(purpose, truth[j]["q_cond"], side, p0)
                        acc[(ranker, norm, metric)]["success"].append(int(ok))
                        acc[(ranker, norm, metric)]["quality"].append(quality)
                    agree[0] += picks[("AR", "front", None)] == picks[("IP", "front", "l1")]
                    agree[1] += 1
                for (ranker, norm, metric), m in acc.items():
                    rows.append({"calibration_size": unit["calibration_size"], "mode": mode, "purpose": purpose,
                                 "selector": ranker if metric is None else f"IP_{metric}", "normalisation": norm,
                                 "replicate": unit["replicate"], "conditional_success": _mean(m["success"]),
                                 "oracle_quality": _mean(m["quality"])})
    return rows, {"cases": agree[1], "identical_AR_front_vs_IP_L1": agree[0]}


def e3_regret(units) -> list[dict]:
    """Original regret experiment, decomposed (q = q_cond, as in PROTOCOL.md)."""
    rows = []
    for unit in units:
        for mode in MODES:
            acc = defaultdict(lambda: defaultdict(list))
            for case in unit["modes"][mode]:
                c0 = float(case["base_prediction"])
                if c0 >= 0.5:
                    continue
                coords = coordinates(case)
                truth = oracle(case)
                elig = {i for i, v in coords.items() if v["C"] > c0}
                if not elig:
                    continue
                best = max(truth[i]["q_cond"] for i in elig)
                picks = {"P_w1": article(coords, elig, 1.0), "A_w05": article(coords, elig, 0.5),
                         "I_stepka_l1": ideal_point(coords, elig, "challenge", 1)}
                for name, j in picks.items():
                    q, c = truth[j]["q_cond"], coords[j]["C"]
                    for cost in ue.COSTS:
                        selection = max(0.0, best - cost) - max(0.0, q - cost)
                        decision = max(0.0, q - cost) - ((q - cost) if c >= cost else 0.0)
                        acc[(name, cost)]["regret"].append(selection + decision)
                        acc[(name, cost)]["selection_loss"].append(selection)
                        acc[(name, cost)]["decision_loss"].append(decision)
            for (name, cost), m in acc.items():
                rows.append({"calibration_size": unit["calibration_size"], "mode": mode, "selector": name,
                             "cost": cost, "replicate": unit["replicate"],
                             **{k: _mean(v) for k, v in m.items()}})
    return rows


def estimand_gap(units) -> list[dict]:
    rows = []
    for unit in units:
        for mode in MODES:
            ce_err, gap, cond_err, shift, n = [], [], [], 0, 0
            for case in unit["modes"][mode]:
                for c in case["candidates"]:
                    n += 1
                    shift += bool(c.get("label_shift"))
                    ce_err.append(c["prediction"] - c["q_ce"])
                    gap.append(c["q_ce"] - c["q_cond"])
                    cond_err.append(c["prediction"] - c["q_cond"])
            rows.append({"calibration_size": unit["calibration_size"], "mode": mode, "replicate": unit["replicate"],
                         "n_candidates": n, "label_shift_pct": 100 * shift / n,
                         "mean_C_minus_q_ce": float(np.mean(ce_err)), "mean_abs_C_minus_q_ce": float(np.mean(np.abs(ce_err))),
                         "mean_q_ce_minus_q_cond": float(np.mean(gap)), "mean_abs_q_ce_minus_q_cond": float(np.mean(np.abs(gap))),
                         "mean_abs_C_minus_q_cond": float(np.mean(np.abs(cond_err)))})
    return rows


# ---------------------------------------------------------------------------


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    units = load_units()
    keys = ("calibration_size", "mode", "purpose", "condition", "ranker")
    metrics = ("empty_rate", "conditional_success", "overall_success", "oracle_quality")

    gap = estimand_gap(units)
    write(OUT / "estimand_gap_replicates.csv", gap)
    write(OUT / "estimand_gap.csv", summarise(gap, ("calibration_size", "mode"),
                                              tuple(k for k in gap[0] if k not in ("calibration_size", "mode", "replicate"))))

    for label, exclude in (("", False), ("_no_label_shift", True)):
        rows = e1(units, exclude_shift=exclude)
        write(OUT / f"e1_replicates{label}.csv", rows)
        write(OUT / f"e1_summary{label}.csv", summarise(rows, keys, metrics))
        eligible = [r for r in rows if r["condition"] == "eligible"]
        c1 = contrasts(eligible, ("calibration_size", "mode", "purpose"), "ranker",
                       (("AR", "PO"), ("AR", "IP"), ("IP", "PO"), ("AR", "B0")), ("conditional_success", "oracle_quality"))
        tagged = [{**r, "arm": f"{r['ranker']}|{r['condition']}"} for r in rows]
        c2 = contrasts(tagged, ("calibration_size", "mode", "purpose"), "arm",
                       tuple((f"{k}|eligible", f"{k}|all_valid") for k in RANKERS),
                       ("empty_rate", "conditional_success", "overall_success", "oracle_quality"))
        write(OUT / f"e1_contrasts_rankers{label}.csv", c1)
        write(OUT / f"e1_contrasts_eligibility{label}.csv", c2)

        e2_rows, reliability, association = e2(units, exclude_shift=exclude)
        write(OUT / f"e2_replicates{label}.csv", e2_rows)
        write(OUT / f"e2_summary{label}.csv", summarise(e2_rows, ("calibration_size", "mode", "purpose", "setting", "selector"),
                                                         ("abs_error", "sq_error", "signed_error", "width")))
        e2_pairs = tuple((a, "random") for a in ("PO", "minwidth", "AR", "IP")) + (("AR", "PO"), ("minwidth", "PO"))
        write(OUT / f"e2_contrasts_selectors{label}.csv",
              contrasts(e2_rows, ("calibration_size", "mode", "purpose", "setting"), "selector", e2_pairs,
                        ("abs_error", "sq_error", "signed_error", "width")))
        tagged = [{**r, "arm": f"{r['selector']}|{r['setting']}"} for r in e2_rows]
        write(OUT / f"e2_contrasts_ensured{label}.csv",
              contrasts(tagged, ("calibration_size", "mode", "purpose"), "arm",
                        tuple((f"{s}|purpose_ensured", f"{s}|purpose") for s in E2_SELECTORS),
                        ("abs_error", "sq_error", "signed_error", "width")))
        write(OUT / f"e2_reliability_bins{label}.csv", reliability)
        write(OUT / f"e2_width_error_association{label}.csv",
              summarise(association, ("calibration_size", "mode"),
                        ("mean_spearman_width_abs_error", "narrow_minus_wide_abs_error")))

    # E3
    w = e3_weights(units)
    write(OUT / "e3_weight_grid.csv", summarise(w, ("calibration_size", "mode", "purpose", "abs_weight"),
                                                  ("conditional_success", "oracle_quality", "abs_error_q_ce")))
    sens = []
    for tau in (0.4, 0.5, 0.6):
        for r in e1(units, tau=tau, purposes=("challenge", "reinforcement")):
            sens.append({**r, "tau": tau, "review_radius": None})
    for radius in (0.05, 0.10, 0.15):
        for r in e1(units, radius=radius, purposes=("review",)):
            sens.append({**r, "tau": TAU, "review_radius": radius})
    write(OUT / "e3_boundary_sensitivity.csv",
          summarise(sens, ("calibration_size", "mode", "purpose", "tau", "review_radius", "condition", "ranker"), metrics))
    norm_rows, agreement = e3_normalisation(units)
    write(OUT / "e3_normalisation.csv",
          summarise(norm_rows, ("calibration_size", "mode", "purpose", "selector", "normalisation"),
                    ("conditional_success", "oracle_quality")))
    write(OUT / "e3_equivalence_check.csv", [agreement])
    regret = e3_regret(units)
    write(OUT / "e3_regret_decomposition.csv",
          summarise(regret, ("calibration_size", "mode", "selector", "cost"), ("regret", "selection_loss", "decision_loss")))
    print("equivalence:", agreement)


if __name__ == "__main__":
    main()
