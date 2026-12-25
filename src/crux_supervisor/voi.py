"""Bayesian Double-Crux & Value-of-Information (VOI) Ranker.

Operationalizes CFAR Double Crux and decision-theoretic Value of Sample Information (EVSI):
given a focal hypothesis prior P(H), a decision threshold `decision_threshold` above which
the recommended action switches, and candidate questions/experiments with likelihoods
P(obs+ | H) and P(obs+ | ~H) and optional `cost`, deterministically ranks which single
question or experiment has the highest expected decision-flip leverage per unit cost.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping


def _entropy_bits(p: float) -> float:
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -(p * math.log2(p) + (1.0 - p) * math.log2(1.0 - p))


@dataclass(frozen=True)
class CandidateCrux:
    id: str
    question: str
    p_obs_given_true: float
    p_obs_given_false: float
    cost: float = 1.0

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "CandidateCrux":
        c = cls(
            id=str(raw["id"]),
            question=str(raw["question"]),
            p_obs_given_true=float(raw["p_obs_given_true"]),
            p_obs_given_false=float(raw["p_obs_given_false"]),
            cost=float(raw.get("cost", 1.0)),
        )
        if not (0.0 <= c.p_obs_given_true <= 1.0 and 0.0 <= c.p_obs_given_false <= 1.0):
            raise ValueError(f"Likelihoods for {c.id} must be in [0, 1].")
        if c.cost <= 0.0:
            raise ValueError(f"Cost for {c.id} must be positive.")
        return c


@dataclass(frozen=True)
class RankedCrux:
    id: str
    question: str
    p_obs_positive: float
    posterior_if_positive: float
    posterior_if_negative: float
    can_flip_decision: bool
    evsi: float
    info_gain_bits: float
    cost: float
    voi_per_cost: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _action_utility(prob_true: float, threshold: float) -> float:
    """Normalized piecewise-linear decision payoff around `threshold`.

    Choosing Action_Act yields (prob_true - threshold); choosing Action_Hold yields 0.
    Optimal expected utility at belief p is max(0, p - threshold).
    """
    return max(0.0, prob_true - threshold)


def rank_candidate_cruxes(
    prior: float,
    decision_threshold: float,
    candidates: Iterable[CandidateCrux],
) -> list[RankedCrux]:
    if not (0.0 < prior < 1.0):
        raise ValueError("prior must be strictly between 0 and 1")
    if not (0.0 < decision_threshold < 1.0):
        raise ValueError("decision_threshold must be strictly between 0 and 1")

    base_action = prior >= decision_threshold
    base_eu = _action_utility(prior, decision_threshold)
    base_h = _entropy_bits(prior)
    ranked: list[RankedCrux] = []

    for c in candidates:
        p_pos = prior * c.p_obs_given_true + (1.0 - prior) * c.p_obs_given_false
        p_neg = 1.0 - p_pos

        post_pos = (prior * c.p_obs_given_true / p_pos) if p_pos > 1e-12 else prior
        post_neg = (prior * (1.0 - c.p_obs_given_true) / p_neg) if p_neg > 1e-12 else prior

        flips = (post_pos >= decision_threshold) != base_action or (post_neg >= decision_threshold) != base_action
        expected_post_eu = p_pos * _action_utility(post_pos, decision_threshold) + p_neg * _action_utility(post_neg, decision_threshold)
        evsi = max(0.0, expected_post_eu - base_eu)

        expected_post_h = p_pos * _entropy_bits(post_pos) + p_neg * _entropy_bits(post_neg)
        ig = max(0.0, base_h - expected_post_h)

        # Combine decision-flip EVSI (primary) with epistemic mutual info tie-breaker, normalized by cost
        score = (evsi + 0.05 * ig) / c.cost
        ranked.append(
            RankedCrux(
                id=c.id,
                question=c.question,
                p_obs_positive=round(p_pos, 4),
                posterior_if_positive=round(post_pos, 4),
                posterior_if_negative=round(post_neg, 4),
                can_flip_decision=flips,
                evsi=round(evsi, 5),
                info_gain_bits=round(ig, 5),
                cost=round(c.cost, 3),
                voi_per_cost=round(score, 5),
            )
        )

    ranked.sort(key=lambda r: (r.can_flip_decision, r.voi_per_cost, r.info_gain_bits), reverse=True)
    return ranked
