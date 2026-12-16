# Green tests, broken design: formal verification 101 with Quint

A small refund flow passes all of its tests, yet a client retry combined with a slow payment provider credits the customer twice. A Quint model of the same flow, checked with TLC, finds the double refund in about a second.

Live page: https://itsnoobj.github.io/green-tests-broken-design-formal-verification-101/

## What the page is

`site/index.html` is a simulation. It runs no real tool. It explains five levels of checking code and lists the commands from this repo with their expected output.

## Layout

```
README.md
LICENSE
site/index.html                  static page, deployed by .github/workflows/pages.yml
shopfront/                       fake shop; only refunds is real, other features are placeholders
  app/refunds/refund_service.py  the refund handler (Python)
  app/refunds/README.md          demo steps and what the numbers mean
  tests/refunds/                 5 passing tests
  specs/refunds/refund.qnt       one order; idempotencyKey = false, so the bug is present
  specs/refunds/refund_n.qnt     four orders at once; idempotencyKey = true
  specs/refunds/trace.itf.json   the 4-step violation trace
  scripts/explore_refund_traces.py   walks every trace through the handler, with a time budget
  scripts/draw_state_graph.sh        draws the reachable states with TLC and graphviz
docs/why-tlc-is-faster.md        tests pay per trace, TLC pays per state
docs/diagrams/                   images used by the docs, plus the generator for one of them
```

## Quick start

Prerequisites:

- Python 3.12 or newer, and pytest (`uv` runs it without installing; otherwise `pip install pytest`).
- Quint 0.33.x: `npm i -g @informalsystems/quint` (Node is needed only for this install; the site has no build step).
- Java 17 or newer, for TLC and Apalache.
- graphviz, for the state graph script.

The first `quint verify` downloads Apalache and TLC into `~/.quint`. The state graph script needs that download.

Tests, from `shopfront/` (5 pass):

```
cd shopfront
python3 -m pytest -q                      # or: uv run --with pytest pytest -q
```

Walk traces through the handler, 4 orders with 1 retry each. The run stops after the 10 s budget and prints how long the rest would take:

```
python3 scripts/explore_refund_traces.py --orders-at-once 4 --requests-per-order 2 --run-seconds 10
python3 scripts/explore_refund_traces.py --orders-at-once 3 --requests-per-order 2 --no-idempotency-key     # stops at the 4-step double refund
```

Flags (`--help` lists them):

- `--orders-at-once N`: orders refunding at the same time, each an independent refund flow.
- `--requests-per-order N`: max provider requests per order. 1 = no retry, 2 = one retry, 4 = three retries.
- `--run-seconds S`: seconds to walk traces one by one. Then the script stops and prints how long the rest would take.
- `--no-idempotency-key`: run without the idempotency key. Stops at the first double refund and prints the steps.
- `--count-only`: only count states and traces with arithmetic, walk nothing.

Quint, from `shopfront/specs/refunds/`:

```
cd specs/refunds
quint run refund.qnt --invariant=noOverRefund                            # violation at state 4, refunded: 200
quint verify refund_n.qnt --backend=tlc --invariant=noOverRefund         # 65536 distinct states, no violation, about 1 s
quint verify refund.qnt --invariant=noOverRefund                         # Apalache finds the same violation as `quint run`
```

Set `idempotencyKey = false` in `refund_n.qnt` and rerun the TLC command to see the violation there. Set it back to `true` afterwards.

State graph, from `shopfront/`. It writes `out/refund/states.png` (7 states, 1 violating):

```
./scripts/draw_state_graph.sh specs/refunds/refund.qnt --no-open
```

More flags (`--svg`, `--project`, `--bad`) are in `shopfront/README.md`.

## License

MIT. See `LICENSE`.
