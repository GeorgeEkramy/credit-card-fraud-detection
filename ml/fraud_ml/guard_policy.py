"""Approve, review or block: whichever is expected to cost least for this payment.

The defaults are examples, not facts about any business. The dispute fee and overhead sit inside commonly
quoted ranges ($15 to $46 and $25 to $82); margin, churn penalty and review cost are assumptions to replace.
"""

from dataclasses import dataclass

import numpy as np

APPROVE, REVIEW, BLOCK = 0, 1, 2
ACTIONS = ["approve", "review", "block"]


@dataclass(frozen=True)
class Policy:
    gross_margin: float = 0.40  # profit share of a sale, lost when a good order is blocked
    dispute_fee: float = 30.0
    operations_overhead: float = 50.0
    churn_penalty: float = 15.0  # what an insulted good customer costs later
    review_cost: float = 4.0
    card_issuer: bool = False  # an issuer loses the whole missed amount, a merchant its cost of goods
    country: str = "US"  # where the cardholders live, which decides how large an amount is
    currency: str = "USD"  # the currency of the costs above, and of payments that do not say otherwise

    def missed_fraud(self, amount):
        lost = amount if self.card_issuer else amount * (1 - self.gross_margin)
        return lost + self.dispute_fee + self.operations_overhead

    def wrongly_blocked(self, amount):
        return amount * self.gross_margin + self.churn_penalty

    def expected(self, probability, amount) -> np.ndarray:
        """Expected cost of each action, in ACTIONS order along the last axis."""
        probability, amount = np.broadcast_arrays(np.asarray(probability, float), np.asarray(amount, float))
        return np.stack(
            [
                probability * self.missed_fraud(amount),
                np.full_like(probability, self.review_cost),
                (1 - probability) * self.wrongly_blocked(amount),
            ],
            axis=-1,
        )

    def decide(self, probability, amount) -> np.ndarray:
        return self.expected(probability, amount).argmin(axis=-1)

    def realised(self, actions, labels, amounts, weights=None) -> dict:
        """What the decisions cost once the truth is known. Assumes a reviewer is always right."""
        actions, labels, amounts = map(np.asarray, (actions, labels, amounts))
        weights = np.ones(len(labels)) if weights is None else np.asarray(weights, dtype=float)
        fraud = labels == 1
        cost = np.where(actions == REVIEW, self.review_cost, 0.0)
        cost += np.where((actions == APPROVE) & fraud, self.missed_fraud(amounts), 0.0)
        cost += np.where((actions == BLOCK) & ~fraud, self.wrongly_blocked(amounts), 0.0)
        stopped, frauds = (actions != APPROVE), (weights * fraud).sum()
        flagged = (weights * stopped).sum()
        return {
            "cost": float((weights * cost).sum()),
            "cost_approving_everything": float((weights * fraud * self.missed_fraud(amounts)).sum()),
            "recall": float((weights * (stopped & fraud)).sum() / frauds) if frauds else 0.0,
            "precision": float((weights * (stopped & fraud)).sum() / flagged) if flagged else 0.0,
            "review_share": float((weights * (actions == REVIEW)).sum() / weights.sum()),
            "block_share": float((weights * (actions == BLOCK)).sum() / weights.sum()),
        }
