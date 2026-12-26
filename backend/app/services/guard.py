"""Decide on a payment while it is being made: what the card did lately, how risky, what is cheapest."""

from dataclasses import asdict, replace
from datetime import timedelta

import numpy as np

from fraud_ml import countries, guard_features
from fraud_ml.guard_policy import ACTIONS, Policy

from ..core.errors import NotFoundError
from ..domain.entities import AuditEvent, CardPayment, GuardDecision, Verdict
from ..domain.ports import AuditLog, CardHistory, PolicyStore, RiskModel

WINDOW = timedelta(seconds=guard_features.WINDOW)


class GuardService:
    def __init__(self, model: RiskModel, history: CardHistory, policies: PolicyStore, audit: AuditLog):
        self._model, self._history, self._policies, self._audit = model, history, policies, audit

    def policy(self) -> Policy:
        return Policy(**(self._policies.load() or {}))

    def change_policy(self, policy: Policy, actor: str) -> Policy:
        self._policies.save(asdict(policy))
        self._audit.record(
            AuditEvent(
                actor, "guard_policy_changed", ", ".join(f"{k}={v}" for k, v in asdict(policy).items())
            )
        )
        return policy

    def outcome(self, policy: Policy) -> tuple[dict, int]:
        """What this policy would have done on payments held out from training."""
        probability, amount, label, weight = (
            self._model.sample[k] for k in ("probability", "amount", "label", "weight")
        )
        # The held-out payments are in US dollars: show what they are worth in the policy's country and money.
        amount = amount / countries.to_model_amount(1.0, policy.currency, policy.country)
        actions = policy.decide(probability, amount)
        return policy.realised(actions, label, amount, weight), round(float(weight.sum()))

    def decide(self, payment: CardPayment, actor: str) -> GuardDecision:
        policy = self.policy()
        payment = replace(payment, currency=payment.currency or policy.currency)

        def dollars(p: CardPayment) -> float:  # the model's own scale
            return countries.to_model_amount(p.amount, p.currency or policy.currency, policy.country)

        past = self._history.before(payment.card_id, payment.at, payment.at - WINDOW)
        # The model learned the hour of day as cardholders see it, so all times move to the payment's offset.
        offset = payment.at.utcoffset().total_seconds()
        history = guard_features.History(
            times=np.array([p.at.timestamp() + offset for p in past], dtype=float),
            amounts=np.array([dollars(p) for p in past], dtype=float),
            merchants=np.array([p.merchant for p in past], dtype=object),
            categories=np.array([guard_features.category_code(p.category) for p in past], dtype=int),
        )
        row = guard_features.features(
            history,
            payment.at.timestamp() + offset,
            dollars(payment),
            payment.merchant,
            guard_features.category_code(payment.category),
        )
        scored = self._model.assess(row)
        in_policy_money = dollars(payment) / countries.to_model_amount(1.0, policy.currency, policy.country)
        costs = policy.expected(scored.probability, in_policy_money)
        return self._history.add(
            GuardDecision(
                payment=payment,
                probability=scored.probability,
                action=ACTIONS[int(costs.argmin())],
                expected_costs=dict(zip(ACTIONS, (round(float(c), 2) for c in costs), strict=True)),
                reasons=scored.contributions,
                history_size=len(past),
                model_version=self._model.version,
                created_by=actor,
            )
        )

    def recent(self, limit: int) -> list[GuardDecision]:
        return self._history.recent(limit)

    def tally(self) -> dict[str, int]:
        return self._history.tally()

    def review(self, decision_id: int, verdict: Verdict, actor: str) -> GuardDecision:
        if not (updated := self._history.review(decision_id, verdict, actor)):
            raise NotFoundError("That transaction could not be found. It may have been removed.")
        self._audit.record(AuditEvent(actor, "guard_reviewed", f"#{decision_id} {verdict}"))
        return updated
