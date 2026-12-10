# Superteam Earn submission draft — Long Tail, AI Agents track

Fill the form at
https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/
before **15 Dec 2026 23:59 UTC (16 Dec 06:59 WIB)**.

## Project title

WhyMoved — a Solana move-explainer agent

## One-line description

An autonomous agent that watches Solana tokens, detects sharp moves, and
writes a grounded, evidence-cited explanation of why each move happened.

## Track

AI Agents with CoinGecko Data

## Links

- Public GitHub repo: https://github.com/adhais23/solana-why-moved
  (TODO: confirm the repo is public after the 14 Dec push)
- Demo video (≤ 3 min): TODO — YouTube link, recorded 14 Dec
- Live demo / repo: no hosted UI — the agent runs from the repo
  (CLI + MCP server + local dashboard), per the listing's "link the repo"
  rule for agents/bots.

## What it does (for the form's description field)

WhyMoved runs watch → detect → explain → publish on Solana data.
It scans trending/new pools, megafilter and Solana-ecosystem movers,
flags sharp moves with deterministic rules, then explains each move
from live onchain evidence: OHLCV move shape, volume vs liquidity,
holder concentration, mint/freeze authority, honeypot flag, new-pool
context, SOL/ecosystem direction and top traders. Every brief carries a
verdict, a confidence level, and an evidence table where each number
cites the CoinGecko endpoint it came from. It ships as a CLI, an MCP
server (4 tools), and a local dashboard, in Python stdlib only.

## How CoinGecko API is used

Core to the product: every number comes from CoinGecko Pro API
(`pro-api.coingecko.com/api/v3`, Analyst plan). Endpoints: `/simple/price`,
`/coins/markets?category=solana-ecosystem`, `/onchain/networks/solana/
trending_pools`, `/new_pools`, `/onchain/pools/megafilter`,
`/onchain/networks/solana/tokens/{address}` (+ `/info`, `/top_holders`,
`/top_traders`), `/onchain/networks/solana/pools/{pool}/ohlcv/hour`.
See README + `docs/api-evidence.md` for the full table and real
request/response excerpts.

## How Solana is used

Every data call is scoped to network `solana`: pools, tokens, holders,
OHLCV and trades are Solana DEX activity. The watchlist is the Solana
ecosystem plus SOL; token input is a Solana mint address; safety checks
read Solana mint/freeze authorities. Read-only onchain data — no wallet
connection, no signing, no mainnet funds.

## What was built from 1 Dec onwards

The whole project: new repo, new code, built 10–14 Dec 2026 for this
hackathon. No prior project reused as-is.

## Notes for the submitter (parent agent)

- The form is on Superteam Earn, logged in as adhais23 ("adhytia trio").
  Submitting needs her live browser session if the Earn form cannot be
  completed from the API — do NOT fake it; report the exact clicks.
- Verify before submitting: repo is public, demo video link is viewable
  by anyone with the link, README has 2–4 screenshots (`demo/screenshots/`).
- No fee, no signature, no wallet needed for this submission.
