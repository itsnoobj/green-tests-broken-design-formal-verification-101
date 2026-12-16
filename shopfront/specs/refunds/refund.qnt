// Refund flow with client retries. Mirrors `step` in demo/verification-levels.html (level 5).
// Rule: money refunded never exceeds money paid.
module refund {
  type Phase = Idle | Refunding | Cancelled

  pure val paid = 100

  // The fix. false = the bug (every landed request credits `paid`).
  // true = idempotency key: the provider ignores a repeat once it has credited.
  pure val idempotencyKey = false

  var phase: Phase
  var refunded: int
  var inflight: int   // requests sent, not yet answered by the provider
  var sent: int
  var acknowledged: bool

  action init = all {
    phase' = Idle,
    refunded' = 0,
    inflight' = 0,
    sent' = 0,
    acknowledged' = false,
  }

  action clickRefund = all {
    phase == Idle,
    phase' = Refunding,
    inflight' = 1,
    sent' = 1,
    refunded' = refunded,
    acknowledged' = acknowledged,
  }

  action cancelOrder = all {
    phase == Idle,
    phase' = Cancelled,
    inflight' = inflight,
    sent' = sent,
    refunded' = refunded,
    acknowledged' = acknowledged,
  }

  // Client gave up waiting and sends again.
  action timeoutRetry = all {
    phase == Refunding,
    not(acknowledged),
    sent < 2,
    inflight' = inflight + 1,
    sent' = sent + 1,
    phase' = phase,
    refunded' = refunded,
    acknowledged' = acknowledged,
  }

  action providerLands = all {
    inflight > 0,
    inflight' = inflight - 1,
    refunded' = if (idempotencyKey and refunded > 0) refunded else refunded + paid,
    acknowledged' = true,
    phase' = phase,
    sent' = sent,
  }

  // Flow is finished: nothing left to do. Without this, the model checker
  // reports a finished flow as a deadlock.
  action finished = all {
    phase == Cancelled or (acknowledged and inflight == 0),
    phase' = phase,
    refunded' = refunded,
    inflight' = inflight,
    sent' = sent,
    acknowledged' = acknowledged,
  }

  // The checker picks which step happens next.
  action step = any {
    clickRefund,
    cancelOrder,
    timeoutRetry,
    providerLands,
    finished,
  }

  val noOverRefund = refunded <= paid
}
