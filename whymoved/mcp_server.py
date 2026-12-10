"""WhyMoved MCP server (stdio, JSON-RPC 2.0, hand-rolled — stdlib only).

Protocol: initialize / notifications/initialized / tools/list /
tools/call / ping. Nothing but JSON-RPC goes to stdout; all diagnostics
go to stderr.

Tools:
- explain_move {mint, pool_address?} — full grounded brief for one token
- scan_moves {explain_top?} — one detection cycle + briefs
- token_diligence {mint} — safety snapshot (info + top holders)
- solana_market_snapshot {} — SOL price + ecosystem direction
"""
import json
import sys

from .cg import CgError, CoinGeckoClient
from .explain import _is_honeypot, _is_live_authority, explain_move
from .scan import run_scan

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "whymoved", "version": "0.1.0"}

TOOLS = [
    {
        "name": "explain_move",
        "description": ("Explain why one Solana token moved: gathers live "
                        "CoinGecko onchain evidence and returns a verdict, "
                        "confidence, drivers, risks and a cited evidence "
                        "table. Input is a Solana mint address."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mint": {"type": "string",
                         "description": "Solana mint address"},
                "pool_address": {"type": "string",
                                 "description": "Pool address (optional)"},
            },
            "required": ["mint"],
        },
    },
    {
        "name": "scan_moves",
        "description": ("Run one detection cycle over Solana trending/new "
                        "pools and ecosystem movers, then explain the "
                        "sharpest moves."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "explain_top": {"type": "integer",
                                "description": "How many moves to explain "
                                               "(default 5, max 10)"},
            },
        },
    },
    {
        "name": "token_diligence",
        "description": ("Safety snapshot for one Solana mint: GT Score, "
                        "holders, mint/freeze authority, honeypot flag, "
                        "developer holding, top-10 holder share."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mint": {"type": "string",
                         "description": "Solana mint address"},
            },
            "required": ["mint"],
        },
    },
    {
        "name": "solana_market_snapshot",
        "description": ("Solana market context: SOL price + 24h change and "
                        "the share of top Solana-ecosystem coins that are up "
                        "in 24h."),
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _log(msg):
    print(f"[whymoved-mcp] {msg}", file=sys.stderr, flush=True)


def _text(payload):
    return {"content": [{"type": "text",
                         "text": json.dumps(payload, indent=2)}]}


def _call_tool(cg, name, args):
    if name == "explain_move":
        return _text(explain_move(cg, args["mint"],
                                  args.get("pool_address")))
    if name == "scan_moves":
        top = min(max(int(args.get("explain_top", 5)), 1), 10)
        return _text(run_scan(cg, explain_top=top))
    if name == "token_diligence":
        mint = args["mint"]
        info = cg.token_info(mint).get("data", {}).get("attributes", {})
        holders_resp = cg.top_holders(mint)
        hdata = holders_resp.get("data", {})
        if isinstance(hdata, list):
            holders = hdata
        else:
            holders = hdata.get("attributes", {}).get("holders", [])
        pcts = [float(h["percentage"]) for h in holders[:10]
                if h.get("percentage") is not None]
        holders_block = info.get("holders") or {}
        if not isinstance(holders_block, dict):
            holders_block = {}
        dist = holders_block.get("distribution_percentage") or {}
        return _text({
            "mint": mint,
            "symbol": info.get("symbol"),
            "name": info.get("name"),
            "gt_score": info.get("gt_score"),
            "gt_verified": info.get("gt_verified"),
            "is_honeypot": _is_honeypot(info.get("is_honeypot")),
            "honeypot_flag_raw": info.get("is_honeypot"),
            "mint_authority_live":
                _is_live_authority(info.get("mint_authority")),
            "freeze_authority_live":
                _is_live_authority(info.get("freeze_authority")),
            "holders_count": holders_block.get("count"),
            "top10_share_pct_info": dist.get("top_10"),
            "developer_holding_pct":
                info.get("developer_holding_percentage"),
            "top10_holder_share_pct":
                round(sum(pcts), 2) if pcts else None,
            "source": "/onchain/networks/solana/tokens/{address}/info "
                      "+ /top_holders",
        })
    if name == "solana_market_snapshot":
        sol = cg.sol_price().get("solana", {})
        movers = cg.ecosystem_movers(per_page=50)
        ups = [m for m in movers
               if (m.get("price_change_percentage_24h") or 0) > 0]
        return _text({
            "sol_usd": sol.get("usd"),
            "sol_change_24h_pct": sol.get("usd_24h_change"),
            "sol_volume_24h_usd": sol.get("usd_24h_vol"),
            "ecosystem_up_share":
                round(len(ups) / len(movers), 2) if movers else None,
            "ecosystem_coins_checked": len(movers),
            "source": "/simple/price + /coins/markets?category="
                      "solana-ecosystem",
        })
    raise ValueError(f"unknown tool: {name}")


def serve():
    try:
        cg = CoinGeckoClient()
    except CgError as e:
        _log(f"cannot start: {e}")
        return 1
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        method = msg.get("method", "")
        msg_id = msg.get("id")
        if method == "notifications/initialized" or msg_id is None:
            continue
        try:
            if method == "initialize":
                result = {"protocolVersion": PROTOCOL_VERSION,
                          "capabilities": {"tools": {}},
                          "serverInfo": SERVER_INFO}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = msg.get("params", {})
                result = _call_tool(cg, params.get("name", ""),
                                    params.get("arguments", {}) or {})
            elif method == "ping":
                result = {}
            else:
                raise ValueError(f"unknown method: {method}")
            sys.stdout.write(json.dumps(
                {"jsonrpc": "2.0", "id": msg_id, "result": result}) + "\n")
        except Exception as e:  # noqa: BLE001 - report JSON-RPC errors
            _log(f"error on {method}: {e}")
            sys.stdout.write(json.dumps(
                {"jsonrpc": "2.0", "id": msg_id,
                 "error": {"code": -32603, "message": str(e)}}) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())
