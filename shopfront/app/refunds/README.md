# State-space demo: local code vs Quint

Same refund flow, several orders at once. A retry is allowed, not forced. Orders 4 / sends 2 is the realistic case, orders 4 / sends 4 is the stress case. Walking every trace through the handler does not finish. Quint with the TLC backend covers every state in about a second.

Commands run from `shopfront/` (Python) or `shopfront/specs/refunds/` (Quint).

## Pre-flight

```
cd shopfront && uv run --with pytest pytest -q                 # 5 passed
cd specs/refunds && export JAVA_HOME=/path/to/jdk PATH=$JAVA_HOME/bin:$PATH             # skip if `java` is already 17+
java -version                                                         # must be 17 or newer
quint verify refund_n.qnt --backend=tlc --invariant=noOverRefund      # run once, downloads TLC
```

Check `pure val idempotencyKey = true` in `shopfront/specs/refunds/refund_n.qnt`.

## Demo

1. Green tests. From `shopfront/`:
   ```
   uv run --with pytest pytest -q
   ```
2. Walk traces, realistic size: 4 orders, 1 retry each. 79 million traces, 10 s budget, about 2% done, rest needs about 7 minutes:
   ```
   python3 scripts/explore_refund_traces.py --orders-at-once 4 --requests-per-order 2 --run-seconds 10
   ```
3. Walk traces, stress size: 4 orders, 3 retries each. About 1.25 x 10^17 traces, estimate tens of thousands of years:
   ```
   python3 scripts/explore_refund_traces.py --orders-at-once 4 --requests-per-order 4 --run-seconds 10
   ```
4. Quint covers every state. From `shopfront/specs/refunds/` with the Java `export` above:
   ```
   quint verify refund_n.qnt --backend=tlc --invariant=noOverRefund
   ```
   Expect `65536 distinct states found` and `[ok] No violation found`, about 1 s.
5. Flip `idempotencyKey` to `false` in `refund_n.qnt`, rerun step 4. Expect `[violation]` in about 1 s.
   The readable 4-step trace comes from the single-order spec `shopfront/specs/refunds/refund.qnt`. The 4-order trace is long.
6. Optional: the same bug through the local handler, which stops at the 4-step trace:
   ```
   python3 scripts/explore_refund_traces.py --orders-at-once 3 --requests-per-order 2 --no-idempotency-key
   ```

Set `idempotencyKey` back to `true` after the demo.

## What the numbers mean

One order has 7 states with up to 2 sends, 11 with 3 sends, 16 with 4 sends. N orders at once multiply: 7^3 = 343, 11^3 = 1,331, 16^4 = 65,536. Traces are the orders in which those steps interleave, which grows much faster. Tests walk traces. TLC walks each state once.

| Orders | Sends | Distinct states | Complete traces |
|---|---|---|---|
| 1 | 2 | 7 | 3 |
| 2 | 2 | 49 | 124 |
| 3 | 2 | 343 | 48,192 |
| 3 | 3 | 1,331 | 23,267,766 |
| 4 | 2 | 2,401 | 79,316,664 |
| 4 | 4 | 65,536 | 125,307,761,175,303,720 |

`python3 scripts/explore_refund_traces.py --orders-at-once N --requests-per-order S --count-only` prints the last two columns. TLC prints the states column and the two agree.

## Notes

- Default `quint verify` (Apalache) is bounded by `--max-steps` and takes 203 s at 3 orders and 2 sends. Use `--backend=tlc` for the whole reachable graph.
- `quint run` stays fast at every size but only samples.
- The handler (`app/refunds/refund_service.py`) is the model written in Python. The demo shows state-space size, not drift between model and code.
- macOS has no `timeout` command.
