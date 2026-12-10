"""Drive the MCP server over stdio (dev test): initialize, list tools,
call explain_move + solana_market_snapshot. Prints short result excerpts.
"""
import json
import subprocess
import sys

MSGS = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize",
     "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
     "params": {"name": "solana_market_snapshot", "arguments": {}}},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
     "params": {"name": "explain_move",
                "arguments": {
                    "mint": "7jHGjfwer6d7eMjvPuHJdxpRxsQk7TDZ7BxVyHEFpump"}}},
]


def main():
    proc = subprocess.Popen(
        [sys.executable, "-m", "whymoved.mcp_server"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, cwd=".")
    inp = "\n".join(json.dumps(m) for m in MSGS) + "\n"
    try:
        out, err = proc.communicate(input=inp, timeout=120)
    except subprocess.TimeoutExpired:
        proc.kill()
        print("TIMEOUT")
        return 1
    for line in out.strip().split("\n"):
        msg = json.loads(line)
        rid = msg.get("id")
        if "result" in msg:
            res = msg["result"]
            if rid == 2:
                print(f"id={rid} tools=" +
                      f"{[t['name'] for t in res['tools']]}")
            elif rid in (3, 4):
                text = res["content"][0]["text"]
                print(f"id={rid} result excerpt: {text[:400]}")
            else:
                print(f"id={rid} result: {json.dumps(res)[:200]}")
        else:
            print(f"id={rid} ERROR: {msg.get('error')}")
    if err.strip():
        print("stderr:", err.strip()[:500], file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
