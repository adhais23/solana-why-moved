"""WhyMoved — Solana move-explainer agent (CLI).

Commands:
  smoke            verify the CoinGecko key + core endpoints
  scan             one detection cycle, explain top moves, write briefs
  explain <mint>   explain one Solana token right now
  briefing         print the latest scan summary from the ledger
  serve            serve the brief dashboard on localhost
  mcp              run the MCP server over stdio

The CoinGecko key comes from COINGECKO_API_KEY only (never a flag).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from whymoved.brief import render_markdown, write_brief  # noqa: E402
from whymoved.cg import CgError, CoinGeckoClient  # noqa: E402
from whymoved.explain import explain_move  # noqa: E402
from whymoved.scan import run_scan  # noqa: E402

DEFAULT_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "briefs")


def _client():
    try:
        return CoinGeckoClient()
    except CgError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        print("Set COINGECKO_API_KEY (see .env.example).", file=sys.stderr)
        raise SystemExit(2)


def cmd_smoke(_args):
    cg = _client()
    checks = [
        ("ping", lambda: cg.ping()),
        ("sol-price", lambda: cg.sol_price()),
        ("ecosystem-movers", lambda: cg.ecosystem_movers(per_page=5)),
        ("trending-pools", lambda: cg.trending_pools()),
        ("new-pools", lambda: cg.new_pools()),
        ("megafilter", lambda: cg.megafilter(limit=3)),
    ]
    ok = 0
    for name, fn in checks:
        try:
            fn()
            print(f"  ok   {name}")
            ok += 1
        except CgError as e:
            print(f"  FAIL {name}: {e}")
    print(f"{ok}/{len(checks)} checks passed ({cg.calls_made} API calls)")
    return 0 if ok == len(checks) else 1


def cmd_scan(args):
    cg = _client()
    scan = run_scan(cg, explain_top=args.explain_top)
    print(f"scan {scan['generated_at']}: SOL "
          f"{scan['sol_change_24h_pct']:+.2f}% 24h, "
          f"ecosystem up {scan['ecosystem_up_share']}")
    print(f"detections: {len(scan['detections'])}, "
          f"explained: {len(scan['explanations'])}, "
          f"API calls: {scan['calls_made']}")
    for err in scan["errors"]:
        print(f"  note: {err}")
    for expl in scan["explanations"]:
        md, _html = write_brief(args.out, expl)
        print(f"  - {expl['symbol']}: {expl['verdict']} "
              f"({expl['confidence']}) -> {md}")
    return 0


def cmd_explain(args):
    cg = _client()
    expl = explain_move(cg, args.mint, args.pool)
    print(render_markdown(expl))
    if args.out:
        md, html = write_brief(args.out, expl)
        print(f"saved: {md}\n       {html}", file=sys.stderr)
    return 0


def cmd_briefing(args):
    ledger = os.path.join(args.out, "ledger.jsonl")
    if not os.path.exists(ledger):
        print("No briefs yet — run `python cli.py scan` first.")
        return 1
    latest = None
    with open(ledger, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                latest = json.loads(line)
    if not latest:
        print("Ledger is empty.")
        return 1
    print(render_markdown(latest))
    return 0


def cmd_serve(args):
    from whymoved.dashboard import serve
    return serve(args.out, port=args.port)


def cmd_mcp(_args):
    from whymoved.mcp_server import serve
    return serve()


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="whymoved",
        description="WhyMoved — explain why a Solana token moved.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("smoke", help="verify key + core endpoints")
    p_scan = sub.add_parser("scan", help="one detection + explain cycle")
    p_scan.add_argument("--explain-top", type=int, default=5)
    p_scan.add_argument("--out", default=DEFAULT_OUT)
    p_exp = sub.add_parser("explain", help="explain one mint address")
    p_exp.add_argument("mint")
    p_exp.add_argument("--pool", default=None)
    p_exp.add_argument("--out", default=DEFAULT_OUT)
    p_br = sub.add_parser("briefing", help="print the latest brief")
    p_br.add_argument("--out", default=DEFAULT_OUT)
    p_srv = sub.add_parser("serve", help="serve the brief dashboard")
    p_srv.add_argument("--out", default=DEFAULT_OUT)
    p_srv.add_argument("--port", type=int, default=8000)
    sub.add_parser("mcp", help="run the MCP server over stdio")

    args = parser.parse_args(argv)
    handler = {"smoke": cmd_smoke, "scan": cmd_scan,
               "explain": cmd_explain, "briefing": cmd_briefing,
               "serve": cmd_serve, "mcp": cmd_mcp}[args.command]
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
