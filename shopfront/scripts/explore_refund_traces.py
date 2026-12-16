"""Walk every order of steps through the real handler, one trace at a time, with a time budget.

Shows why enumerating traces does not scale: the count explodes, the state count does not.
Run from shopfront/:
  python3 scripts/explore_refund_traces.py --orders-at-once 4 --requests-per-order 4 --run-seconds 10
  python3 scripts/explore_refund_traces.py --orders-at-once 3 --requests-per-order 2 --no-idempotency-key     # finds the double refund
  python3 scripts/explore_refund_traces.py --orders-at-once 4 --requests-per-order 4 --count-only          # states + traces, no enumeration
"""

import argparse
import sys
import time
from functools import lru_cache
from pathlib import Path

# The script lives in scripts/, the handler in app/: put shopfront/ on the import path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.refunds.refund_service import Order, next_steps, over_refunded  # noqa: E402


def moves(state: tuple[Order, ...], max_sends: int, idempotency_key: bool):
    """Every (label, next combined state): any order may take any of its steps."""
    for index, order in enumerate(state):
        for name, new_order in next_steps(order, max_sends, idempotency_key):
            yield (
                f"order {index + 1}: {name}",
                state[:index] + (new_order,) + state[index + 1 :],
            )


def count_states_and_traces(
    orders: int, max_sends: int, idempotency_key: bool
) -> tuple[int, int]:
    """Distinct reachable states, and complete traces (start to a state with no next step)."""

    @lru_cache(maxsize=None)
    def traces(state):
        next_states = [s for _, s in moves(state, max_sends, idempotency_key)]
        return 1 if not next_states else sum(traces(s) for s in next_states)

    start = (Order(),) * orders
    seen, frontier = {start}, [start]
    while frontier:
        frontier = [
            next_state
            for state in frontier
            for _, next_state in moves(state, max_sends, idempotency_key)
            if not (next_state in seen or seen.add(next_state))
        ]
    return len(seen), traces(start)


def percent(done: int, total: int) -> str:
    share = 100 * done / total
    return f"{share:.2f}%" if share >= 0.01 else f"{share:.1e}%"


def human_time(seconds: float) -> str:
    for unit, size in (
        ("years", 31_536_000),
        ("days", 86_400),
        ("hours", 3_600),
        ("minutes", 60),
    ):
        if seconds >= size:
            return f"{seconds / size:,.1f} {unit}"
    return f"{seconds:,.1f} seconds"


def walk_traces(
    orders: int, max_sends: int, idempotency_key: bool, budget: float, total: int
) -> None:
    start = (Order(),) * orders
    stack = [(start, moves(start, max_sends, idempotency_key))]
    path: list[str] = []
    done, start_time, last_print = 0, time.monotonic(), 0.0
    while stack:
        state, remaining_moves = stack[-1]
        move = next(remaining_moves, None)
        if move is None:
            stack.pop()
            if path:
                path.pop()
            continue
        label, new_state = move
        path.append(label)
        if any(over_refunded(order) for order in new_state):
            print(f"\nVIOLATION after {done:,} complete traces. Steps:")
            print(
                "\n".join(f"  {number + 1}. {step}" for number, step in enumerate(path))
            )
            return
        children = list(moves(new_state, max_sends, idempotency_key))
        if not children:  # a complete trace
            done += 1
            path.pop()
        else:
            stack.append((new_state, iter(children)))
        elapsed = time.monotonic() - start_time
        if elapsed - last_print >= 1.0:
            last_print = elapsed
            rate = done / elapsed
            print(
                f"  {elapsed:4.0f}s  {done:>14,} traces walked  {rate:>10,.0f}/s  {percent(done, total)} done",
                flush=True,
            )
        if elapsed >= budget:
            rate = done / elapsed
            print(
                f"\nBudget of {budget:.0f}s used. {done:,} of {total:,} traces walked ({percent(done, total)})."
            )
            print(
                f"At {rate:,.0f} traces/s the rest needs about {human_time((total - done) / rate)}."
            )
            return
    print(
        f"\nAll {done:,} traces walked in {time.monotonic() - start_time:.1f}s. No violation."
    )


def describe_run(args: argparse.Namespace) -> str:
    """One line that restates the settings in words."""
    orders = f"{args.orders_at_once} order{'s' if args.orders_at_once != 1 else ''} at once"
    retries = args.requests_per_order - 1
    retry_text = (
        "no retry" if retries == 0 else f"{retries} retr{'y' if retries == 1 else 'ies'}"
    )
    what = (
        "counting only, walking nothing"
        if args.count_only
        else f"walking traces for {args.run_seconds:g} s"
    )
    key = "; no idempotency key" if args.no_idempotency_key else ""
    return f"{orders}, each may send up to {args.requests_per_order} request{'s' if args.requests_per_order != 1 else ''} ({retry_text}){key}; {what}"


def main() -> None:
    parser = argparse.ArgumentParser(
        allow_abbrev=False,  # so the old `--orders` does not match `--orders-at-once`
        description=(
            "Count the states and traces of the refund flow for several orders refunding at the same time, "
            "then walk the traces one by one through the real handler for a limited time."
        ),
        epilog=(
            "examples:\n"
            "  %(prog)s --orders-at-once 4 --requests-per-order 2 --run-seconds 10   walk 4 orders with one retry each for 10 s\n"
            "  %(prog)s --orders-at-once 3 --requests-per-order 2 --no-idempotency-key   find the double refund and print its steps"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--orders-at-once",
        type=int,
        default=3,
        help="orders refunding at the same time (each one is an independent refund flow) (default: %(default)s)",
    )
    parser.add_argument(
        "--requests-per-order",
        type=int,
        default=3,
        help="max provider requests one order may send; 1 = no retry, 2 = one retry, 4 = three retries (default: %(default)s)",
    )
    parser.add_argument(
        "--run-seconds",
        type=float,
        default=10,
        help="seconds to walk traces one by one, then stop and print how long the rest would take (default: %(default)s)",
    )
    parser.add_argument(
        "--no-idempotency-key",
        action="store_true",
        help="run without the idempotency key; stop at the first double refund and print the steps",
    )
    parser.add_argument(
        "--count-only",
        action="store_true",
        help="only count states and traces with arithmetic, walk nothing",
    )
    args = parser.parse_args()
    idempotency_key = not args.no_idempotency_key

    print(describe_run(args))
    states, total = count_states_and_traces(args.orders_at_once, args.requests_per_order, idempotency_key)
    print(f"orders={args.orders_at_once} sends<={args.requests_per_order} idempotency_key={idempotency_key}")
    print(f"  distinct states : {states:>22,}")
    print(f"  complete traces : {total:>22,}")
    if not args.count_only:
        print(
            f"\nWalking traces through the real handler ({args.run_seconds:.0f}s budget):"
        )
        walk_traces(args.orders_at_once, args.requests_per_order, idempotency_key, args.run_seconds, total)


if __name__ == "__main__":
    main()
