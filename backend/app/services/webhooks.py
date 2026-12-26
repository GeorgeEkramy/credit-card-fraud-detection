"""Tell a person's own system about the payments that need them."""

import json
import secrets
import threading
from datetime import UTC, datetime
from urllib.parse import urlsplit

from ..core.errors import NotFoundError
from ..core.security import SecretBox
from ..domain.entities import AuditEvent, Principal, User, Webhook
from ..domain.ports import AuditLog, WebhookSender, WebhookStore

# A slow receiver must not take every worker thread. Beyond this many at once, an alert is marked failed.
# ponytail: no queue and no retries; add a queue with retries when alerts must never be lost.
_sending = threading.BoundedSemaphore(8)


class WebhookService:
    def __init__(self, hooks: WebhookStore, box: SecretBox, sender: WebhookSender, audit: AuditLog):
        self._hooks, self._box, self._sender, self._audit = hooks, box, sender, audit

    def view(self, user_id: int) -> tuple[str | None, datetime | None, bool | None]:
        """The address, and how the last delivery went."""
        if not (hook := self._hooks.get(user_id)):
            return None, None, None
        return self._box.open(hook.sealed_url), hook.last_at, hook.last_ok

    def save(self, user: User, url: str) -> str:
        """The signing secret is returned once. Both it and the address are stored encrypted."""
        self._sender.check(url)
        secret = "whsec_" + secrets.token_urlsafe(32)
        self._hooks.put(user.id, self._box.seal(url), self._box.seal(secret))
        # The path of an address can hold a token: only the host is written down.
        self._audit.record(AuditEvent(user.username, "webhook_set", urlsplit(url).hostname or ""))
        return secret

    def remove(self, caller: Principal | User) -> None:
        if self._hooks.remove(caller.id):
            self._audit.record(AuditEvent(caller.username, "webhook_removed"))

    def test(self, user_id: int) -> bool:
        if not (hook := self._hooks.get(user_id)):
            raise NotFoundError("No web address is saved yet.")
        return self._deliver(user_id, hook, {"event": "test", "text": "Sentinel: this is a test alert."})

    def alert(self, user_id: int, decision: dict) -> None:
        if hook := self._hooks.get(user_id):
            money = f"{decision['amount']:,.2f} {decision['currency']}".strip()
            # "text" is what Slack, Google Chat and Mattermost show as the message.
            text = (
                f"Sentinel: {decision['action']} the payment of {money} at {decision['merchant']} "
                f"({decision['probability']:.0%} risk, card {decision['card_id']})."
            )
            self._deliver(user_id, hook, {"event": "payment.flagged", "text": text, "decision": decision})

    def _deliver(self, user_id: int, hook: Webhook, event: dict) -> bool:
        url, secret = self._box.open(hook.sealed_url), self._box.open(hook.sealed_secret)
        delivered = False
        if url and secret and _sending.acquire(blocking=False):
            try:
                delivered = self._sender.send(url, secret, json.dumps(event).encode())
            finally:
                _sending.release()
        self._hooks.record(user_id, delivered, datetime.now(UTC))
        return delivered
