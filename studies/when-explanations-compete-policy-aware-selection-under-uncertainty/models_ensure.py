"""Two fixed model families for the article's robustness check."""

from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def model_details(task: str, family: str, seed: int) -> dict:
    """Return the explicit estimator and preprocessing specification."""
    if family == "random_forest":
        kind = "RandomForestRegressor" if task == "regression" else "RandomForestClassifier"
        return {"family": family, "estimator": kind, "parameters": {"n_estimators": 100, "random_state": seed}, "preprocessing": []}
    if family == "linear":
        kind = "Ridge" if task == "regression" else "LogisticRegression"
        params = {"alpha": 1.0} if task == "regression" else {"C": 1.0, "max_iter": 1000}
        return {"family": family, "estimator": kind, "parameters": params, "preprocessing": ["SimpleImputer(strategy=median)", "StandardScaler()"]}
    raise ValueError(f"Unknown model family: {family}")


def make_estimator(task: str, family: str, seed: int):
    """Construct the specified, fixed sklearn model without tuning."""
    model_details(task, family, seed)
    if family == "random_forest":
        if task == "regression":
            return RandomForestRegressor(random_state=seed)
        return RandomForestClassifier(random_state=seed)
    estimator = Ridge(alpha=1.0) if task == "regression" else LogisticRegression(C=1.0, max_iter=1000)
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), estimator)
