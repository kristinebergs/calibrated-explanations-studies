"""Compact LaTeX tables from the E1-E3 CSV outputs (no recomputation).

    python usefulness/make_tables.py
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("WEC_EVIDENCE") or HERE.parent / "evidence").resolve() / "usefulness_followup"
PURPOSE = {"challenge": "Challenge", "reinforcement": "Reinforcement", "review": "Review"}
MODE = {"explore": "single", "conjugate": "conj."}


def read(name: str) -> list[dict]:
    with (OUT / name).open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def pct(v: str) -> str:
    return f"{100 * float(v):.1f}"


def ci(row: dict, m: str, scale: float = 100, digits: int = 1) -> str:
    return f"{scale * float(row[m]):.{digits}f} [{scale * float(row[m + '_ci_low']):.{digits}f}, {scale * float(row[m + '_ci_high']):.{digits}f}]"


def purpose_table(cal: str = "100") -> str:
    rows = {(r["mode"], r["purpose"], r["condition"], r["ranker"]): r
            for r in read("e1_summary.csv") if r["calibration_size"] == cal}
    lines = [r"\begin{table}[ht]", r"\centering", r"\small",
             r"\caption{Explanatory-purpose suitability in the synthetic study (known data-generating process, "
             r"20 replicates, calibration size 100). Eligible sets follow the manuscript's types: counter-oriented "
             r"(challenge), super-oriented (reinforcement) and potential (review). Success is judged by the oracle "
             r"probability of the stated condition: crossing the factual decision boundary (challenge), exceeding the "
             r"true factual probability on the factual side (reinforcement), or lying in $[0.4,0.6]$ (review). "
             r"PO: purpose-matched prediction-only ($w=\pm1$; boundary proximity for review); AR: article signed "
             r"ranking ($w=\pm0.5$; $w=0$ for review); IP: Stępka-inspired L1 ideal point; B0: minimum width. "
             r"Cond.: success among returned explanations; Overall: successes over all cases (abstention counts as "
             r"failure). The last two columns apply AR without eligibility. Exploratory; 95\% replicate-bootstrap "
             r"intervals in the supplementary CSV files.}",
             r"\label{tab:purpose-suitability}", r"\begin{tabular}{llrrrrrrrr}", r"\hline",
             r" & & & \multicolumn{4}{c}{Cond. success (\%), eligible set} & Overall (\%) & \multicolumn{2}{c}{AR, all candidates} \\",
             r"Purpose & Mode & Empty (\%) & PO & AR & IP & B0 & AR & Cond. & Overall \\", r"\hline"]
    for purpose in ("challenge", "reinforcement", "review"):
        for mode in ("explore", "conjugate"):
            g = lambda c, k: rows[(mode, purpose, c, k)]  # noqa: E731
            lines.append(f"{PURPOSE[purpose]} & {MODE[mode]} & {pct(g('eligible', 'AR')['empty_rate'])} & "
                         + " & ".join(pct(g("eligible", k)["conditional_success"]) for k in ("PO", "AR", "IP", "B0"))
                         + f" & {pct(g('eligible', 'AR')['overall_success'])} & "
                         f"{pct(g('all_valid', 'AR')['conditional_success'])} & {pct(g('all_valid', 'AR')['overall_success'])} " + r"\\")
    lines += [r"\hline", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines) + "\n"


def reliability_table(cal: str = "100") -> str:
    rows = {(r["mode"], r["purpose"], r["setting"], r["selector"]): r
            for r in read("e2_summary.csv") if r["calibration_size"] == cal}
    assoc = {r["mode"]: r for r in read("e2_width_error_association.csv") if r["calibration_size"] == cal}
    lines = [r"\begin{table}[ht]", r"\centering", r"\small",
             r"\caption{Post-selection reliability in the synthetic study (calibration size 100, 20 replicates). "
             r"Mean absolute error $|C-q|$ of the selected candidate's calibrated estimate relative to the oracle "
             r"value of the same estimand CE computes ($\times 100$), and selected interval width $U$ ($\times 100$). "
             r"Random is the exact expectation over the eligible set. Rows use cases whose purpose-eligible set "
             r"contains a strictly ensured candidate ($U_j<U_0$); \emph{+ensured} restricts selection to those "
             r"candidates. Venn--Abers widths are not interpreted as coverage intervals. Within candidate sets the "
             r"Spearman correlation between width and absolute error is "
             + f"{float(assoc['explore']['mean_spearman_width_abs_error']):.3f} (single) and "
             f"{float(assoc['conjugate']['mean_spearman_width_abs_error']):.3f} (conjunctive).}}",
             r"\label{tab:reliability}", r"\begin{tabular}{lllrrrrr}", r"\hline",
             r"Purpose & Mode & Set & Random & PO & Min. width & AR & IP \\", r"\hline"]
    for purpose in ("challenge", "reinforcement"):
        for mode in ("explore", "conjugate"):
            for setting, label in (("purpose", "eligible"), ("purpose_ensured", "+ensured")):
                cells = [f"{100 * float(rows[(mode, purpose, setting, s)]['abs_error']):.1f}"
                         for s in ("random", "PO", "minwidth", "AR", "IP")]
                lines.append(f"{PURPOSE[purpose]} & {MODE[mode]} & {label} & " + " & ".join(cells) + r" \\")
            widths = [f"({100 * float(rows[(mode, purpose, 'purpose', s)]['width']):.1f})"
                      for s in ("random", "PO", "minwidth", "AR", "IP")]
            lines.append(r" & & width $U$ & " + " & ".join(widths) + r" \\")
    lines += [r"\hline", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines) + "\n"


def sensitivity_table(cal: str = "100") -> str:
    grid = {(r["mode"], r["purpose"], r["abs_weight"]): r for r in read("e3_weight_grid.csv") if r["calibration_size"] == cal}
    norm = {(r["mode"], r["purpose"], r["selector"], r["normalisation"]): r
            for r in read("e3_normalisation.csv") if r["calibration_size"] == cal}
    lines = [r"\begin{table}[ht]", r"\centering", r"\small",
             r"\caption{Supplementary sensitivity (synthetic study, calibration size 100, single-feature mode). "
             r"Top: conditional purpose success (\%) and absolute estimation error ($\times100$) of the article score "
             r"on purpose-eligible sets as the confidence weight $|w|$ varies; no weight is selected from these "
             r"results. Bottom: conditional success (\%) of the article score (AR, $|w|=0.5$) and L1/L2/L$_\infty$ "
             r"ideal points under three normalisations; with front normalisation AR and L1 coincide in all 14,010 "
             r"evaluated cases.}",
             r"\label{tab:sensitivity}", r"\begin{tabular}{lrrrrrr}", r"\hline",
             r"$|w|$ & 0 & 0.2 & 0.4 & 0.5 & 0.8 & 1 \\", r"\hline"]
    for purpose in ("challenge", "reinforcement"):
        for metric, label, scale in (("conditional_success", "success", 100), ("abs_error_q_ce", "error", 100)):
            cells = [f"{scale * float(grid[('explore', purpose, w)][metric]):.1f}" for w in ("0.0", "0.2", "0.4", "0.5", "0.8", "1.0")]
            lines.append(f"{PURPOSE[purpose]} {label} & " + " & ".join(cells) + r" \\")
    lines += [r"\hline", r" & Raw & Eligible & Front & & & \\", r"\hline"]
    for purpose in ("challenge", "reinforcement"):
        for sel in ("AR", "IP_l1", "IP_l2", "IP_linf"):
            cells = [pct(norm[("explore", purpose, sel, n)]["conditional_success"]) for n in ("raw", "eligible", "front")]
            lines.append(f"{PURPOSE[purpose]} {sel.replace('_', ' ')} & " + " & ".join(cells) + r" & & & \\")
    lines += [r"\hline", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines) + "\n"


def main() -> None:
    (OUT / "table_purpose_suitability.tex").write_text(purpose_table(), encoding="utf-8")
    (OUT / "table_reliability.tex").write_text(reliability_table(), encoding="utf-8")
    (OUT / "table_sensitivity.tex").write_text(sensitivity_table(), encoding="utf-8")
    print("written", [p.name for p in OUT.glob("table_*.tex")])


if __name__ == "__main__":
    main()
