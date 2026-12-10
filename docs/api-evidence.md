# API evidence — real CoinGecko calls made by WhyMoved

All calls go to `https://pro-api.coingecko.com/api/v3` with the
`x-cg-pro-api-key` header (Analyst plan). Key redacted everywhere.
Captured 10 Dec 2026, live, by `python cli.py smoke` and
`scripts/smoke.py` (12/12 endpoints HTTP 200) and one `scan` cycle
(35 calls for 5 explanations).

## Ping

```
GET /ping
→ 200 {"gecko_says":"(V3) To the Moon!"}
```

## SOL context

```
GET /simple/price?ids=solana&vs_currencies=usd&include_24hr_vol=true&include_24hr_change=true
→ 200 {"solana":{"usd":60.74,"usd_24h_vol":4034725797.4,"usd_24h_change":1.99}}
```

## Ecosystem movers

```
GET /coins/markets?vs_currency=usd&category=solana-ecosystem&order=volume_desc&per_page=5&page=1
→ 200 [{"id":"tether","symbol":"usdt","current_price":0.999669,
        "market_cap":171836347540,"total_volume":59294500848, ...}]
```

## Trending pools (Solana)

```
GET /onchain/networks/solana/trending_pools?include=base_token&page=1
→ 200 {"data":[{"id":"solana_HdngvFTYVLFETcmv5ND3G3upH4yNR5r6NLyFUJtYD5mo",
  "attributes":{"name":"TWO / SOL","pool_created_at":"2026-12-09T12:10:13Z",
  "base_token_price_usd":"0.0008947…","fdv_usd":801748.67,
  "price_change_percentage":{"h24":2998.8,"h6":30.4,"h1":-7.2},
  "volume_usd":{"h24":3240124.7},"reserve_in_usd":70002.5,
  "transactions":{"h24":{"buys":40518,"sells":32921,"buyers":9819,
  "sellers":8539}}}}]}
```

## Token + safety (TWO, the +3,117% mover)

```
GET /onchain/networks/solana/tokens/7jHGjfwer6d7eMjvPuHJdxpRxsQk7TDZ7BxVyHEFpump?include=top_pools
→ 200 {"data":{"attributes":{"name":"TwoStrangers","symbol":"TWO",
  "price_usd":0.0008526,"fdv_usd":817624.7,"market_cap_usd":817624.7,
  "volume_usd":{"h24":4005343.85},"total_reserve_in_usd":41566.5}}}

GET /onchain/networks/solana/tokens/7jHGjf…/info
→ 200 {"data":{"attributes":{"gt_score":78.70,"gt_verified":true,
  "is_honeypot":"unknown","mint_authority":"no","freeze_authority":"no",
  "holders":{"count":2815,"distribution_percentage":{"top_10":"23.4479"}},
  "developer_holding_percentage":"0.04"}}}

GET /onchain/networks/solana/tokens/7jHGjf…/top_holders
→ 200 {"data":{"attributes":{"holders":[{"rank":1,"label":"LP",
  "percentage":"30.1895", ...}]}}}
```

Note: `is_honeypot` returns the string `"unknown"` (not a boolean) and
authorities return `"no"` when renounced — the explainer normalises
these (see `whymoved/explain.py`).

## OHLCV (hourly candles, newest-first — the client sorts ascending)

```
GET /onchain/networks/solana/pools/HdngvFTYVLFETcmv5ND3G3upH4yNR5r6NLyFUJtYD5mo/ohlcv/hour?aggregate=1&limit=24
→ 200 {"data":{"attributes":{"ohlcv_list":[[1796875200,274.98,275.83,...], ...]}}}
```

## Megafilter (Analyst+)

```
GET /onchain/pools/megafilter?networks=solana&sort=h24_trending&reserve_in_usd_min=1000&checks=good_gt_score&include=base_token&limit=3
→ 200 (pools with base-token relationships, same shape as trending_pools)
```

## What the API made possible / where it got in the way

- Possible: every number in a brief comes from one API family, so the
  whole product is grounded in a single source — trending/new pools for
  discovery, token/info/holders for safety, OHLCV for move shape.
- Friction: `top_holders` returns two shapes (`data` as a dict with
  `attributes.holders`, or a bare list) depending on the token; the
  client handles both. `is_honeypot`/`mint_authority` are strings, not
  booleans. OHLCV comes newest-first. `top_traders` only covers tokens
  created after 1 Sep 2023, so it is best-effort evidence.
