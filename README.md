# Green tests, broken design: formal verification 101 with Quint

![Tests check chosen paths; formal verification checks every state and returns the failing trace](docs/diagrams/tests-vs-formal-verification.png)

**Tests walk paths someone thought of. A model checker walks every state, checks the rule in each, and hands back the trace that breaks it.** The refund flow above passes its tests and still credits twice.

Why paths are the wrong thing to count: with orders that each need 2 steps and steps of different orders mixing freely, the number of traces explodes while the number of distinct states stays small.

![Traces explode as orders are added: 2 orders 6 traces, 3 orders 90, 4 orders 2,520, 5 orders 113,400](docs/diagrams/traces-explode.png)

| Orders | Traces (what tests would have to cover) | States (what the checker visits) |
|---|---|---|
| 2 | 6 | 9 |
| 3 | 90 | 27 |
| 4 | 2,520 | 81 |
| 5 | 113,400 | 243 |

A small refund flow passes all of its tests, yet a client retry combined with a slow payment provider credits the customer twice. The flow is one order with four actors: customer, warehouse, app and payment provider. A Quint model of it finds the double refund in about a second.

- Slides: [Green Tests, Broken Design (Google Slides)](https://docs.google.com/presentation/d/e/2PACX-1vRMuZOjLpIQCRf7a7SJrWrAtkcrwYqQxPUV7PKpdsPUID4EMY08ICcEXNLWngxX869vhMdJMlO_iNZZ/pub?start=false&loop=true&delayms=60000)
- Simulation: https://itsnoobj.github.io/green-tests-broken-design-formal-verification-101/

## What the page is

`site/index.html` is a simulation. It runs no real tool. It explains five levels of checking code and lists the commands from this repo with their expected output.

<details>
<summary>Layout</summary>

```
README.md
LICENSE
site/index.html                  static page, deployed by .github/workflows/pages.yml
shopfront/                       fake shop; only refunds is real, other features are placeholders
  app/refunds/refund_service.py  the refund handler (Python)
  app/refunds/README.md          demo steps and what the numbers mean
  tests/refunds/                 5 passing tests
  specs/refunds/refund.qnt       one order; no idempotency key, so the bug is present
  specs/refunds/trace.itf.json   the violation trace
  scripts/controlled_world.py        the order, provider and network under step-by-step control
  scripts/explore_refund_traces.py   lists every trace of the real handlers, and walks many orders with a time budget
  scripts/draw_state_graph.sh        draws the reachable states with TLC and graphviz
docs/why-tlc-is-faster.md        older note on scale with many independent orders (see the talk for the one-order story)
docs/diagrams/                   images used by the docs and this README, plus the generator for one of them
```

</details>

## Quick start

Prerequisites:

- Python 3.12 or newer, and pytest and pytest-asyncio (`uv` runs them without installing; otherwise `pip install pytest pytest-asyncio`).
- Quint 0.33.x: `npm i -g @informalsystems/quint` (Node is needed only for this install; the site has no build step).
- Java 17 or newer, for TLC and Apalache.
- graphviz, for the state graph script.

The first `quint verify` downloads Apalache and TLC into `~/.quint`. The state graph script needs that download.

Tests, from `shopfront/` (5 pass):

```
cd shopfront
uv run --with pytest --with pytest-asyncio pytest -q   # or: python3 -m pytest -q
```

Find the double refund through the handler. One order, one retry. It stops at the first violation and prints the 6 steps:

```
python3 scripts/explore_refund_traces.py --orders-at-once 1 --requests-per-order 2
python3 scripts/explore_refund_traces.py --orders-at-once 1 --requests-per-order 2 --count-only     # 9 states, 4 traces
```

Flags (`--help` lists them):

- `--orders-at-once N`: orders refunding at the same time, each an independent refund flow. The talk uses 1.
- `--requests-per-order N`: max provider requests per order. 1 = no retry, 2 = one retry, 4 = three retries.
- `--run-seconds S`: seconds to walk traces one by one. Then the script stops and prints how long the rest would take.
- `--list-traces`: one order only. Print every complete trace and the amount refunded at its end; the broken one is shown step by step.
- `--count-only`: only count states and traces with arithmetic, walk nothing.

Quint, from `shopfront/specs/refunds/`:

```
cd specs/refunds
quint run refund.qnt --invariant=noOverRefund                            # violation at state 6, amountRefunded: 200
quint verify refund.qnt --invariant=noOverRefund                         # Apalache finds the same violation, about 1.5 s
```

The model and the handler have no idempotency key, so both commands stop at the failing trace. The fix (the provider ignores a repeat once it has credited) is made after the check, in the model and the code.

State graph, from `shopfront/`. It writes `out/refund/states.png` (9 states, 1 violating):

```
./scripts/draw_state_graph.sh specs/refunds/refund.qnt --no-open
```

More flags (`--svg`, `--project`, `--bad`) are in `shopfront/README.md`.

## License

MIT. See `LICENSE`.
