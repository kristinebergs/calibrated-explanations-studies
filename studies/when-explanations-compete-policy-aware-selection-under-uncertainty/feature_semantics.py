"""Documented feature semantics for the domain-restriction (eligibility) check.

Only datasets whose feature meaning can be established from provenance are
listed. The restriction expresses *feasibility of the stated condition for an
individual*, not causal recourse: removing alternatives that change immutable
features says nothing about whether acting on the remaining features would
change the real-world outcome.

diabetes (Pima Indians Diabetes, UCI / NIDDK)
    The local file ``data/diabetes.csv`` stores anonymous columns X1..X8. Its
    first record (6;148;72;35;0;33.6;0.627;50;1) and shape (768 x 8 + target)
    match the canonical UCI file, whose column order is Pregnancies, Glucose,
    BloodPressure, SkinThickness, Insulin, BMI, DiabetesPedigreeFunction, Age.
    Immutable for an individual: Age (X8), DiabetesPedigreeFunction (X7, a
    family-history score) and Pregnancies (X1, a historical count that cannot
    be decreased; increasing it is not a meaningful intervention either).

housing (California Housing, Pace and Barry 1997, ``data/reg/housing.csv``)
    Named columns. A district's location cannot be changed: longitude,
    latitude and ocean_proximity are immutable. housing_median_age is not an
    actionable lever (it only changes with time) and is also treated as
    immutable. Remaining features are aggregate counts and income.
"""

from __future__ import annotations

import re

FEATURE_NAMES = {
    "diabetes": {"X1": "Pregnancies", "X2": "Glucose", "X3": "BloodPressure", "X4": "SkinThickness",
                 "X5": "Insulin", "X6": "BMI", "X7": "DiabetesPedigreeFunction", "X8": "Age"},
    "housing": {name: name for name in ("longitude", "latitude", "housing_median_age", "total_rooms",
                                         "total_bedrooms", "population", "households", "median_income",
                                         "ocean_proximity")},
}

IMMUTABLE = {
    "diabetes": frozenset({"X1", "X7", "X8"}),
    "housing": frozenset({"longitude", "latitude", "ocean_proximity", "housing_median_age"}),
}

_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def rule_features(rule: str, dataset: str) -> set[str]:
    """Feature columns referenced by a CE rule string (all conjuncts).

    Raises if no known feature is found, so unparsable rules cannot silently
    pass the restriction.
    """
    known = FEATURE_NAMES[dataset]
    found = {token for token in _TOKEN.findall(rule) if token in known}
    if not found:
        raise ValueError(f"No known feature in rule {rule!r} for {dataset}")
    return found


def is_actionable(rule: str, dataset: str) -> bool:
    """True when the rule changes no immutable feature."""
    return not (rule_features(rule, dataset) & IMMUTABLE[dataset])
