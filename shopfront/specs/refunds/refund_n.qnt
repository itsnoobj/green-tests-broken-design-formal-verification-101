// orderCount refund orders in flight at once. Same flow as refund.qnt, one copy per order.
// Used for the state-space demo: `quint verify --backend=tlc` visits every reachable state.
// Change orderCount, maxSends or idempotencyKey below to resize the demo or switch between bug and fix.
module refundN {
  type Phase = Idle | Refunding | Cancelled
  type Order = { phase: Phase, refunded: int, inflight: int, sent: int, acknowledged: bool }

  pure val orderCount = 4           // orders at once
  pure val maxSends = 4             // requests one order may send (1 click + retries)
  pure val paid = 100
  pure val idempotencyKey = true    // false = the bug: every landed request credits `paid`
  pure val orderIds = 1.to(orderCount)

  var orders: int -> Order

  action init = orders' = orderIds.mapBy(_ => { phase: Idle, refunded: 0, inflight: 0, sent: 0, acknowledged: false })

  action clickRefund(orderId) = all {
    orders.get(orderId).phase == Idle,
    orders' = orders.set(orderId, { ...orders.get(orderId), phase: Refunding, inflight: 1, sent: 1 }),
  }

  action cancelOrder(orderId) = all {
    orders.get(orderId).phase == Idle,
    orders' = orders.set(orderId, { ...orders.get(orderId), phase: Cancelled }),
  }

  // Client gave up waiting and sends again.
  action timeoutRetry(orderId) = all {
    orders.get(orderId).phase == Refunding,
    not(orders.get(orderId).acknowledged),
    orders.get(orderId).sent < maxSends,
    orders' = orders.set(orderId, { ...orders.get(orderId),
      inflight: orders.get(orderId).inflight + 1,
      sent: orders.get(orderId).sent + 1 }),
  }

  action providerLands(orderId) = all {
    orders.get(orderId).inflight > 0,
    orders' = orders.set(orderId, { ...orders.get(orderId),
      inflight: orders.get(orderId).inflight - 1,
      refunded: if (idempotencyKey and orders.get(orderId).refunded > 0)
                  orders.get(orderId).refunded
                else
                  orders.get(orderId).refunded + paid,
      acknowledged: true }),
  }

  pure def isDone(order) = order.phase == Cancelled or (order.acknowledged and order.inflight == 0)

  // Every order is finished. Without this the checker reports a deadlock.
  action finished = all {
    orderIds.forall(orderId => isDone(orders.get(orderId))),
    orders' = orders,
  }

  // The checker picks which order moves and which step it takes.
  action step = {
    nondet orderId = orderIds.oneOf()
    any { clickRefund(orderId), cancelOrder(orderId), timeoutRetry(orderId), providerLands(orderId), finished }
  }

  val noOverRefund = orderIds.forall(orderId => orders.get(orderId).refunded <= paid)
}
