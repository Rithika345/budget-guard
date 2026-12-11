"""CLI:
  python -m budget_guard serve [--ledger ledger.jsonl] [--port 8765]
  python -m budget_guard demo  [--limit 0.05] [--live] [--delay 0.6]
"""
import argparse
import os
import time

from .guard import BudgetGuard, BudgetExceeded

QUERIES = [
    "latest Parallel API changelog entries",
    "how do I rate limit an AI agent that calls search",
    "best practices for webhook signature verification",
    "difference between server-sent events and webhooks",
    "how to estimate LLM agent cost per task",
    "OpenAI Responses API compatible providers",
    "what is point-in-time web search",
    "how to evaluate a search API for agents",
    "MCP server authentication options",
    "how to write intent-style monitor queries",
    "retry with exponential backoff best practices",
    "pricing models for developer APIs",
    "how do usage-based billing systems enforce limits",
    "prepaid credits vs postpaid billing for APIs",
    "spend caps in cloud billing consoles",
]


class MockClient:
    """Stands in for the Parallel SDK so the demo runs with no key."""

    class _R:
        results = []

    def search(self, **kw):
        return self._R()

    def extract(self, **kw):
        return self._R()


def main():
    p = argparse.ArgumentParser(prog="budget_guard")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--ledger", default="ledger.jsonl")
    s.add_argument("--port", type=int, default=8765)
    d = sub.add_parser("demo")
    d.add_argument("--ledger", default="ledger.jsonl")
    d.add_argument("--limit", type=float, default=0.05)
    d.add_argument("--live", action="store_true", help="use real Parallel API (needs PARALLEL_API_KEY)")
    d.add_argument("--mode", default=None, help="search mode; leave unset to show the default-mode warning")
    d.add_argument("--delay", type=float, default=0.6)
    a = p.parse_args()

    if a.cmd == "serve":
        from .dashboard import serve
        serve(a.ledger, a.port)
        return

    if a.live:
        if not os.environ.get("PARALLEL_API_KEY"):
            raise SystemExit("Set PARALLEL_API_KEY first (create one at platform.parallel.ai).")
        from parallel import Parallel  # pip install parallel-web
        client = Parallel()
    else:
        client = MockClient()

    guard = BudgetGuard(client, limit_usd=a.limit, ledger_path=a.ledger, reset=True)
    print(f"Budget: ${a.limit:.2f} ({'LIVE' if a.live else 'mock'} mode)")
    for i, q in enumerate(QUERIES * 3, 1):
        try:
            kw = {"objective": q, "search_queries": [q]}
            if a.mode:
                kw["mode"] = a.mode
            guard.search(**kw)
            print(f"{i:>2}. ok      remaining ${guard.remaining():.4f}  {q}")
        except BudgetExceeded as e:
            print(f"{i:>2}. BLOCKED {e}")
            break
        time.sleep(a.delay)


if __name__ == "__main__":
    main()
