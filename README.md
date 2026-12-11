# WhyMoved — why did that Solana token move?

An autonomous agent that watches Solana tokens, detects sharp moves, and
writes a grounded, evidence-cited explanation of **why** each move
happened. Built for the **Long Tail: AI Agents with CoinGecko Data**
hackathon (Superteam × CoinGecko), **AI Agents track**, 10–14 Dec 2026.

Every trader asks "why did it move?" dozens of times a day. Charts show
*that* it moved; WhyMoved answers *why* — with numbers that trace back
to live CoinGecko onchain data, not vibes.

Example (live, 10 Dec 2026): **TWO (TwoStrangers) +3,117% in 24h** →
verdict **fresh-listing momentum** (pool 17.9h old, $3.2M volume on
$71k reserve, mint/freeze authorities renounced, GT Score 78.7) —
confidence high. See `briefs/` for the full brief with its evidence
table.

## What it does

Pipeline: **watch → detect → explain → publish.**

1. **Watch** — scans Solana trending/new pools, megafilter, and the
   Solana-ecosystem movers, plus SOL context.
2. **Detect** — deterministic rules flag sharp moves (see thresholds
   below). No ML, no hidden scoring.
3. **Explain** — gathers evidence (OHLCV move shape, volume vs
   liquidity, holder concentration, mint/freeze authority, honeypot flag,
   new-pool context, SOL/ecosystem direction, top traders) and attributes
   the move to a verdict with a confidence level. Every number cites the
   CoinGecko endpoint it came from.
4. **Serve** — CLI, MCP server (stdio), and a local dashboard of briefs,
   plus a JSONL evidence ledger recording the endpoint trail behind
   every brief.

On demand: `python cli.py explain <solana-mint-address>` answers the
question for any Solana token in one shot.

## Detection rules (thresholds are in `whymoved/detect.py`)

| Rule | Threshold |
|---|---|
| Sharp move (pools) | \|h24 change\| ≥ 100% or \|h6\| ≥ 50%, with 24h volume ≥ $1,000 |
| Sharp move (ecosystem majors) | \|24h change\| ≥ 10% |
| Volume surge | 24h volume ≥ 3× pool reserve and ≥ $50,000 |
| New listing | pool created < 24h ago and reserve ≥ $10,000 |

## Verdicts (rules in `whymoved/explain.py`, first match wins)

1. **high-risk — honeypot flag set** / **mint authority live with large
   developer holding** (≥ 20%)
2. **fresh-listing momentum** — pool younger than 24h
3. **thin-pool noise — low confidence** — reserve < $10,000
4. **large-actor flow** — volume ≥ 10× reserve, buys ≥ 60%, concentrated
   hourly candles
5. **market-wide move** — SOL and ≥ 60% of the ecosystem moved the same
   way, and the token's move is comparable in size
6. **steady momentum** — gradual multi-hour climb
7. **unexplained momentum** — no single driver stands out

Verdicts, confidence levels and computed scores are WhyMoved's own
analysis, not CoinGecko fields. Not financial advice.

## Setup

Requires **Python 3.11+**. No third-party dependencies — standard
library only. No build step.

```bash
git clone https://github.com/adhais23/solana-why-moved.git
cd solana-why-moved
cp .env.example .env        # then put your CoinGecko key in .env
python cli.py smoke         # verify the key + core endpoints
python cli.py scan          # one detection cycle, writes briefs/
python cli.py explain <mint-address>
python cli.py serve         # dashboard at http://127.0.0.1:8000
```

The key can also come from the environment directly:

```bash
export COINGECKO_API_KEY=your_key_here
```

Never commit a real key. `.env` is gitignored; `.env.example` is empty
on purpose.

## MCP server (stdio)

```bash
python cli.py mcp
```

Tools: `explain_move` · `scan_moves` · `token_diligence` ·
`solana_market_snapshot`. Any MCP client (Claude Code, Codex, Cursor)
can ask "why did this Solana token move?" and get a cited brief back.

## Tests

```bash
python3 -m unittest discover -s tests -v   # mocked, no key, no network
```

19 tests: detectors, explainer verdicts, client retry/cache, brief
rendering, MCP tools.

## Screenshots

Live run, 11 Dec 2026 (SOL −4.22% 24h; 10 detections, 5 explained,
35 API calls). Headline brief: **MOONCAT +960.5% in 24h** →
fresh-listing momentum, confidence high.

![Dashboard feed](demo/screenshots/01-dashboard-feed.png)

![MOONCAT brief with evidence table](demo/screenshots/02-brief-mooncat.png)

![Terminal scan + briefing](demo/screenshots/03-terminal-scan-briefing.png)

## How CoinGecko API is used

Base URL `https://pro-api.coingecko.com/api/v3` (Analyst plan), header
`x-cg-pro-api-key`. The key is read from the environment only and is
never committed. The client retries once on HTTP 429, caches for 60 s,
and paces calls far under the 500 RPM limit. One scan cycle costs
~15–35 calls.

| Purpose | Endpoint |
|---|---|
| SOL price + 24h change/volume | `GET /simple/price?ids=solana` |
| Ecosystem movers by volume | `GET /coins/markets?category=solana-ecosystem` |
| Trending / new Solana pools | `GET /onchain/networks/solana/trending_pools`, `/new_pools` |
| Pool screening | `GET /onchain/pools/megafilter?networks=solana` |
| Token market data + top pools | `GET /onchain/networks/solana/tokens/{address}?include=top_pools` |
| Token safety (GT Score, holders, mint/freeze authority, honeypot, dev holding) | `GET /onchain/networks/solana/tokens/{address}/info` |
| Holder concentration | `GET /onchain/networks/solana/tokens/{address}/top_holders` |
| Move shape (hourly candles) | `GET /onchain/networks/solana/pools/{pool}/ohlcv/hour` |
| Top traders | `GET /onchain/networks/solana/tokens/{address}/top_traders` |
| Batch token prices | `GET /onchain/simple/networks/solana/token_price/{addresses}` |

Real request/response excerpts: `docs/api-evidence.md`.

## How Solana is used

- **Every data call is scoped to network `solana`**: pools, tokens,
  holders, OHLCV and trades are Solana DEX activity (Raydium, Orca,
  Meteora, PumpSwap pools as returned by the API).
- The watchlist is the **Solana ecosystem** (`solana-ecosystem`
  category) plus SOL itself as market context.
- Token input is a **Solana mint address**; safety checks read Solana
  mint/freeze authorities; pools are Solana DEX pools.
- Read-only onchain data: no wallet connection, no signing, no mainnet
  funds. Nothing to sign, nothing to pay.

## What was built, and when

The whole project is new work for this hackathon, built 10–14 Dec
2026. It does not reuse the author's earlier CMC Agent Toolkit (a
CoinMarketCap MCP server); only the general MCP-server/CLI pattern
informed the design, and all code here is new. It is not the Builder
Kit's 24/7 market-agent recipe: that recipe links news/movers to a
wallet's holdings; WhyMoved attributes individual token moves from
onchain evidence, with no wallet link and no news headlines.

## Attribution

Market and on-chain data: CoinGecko API.

## License

MIT — see `LICENSE`.
