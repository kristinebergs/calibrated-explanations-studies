"""Recompute the manuscript's δ-CLUE figures from the archived CSV outputs.

Reads only the CSV files in ``delta_clue/full_delta_clue`` (the pickle is not
needed) and writes ``evidence/delta_clue``. The archive covers the 25 binary
datasets of the historical registry; the manuscript reports the five binary
datasets of Appendix B. Both universes are summarised.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SRC = HERE / "full_delta_clue"
OUT = HERE.parent / "evidence" / "delta_clue"
APPENDIX_B_BINARY = ("diabetes", "german", "kc1", "pc4", "ttt")
MANUSCRIPT = {"cases_with_candidates_pct": 85.2, "cases_with_multiple_pct": 84.8,
              "mean_set_size": 16.08, "wm05_vs_w05": 11.3, "w0_vs_w1": 12.7}


def summarize(keep: list[str], label: str, case: pd.DataFrame, policy: pd.DataFrame) -> list[dict]:
    c = case[case.dataset.isin(keep)]
    p = policy[policy.dataset.isin(keep)]
    rows = [{"universe": label, "measure": "n_datasets", "value": len(keep)},
            {"universe": label, "measure": "n_test_cases", "value": len(c)},
            {"universe": label, "measure": "cases_with_candidates_pct", "value": 100 * (c.n_candidates > 0).mean()},
            {"universe": label, "measure": "cases_with_multiple_pct", "value": 100 * (c.n_candidates > 1).mean()},
            {"universe": label, "measure": "mean_set_size_all_cases", "value": c.n_candidates.mean()},
            {"universe": label, "measure": "mean_set_size_cases_with_candidates",
             "value": c[c.n_candidates > 0].n_candidates.mean()}]
    for comparison, g in p.groupby("comparison"):
        rows.append({"universe": label, "measure": f"{comparison}_disagree_pct_dataset_mean", "value": g.disagree_pct.mean()})
        rows.append({"universe": label, "measure": f"{comparison}_disagree_pct_pooled_cases",
                     "value": 100 * g.n_disagree.sum() / g.n_valid_cases.sum()})
        rows.append({"universe": label, "measure": f"{comparison}_dataset_min_pct", "value": g.disagree_pct.min()})
        rows.append({"universe": label, "measure": f"{comparison}_dataset_max_pct", "value": g.disagree_pct.max()})
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    case = pd.read_csv(SRC / "case_level_results.csv")
    policy = pd.read_csv(SRC / "policy_disagreement_by_dataset.csv")
    selections = pd.read_csv(SRC / "policy_selections.csv")
    all_names = sorted(case.dataset.unique())
    rows = summarize(list(APPENDIX_B_BINARY), "appendix_b_binary_5", case, policy)
    rows += summarize(all_names, "historical_binary_25", case, policy)
    with (OUT / "delta_clue_summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["universe", "measure", "value"])
        writer.writeheader()
        writer.writerows(rows)
    per_dataset = policy[policy.dataset.isin(APPENDIX_B_BINARY)]
    per_dataset.to_csv(OUT / "delta_clue_appendix_b_by_dataset.csv", index=False)

    five = {r["measure"]: r["value"] for r in rows if r["universe"] == "appendix_b_binary_5"}
    check = {
        "cases_with_candidates_pct": five["cases_with_candidates_pct"],
        "cases_with_multiple_pct": five["cases_with_multiple_pct"],
        "mean_set_size": five["mean_set_size_all_cases"],
        "wm05_vs_w05": five["wm05_vs_w05_disagree_pct_dataset_mean"],
        "w0_vs_w1": five["u_only_vs_c_only_disagree_pct_dataset_mean"],
    }
    reproduced = {k: bool(round(check[k], 2 if k == "mean_set_size" else 1) == v) for k, v in MANUSCRIPT.items()}
    # Stored scores: equal to the article score up to a constant -|w| for w<0
    # (the CE helper offset), which does not change the argmax.
    w = selections.w.to_numpy()
    direction = np.where(w >= 0, selections.selected_C, 1 - selections.selected_C)
    article = (1 - np.abs(w)) * (1 - selections.selected_U) + np.abs(w) * direction
    offset = selections.selected_score.to_numpy() - article
    merged = selections.merge(case, on=["dataset", "case_index"])
    report = {"manuscript_values": MANUSCRIPT, "recomputed": check, "reproduced": reproduced,
              "score_offset_by_weight": {str(k): [float(offset[w == k].min()), float(offset[w == k].max())]
                                         for k in sorted(set(w))},
              "selected_entropy_below_factual_share": float((merged.selected_U < merged.factual_U).mean())}
    (OUT / "delta_clue_reproduction.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
