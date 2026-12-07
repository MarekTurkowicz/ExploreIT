"""Expectation maximisation (EM), as Weka's EM clusterer does it with its defaults.

Each group is a normal distribution per attribute (attributes independent of each
other) with a share of all documents (its prior).
- Start: the best of 10 k-means runs (lowest squared error) gives the means, spreads
  and priors.
- E step: how likely each document belongs to each group.
- M step: means, spreads and priors again from these weighted memberships.
- Stop once the log likelihood grows by less than 1e-6, or after 100 rounds.
A spread below 1e-6 is replaced by the attribute's spread over all documents, so a
group never collapses onto a single value.

Without a number of groups, it is chosen by 10-fold cross-validation: start with one
group and add groups while the average log likelihood of the held-out documents grows.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.special import logsumexp

from exploreit.clustering.distance import Matrix
from exploreit.clustering.kmeans import simple_kmeans

SEED = 100
MAX_ITERATIONS = 100
MIN_STD_DEV = 1e-6
KMEANS_RUNS = 10
FOLDS = 10
TOLERANCE = 1e-6


@dataclass(frozen=True)
class Mixture:
    priors: Matrix
    means: Matrix
    std_devs: Matrix


@dataclass(frozen=True)
class EMResult:
    assignments: NDArray[np.int64]
    mixture: Mixture
    log_likelihood: float
    iterations: int
    cv_log_likelihoods: dict[int, float]
    """Average held-out log likelihood for each number of groups tried (empty if given)."""

    @property
    def clusters(self) -> int:
        return len(self.mixture.priors)


def em(values: Matrix, clusters: int | None = None, seed: int = SEED) -> EMResult:
    data = np.asarray(values, dtype=float)
    if len(data) == 0:
        raise ValueError("there are no documents to group")
    if clusters is not None and clusters < 1:
        raise ValueError("clusters must be at least 1")
    tried: dict[int, float] = {}
    if clusters is None:
        tried = cross_validated_likelihoods(data, seed)
        clusters = max(tried, key=lambda count: (tried[count], -count))
    mixture = initial_mixture(data, clusters, seed)
    mixture, log_likelihood, iterations = fit(data, mixture)
    return EMResult(
        assignments=np.argmax(memberships(data, mixture)[0], axis=1),
        mixture=mixture,
        log_likelihood=log_likelihood,
        iterations=iterations,
        cv_log_likelihoods=tried,
    )


def initial_mixture(data: Matrix, clusters: int, seed: int) -> Mixture:
    run_seeds = np.random.default_rng(seed).integers(2**31, size=KMEANS_RUNS)
    best = min(
        (simple_kmeans(data, clusters, int(run_seed)) for run_seed in run_seeds),
        key=lambda result: result.squared_error,
    )
    overall = _overall_std(data)
    std_devs = np.where(best.std_devs < MIN_STD_DEV, overall, best.std_devs)
    priors = np.array(best.sizes, dtype=float)
    return Mixture(priors / priors.sum(), best.centers, std_devs)


def memberships(data: Matrix, mixture: Mixture) -> tuple[Matrix, float]:
    """Probability of each group for each document, and the mean log likelihood."""
    with np.errstate(divide="ignore"):
        log_priors = np.log(mixture.priors)
    differences = data[:, np.newaxis, :] - mixture.means[np.newaxis, :, :]
    log_density = -(differences**2) / (2 * mixture.std_devs**2) - np.log(
        np.sqrt(2 * np.pi) * mixture.std_devs
    )
    joint = log_priors + log_density.sum(axis=2)
    totals = logsumexp(joint, axis=1, keepdims=True)
    return np.exp(joint - totals), float(totals.mean())


def fit(data: Matrix, mixture: Mixture) -> tuple[Mixture, float, int]:
    log_likelihood = -np.inf
    overall = _overall_std(data)
    for iteration in range(1, MAX_ITERATIONS + 1):
        weights, new_log_likelihood = memberships(data, mixture)
        if iteration > 1 and new_log_likelihood - log_likelihood < TOLERANCE:
            return mixture, new_log_likelihood, iteration - 1
        log_likelihood = new_log_likelihood
        mixture = _maximise(data, weights, overall)
    return mixture, memberships(data, mixture)[1], MAX_ITERATIONS


def cross_validated_likelihoods(data: Matrix, seed: int, folds: int = FOLDS) -> dict[int, float]:
    """Average held-out log likelihood for 1, 2, ... groups, while it keeps growing."""
    folds = min(folds, len(data))
    order = np.random.default_rng(seed).permutation(len(data))
    parts = np.array_split(order, folds)
    tried: dict[int, float] = {}
    clusters = 1
    while True:
        scores = []
        for held_out in parts:
            train = data[np.setdiff1d(order, held_out)]
            if clusters > len(train):
                return tried
            mixture, _, _ = fit(train, initial_mixture(train, clusters, seed))
            scores.append(memberships(data[held_out], mixture)[1])
        tried[clusters] = float(np.mean(scores))
        if clusters > 1 and tried[clusters] <= tried[clusters - 1]:
            return tried
        clusters += 1


def _maximise(data: Matrix, weights: Matrix, overall: Matrix) -> Mixture:
    totals = weights.sum(axis=0)
    safe = np.maximum(totals, np.finfo(float).tiny)[:, np.newaxis]
    means = weights.T @ data / safe
    variances = weights.T @ data**2 / safe - means**2
    std_devs = np.sqrt(np.maximum(variances, 0))
    std_devs = np.where(std_devs <= MIN_STD_DEV, overall, std_devs)
    return Mixture(totals / totals.sum(), means, std_devs)


def _overall_std(data: Matrix) -> Matrix:
    spread = data.std(axis=0, ddof=1) if len(data) > 1 else np.zeros(data.shape[1])
    floored: Matrix = np.maximum(spread, MIN_STD_DEV)
    return floored
