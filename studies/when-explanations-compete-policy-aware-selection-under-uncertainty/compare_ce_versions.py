"""Compare headline benchmark results between two CE versions (no recomputation).

Reads the exports of two complete benchmark runs and writes, for every policy
pair, task and mode, the disagreement rate and number of valid cases under
each version, plus the Table 6 candidate counts and the empty-set rate of the
unrestricted candidate set.

    python compare_ce_versions.py OLD_EXPORT_DIR NEW_EXPORT_DIR OUT_DIR
        [--old-label 0.11.3] [--new-label 1.1.1]

The CE 0.11.3 export is in Git at commit 203927e (``evidence/all``); extract
it with ``git archive 203927e evidence/all | tar -x -C <dir>``.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _num(value: str) -> float | None:
    return float(value) if value not in ("", None) else None


def _diff(new: float | None, old: float | None) -> float | None:
    return None if new is None or old is None else new - old


def compare(old: Path, new: Path, out: Path, old_label: str, new_label: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    a, b = (f"ce_{old_label}", f"ce_{new_label}")

    pairs_old = {(r["policy_pair"], r["task"], r["mode"]): r for r in _read(old / "supplementary_policy_pairs.csv")}
    pairs_new = {(r["policy_pair"], r["task"], r["mode"]): r for r in _read(new / "supplementary_policy_pairs.csv")}
    rows = []
    for key, r_old in pairs_old.items():
        r_new = pairs_new[key]
        rows.append({
            "policy_pair": key[0], "task": key[1], "mode": key[2],
            f"n_valid_{a}": int(r_old["n_valid"]), f"n_valid_{b}": int(r_new["n_valid"]),
            f"disagreement_pct_{a}": _num(r_old["disagreement_pct"]),
            f"disagreement_pct_{b}": _num(r_new["disagreement_pct"]),
            f"ci_{b}": f"[{float(r_new['ci_low_pct']):.1f}, {float(r_new['ci_high_pct']):.1f}]",
            "difference_pp": _diff(_num(r_new["disagreement_pct"]), _num(r_old["disagreement_pct"])),
        })
    _write(out / "disagreement_by_version.csv", rows)

    t6_old = {(r["setting"], r["mode"]): r for r in _read(old / "table6_compatibility.csv")}
    t6_new = {(r["setting"], r["mode"]): r for r in _read(new / "table6_compatibility.csv")}
    rows = []
    for key, r_old in t6_old.items():
        r_new = t6_new[key]
        rows.append({
            "setting": key[0], "mode": key[1], "arxiv_v2_total": _num(r_old["manuscript_total"]),
            f"total_{a}": _num(r_old["total"]), f"total_{b}": _num(r_new["total"]),
            f"non_increasing_share_pct_{a}": _num(r_old["share_pct"]),
            f"non_increasing_share_pct_{b}": _num(r_new["share_pct"]),
        })
    _write(out / "candidate_counts_by_version.csv", rows)

    el_old = {(r["task"], r["mode"]): r for r in _read(old / "eligibility_summary.csv") if r["purpose"] == "all"}
    el_new = {(r["task"], r["mode"]): r for r in _read(new / "eligibility_summary.csv") if r["purpose"] == "all"}
    rows = [{"task": k[0], "mode": k[1],
             f"mean_empty_case_pct_{a}": _num(el_old[k]["mean_empty_case_pct"]),
             f"mean_empty_case_pct_{b}": _num(el_new[k]["mean_empty_case_pct"]),
             f"max_empty_case_pct_{b}": _num(el_new[k]["max_empty_case_pct"])}
            for k in el_old]
    _write(out / "empty_sets_by_version.csv", rows)
    print("written", sorted(p.name for p in out.glob("*_by_version.csv")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--old-label", default="0.11.3")
    parser.add_argument("--new-label", default="1.1.1")
    args = parser.parse_args()
    compare(args.old, args.new, args.out, args.old_label, args.new_label)
