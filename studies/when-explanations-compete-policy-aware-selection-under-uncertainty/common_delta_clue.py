from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


@dataclass(frozen=True)
class DeltaClueConfig:
    # Matched to the ENSURED binary setup where meaningful.
    test_size: int = 100
    random_state: int = 42
    ranking_weights: tuple[float, ...] = (-1.0, -0.5, 0.0, 0.5, 1.0)

    # Guard against pathological splits such as 100 test / 4 train.
    # If the requested test size would leave fewer than this many training
    # observations, use a 20% test split instead.
    min_train_samples: int = 20

    # delta-CLUE-specific predictor/search settings.
    hidden_dim: int = 64
    dropout: float = 0.20
    classifier_epochs: int = 150
    classifier_lr: float = 1e-3
    mc_samples_eval: int = 50
    mc_samples_search: int = 10

    latent_dim: int = 8
    vae_hidden_dim: int = 64
    vae_epochs: int = 200
    vae_lr: float = 1e-3
    vae_beta: float = 1e-3

    # Number of latent search starts; not guaranteed number of returned candidates.
    n_starts: int = 20
    delta: float = 1.0
    clue_steps: int = 150
    clue_lr: float = 0.05
    lambda_x: float = 0.03

    # Accept only uncertainty-reducing endpoints.
    acceptance_tol: float = 1e-6
    dedupe_tol: float = 1e-5

    # For categorical features, constrain the VAE forward values to category
    # levels observed in the training split. A straight-through estimator keeps
    # the projected forward pass differentiable for latent optimisation.
    project_categorical_features: bool = True
    device: str = "cpu"


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


class Standardizer:
    def fit(self, x: np.ndarray) -> "Standardizer":
        x = np.asarray(x, dtype=np.float32)
        self.mean_ = x.mean(axis=0)
        self.scale_ = x.std(axis=0)
        self.scale_[self.scale_ < 1e-8] = 1.0
        return self

    def transform(self, x: np.ndarray) -> np.ndarray:
        return (np.asarray(x, dtype=np.float32) - self.mean_) / self.scale_

    def inverse_transform(self, x: np.ndarray) -> np.ndarray:
        return np.asarray(x, dtype=np.float32) * self.scale_ + self.mean_


class MCDropoutClassifier(nn.Module):
    def __init__(self, n_features: int, n_classes: int, hidden_dim: int, dropout: float):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(n_features, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, n_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class VAE(nn.Module):
    """VAE with exact per-feature categorical projection in the forward pass.

    Continuous coordinates are decoded normally. For categorical coordinates,
    the forward value is snapped to the nearest category level observed in the
    training split. The straight-through form gives the hard projected value in
    the forward pass while retaining the raw decoder gradient in the backward
    pass. Thus the classifier and the delta-CLUE objective never evaluate
    fractional values for categorical features.
    """

    def __init__(
        self,
        n_features: int,
        hidden_dim: int,
        latent_dim: int,
        categorical_values: dict[int, np.ndarray] | None = None,
    ):
        super().__init__()
        self.n_features = int(n_features)
        self.encoder = nn.Sequential(nn.Linear(n_features, hidden_dim), nn.ReLU())
        self.mu = nn.Linear(hidden_dim, latent_dim)
        self.logvar = nn.Linear(hidden_dim, latent_dim)
        self.decoder_raw = nn.Sequential(
            nn.Linear(latent_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, n_features),
        )

        self._categorical_buffers: dict[int, str] = {}
        for feature_idx, values in sorted((categorical_values or {}).items()):
            idx = int(feature_idx)
            arr = np.unique(np.asarray(values, dtype=np.float32))
            if arr.size == 0:
                continue
            name = f"_categorical_values_{idx}"
            self.register_buffer(name, torch.as_tensor(arr, dtype=torch.float32))
            self._categorical_buffers[idx] = name

    @property
    def categorical_indices(self) -> tuple[int, ...]:
        return tuple(sorted(self._categorical_buffers))

    def encode(self, x: torch.Tensor):
        h = self.encoder(x)
        return self.mu(h), self.logvar(h)

    def _project_categorical(self, x_raw: torch.Tensor) -> torch.Tensor:
        if not self._categorical_buffers:
            return x_raw

        columns = []
        for j in range(self.n_features):
            raw = x_raw[:, j : j + 1]
            buffer_name = self._categorical_buffers.get(j)
            if buffer_name is None:
                columns.append(raw)
                continue

            levels = getattr(self, buffer_name).view(1, -1)
            nearest_idx = torch.argmin(torch.abs(raw - levels), dim=1)
            hard = levels[0, nearest_idx].view(-1, 1)
            # Forward: exact observed category. Backward: identity wrt raw.
            projected = raw + (hard - raw).detach()
            columns.append(projected)

        return torch.cat(columns, dim=1)

    def decode(self, z: torch.Tensor) -> torch.Tensor:
        return self._project_categorical(self.decoder_raw(z))

    def forward(self, x: torch.Tensor):
        mu, logvar = self.encode(x)
        std = torch.exp(0.5 * logvar)
        z = mu + torch.randn_like(std) * std
        return self.decode(z), mu, logvar


def build_categorical_values(
    x_train_standardized: np.ndarray,
    categorical_indices: list[int] | tuple[int, ...],
) -> dict[int, np.ndarray]:
    x = np.asarray(x_train_standardized, dtype=np.float32)
    out: dict[int, np.ndarray] = {}
    for j in categorical_indices:
        j = int(j)
        if j < 0 or j >= x.shape[1]:
            raise IndexError(f"Categorical feature index {j} outside 0..{x.shape[1]-1}")
        out[j] = np.unique(x[:, j]).astype(np.float32)
    return out


def train_classifier(
    x_train: np.ndarray,
    y_train: np.ndarray,
    *,
    n_classes: int,
    config: DeltaClueConfig,
):
    set_seed(config.random_state)
    device = torch.device(config.device)
    model = MCDropoutClassifier(
        x_train.shape[1], n_classes, config.hidden_dim, config.dropout
    ).to(device)
    x = torch.as_tensor(x_train, dtype=torch.float32, device=device)
    y = torch.as_tensor(y_train, dtype=torch.long, device=device)
    opt = torch.optim.Adam(model.parameters(), lr=config.classifier_lr)
    model.train()
    for _ in range(config.classifier_epochs):
        opt.zero_grad()
        loss = F.cross_entropy(model(x), y)
        loss.backward()
        opt.step()
    return model


def train_vae(
    x_train: np.ndarray,
    *,
    config: DeltaClueConfig,
    categorical_values: dict[int, np.ndarray] | None = None,
):
    set_seed(config.random_state)
    device = torch.device(config.device)
    latent_dim = min(config.latent_dim, max(2, x_train.shape[1]))
    model = VAE(
        x_train.shape[1],
        config.vae_hidden_dim,
        latent_dim,
        categorical_values=categorical_values if config.project_categorical_features else None,
    ).to(device)
    x = torch.as_tensor(x_train, dtype=torch.float32, device=device)
    opt = torch.optim.Adam(model.parameters(), lr=config.vae_lr)
    model.train()
    for _ in range(config.vae_epochs):
        opt.zero_grad()
        recon, mu, logvar = model(x)
        recon_loss = F.mse_loss(recon, x)
        kl = -0.5 * torch.mean(1 + logvar - mu.pow(2) - logvar.exp())
        loss = recon_loss + config.vae_beta * kl
        loss.backward()
        opt.step()
    return model


def _mean_probs_tensor(model, x, *, n_samples: int):
    model.train()
    draws = [torch.softmax(model(x), dim=1) for _ in range(n_samples)]
    return torch.stack(draws, dim=0).mean(dim=0)


def predictive_entropy_tensor(model, x, *, n_samples: int):
    p = _mean_probs_tensor(model, x, n_samples=n_samples)
    k = p.shape[1]
    ent = -(p * torch.log(torch.clamp(p, min=1e-12))).sum(dim=1)
    return ent / math.log(k) if k > 1 else torch.zeros_like(ent)


def mc_predict_proba(
    model,
    x: np.ndarray,
    *,
    n_samples: int,
    device: str,
    seed: int,
) -> np.ndarray:
    torch.manual_seed(int(seed))
    xt = torch.as_tensor(x, dtype=torch.float32, device=device)
    with torch.no_grad():
        p = _mean_probs_tensor(model, xt, n_samples=n_samples)
    return p.cpu().numpy()


def normalized_entropy(probs: np.ndarray) -> np.ndarray:
    p = np.asarray(probs, dtype=float)
    if p.ndim == 1:
        p = p[None, :]
    p = p / np.clip(p.sum(axis=1, keepdims=True), 1e-12, None)
    k = p.shape[1]
    if k <= 1:
        return np.zeros(p.shape[0], dtype=float)
    return -(p * np.log(np.clip(p, 1e-12, 1.0))).sum(axis=1) / math.log(k)


def _project_delta(z: torch.Tensor, z0: torch.Tensor, delta: float) -> None:
    with torch.no_grad():
        off = z - z0
        norm = torch.linalg.vector_norm(off, dim=1, keepdim=True)
        scale = torch.clamp(delta / torch.clamp(norm, min=1e-12), max=1.0)
        z.copy_(z0 + off * scale)


def generate_search_endpoints(
    factual_x: np.ndarray,
    *,
    classifier,
    vae,
    config: DeltaClueConfig,
    case_seed: int,
) -> np.ndarray:
    device = torch.device(config.device)
    x0 = torch.as_tensor(
        np.asarray(factual_x, dtype=np.float32)[None, :],
        dtype=torch.float32,
        device=device,
    )
    vae.eval()
    with torch.no_grad():
        z0, _ = vae.encode(x0)

    endpoints = []
    for start_i in range(config.n_starts):
        torch.manual_seed(config.random_state + 10000 * case_seed + start_i)
        direction = torch.randn_like(z0)
        direction /= torch.clamp(
            torch.linalg.vector_norm(direction, dim=1, keepdim=True), min=1e-12
        )
        radius = torch.rand((1, 1), device=device) * config.delta
        z = (z0 + radius * direction).detach().clone().requires_grad_(True)
        opt = torch.optim.Adam([z], lr=config.clue_lr)
        best_loss = float("inf")
        best_z = z.detach().clone()

        for _ in range(config.clue_steps):
            opt.zero_grad()
            # vae.decode() includes exact categorical projection, so both the
            # classifier and distance term see valid categorical levels.
            x_hat = vae.decode(z)
            h = predictive_entropy_tensor(
                classifier, x_hat, n_samples=config.mc_samples_search
            ).mean()
            d_x = torch.mean(torch.abs(x_hat - x0))
            loss = h + config.lambda_x * d_x
            loss.backward()
            opt.step()
            _project_delta(z, z0, config.delta)
            value = float(loss.detach().cpu())
            if value < best_loss:
                best_loss = value
                best_z = z.detach().clone()

        with torch.no_grad():
            endpoints.append(vae.decode(best_z).cpu().numpy()[0])

    return np.asarray(endpoints, dtype=np.float32)


def evaluate_delta_clues(
    *,
    factual_probs,
    endpoint_probs,
    endpoints,
    ranking_weights,
    policy_pairs,
    calculate_metrics_fn,
    acceptance_tol,
    dedupe_tol,
):
    factual_probs = np.asarray(factual_probs, dtype=float)
    endpoint_probs = np.asarray(endpoint_probs, dtype=float)
    target_class = int(np.argmax(factual_probs))
    factual_c = float(factual_probs[target_class])
    factual_u = float(normalized_entropy(factual_probs)[0])

    endpoint_u = (
        normalized_entropy(endpoint_probs)
        if len(endpoint_probs)
        else np.asarray([], dtype=float)
    )
    accept = endpoint_u < (factual_u - acceptance_tol)
    accepted_x = endpoints[accept]
    accepted_probs = endpoint_probs[accept]

    keep_idx, kept = [], []
    for i, row in enumerate(accepted_x):
        if not kept or min(float(np.linalg.norm(row - old)) for old in kept) > dedupe_tol:
            kept.append(row)
            keep_idx.append(i)
    if keep_idx:
        accepted_probs = accepted_probs[np.asarray(keep_idx, dtype=int)]
    else:
        accepted_probs = np.empty(
            (0, endpoint_probs.shape[1] if endpoint_probs.ndim == 2 else 0)
        )

    c = (
        accepted_probs[:, target_class]
        if len(accepted_probs)
        else np.asarray([], dtype=float)
    )
    u = (
        normalized_entropy(accepted_probs)
        if len(accepted_probs)
        else np.asarray([], dtype=float)
    )

    per_w, selections = {}, {}
    for w in ranking_weights:
        w = float(w)
        if len(c) == 0:
            selections[str(w)] = None
            continue
        score = np.asarray(
            calculate_metrics_fn(
                uncertainty=u,
                prediction=c,
                w=w,
                metric="ensured",
                normalize=False,
            ),
            dtype=float,
        )
        if score.size == 0 or np.all(np.isnan(score)):
            selections[str(w)] = None
            continue
        idx = int(np.nanargmax(score))
        selections[str(w)] = idx
        per_w[str(w)] = {
            "selected_index": idx,
            "selected_C": float(c[idx]),
            "selected_U": float(u[idx]),
            "selected_score": float(score[idx]),
        }

    disagreement = {}
    for name, (wa, wb) in policy_pairs.items():
        ia = selections.get(str(float(wa)))
        ib = selections.get(str(float(wb)))
        if ia is None or ib is None:
            disagreement[name] = {
                "valid": 0,
                "changed": None,
                "delta_C": None,
                "delta_U": None,
            }
        else:
            changed = int(ia != ib)
            disagreement[name] = {
                "valid": 1,
                "changed": changed,
                "delta_C": abs(float(c[ia]) - float(c[ib])) if changed else None,
                "delta_U": abs(float(u[ia]) - float(u[ib])) if changed else None,
            }

    return {
        "target_class": target_class,
        "factual_C": factual_c,
        "factual_U": factual_u,
        "n_starts": int(len(endpoint_probs)),
        "n_accepted_raw": int(np.sum(accept)),
        "n_candidates": int(len(accepted_probs)),
        "per_w": per_w,
        "policy_disagreement": disagreement,
    }


def summarize_cases(
    rows: list[dict[str, Any]],
    policy_pairs: dict[str, tuple[float, float]],
) -> dict[str, Any]:
    n_cases = len(rows)
    n_with_1 = sum(int(r.get("n_candidates", 0) >= 1) for r in rows)
    n_with_2 = sum(int(r.get("n_candidates", 0) >= 2) for r in rows)

    def mean(field: str) -> float:
        return (
            float(np.mean([float(r.get(field, 0.0)) for r in rows]))
            if rows
            else float("nan")
        )

    candidate_summary = {
        "n_test_cases": n_cases,
        "n_cases_with_candidates": n_with_1,
        "cases_with_candidates_pct": 100.0 * n_with_1 / n_cases if n_cases else float("nan"),
        "n_cases_with_multiple_candidates": n_with_2,
        "cases_with_multiple_candidates_pct": 100.0 * n_with_2 / n_cases if n_cases else float("nan"),
        "mean_search_starts": mean("n_starts"),
        "mean_accepted_raw": mean("n_accepted_raw"),
        "mean_candidates": mean("n_candidates"),
    }

    policy_rows = []
    for name, (wa, wb) in policy_pairs.items():
        recs = [r.get("policy_disagreement", {}).get(name) for r in rows]
        recs = [r for r in recs if r and int(r.get("valid", 0)) == 1]
        changed = [int(r["changed"]) for r in recs]
        dc = [float(r["delta_C"]) for r in recs if r.get("delta_C") is not None]
        du = [float(r["delta_U"]) for r in recs if r.get("delta_U") is not None]
        policy_rows.append(
            {
                "comparison": name,
                "w_a": float(wa),
                "w_b": float(wb),
                "n_valid_cases": len(recs),
                "n_disagree": int(sum(changed)) if changed else 0,
                "disagree_pct": 100.0 * float(np.mean(changed)) if changed else float("nan"),
                "median_abs_delta_C": float(np.median(dc)) if dc else float("nan"),
                "median_abs_delta_U": float(np.median(du)) if du else float("nan"),
            }
        )

    return {
        "candidate_summary": candidate_summary,
        "policy_disagreement": policy_rows,
    }
