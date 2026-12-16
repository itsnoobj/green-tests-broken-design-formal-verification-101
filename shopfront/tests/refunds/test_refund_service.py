"""Five example tests, all green with the bug present. Each one runs a single, plausible path."""

from app.refunds.refund_service import (
    PAID,
    Order,
    cancel_order,
    click_refund,
    next_steps,
    over_refunded,
    provider_lands,
    retry_on_timeout,
)


def test_refund_full_amount():
    order = provider_lands(click_refund(Order()), idempotency_key=False)
    assert order.refunded == PAID


def test_refund_after_cancel_is_not_offered():
    order = cancel_order(Order())
    assert next_steps(order, max_sends=2, idempotency_key=False) == []


def test_refund_retry_after_timeout_sends_second_request():
    order = retry_on_timeout(click_refund(Order()))
    assert (order.sent, order.inflight) == (2, 2)


def test_refund_single_landing_never_over_refunds():
    order = provider_lands(
        retry_on_timeout(click_refund(Order())), idempotency_key=False
    )
    assert not over_refunded(order)


def test_refund_no_retry_after_acknowledgement():
    order = provider_lands(click_refund(Order()), idempotency_key=False)
    names = [name for name, _ in next_steps(order, max_sends=2, idempotency_key=False)]
    assert "retry" not in names
