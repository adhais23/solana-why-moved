"""Deterministic move detectors for Solana pools/tokens.

Every rule is a plain threshold, written down here and in the README —
no ML, no hidden scoring. A detection is a candidate for the explainer;
it is not a trade signal and never says "buy".

Thresholds (long-tail pools move fast; majors move slow):
- SHARP pools: |h24 change| >= 100%, or |h6| >= 50% (and 24h volume
  >= $1,000 — below that is noise, not a move)
- SHARP ecosystem majors: |24h change| >= 10%
- VOLUME_SURGE: 24h volume >= 3x pool reserve AND >= $50,000
- NEW_LISTING: pool created < 24h ago AND reserve >= $10,000
"""
from datetime import datetime, timezone

SHARP_POOL_H24 = 100.0
SHARP_POOL_H6 = 50.0
SHARP_MAJOR_PCT = 10.0
SURGE_RATIO = 3.0
SURGE_MIN_VOLUME_USD = 50_000.0
# A "sharp" move on $49 of volume is noise, not a move.
SHARP_MIN_VOLUME_USD = 1_000.0
NEW_MAX_AGE_HOURS = 24.0
NEW_MIN_RESERVE_USD = 10_000.0
MAX_DETECTIONS = 10


def _f(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _pool_age_hours(pool_created_at):
    if not pool_created_at:
        return None
    try:
        created = datetime.fromisoformat(
            pool_created_at.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - created).total_seconds() / 3600
    except ValueError:
        return None


def _mint_from_pool(pool):
    """Base-token mint of a pool object.

    Pool ids are `solana_<pool-address>` — the mint lives in
    relationships.base_token.data.id (`solana_<mint>`). Pools without a
    base-token relationship cannot be explained; return "" for them.
    """
    rel = (pool.get("relationships", {}) or {}).get("base_token", {}) or {}
    token_id = (rel.get("data", {}) or {}).get("id", "")
    if token_id:
        return token_id.split("_")[-1]
    return ""


def detect_from_pools(pools, source):
    """Detect moves in a list of onchain pool objects (trending/new/megafilter).

    Returns a list of detection dicts, ranked by |h24 change|, deduped by
    mint address (strongest rule wins per mint).
    """
    by_mint = {}
    for pool in pools:
        attrs = pool.get("attributes", {}) or {}
        pool_id = pool.get("id", "")
        mint = _mint_from_pool(pool)
        if not mint:
            continue
        changes = attrs.get("price_change_percentage", {}) or {}
        volumes = attrs.get("volume_usd", {}) or {}
        h24 = _f(changes.get("h24"))
        h6 = _f(changes.get("h6"))
        h1 = _f(changes.get("h1"))
        vol_h24 = _f(volumes.get("h24"))
        reserve = _f(attrs.get("reserve_in_usd"))
        ratio = vol_h24 / reserve if reserve > 0 else 0.0
        age = _pool_age_hours(attrs.get("pool_created_at"))
        kinds = []
        if vol_h24 >= SHARP_MIN_VOLUME_USD and (
                abs(h24) >= SHARP_POOL_H24 or abs(h6) >= SHARP_POOL_H6):
            kinds.append("sharp_down" if h24 < 0 else "sharp_up")
        if ratio >= SURGE_RATIO and vol_h24 >= SURGE_MIN_VOLUME_USD:
            kinds.append("volume_surge")
        if age is not None and age <= NEW_MAX_AGE_HOURS \
                and reserve >= NEW_MIN_RESERVE_USD:
            kinds.append("new_listing")
        if not kinds:
            continue
        det = {
            "mint": mint,
            "pool_address": attrs.get("address", ""),
            "pool_name": attrs.get("name", ""),
            "symbol": (attrs.get("name", "").split("/")[0].strip()
                       or mint[:8]),
            "kinds": kinds,
            "price_usd": _f(attrs.get("base_token_price_usd")),
            "h24_change": h24,
            "h6_change": h6,
            "h1_change": h1,
            "volume_h24_usd": vol_h24,
            "reserve_usd": reserve,
            "volume_reserve_ratio": round(ratio, 2),
            "pool_age_hours": round(age, 1) if age is not None else None,
            "fdv_usd": _f(attrs.get("fdv_usd")),
            "market_cap_usd": _f(attrs.get("market_cap_usd")),
            "source": source,
        }
        prev = by_mint.get(mint)
        if prev is None or abs(h24) > abs(prev["h24_change"]):
            by_mint[mint] = det
        elif prev is not None:
            prev["kinds"] = sorted(set(prev["kinds"]) | set(kinds))
    ranked = sorted(by_mint.values(),
                    key=lambda d: abs(d["h24_change"]), reverse=True)
    return ranked[:MAX_DETECTIONS]


def detect_from_movers(movers):
    """Detect sharp moves among Solana-ecosystem majors (/coins/markets)."""
    out = []
    for coin in movers:
        pct = _f(coin.get("price_change_percentage_24h"))
        if abs(pct) < SHARP_MAJOR_PCT:
            continue
        out.append({
            "mint": "",  # majors are identified by CoinGecko id, not mint
            "coin_id": coin.get("id", ""),
            "symbol": (coin.get("symbol") or "").upper(),
            "pool_address": "",
            "pool_name": coin.get("name", ""),
            "kinds": ["sharp_down" if pct < 0 else "sharp_up"],
            "price_usd": _f(coin.get("current_price")),
            "h24_change": pct,
            "h6_change": None,
            "h1_change": None,
            "volume_h24_usd": _f(coin.get("total_volume")),
            "reserve_usd": None,
            "volume_reserve_ratio": None,
            "pool_age_hours": None,
            "fdv_usd": _f(coin.get("fully_diluted_valuation")),
            "market_cap_usd": _f(coin.get("market_cap")),
            "source": "coins/markets: solana-ecosystem",
        })
    return sorted(out, key=lambda d: abs(d["h24_change"]), reverse=True)
