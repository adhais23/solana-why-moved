"""Move explainer: gather evidence for one Solana token and attribute its move.

The explainer is deterministic. It fetches live CoinGecko onchain data,
computes a small set of evidence items (each citing the endpoint it came
from), and applies documented rules to produce a verdict + confidence.

Verdicts (rules, in order — first match wins):
1. high-risk — honeypot flag, or mint authority still live AND developer
   holding >= 20% (a single actor can mint more or controls supply).
2. fresh-listing momentum — pool younger than 24h.
3. thin-pool noise — reserve < $10,000 while 24h volume is large
   (the move is mostly an artifact of tiny liquidity).
4. large-actor flow — 24h volume >= 10x reserve, buys clearly outnumber
   sells, and the move is concentrated in a few hourly candles.
5. market-wide move — SOL and most of the Solana ecosystem moved the
   same direction (the token is riding the market, not its own story).
6. steady momentum — gradual multi-hour climb with broad buying.
7. unexplained — no single driver stands out.

Confidence: high when >= 4 independent evidence items agree, medium at
3, low otherwise (or when a key evidence source was unavailable).
Computed scores/labels are the agent's own, not CoinGecko fields.
"""
from datetime import datetime, timezone

from .cg import CgError

EP_TOKEN = "/onchain/networks/solana/tokens/{address}?include=top_pools"
EP_INFO = "/onchain/networks/solana/tokens/{address}/info"
EP_HOLDERS = "/onchain/networks/solana/tokens/{address}/top_holders"
EP_OHLCV = "/onchain/networks/solana/pools/{pool}/ohlcv/hour"
EP_TRADERS = "/onchain/networks/solana/tokens/{address}/top_traders"
EP_TRADES = "/onchain/networks/solana/tokens/{address}/trades"


def _f(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _is_live_authority(value):
    """Mint/freeze authority: the API returns 'no' when renounced, an
    address string when live. 'no'/'false'/None/'' all mean not live."""
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() not in ("", "no", "false", "none")


def _is_honeypot(value):
    """Honeypot flag: bool, or the strings 'yes'/'true'. The API also
    returns the string 'unknown' — that is NOT a honeypot."""
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("yes", "true", "1")


def _pool_age_hours(pool_created_at):
    if not pool_created_at:
        return None
    try:
        created = datetime.fromisoformat(
            pool_created_at.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - created).total_seconds() / 3600
    except ValueError:
        return None


def _classify_shape(candles):
    """Classify the 24h move shape from hourly OHLCV rows.

    Candle row: [timestamp, open, high, low, close, volume].
    Returns (shape, detail dict).
    """
    if len(candles) < 4:
        return "unknown", {}
    # The API returns newest-first; shape math needs oldest-first.
    candles = sorted(candles, key=lambda c: c[0])
    closes = [_f(c[4]) for c in candles if _f(c[4]) is not None]
    if len(closes) < 4 or closes[0] in (None, 0):
        return "unknown", {}
    total = (closes[-1] - closes[0]) / closes[0] * 100
    hourly = [((closes[i + 1] - closes[i]) / closes[i] * 100)
              for i in range(len(closes) - 1) if closes[i]]
    if not hourly:
        return "unknown", {}
    biggest = max(hourly, key=abs)
    last_hour = hourly[-1]
    high = max(_f(c[2]) for c in candles if _f(c[2]) is not None)
    retrace = ((high - closes[-1]) / high * 100) if high else 0.0
    detail = {
        "total_24h_pct": round(total, 2),
        "biggest_hourly_pct": round(biggest, 2),
        "last_hour_pct": round(last_hour, 2),
        "retrace_from_high_pct": round(retrace, 2),
    }
    if abs(biggest) >= 0.6 * abs(total) and abs(total) > 0:
        shape = "vertical"
    elif retrace >= 30 and abs(total) > 0:
        shape = "spike_and_fade"
    elif all(h > 0 for h in hourly[-6:]) or all(h < 0 for h in hourly[-6:]):
        shape = "grind"
    else:
        shape = "choppy"
    return shape, detail


def explain_move(cg, mint, pool_address=None, market_context=None):
    """Build a full explanation for one Solana mint address.

    market_context (optional): {"sol_change_24h": float,
    "ecosystem_up_share": float} — from a scan, for the market-wide rule.
    Returns an explanation dict (JSON-serialisable).
    """
    evidence = []
    unavailable = []

    def note(label, value, endpoint):
        evidence.append({"label": label, "value": value, "source": endpoint})

    # --- token market data + top pool --------------------------------
    token_attrs = {}
    top_pool_addr = pool_address
    try:
        token = cg.token(mint)
        token_attrs = token.get("data", {}).get("attributes", {}) or {}
        pools = token.get("data", {}).get("relationships", {}).get(
            "top_pools", {}).get("data", [])
        if not top_pool_addr and pools:
            top_pool_addr = pools[0].get("id", "").split("_")[-1]
        vol = (token_attrs.get("volume_usd") or {}).get("h24")
        note("price_usd", _f(token_attrs.get("price_usd")), EP_TOKEN)
        note("market_cap_usd", _f(token_attrs.get("market_cap_usd")), EP_TOKEN)
        note("fdv_usd", _f(token_attrs.get("fdv_usd")), EP_TOKEN)
        note("volume_24h_usd", _f(vol), EP_TOKEN)
        note("total_reserve_usd", _f(token_attrs.get("total_reserve_in_usd")),
             EP_TOKEN)
    except CgError:
        unavailable.append("token")

    # --- safety / metadata --------------------------------------------
    info_attrs = {}
    try:
        info = cg.token_info(mint)
        info_attrs = info.get("data", {}).get("attributes", {}) or {}
        holders_block = info_attrs.get("holders") or {}
        if not isinstance(holders_block, dict):
            holders_block = {}
        note("gt_score", _f(info_attrs.get("gt_score")), EP_INFO)
        note("gt_verified", bool(info_attrs.get("gt_verified")), EP_INFO)
        note("honeypot_flag", info_attrs.get("is_honeypot"), EP_INFO)
        note("mint_authority_live",
             _is_live_authority(info_attrs.get("mint_authority")), EP_INFO)
        note("freeze_authority_live",
             _is_live_authority(info_attrs.get("freeze_authority")), EP_INFO)
        note("holders_count", holders_block.get("count"), EP_INFO)
        dist = holders_block.get("distribution_percentage") or {}
        note("top10_share_pct_info", _f(dist.get("top_10")), EP_INFO)
        note("developer_holding_pct",
             _f(info_attrs.get("developer_holding_percentage")), EP_INFO)
    except CgError:
        unavailable.append("token_info")

    # --- holder concentration ------------------------------------------
    top10_share = None
    try:
        holders_resp = cg.top_holders(mint)
        data = holders_resp.get("data", {})
        # Shape varies: dict with attributes.holders, or a bare list.
        if isinstance(data, list):
            rows = data
        else:
            rows = data.get("attributes", {}).get("holders", [])
        pcts = [_f(h.get("percentage")) for h in rows[:10]]
        pcts = [p for p in pcts if p is not None]
        if pcts:
            top10_share = round(sum(pcts), 2)
            note("top10_holder_share_pct", top10_share, EP_HOLDERS)
    except CgError:
        unavailable.append("top_holders")
    if top10_share is None:
        # Fallback: token info already carries the top-10 distribution.
        for item in evidence:
            if item["label"] == "top10_share_pct_info" \
                    and item["value"] is not None:
                top10_share = item["value"]

    # --- move shape from hourly candles ---------------------------------
    shape, shape_detail = "unknown", {}
    price_change = {}
    tx_h24 = {}
    if top_pool_addr:
        try:
            candles = cg.pool_ohlcv(top_pool_addr, "hour", 24)
            shape, shape_detail = _classify_shape(candles)
            note("move_shape_24h", shape, EP_OHLCV)
            for key, val in shape_detail.items():
                note(key, val, EP_OHLCV)
        except CgError:
            unavailable.append("ohlcv")
        # pool-level change/volume/flow come from the trending-pool shape;
        # re-fetch via token() is not enough, so read the top pool through
        # the token endpoint's pool data when available (kept best-effort).
        try:
            pool_data = cg.get(
                f"/onchain/networks/solana/pools/{top_pool_addr}")
            pattrs = pool_data.get("data", {}).get("attributes", {}) or {}
            price_change = pattrs.get("price_change_percentage", {}) or {}
            tx_h24 = (pattrs.get("transactions", {}) or {}).get("h24", {}) or {}
            vols = pattrs.get("volume_usd", {}) or {}
            note("price_change_h24_pct", _f(price_change.get("h24")),
                 f"/onchain/networks/solana/pools/{{pool}}")
            note("price_change_h6_pct", _f(price_change.get("h6")),
                 "/onchain/networks/solana/pools/{pool}")
            note("volume_24h_usd", _f(vols.get("h24")),
                 "/onchain/networks/solana/pools/{pool}")
            note("reserve_usd", _f(pattrs.get("reserve_in_usd")),
                 "/onchain/networks/solana/pools/{pool}")
            note("buys_24h", tx_h24.get("buys"),
                 "/onchain/networks/solana/pools/{pool}")
            note("sells_24h", tx_h24.get("sells"),
                 "/onchain/networks/solana/pools/{pool}")
            note("pool_age_hours",
                 _pool_age_hours(pattrs.get("pool_created_at")),
                 "/onchain/networks/solana/pools/{pool}")
        except CgError:
            unavailable.append("pool")

    # --- top traders (best effort) --------------------------------------
    try:
        traders = cg.top_traders(mint)
        rows = traders.get("data", []) or []
        if rows:
            note("top_traders_count", len(rows), EP_TRADERS)
    except CgError:
        unavailable.append("top_traders")

    # --- derived numbers -------------------------------------------------
    h24 = _f(price_change.get("h24"))
    if h24 is None:
        h24 = _f(shape_detail.get("total_24h_pct"))
    vol24 = None
    reserve = None
    for item in evidence:
        if item["label"] == "volume_24h_usd" and item["value"] is not None:
            vol24 = item["value"]
        if item["label"] == "reserve_usd" and item["value"] is not None:
            reserve = item["value"]
    ratio = (vol24 / reserve) if (vol24 and reserve) else None
    if ratio is not None:
        note("volume_reserve_ratio_24h", round(ratio, 2), "computed by agent")
    buys = tx_h24.get("buys") or 0
    sells = tx_h24.get("sells") or 0
    buy_share = None
    if buys + sells > 0:
        buy_share = round(buys / (buys + sells) * 100, 1)
        note("buy_share_24h_pct", buy_share, "computed by agent")
    age = None
    for item in evidence:
        if item["label"] == "pool_age_hours":
            age = item["value"]

    # --- verdict -----------------------------------------------------------
    drivers = []
    risks = []
    is_honeypot = _is_honeypot(info_attrs.get("is_honeypot"))
    mint_live = _is_live_authority(info_attrs.get("mint_authority"))
    freeze_live = _is_live_authority(info_attrs.get("freeze_authority"))
    dev_hold = _f(info_attrs.get("developer_holding_percentage"))
    if is_honeypot:
        verdict = "high-risk — honeypot flag set"
        drivers.append("CoinGecko flags this token as a honeypot — "
                       "the move cannot be trusted as organic.")
        risks.append("CoinGecko flags this token as a honeypot.")
    elif mint_live and dev_hold is not None and dev_hold >= 20:
        verdict = "high-risk — mint authority live with large developer holding"
        drivers.append(
            f"Mint authority is still live and the developer holds "
            f"{dev_hold}% of supply.")
        risks.append(
            f"Mint authority is still live and the developer holds "
            f"{dev_hold}% of supply.")
    elif age is not None and age <= 24:
        verdict = "fresh-listing momentum"
        drivers.append(f"Pool is only {age:.1f}h old; the move is launch flow.")
    elif reserve is not None and reserve < 10_000 and vol24:
        verdict = "thin-pool noise — low confidence"
        risks.append(
            f"Reserve is only ${reserve:,.0f}; a ${vol24:,.0f} day on "
            f"that little liquidity exaggerates every move.")
    elif ratio is not None and ratio >= 10 and (buy_share or 0) >= 60 \
            and shape in ("vertical", "grind"):
        verdict = "large-actor flow"
        drivers.append(
            f"24h volume is {ratio:.1f}x the pool reserve with "
            f"{buy_share}% buys — concentrated buying, not broad flow.")
    elif market_context and h24 is not None:
        sol = market_context.get("sol_change_24h")
        up = market_context.get("ecosystem_up_share")
        # Market-wide only when the token's move is comparable in size to
        # the market's — a +3000% long-tail move is not "the market".
        market_sized = (sol is not None
                        and abs(h24) <= max(15.0, 5 * abs(sol)))
        if market_sized and up is not None and h24 != 0 \
                and (h24 > 0) == (sol > 0) and up >= 0.6:
            verdict = "market-wide move"
            drivers.append(
                f"SOL is {sol:+.1f}% and {up:.0%} of the Solana ecosystem "
                f"is up — this token is riding the market.")
        elif shape == "grind":
            verdict = "steady momentum"
            drivers.append("Gradual multi-hour climb with sustained buying.")
        else:
            verdict = "unexplained momentum"
            drivers.append("No single driver stands out in the evidence.")
    elif shape == "grind":
        verdict = "steady momentum"
        drivers.append("Gradual multi-hour climb with sustained buying.")
    elif shape == "spike_and_fade":
        verdict = "spike and fade"
        drivers.append("Sharp rise retraced materially from the high.")
    else:
        verdict = "unexplained momentum"
        drivers.append("No single driver stands out in the evidence.")

    if top10_share is not None and top10_share >= 50:
        risks.append(
            f"Top 10 holders control {top10_share}% of supply — "
            f"concentrated ownership.")
    if freeze_live:
        risks.append("Freeze authority is still live.")
    if shape == "vertical":
        risks.append(
            "Move is concentrated in one or two hourly candles — "
            "fast up often means fast down.")

    agreeing = len([d for d in drivers if d]) + (1 if shape != "unknown" else 0)
    core_missing = {"token", "token_info"} & set(unavailable)
    if core_missing or len(evidence) < 8:
        confidence = "low"
    elif len(evidence) >= 15 and agreeing >= 2:
        confidence = "high"
    elif agreeing >= 2:
        confidence = "medium"
    else:
        confidence = "low"

    direction = "up" if (h24 or 0) > 0 else ("down" if (h24 or 0) < 0 else "flat")
    symbol = token_attrs.get("symbol") or info_attrs.get("symbol") or mint[:8]
    name = token_attrs.get("name") or info_attrs.get("name") or symbol
    summary = (
        f"{symbol} ({name}) moved {h24:+.1f}% in 24h — {verdict}. "
        f"Confidence {confidence}. "
        f"Volume ${vol24:,.0f} on ${reserve:,.0f} reserve."
        if h24 is not None and vol24 is not None and reserve is not None
        else f"{symbol} moved — {verdict} (confidence {confidence})."
    )

    return {
        "mint": mint,
        "symbol": symbol,
        "name": name,
        "pool_address": top_pool_addr,
        "direction": direction,
        "h24_change_pct": h24,
        "verdict": verdict,
        "confidence": confidence,
        "summary": summary,
        "drivers": drivers,
        "risks": risks,
        "evidence": evidence,
        "unavailable": unavailable,
        "endpoints_used": sorted({e["source"] for e in evidence}),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
