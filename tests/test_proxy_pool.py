"""Unit tests for the pure logic (no network needed): parsing, dedupe, selection,
ranking and the HTML report."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fetch
import report
from models import Proxy, select_good


class ParseTests(unittest.TestCase):
    def test_bare_host_port_uses_default_protocol(self):
        proxies = fetch.parse_proxies("1.2.3.4:8080\n5.6.7.8:3128\n", "http")
        self.assertEqual(len(proxies), 2)
        self.assertEqual(proxies[0].host, "1.2.3.4")
        self.assertEqual(proxies[0].port, 8080)
        self.assertEqual(proxies[0].protocol, "http")

    def test_scheme_prefix_overrides_default(self):
        proxies = fetch.parse_proxies("socks5://9.9.9.9:1080", "http")
        self.assertEqual(proxies[0].protocol, "socks5")
        self.assertEqual(proxies[0].url, "socks5://9.9.9.9:1080")

    def test_trailing_junk_and_comments_ignored(self):
        text = "# a comment\n1.2.3.4:8080 TN 120ms\n\nnot-a-proxy\nhost:port\n"
        proxies = fetch.parse_proxies(text, "http")
        self.assertEqual(len(proxies), 1)
        self.assertEqual(proxies[0].address, "1.2.3.4:8080")

    def test_bad_port_rejected(self):
        self.assertEqual(fetch.parse_proxies("1.2.3.4:99999", "http"), [])

    def test_dedupe_keeps_one_per_key(self):
        proxies = [Proxy("1.1.1.1", 80, "http"), Proxy("1.1.1.1", 80, "http"),
                   Proxy("1.1.1.1", 80, "socks5")]
        self.assertEqual(len(fetch.dedupe(proxies)), 2)


class SelectionTests(unittest.TestCase):
    def _p(self, **kw):
        base = dict(host="1.1.1.1", port=80, protocol="http", alive=True, anonymous=True,
                    latency_ms=500, targets_ok=1, targets_total=1)
        base.update(kw)
        return Proxy(**base)

    def test_requires_alive_and_anonymous(self):
        self.assertFalse(self._p(alive=False).is_good(8000, True))
        self.assertFalse(self._p(anonymous=False).is_good(8000, True))

    def test_latency_cap(self):
        self.assertFalse(self._p(latency_ms=9000).is_good(8000, True))
        self.assertTrue(self._p(latency_ms=9000).is_good(10000, True))

    def test_target_required_only_when_asked(self):
        p = self._p(targets_ok=0, targets_total=1)
        self.assertFalse(p.is_good(8000, require_target=True))
        self.assertTrue(p.is_good(8000, require_target=False))

    def test_all_vs_any_mode(self):
        p = self._p(targets_ok=1, targets_total=3)  # loaded 1 of 3 target sites
        self.assertFalse(p.is_good(8000, True, target_mode="all"))
        self.assertTrue(p.is_good(8000, True, target_mode="any"))

    def test_ranking_more_targets_then_latency(self):
        a = self._p(latency_ms=100, targets_ok=0, targets_total=2)
        b = self._p(latency_ms=900, targets_ok=2, targets_total=2)
        c = self._p(latency_ms=300, targets_ok=2, targets_total=2)
        good = select_good([a, b, c], 8000, require_target=False)
        # more targets passed first; among equals, faster first
        self.assertEqual([p.latency_ms for p in good], [300, 900, 100])


class ReportTests(unittest.TestCase):
    def test_mask_ip(self):
        self.assertEqual(report.mask_ip("41.226.11.5"), "41.226.x.x")
        self.assertEqual(report.mask_ip(None), "unknown")

    def test_html_has_counts_and_rows(self):
        good = [Proxy("1.2.3.4", 8080, "http", alive=True, anonymous=True,
                      latency_ms=250, targets_ok=1, targets_total=1)]
        stats = {"generated_at": "2026-11-29 16:00", "duration_s": 12, "fetched": 100,
                 "tested": 100, "alive": 30, "anonymous": 20, "target_ok": 5, "good": 1,
                 "check_target": True, "target_mode": "all",
                 "targets": ["https://example.com/"], "real_ip": "41.2.x.x"}
        out = report.build_html(good, stats)
        self.assertIn("1.2.3.4:8080", out)
        self.assertIn("Good", out)
        self.assertIn("https://example.com/", out)


class ConnectTimeoutTests(unittest.IsolatedAsyncioTestCase):
    """The connect/total timeout split is the main speed fix, so pin that it's actually wired."""

    class _Cfg:
        TIMEOUT_S = 12.0
        CONNECT_TIMEOUT_S = 5.0
        USER_AGENT = "test"

    async def test_sock_connect_separated_from_total(self):
        import validate
        session, kwargs = await validate._open_session(Proxy("1.2.3.4", 8080, "http"), self._Cfg)
        try:
            self.assertEqual(session.timeout.total, 12.0)
            self.assertEqual(session.timeout.sock_connect, 5.0)
            self.assertEqual(kwargs, {"proxy": "http://1.2.3.4:8080"})
        finally:
            await session.close()

    async def test_missing_connect_timeout_falls_back_safely(self):
        import validate

        class Cfg:
            TIMEOUT_S = 12.0
            USER_AGENT = "test"

        session, _ = await validate._open_session(Proxy("1.2.3.4", 8080, "http"), Cfg)
        try:
            self.assertEqual(session.timeout.total, 12.0)
            self.assertIsNone(session.timeout.sock_connect)
        finally:
            await session.close()


if __name__ == "__main__":
    unittest.main()
