"""One scan cycle: watch -> detect -> explain.

Budget: ~5 calls for the watch step, ~4-6 calls per explanation.
A full cycle with 5 explanations costs roughly 30-35 calls — far under
the Analyst plan's 500 RPM / 500k calls.
"""
from datetime import datetime, timezone

from .cg import CgError
from .detect import detect_from_movers, detect_from_pools
from .explain import explain_move


def _f(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def run_scan(cg, explain_top=5, per_page=50):
    """Run one full scan cycle. Returns a scan dict (JSON-serialisable)."""
    started = datetime.now(timezone.utc).isoformat()
    errors = []

    # --- market context -------------------------------------------------
    sol_change = None
    try:
        sol = cg.sol_price().get("solana", {})
        sol_change = _f(sol.get("usd_24h_change"))
    except CgError as e:
        errors.append(f"sol_price: {e}")

    movers = []
    up_share = None
    try:
        movers = cg.ecosystem_movers(per_page=per_page)
        ups = [m for m in movers
               if _f(m.get("price_change_percentage_24h"), 0) > 0]
        if movers:
            up_share = round(len(ups) / len(movers), 2)
    except CgError as e:
        errors.append(f"ecosystem_movers: {e}")

    market_context = {"sol_change_24h": sol_change,
                      "ecosystem_up_share": up_share}

    # --- pool watchlists ---------------------------------------------------
    pools = []
    for label, fetcher in (("trending_pools", cg.trending_pools),
                           ("new_pools", cg.new_pools)):
        try:
            pools.extend(fetcher().get("data", []))
        except CgError as e:
            errors.append(f"{label}: {e}")
    try:
        pools.extend(cg.megafilter(limit=20).get("data", []))
    except CgError as e:
        errors.append(f"megafilter: {e}")

    # --- detect ------------------------------------------------------------
    detections = detect_from_pools(pools, "onchain pools")
    detections += [d for d in detect_from_movers(movers) if d["mint"]]
    seen, ranked = set(), []
    for det in sorted(detections, key=lambda d: abs(d["h24_change"] or 0),
                      reverse=True):
        key = det["mint"] or det.get("coin_id", "")
        if key and key not in seen:
            seen.add(key)
            ranked.append(det)
    detections = ranked[:10]

    # --- explain -------------------------------------------------------------
    explanations = []
    for det in detections[:explain_top]:
        if not det["mint"]:
            continue
        try:
            explanations.append(explain_move(
                cg, det["mint"], det.get("pool_address") or None,
                market_context))
        except CgError as e:
            errors.append(f"explain {det['mint'][:8]}: {e}")

    return {
        "generated_at": started,
        "calls_made": cg.calls_made,
        "sol_change_24h_pct": sol_change,
        "ecosystem_up_share": up_share,
        "detections": detections,
        "explanations": explanations,
        "errors": errors,
    }
