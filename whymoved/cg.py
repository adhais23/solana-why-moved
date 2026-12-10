"""CoinGecko API client for WhyMoved (stdlib only).

Key handling: the API key comes from the COINGECKO_API_KEY environment
variable only. It is never printed, logged, or written anywhere by this
module. All requests go to the Pro base URL with the x-cg-pro-api-key
header. Analyst plan: 500 RPM, 500k calls.

Design notes:
- One retry on HTTP 429 / 5xx with exponential backoff; 401/403 fail fast
  (a bad key will not fix itself by retrying).
- Tiny in-memory TTL cache (default 60 s) so repeated lookups of the same
  token inside one scan cycle cost one call.
- Gentle pacing (min 0.15 s between calls) keeps us far under 500 RPM.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://pro-api.coingecko.com/api/v3"
SOLANA = "solana"
WSOL = "So11111111111111111111111111111111111111112"


class CgError(Exception):
    """A CoinGecko API call failed (status + short reason, never the key)."""


def _api_key():
    key = os.environ.get("COINGECKO_API_KEY", "")
    if not key:
        raise CgError("COINGECKO_API_KEY is not set in the environment")
    return key


class CoinGeckoClient:
    def __init__(self, api_key=None, base_url=BASE_URL, timeout=30,
                 cache_ttl=60, min_interval=0.15):
        self.api_key = api_key or _api_key()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self.min_interval = min_interval
        self._cache = {}
        self._last_call = 0.0
        self.calls_made = 0

    # -- low level -----------------------------------------------------
    def get(self, path, params=None):
        """GET path (with optional query params) -> parsed JSON.

        Raises CgError on failure. Results are cached for cache_ttl.
        """
        query = urllib.parse.urlencode(params or {}, doseq=True)
        url = self.base_url + path + ("?" + query if query else "")
        now = time.time()
        hit = self._cache.get(url)
        if hit and now - hit[0] < self.cache_ttl:
            return hit[1]
        wait = self.min_interval - (now - self._last_call)
        if wait > 0:
            time.sleep(wait)
        last_exc = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    url, headers={"x-cg-pro-api-key": self.api_key})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    self._last_call = time.time()
                    self.calls_made += 1
                    data = json.loads(resp.read().decode("utf-8"))
                    self._cache[url] = (time.time(), data)
                    return data
            except urllib.error.HTTPError as e:
                last_exc = e
                if e.code in (401, 403, 404):
                    raise CgError(f"GET {path} -> HTTP {e.code}") from e
                time.sleep(2 ** attempt)
            except (urllib.error.URLError, TimeoutError) as e:
                last_exc = e
                time.sleep(2 ** attempt)
        raise CgError(f"GET {path} failed after retries: {last_exc}")

    # -- market context -------------------------------------------------
    def ping(self):
        return self.get("/ping")

    def sol_price(self):
        """SOL price + 24h volume/change."""
        return self.get("/simple/price", {
            "ids": "solana", "vs_currencies": "usd",
            "include_24hr_vol": "true", "include_24hr_change": "true",
        })

    def ecosystem_movers(self, per_page=50):
        """Solana-ecosystem coins ordered by 24h volume (desc)."""
        return self.get("/coins/markets", {
            "vs_currency": "usd", "category": "solana-ecosystem",
            "order": "volume_desc", "per_page": per_page, "page": 1,
            "price_change_percentage": "24h",
        })

    def categories(self):
        return self.get("/coins/categories")

    def insights(self, per_page=10):
        """CoinGecko Insights (Analyst+). News-like items with related coins."""
        return self.get("/insights", {"per_page": per_page, "page": 1})

    # -- onchain: pools ---------------------------------------------------
    def trending_pools(self, page=1):
        return self.get(f"/onchain/networks/{SOLANA}/trending_pools",
                        {"include": "base_token", "page": page})

    def new_pools(self, page=1):
        return self.get(f"/onchain/networks/{SOLANA}/new_pools",
                        {"include": "base_token", "page": page})

    def megafilter(self, sort="h24_trending", reserve_min=1000, limit=20):
        """Screen Solana pools (Analyst+). No honeypot check on Solana."""
        return self.get("/onchain/pools/megafilter", {
            "networks": SOLANA, "sort": sort,
            "reserve_in_usd_min": reserve_min,
            "checks": "good_gt_score",
            "include": "base_token",
            "limit": limit,
        })

    def pool_ohlcv(self, pool_address, timeframe="hour", limit=24):
        """OHLCV candles for one pool. Returns the ohlcv_list rows."""
        data = self.get(
            f"/onchain/networks/{SOLANA}/pools/{pool_address}/ohlcv/{timeframe}",
            {"aggregate": 1, "limit": limit})
        attrs = data.get("data", {}).get("attributes", {})
        return attrs.get("ohlcv_list", [])

    # -- onchain: tokens ---------------------------------------------------
    def token(self, address):
        """Token market data + top pools."""
        return self.get(f"/onchain/networks/{SOLANA}/tokens/{address}",
                        {"include": "top_pools"})

    def token_info(self, address):
        """Token safety/metadata: GT Score, holders, mint/freeze authority,
        honeypot flag, developer holding."""
        return self.get(f"/onchain/networks/{SOLANA}/tokens/{address}/info")

    def token_price(self, addresses):
        """Batch price lookup by mint address (up to 30 per call)."""
        joined = ",".join(addresses)
        return self.get(
            f"/onchain/simple/networks/{SOLANA}/token_price/{joined}")

    def top_holders(self, address):
        """Top holders (Analyst+)."""
        return self.get(
            f"/onchain/networks/{SOLANA}/tokens/{address}/top_holders")

    def top_traders(self, address):
        """Top traders (Analyst+). Only tokens created after 1 Sep 2023."""
        return self.get(
            f"/onchain/networks/{SOLANA}/tokens/{address}/top_traders")

    def token_trades(self, address):
        """Recent trades (Paid plan)."""
        return self.get(
            f"/onchain/networks/{SOLANA}/tokens/{address}/trades")
