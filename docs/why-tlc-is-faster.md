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
