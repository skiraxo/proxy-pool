"""Pull raw proxies from the feeds and parse them.

Parsing is pure (no network) so it can be unit-tested; fetch_all does the downloading.
"""
from __future__ import annotations
import asyncio
import logging
import re

from models import Proxy

logger = logging.getLogger("proxy_pool.fetch")

# Matches an optional scheme, then an IPv4 host and a port, at the start of a line.
# Anything after the port (country code, latency, "#comment") is ignored.
_LINE_RE = re.compile(
    r"^(?:(?P<scheme>socks4|socks5|https?)://)?"
    r"(?P<host>\d{1,3}(?:\.\d{1,3}){3}):(?P<port>\d{2,5})"
)


def parse_proxies(text, default_protocol):
    """Turn one feed's text into Proxy objects. Bad/blank/comment lines are skipped."""
    proxies = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _LINE_RE.match(line)
        if not match:
            continue
        port = int(match.group("port"))
        if not 0 < port < 65536:
            continue
        proxies.append(Proxy(host=match.group("host"), port=port,
                             protocol=match.group("scheme") or default_protocol))
    return proxies


def dedupe(proxies):
    """Drop repeats, keeping the first occurrence (same host+port+protocol = same proxy)."""
    seen = {}
    for proxy in proxies:
        seen.setdefault(proxy.key, proxy)
    return list(seen.values())


async def _fetch_one(session, url, default_protocol, timeout_s):
    import aiohttp
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout_s)) as resp:
            if resp.status != 200:
                logger.warning("feed %s -> HTTP %s", url, resp.status)
                return []
            text = await resp.text()
    except Exception as e:  # a dead or slow feed must never stop the others
        logger.warning("feed %s failed: %r", url, e)
        return []
    return parse_proxies(text, default_protocol)


async def fetch_all(sources, timeout_s=20):
    """Download every feed in parallel and return the combined, de-duplicated list."""
    import aiohttp
    async with aiohttp.ClientSession(headers={"User-Agent": "proxy-pool"}) as session:
        results = await asyncio.gather(
            *(_fetch_one(session, url, proto, timeout_s) for url, proto in sources)
        )
    return dedupe([p for sublist in results for p in sublist])
