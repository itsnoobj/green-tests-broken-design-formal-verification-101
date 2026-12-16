# Why TLC is faster than walking traces (the math)

Core claim: tests pay per trace. TLC pays per state. States multiply. Traces explode.

## Terms
- State: a snapshot of the system (here: every order's phase, refunded, inflight, sent, acknowledged).
- Step: one allowed move from one state to the next (click Refund, timeout retry, provider lands, cancel).
- Trace: one full history of steps from the start to a finished state.

![Tests walk traces, TLC walks states](diagrams/states-vs-traces.png)

## One order
Max 2 sends: 7 states (A to G). 3 complete traces:
- cancel (1 step)
- click, land (2 steps)
- click, retry, land, land (4 steps, ends in the bug)

## Two orders at once
Orders are independent. Joint state = (state of order 1, state of order 2).
- States: 7 x 7 = 49. Every square of a 7 x 7 grid is one joint state.
- Traces: pick one path for each order, then choose in which order their steps interleave. For path lengths a and b there are C(a+b, a) interleavings.

| Order 1 path length | Order 2 path length | Interleavings |
|---|---|---|
| 1 | 1 | 2 |
| 1 | 2 | 3 |
| 1 | 4 | 5 |
| 2 | 1 | 3 |
| 2 | 2 | 6 |
| 2 | 4 | 15 |
| 4 | 1 | 5 |
| 4 | 2 | 15 |
| 4 | 4 | 70 |
| **Total** | | **124** |

49 states, 124 traces. The same square is reached by many different traces. That is the whole story at small size.

![All 49 joint states of two orders](diagrams/all-states-two-orders.png)

## N orders
- States grow like k^N (k = states per order): 7, 49, 343, 2,401. With up to 4 sends k = 16, so 16^4 = 65,536.
- Traces grow like a factorial: every extra order adds a whole new set of steps to shuffle in. 3, 124, 48,192, 79,316,664 (2 sends). 4 orders with up to 4 sends: about 1.25 x 10^17.

## Worked count: where 3 and 79,316,664 come from

One order has 3 complete flows (a flow is one full history of that order, from the start to the end):

| Flow | Steps | Length |
|---|---|---|
| cancel | cancel | 1 |
| click, provider lands | click, land | 2 |
| click, retry, provider lands twice | click, retry, land, land | 4 |

So 1 order has 3 traces. The last flow is the double-refund flow.

With n orders, each order picks one of the 3 flows. That gives 3^n flow choices. For one choice, the steps of different orders can be mixed in any sequence, as long as each order keeps its own steps in order. If the orders have s1, s2, ..., sn steps, the number of mixes is:

- In words: total steps factorial, divided by the factorial of each order's steps.
- In symbols: (s1 + s2 + ... + sn)! / (s1! x s2! x ... x sn!)

The trace count is the sum of that number over all 3^n flow choices.

Two orders, all 9 flow pairs. Pairs that differ only in which order has which flow give the same number, so they are grouped:

| Flow pair (steps) | Pairs | Total steps | Interleavings per pair | Subtotal |
|---|---|---|---|---|
| (1, 1) | 1 | 2 | 2!/(1! 1!) = 2 | 2 |
| (1, 2) and (2, 1) | 2 | 3 | 3!/(1! 2!) = 3 | 6 |
| (1, 4) and (4, 1) | 2 | 5 | 5!/(1! 4!) = 5 | 10 |
| (2, 2) | 1 | 4 | 4!/(2! 2!) = 6 | 6 |
| (2, 4) and (4, 2) | 2 | 6 | 6!/(2! 4!) = 15 | 30 |
| (4, 4) | 1 | 8 | 8!/(4! 4!) = 70 | 70 |
| **Total** | **9** | | | **124** |

The same sum for more orders:

| Orders | Flow choices | Traces |
|---|---|---|
| 1 | 3 | 3 |
| 2 | 9 | 124 |
| 3 | 27 | 48,192 |
| 4 | 81 | 79,316,664 |

Reproduce it with the standard library only:

```python
from itertools import product
from math import factorial as f, prod
flows = (1, 2, 4)  # steps: cancel; click + land; click + retry + land + land
def traces(n):
    return sum(f(sum(c)) // prod(map(f, c)) for c in product(flows, repeat=n))
print(traces(4))  # 79316664
```

`python3 scripts/explore_refund_traces.py --orders-at-once 4 --requests-per-order 2 --count-only` prints the same number, counted from the real handler's steps.

Not counted:

- The `finished` step in `refund.qnt`. It only lets a completed flow stay completed, so the model checker does not report a deadlock. It is not a move of the refund flow.
- Partial refunds. The model refunds the full amount or nothing.

## Why TLC is fast
TLC (an explicit-state model checker) does breadth-first search with a set of seen states (a hash of each state):
1. Take a state off the queue. Check the rule (`refunded <= paid`).
2. Compute its next states (a handful: at most 3 enabled steps per order).
3. If a next state is already in the set, drop it. Otherwise add it to the set and the queue.

It can drop a repeat because the rule and the next steps depend only on the current state, not on how it was reached. Everything reachable from a seen state was already covered.

Work comparison, 4 orders, up to 4 sends:
- TLC: 65,536 states x at most 12 next steps each = at most about 800,000 step computations.
- Walking traces: 1.25 x 10^17 traces x at least 4 steps each = more than 5 x 10^17 steps (lower bound).
- Ratio: hundreds of billions of times less work. About 1 s for TLC, part of it Java start-up.

![Why TLC is faster](diagrams/why-tlc-is-faster.png)

## Why a test suite cannot do this
- A test runs the real code from the start for each trace. It repeats shared prefixes and cannot see "this state was already checked", because the real system's state is not a value that can be hashed and compared.
- A model makes the state an explicit value. That is what allows the seen-set.
- Stateful property tests and fuzzers sample traces. They are cheap to start but do not cover.

## Limits
- 65,536 states is small. Real systems have billions or more. TLC then needs bounds or smaller models. That is why the advice is to model one contract, not the whole system.
- This works for rules about states (`refunded <= paid`). A rule about history needs the history kept in the state.
- It checks the model, not the code. Model-based testing links the two.
