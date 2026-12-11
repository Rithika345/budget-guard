"""Published Parallel prices (USD), taken from docs.parallel.ai/getting-started/pricing.md.

These are ESTIMATES. Parallel's Usage API is admin-only and some endpoints
(like Responses) return no usage data, so the guard prices calls itself.
Update this file if the published prices change.
"""

# Search: per request. Docs: turbo/fast $1 per 1k, basic/advanced $5 per 1k.
SEARCH_PER_REQUEST = {
    "turbo": 1.0 / 1000,
    "fast": 1.0 / 1000,
    "basic": 5.0 / 1000,
    "advanced": 5.0 / 1000,
}

# Docs say `advanced` is used when `mode` is not set (search/modes.md).
SEARCH_DEFAULT_MODE = "advanced"

# Extract: $1 per 1,000 URLs.
EXTRACT_PER_URL = 1.0 / 1000

# Task API: per run, from the pricing doc ($ per 1,000 runs / 1000).
TASK_PER_RUN = {
    "lite": 5 / 1000,
    "base": 10 / 1000,
    "core": 25 / 1000,
    "core2x": 50 / 1000,
    "pro": 100 / 1000,
    "ultra": 300 / 1000,
    "ultra2x": 600 / 1000,
    "ultra4x": 1200 / 1000,
    "ultra8x": 2400 / 1000,
}

# Responses API: from $10 per 1,000 requests (lowest tier, so a floor).
RESPONSES_PER_REQUEST = 10.0 / 1000
