"""Probe real CoinGecko response shapes (dev-only, prints field names only).

Usage: export COINGECKO_API_KEY=$(cat ~/workspace/long-tail-coingecko/.coingecko-key)
       python3 scripts/probe_shapes.py
"""
import sys

sys.path.insert(0, ".")
from whymoved.cg import CoinGeckoClient  # noqa: E402


def show(label, obj, depth=0):
    if isinstance(obj, dict):
        print(f"{'  ' * depth}{label}: dict keys = {sorted(obj.keys())}")
        for k, v in obj.items():
            if isinstance(v, dict):
                show(k, v, depth + 1)
            elif isinstance(v, list):
                print(f"{'  ' * (depth + 1)}{k}: list[{len(v)}]" +
                      (f" first={str(v[0])[:120]}" if v else ""))
            else:
                print(f"{'  ' * (depth + 1)}{k} = {str(v)[:120]}")
    else:
        print(f"{label}: {type(obj).__name__} {str(obj)[:200]}")


def main():
    cg = CoinGeckoClient()
    pools = cg.trending_pools()
    first = pools["data"][0]
    print("== trending pool[0] ==")
    show("pool", first["attributes"])
    rel = first.get("relationships", {}).get("base_token", {}).get("data", {})
    mint = rel.get("id", "").split("_")[-1]
    print(f"base mint: {mint}")
    print("== token == ")
    tok = cg.token(mint)
    show("token", tok["data"]["attributes"])
    top = tok["data"].get("relationships", {}).get("top_pools", {}).get("data", [])
    print(f"top_pools: {len(top)} entries")
    if top:
        show("top_pool[0]", top[0])
    print("== token info ==")
    info = cg.token_info(mint)
    show("info", info["data"]["attributes"])
    print("== top holders ==")
    holders = cg.top_holders(mint)
    show("holders", holders["data"]["attributes"])
    print(f"calls made: {cg.calls_made}")


if __name__ == "__main__":
    main()
