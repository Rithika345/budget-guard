# Budget Guard for Parallel

A hard spend cap for the Parallel API. Parallel's spend limits are notify-only (per their FAQ). This stops the call before it happens.

## Try it with no API key (mock mode)

```
python3 -m budget_guard serve          # terminal 1, open http://127.0.0.1:8765
python3 -m budget_guard demo --limit 0.05   # terminal 2, watch the meter fill and cut off
python3 -m budget_guard demo --limit 0.05 --mode fast   # same budget, 5x more calls
```

## Use it with your real key

1. Create a key at platform.parallel.ai (API keys / Settings).
2. `pip install parallel-web` and `export PARALLEL_API_KEY=...`
3. `python3 -m budget_guard demo --live --limit 0.05`

In your own code:

```python
from parallel import Parallel
from budget_guard import BudgetGuard, BudgetExceeded

guard = BudgetGuard(Parallel(), limit_usd=0.50)
try:
    guard.search(objective="...", search_queries=["..."], mode="fast")
except BudgetExceeded as e:
    print(e)
```

## How it works
- Reserves the estimated cost before each call, refunds it if the call fails.
- Shared ledger (ledger.jsonl) with a file lock, so scripts and the dashboard share one budget. A 40-thread test never overspends.
- Wrapped: search, extract, task_run_create. Prices live in budget_guard/pricing.py.

## Known limits (say these in the video)
- Costs are estimates from published prices. Parallel's Usage API is admin-only and the Responses API returns no usage.
- Not yet wrapped: Responses, Monitor, FindAll, Decisions.
- Live mode is untested against the real API. The import (`from parallel import Parallel`) and the call shapes come from Parallel's docs.
