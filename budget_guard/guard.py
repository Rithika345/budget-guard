"""BudgetGuard: a hard spend cap in front of the Parallel SDK.

Parallel's spend limits are notify-only per their FAQ. This wrapper is the
opposite: it reserves the estimated cost BEFORE each call and refuses the
call if it would pass the ceiling. If the call fails, the reservation is
refunded.

State lives in a JSON-lines ledger so the dashboard (another process) and
several scripts can share one budget.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from typing import Any

try:
    import fcntl  # POSIX only
except ImportError:  # pragma: no cover
    fcntl = None

from . import pricing


class BudgetExceeded(Exception):
    """Raised before a call is made when it would pass the budget."""

    def __init__(self, needed: float, remaining: float, limit: float):
        self.needed, self.remaining, self.limit = needed, remaining, limit
        super().__init__(
            f"Budget cap hit: call needs ~${needed:.4f}, "
            f"only ${remaining:.4f} left of ${limit:.2f}."
        )


class Ledger:
    """Append-only JSON-lines file with a cross-process lock."""

    def __init__(self, path: str):
        self.path = path
        self._tlock = threading.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if not os.path.exists(path):
            open(path, "a").close()

    def _locked(self):
        ledger = self

        class _Ctx:
            def __enter__(self_inner):
                ledger._tlock.acquire()
                self_inner.f = open(ledger.path, "a+")
                if fcntl:
                    fcntl.flock(self_inner.f, fcntl.LOCK_EX)
                return self_inner.f

            def __exit__(self_inner, *a):
                if fcntl:
                    fcntl.flock(self_inner.f, fcntl.LOCK_UN)
                self_inner.f.close()
                ledger._tlock.release()

        return _Ctx()

    @staticmethod
    def _read(f) -> list[dict]:
        f.seek(0)
        out = []
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return out

    def events(self) -> list[dict]:
        with self._locked() as f:
            return self._read(f)

    def config(self) -> dict:
        cfg: dict[str, Any] = {}
        for e in self.events():
            if e["type"] == "config":
                cfg.update(e["data"])
        return cfg


def summarize(events: list[dict]) -> dict:
    """Fold the event stream into current state. Used by guard and dashboard."""
    limit = 0.0
    spent = 0.0
    calls = []
    refunded = {}
    for e in events:
        t = e["type"]
        if t == "config":
            limit = e["data"].get("limit_usd", limit)
        elif t == "reserve":
            spent += e["cost"]
            calls.append(e)
        elif t == "refund":
            spent -= e["cost"]
            refunded[e["id"]] = True
        elif t == "blocked":
            calls.append(e)
    for c in calls:
        c["refunded"] = bool(refunded.get(c.get("id")))
    return {
        "limit_usd": limit,
        "spent_usd": round(max(spent, 0.0), 6),
        "remaining_usd": round(max(limit - spent, 0.0), 6),
        "capped": any(c["type"] == "blocked" for c in calls),
        "calls": calls[-200:],
        "n_calls": sum(1 for c in calls if c["type"] == "reserve"),
        "n_blocked": sum(1 for c in calls if c["type"] == "blocked"),
    }


class BudgetGuard:
    """Wrap a Parallel client (or anything with the same method shapes).

    guard = BudgetGuard(Parallel(), limit_usd=0.50)
    guard.search(objective="...", search_queries=["..."], mode="fast")
    """

    def __init__(self, client, limit_usd: float, ledger_path: str = "ledger.jsonl",
                 reset: bool = False):
        self.client = client
        self.ledger = Ledger(ledger_path)
        if reset:
            open(ledger_path, "w").close()
        self.ledger_path = ledger_path
        self._append({"type": "config", "data": {"limit_usd": float(limit_usd)}})

    # ---- core ----
    def _append(self, event: dict, f=None):
        event.setdefault("ts", time.time())
        line = json.dumps(event) + "\n"
        if f is not None:
            f.write(line)
            f.flush()
        else:
            with self.ledger._locked() as g:
                g.write(line)
                g.flush()

    def _reserve(self, api: str, cost: float, note: str = "", flag: str = "") -> str:
        """Atomic check-and-reserve under the file lock."""
        call_id = uuid.uuid4().hex[:8]
        with self.ledger._locked() as f:
            state = summarize(self.ledger._read(f))
            if cost > state["remaining_usd"] + 1e-12:
                self._append({"type": "blocked", "id": call_id, "api": api,
                              "cost": cost, "note": note, "flag": flag}, f)
                raise BudgetExceeded(cost, state["remaining_usd"], state["limit_usd"])
            self._append({"type": "reserve", "id": call_id, "api": api,
                          "cost": cost, "note": note, "flag": flag}, f)
        return call_id

    def _refund(self, call_id: str, cost: float):
        self._append({"type": "refund", "id": call_id, "cost": cost})

    def _guarded(self, api: str, cost: float, note: str, fn, flag: str = "", **kw):
        call_id = self._reserve(api, cost, note, flag)
        try:
            return fn(**kw)
        except BaseException:
            self._refund(call_id, cost)  # failed calls are not billed
            raise

    # ---- wrapped endpoints ----
    def search(self, **kw):
        mode = kw.get("mode")
        flag = ""
        if mode is None:
            mode = pricing.SEARCH_DEFAULT_MODE
            flag = "mode_unset"
        cost = pricing.SEARCH_PER_REQUEST.get(mode, pricing.SEARCH_PER_REQUEST["advanced"])
        q = kw.get("objective") or ", ".join(kw.get("search_queries", []) or [])
        return self._guarded(f"search:{mode}", cost, q[:120],
                             self.client.search, flag=flag, **kw)

    def extract(self, **kw):
        urls = kw.get("urls") or []
        cost = pricing.EXTRACT_PER_URL * max(len(urls), 1)
        return self._guarded("extract", cost, f"{len(urls)} url(s)",
                             self.client.extract, **kw)

    def task_run_create(self, **kw):
        proc = kw.get("processor", "base")
        cost = pricing.TASK_PER_RUN.get(proc, pricing.TASK_PER_RUN["ultra8x"])
        return self._guarded(f"task:{proc}", cost, str(kw.get("input", ""))[:120],
                             self.client.task_run.create, **kw)

    # ---- state ----
    def state(self) -> dict:
        return summarize(self.ledger.events())

    def remaining(self) -> float:
        return self.state()["remaining_usd"]
