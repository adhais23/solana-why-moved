"""Live endpoint smoke test for WhyMoved (dev-only).

Reads the CoinGecko Analyst key from the COINGECKO_API_KEY environment
variable only. Never prints the key. Prints HTTP status + a short,
truncated excerpt of each response body (no headers).

Usage:
    export COINGECKO_API_KEY=$(cat ~/workspace/long-tail-coingecko/.coingecko-key)
    python3 scripts/smoke.py
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = "https://pro-api.coingecko.com/api/v3"
WSOL = "So11111111111111111111111111111111111111112"

CALLS = [
    ("ping", "/ping"),
    ("sol-price", "/simple/price?ids=solana&vs_currencies=usd"
                  "&include_24hr_vol=true&include_24hr_change=true"),
    ("eco-movers", "/coins/markets?vs_currency=usd&category=solana-ecosystem"
                   "&order=volume_desc&per_page=5&page=1"),
    ("trending-pools", "/onchain/networks/solana/trending_pools"
                       "?include=base_token&page=1"),
    ("new-pools", "/onchain/networks/solana/new_pools"
                  "?include=base_token&page=1"),
    ("token-wsol", f"/onchain/networks/solana/tokens/{WSOL}?include=top_pools"),
    ("token-info-wsol", f"/onchain/networks/solana/tokens/{WSOL}/info"),
    ("token-price-wsol", f"/onchain/simple/networks/solana/token_price/{WSOL}"),
    ("megafilter", "/onchain/pools/megafilter?networks=solana"
                   "&sort=h24_trending&reserve_in_usd_min=1000"
                   "&checks=good_gt_score&limit=3"),
    ("top-holders-wsol", f"/onchain/networks/solana/tokens/{WSOL}/top_holders"),
    ("ohlcv-wsol-pool", None),  # filled in after token call: needs a pool address
    ("insights", "/insights?per_page=3&page=1"),
]


def call(key, path):
    req = urllib.request.Request(BASE + path, headers={"x-cg-pro-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]
    except Exception as e:  # noqa: BLE001 - smoke script, report and continue
        return 0, f"{type(e).__name__}: {e}"


def main():
    key = os.environ.get("COINGECKO_API_KEY", "")
    if not key:
        print("ERROR: COINGECKO_API_KEY is not set", file=sys.stderr)
        return 1
    results = {}
    pool_addr = None
    for name, path in CALLS:
        if name == "ohlcv-wsol-pool":
            if not pool_addr:
                print(f"{name:20s} SKIP (no pool address from token call)")
                continue
            path = (f"/onchain/networks/solana/pools/{pool_addr}/ohlcv/hour"
                    f"?aggregate=1&limit=5")
        status, body = call(key, path)
        results[name] = status
        excerpt = body[:300].replace("\n", " ")
        print(f"{name:20s} HTTP {status}  {excerpt}")
        if name == "token-wsol" and status == 200:
            try:
                data = json.loads(body)
                pools = data.get("data", {}).get("relationships", {}).get(
                    "top_pools", {}).get("data", [])
                if pools:
                    pool_addr = pools[0].get("id", "").split("_")[-1]
            except Exception:  # noqa: BLE001
                pass
    ok = sum(1 for s in results.values() if s == 200)
    print(f"\n{ok}/{len(results)} endpoints returned HTTP 200")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
