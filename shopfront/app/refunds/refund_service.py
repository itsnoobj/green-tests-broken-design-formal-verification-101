"""Refund handler, as an AI agent might write it. One order, pure functions on a frozen record.

Rule: refunded never exceeds PAID. With idempotency_key=False every landed request credits PAID.
"""

from dataclasses import dataclass, replace

PAID = 100


@dataclass(frozen=True, slots=True)
class Order:
    phase: str = "idle"  # idle | refunding | cancelled
    refunded: int = 0
    inflight: int = 0  # requests sent, not yet answered by the provider
    sent: int = 0
    acknowledged: bool = False


def click_refund(order: Order) -> Order:
    return replace(order, phase="refunding", inflight=1, sent=1)


def cancel_order(order: Order) -> Order:
    return replace(order, phase="cancelled")


def retry_on_timeout(order: Order) -> Order:
    return replace(order, inflight=order.inflight + 1, sent=order.sent + 1)


def provider_lands(order: Order, idempotency_key: bool) -> Order:
    already_credited = idempotency_key and order.refunded > 0
    credit = 0 if already_credited else PAID
    return replace(
        order,
        inflight=order.inflight - 1,
        refunded=order.refunded + credit,
        acknowledged=True,
    )


def next_steps(
    order: Order, max_sends: int, idempotency_key: bool
) -> list[tuple[str, Order]]:
    """Every step the system can take from this order state: (name, new state)."""
    steps = []
    if order.phase == "idle":
        steps += [("click", click_refund(order)), ("cancel", cancel_order(order))]
    if (
        order.phase == "refunding"
        and not order.acknowledged
        and order.sent < max_sends
    ):
        steps.append(("retry", retry_on_timeout(order)))
    if order.inflight > 0:
        steps.append(("land", provider_lands(order, idempotency_key)))
    return steps


def over_refunded(order: Order) -> bool:
    return order.refunded > PAID
