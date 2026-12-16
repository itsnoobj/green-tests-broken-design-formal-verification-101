# shopfront

Fake e-commerce product, laid out by feature. Only `refunds` is modelled; the other folders are placeholders.

```
app/<feature>/service.py   tests/<feature>/   specs/<feature>/*.qnt   scripts/
features: refunds (real), cart, accounts, catalogue, checkout, payments, fulfilment, returns
```

Tests (5 pass): `uv run --with pytest pytest -q`. Trace explorer: `python3 scripts/explore_refund_traces.py --orders-at-once 4 --requests-per-order 2 --run-seconds 10` (`--orders-at-once` = orders at once, `--requests-per-order` = max requests per order (2 = one retry), `--run-seconds` = seconds of walking, `--no-idempotency-key` = no idempotency key, `--count-only` = counts only, no walking; `--help` explains each).
Quint: `cd specs/refunds && quint verify refund_n.qnt --backend=tlc --invariant=noOverRefund`. Demo steps: `app/refunds/README.md`.

State graph: `./scripts/draw_state_graph.sh specs/refunds/refund.qnt` writes `out/<spec>/states.png` (gitignored).
Flags: `--no-open`, `--keep-finished`, `--bad "refunded > 100"` (Python expression; any/all/max/min/sum/len allowed), `--svg` (also `states.svg`), `--project VAR[,VAR]`, `--max-states N` (default 60).
`--project phase` draws only those variables and merges states that look the same, with an "xN states" line per node. VAR is a state variable or a record field inside one; in `refund_n.qnt` it is that field for every order, as a sorted multiset (orders are interchangeable), so 65,536 states become 15 nodes: `./scripts/draw_state_graph.sh specs/refunds/refund_n.qnt --project phase --svg` (about 8 s).
It compiles the spec to TLA+, dumps all reachable states with TLC, relabels them, and draws with graphviz.
Needs quint, java 17+, graphviz and the Apalache jar in `~/.quint`. Without `--project` it refuses graphs over `--max-states`; with it the limit applies to the projected node count. TLC still enumerates every state: 65,536 states is a 108 MB dump (kept out of `out/` above 10 MB); the script warns above 200,000 states.
