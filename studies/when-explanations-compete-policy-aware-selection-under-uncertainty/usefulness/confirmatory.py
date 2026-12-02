"""The two pre-specified contrasts of PROTOCOL_CONFIRMATORY.md on replicates 1000-1009.

    python usefulness/confirmatory.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
for path in (str(STUDY), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

import purpose_analysis as pa  # noqa: E402

REPLICATES = list(range(1000, 1010))
EXPLORATORY = {"C1": 0.173, "C2": 0.0060}


def main() -> None:
    units = pa.load_units(REPLICATES, (100,))
    if len(units) != 10:
        raise SystemExit("Expected 10 aligned confirmatory units")
    e1_rows = [r for r in pa.e1(units, purposes=("challenge",), rankers=("AR",), modes=("explore",))]
    tagged = [{**r, "arm": f"{r['ranker']}|{r['condition']}"} for r in e1_rows]
    c1 = pa.contrasts(tagged, ("calibration_size", "mode", "purpose"), "arm",
                      (("AR|eligible", "AR|all_valid"),), ("conditional_success",))[0]
    e2_rows, _, _ = pa.e2(units)
    e2_rows = [r for r in e2_rows if r["mode"] == "explore" and r["purpose"] == "challenge" and r["selector"] == "AR"]
    tagged = [{**r, "arm": r["setting"]} for r in e2_rows]
    c2 = pa.contrasts(tagged, ("calibration_size", "mode", "purpose"), "arm",
                      (("purpose_ensured", "purpose"),), ("abs_error",))[0]
    out = []
    for name, row in (("C1", c1), ("C2", c2)):
        same_sign = (row["mean_difference"] > 0) == (EXPLORATORY[name] > 0)
        excludes_zero = row["ci_low"] > 0 or row["ci_high"] < 0
        out.append({"contrast": name, **row, "exploratory_estimate": EXPLORATORY[name],
                    "confirmed": bool(excludes_zero and same_sign)})
    pa.OUT.mkdir(parents=True, exist_ok=True)
    pa.write(pa.OUT / "confirmatory_contrasts.csv", out)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
