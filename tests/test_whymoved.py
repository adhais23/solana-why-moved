"""Unit tests for WhyMoved — mocked HTTP, no key, no network.

Run:  python3 -m unittest discover -s tests -v
"""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from whymoved import brief as brief_mod  # noqa: E402
from whymoved import detect as detect_mod  # noqa: E402
from whymoved import explain as explain_mod  # noqa: E402
from whymoved.cg import CgError, CoinGeckoClient  # noqa: E402
from whymoved.mcp_server import TOOLS, _call_tool  # noqa: E402


def _pool(mint, h24=0.0, h6=0.0, vol=0.0, reserve=0.0, age_h=48.0,
          name="TKN / SOL"):
    created = (datetime.now(timezone.utc)
               - timedelta(hours=age_h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": f"solana_pool_{mint}", "attributes": {
        "address": "pooladdr1", "name": name,
        "base_token_price_usd": "0.01", "fdv_usd": 100000,
        "market_cap_usd": 100000, "pool_created_at": created,
        "price_change_percentage": {"h24": h24, "h6": h6, "h1": 0.0},
        "volume_usd": {"h24": vol},
        "reserve_in_usd": reserve,
        "transactions": {"h24": {"buys": 100, "sells": 50}}},
        "relationships": {"base_token": {"data": {
            "id": f"solana_{mint}", "type": "token"}}}}


class TestDetect(unittest.TestCase):
    def test_sharp_up_pool(self):
        dets = detect_mod.detect_from_pools(
            [_pool("mintA", h24=250.0, vol=100000, reserve=50000)], "test")
        self.assertEqual(len(dets), 1)
        self.assertIn("sharp_up", dets[0]["kinds"])
        self.assertEqual(dets[0]["mint"], "mintA")

    def test_volume_surge(self):
        dets = detect_mod.detect_from_pools(
            [_pool("mintB", h24=5.0, vol=300000, reserve=50000)], "test")
        self.assertEqual(len(dets), 1)
        self.assertIn("volume_surge", dets[0]["kinds"])
        self.assertEqual(dets[0]["volume_reserve_ratio"], 6.0)

    def test_new_listing(self):
        dets = detect_mod.detect_from_pools(
            [_pool("mintC", h24=2.0, vol=1000, reserve=20000, age_h=5)],
            "test")
        self.assertEqual(len(dets), 1)
        self.assertIn("new_listing", dets[0]["kinds"])

    def test_quiet_pool_ignored(self):
        dets = detect_mod.detect_from_pools(
            [_pool("mintD", h24=2.0, vol=1000, reserve=50000)], "test")
        self.assertEqual(dets, [])

    def test_tiny_volume_sharp_move_ignored(self):
        # +500% on $49 of volume is noise, not a move.
        dets = detect_mod.detect_from_pools(
            [_pool("mintD2", h24=500.0, vol=49, reserve=2000)], "test")
        self.assertEqual(dets, [])

    def test_dedupe_keeps_strongest(self):
        dets = detect_mod.detect_from_pools(
            [_pool("mintE", h24=120.0, vol=1000, reserve=50000),
             _pool("mintE", h24=300.0, vol=1000, reserve=50000)], "test")
        self.assertEqual(len(dets), 1)
        self.assertEqual(dets[0]["h24_change"], 300.0)

    def test_majors(self):
        movers = [{"id": "solana", "symbol": "sol", "name": "Solana",
                   "current_price": 60.0, "price_change_percentage_24h": -12.5,
                   "total_volume": 1e9, "market_cap": 1e10,
                   "fully_diluted_valuation": 1e10}]
        dets = detect_mod.detect_from_movers(movers)
        self.assertEqual(len(dets), 1)
        self.assertEqual(dets[0]["kinds"], ["sharp_down"])


class TestClient(unittest.TestCase):
    def _resp(self, payload, status=200):
        body = json.dumps(payload).encode()
        resp = mock.MagicMock()
        resp.read.return_value = body
        resp.status = status
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False
        return resp

    def test_get_retries_on_429_then_succeeds(self):
        cg = CoinGeckoClient(api_key="x")
        err = urllib.error.HTTPError("url", 429, "rate", {}, io.BytesIO(b""))
        with mock.patch("urllib.request.urlopen",
                        side_effect=[err, self._resp({"ok": True})]):
            with mock.patch("time.sleep"):
                self.assertEqual(cg.get("/ping"), {"ok": True})

    def test_get_401_fails_fast(self):
        cg = CoinGeckoClient(api_key="x")
        err = urllib.error.HTTPError("url", 401, "unauth", {}, io.BytesIO(b""))
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(CgError):
                cg.get("/ping")

    def test_cache_avoids_second_call(self):
        cg = CoinGeckoClient(api_key="x", cache_ttl=60)
        with mock.patch("urllib.request.urlopen",
                        return_value=self._resp({"ok": True})) as m:
            cg.get("/ping")
            cg.get("/ping")
            self.assertEqual(m.call_count, 1)

    def test_missing_key_raises(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(CgError):
                CoinGeckoClient()


class FakeCg:
    """Stub client returning fixture data for explain tests."""

    def __init__(self, token=None, info=None, holders=None, candles=None,
                 pool=None, traders=None):
        self._token = token or {}
        self._info = info or {}
        self._holders = holders or []
        self._candles = candles if candles is not None else []
        self._pool = pool or {}
        self._traders = traders or []
        self.calls_made = 0

    def token(self, mint):
        return {"data": {"attributes": self._token,
                         "relationships": {"top_pools": {"data": [
                             {"id": "solana_pooladdr1"}]}}}}
    def token_info(self, mint):
        return {"data": {"attributes": self._info}}
    def top_holders(self, mint):
        return {"data": {"attributes": {"holders": self._holders}}}
    def pool_ohlcv(self, pool, timeframe="hour", limit=24):
        return self._candles
    def get(self, path):
        return {"data": {"attributes": self._pool}}
    def top_traders(self, mint):
        return {"data": self._traders}


def _candles_vertical():
    base = 100.0
    rows = []
    for i in range(24):
        price = base if i < 22 else (base * 1.05 if i == 22 else base * 2.0)
        rows.append([1796800000 + i * 3600, price, price, price, price, 1000])
    return rows


class TestExplain(unittest.TestCase):
    def _base(self, **over):
        token = {"symbol": "TKN", "name": "Token", "price_usd": 0.02,
                 "market_cap_usd": 200000, "fdv_usd": 200000,
                 "volume_usd": {"h24": 500000},
                 "total_reserve_in_usd": 40000}
        info = {"symbol": "TKN", "name": "Token", "gt_score": 70,
                "gt_verified": True, "is_honeypot": False,
                "mint_authority": None, "freeze_authority": None,
                "holders": {"count": 1000,
                            "distribution_percentage": {"top_10": "23.0"}},
                "developer_holding_percentage": 2.0}
        pool = {"price_change_percentage": {"h24": 120.0, "h6": 40.0},
                "volume_usd": {"h24": 500000}, "reserve_in_usd": 40000,
                "transactions": {"h24": {"buys": 800, "sells": 200}},
                "pool_created_at": (datetime.now(timezone.utc)
                                    - timedelta(hours=72)
                                    ).strftime("%Y-%m-%dT%H:%M:%SZ")}
        holders = [{"percentage": "5.0"}, {"percentage": "4.0"}]
        kw = {"token": token, "info": info, "holders": holders,
              "candles": _candles_vertical(), "pool": pool, "traders": []}
        kw.update(over)
        return FakeCg(**kw)

    def test_large_actor_flow(self):
        expl = explain_mod.explain_move(self._base(), "mintX")
        self.assertEqual(expl["verdict"], "large-actor flow")
        self.assertEqual(expl["symbol"], "TKN")
        self.assertTrue(any(e["label"] == "volume_reserve_ratio_24h"
                            for e in expl["evidence"]))

    def test_honeypot_flag(self):
        fake = self._base()
        fake._info["is_honeypot"] = True
        expl = explain_mod.explain_move(fake, "mintX")
        self.assertTrue(expl["verdict"].startswith("high-risk"))

    def test_fresh_listing(self):
        fake = self._base()
        fake._pool["pool_created_at"] = (
            datetime.now(timezone.utc) - timedelta(hours=5)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        expl = explain_mod.explain_move(fake, "mintX")
        self.assertEqual(expl["verdict"], "fresh-listing momentum")

    def test_shape_vertical(self):
        shape, detail = explain_mod._classify_shape(_candles_vertical())
        self.assertEqual(shape, "vertical")
        self.assertAlmostEqual(detail["total_24h_pct"], 100.0)

    def test_shape_unknown_on_short_data(self):
        shape, _ = explain_mod._classify_shape([[0, 1, 1, 1, 1, 1]])
        self.assertEqual(shape, "unknown")


class TestBrief(unittest.TestCase):
    def test_render_and_write(self):
        expl = {"mint": "mintX", "symbol": "TKN", "name": "Token",
                "pool_address": "pool1", "direction": "up",
                "h24_change_pct": 120.0, "verdict": "large-actor flow",
                "confidence": "high", "summary": "TKN moved +120%.",
                "drivers": ["d1"], "risks": [], "evidence": [
                    {"label": "price_usd", "value": 0.02,
                     "source": "/onchain/..."}],
                "unavailable": [],
                "endpoints_used": ["/onchain/..."],
                "generated_at": "2026-12-10T00:00:00+00:00"}
        md = brief_mod.render_markdown(expl)
        self.assertIn("large-actor flow", md)
        self.assertIn("CoinGecko API", md)
        with tempfile.TemporaryDirectory() as d:
            md_path, html_path = brief_mod.write_brief(d, expl)
            self.assertTrue(os.path.exists(md_path))
            self.assertTrue(os.path.exists(html_path))
            with open(os.path.join(d, "ledger.jsonl")) as f:
                self.assertEqual(json.loads(f.read())["mint"], "mintX")


class TestMcpTools(unittest.TestCase):
    def test_tools_listed(self):
        names = {t["name"] for t in TOOLS}
        self.assertEqual(names, {"explain_move", "scan_moves",
                                 "token_diligence",
                                 "solana_market_snapshot"})

    def test_token_diligence_with_stub(self):
        fake = FakeCg(info={"symbol": "TKN", "name": "Token",
                            "gt_score": 70, "gt_verified": True,
                            "is_honeypot": False, "mint_authority": None,
                            "freeze_authority": None,
                            "holders": {"count": 500,
                                        "distribution_percentage": {
                                            "top_10": "15.0"}},
                            "developer_holding_percentage": 1.5},
                      holders=[{"percentage": "10.0"},
                               {"percentage": "5.0"}])
        out = _call_tool(fake, "token_diligence", {"mint": "mintX"})
        payload = json.loads(out["content"][0]["text"])
        self.assertEqual(payload["top10_holder_share_pct"], 15.0)
        self.assertFalse(payload["is_honeypot"])


if __name__ == "__main__":
    unittest.main()
