"""Async validation: is a proxy alive, anonymous, fast, and (optionally) able to load the
target site? This is the only place that sends traffic through the proxies."""
from __future__ import annotations
import asyncio
import logging
from time import perf_counter

import config
from models import Proxy  # noqa: F401  (kept for type clarity / external imports)

logger = logging.getLogger("proxy_pool.validate")

try:
    from aiohttp_socks import ProxyConnector
    _HAS_SOCKS = True
except ImportError:  # SOCKS proxies are skipped with a clear error if this isn't installed
    _HAS_SOCKS = False


async def get_real_ip(cfg=config):
    """Our own public IP, fetched directly (no proxy). Used to spot transparent proxies."""
    import aiohttp
    try:
        async with aiohttp.ClientSession(headers={"User-Agent": cfg.USER_AGENT}) as session:
            async with session.get(cfg.IP_ECHO_URL, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                data = await resp.json(content_type=None)
                return data.get("ip")
    except Exception as e:
        logger.warning("could not determine real IP (%r); anonymity check may be unreliable", e)
        return None


async def _open_session(proxy, cfg):
    """A ClientSession wired to this proxy, plus the per-request kwargs to use with it."""
    import aiohttp
    # total = the whole check; sock_connect = just reaching the proxy. A dead proxy fails the
    # TCP connect in CONNECT_TIMEOUT_S instead of hanging for the full TIMEOUT_S, which is where
    # almost all the build time used to go (see config.py). A good-but-slow proxy connects fast
    # and still gets the full total for its fetch, so this never drops a good one.
    connect_timeout = getattr(cfg, "CONNECT_TIMEOUT_S", None)
    timeout = aiohttp.ClientTimeout(total=cfg.TIMEOUT_S, sock_connect=connect_timeout)
    headers = {"User-Agent": cfg.USER_AGENT}
    if proxy.protocol in ("http", "https"):
        session = aiohttp.ClientSession(timeout=timeout, headers=headers)
        return session, {"proxy": f"http://{proxy.host}:{proxy.port}"}
    if not _HAS_SOCKS:
        raise RuntimeError("aiohttp_socks not installed; cannot test SOCKS proxies")
    connector = ProxyConnector.from_url(proxy.url)
    session = aiohttp.ClientSession(timeout=timeout, headers=headers, connector=connector)
    return session, {}


async def _exit_ip(session, kwargs, cfg):
    start = perf_counter()
    async with session.get(cfg.IP_ECHO_URL, **kwargs) as resp:
        if resp.status != 200:
            raise RuntimeError(f"ip echo HTTP {resp.status}")
        data = await resp.json(content_type=None)
    latency_ms = int((perf_counter() - start) * 1000)
    return data.get("ip"), latency_ms


async def _count_targets(session, kwargs, cfg):
    """How many of the target sites this proxy can load (HTTP 200), out of the total.
    Never raises - a target that errors just doesn't count."""
    ok = 0
    for url in cfg.TARGETS:
        try:
            async with session.get(url, **kwargs) as resp:
                await resp.read()
                if resp.status == 200:
                    ok += 1
        except Exception:
            pass
    return ok, len(cfg.TARGETS)


async def check(proxy, real_ip, cfg=config):
    """Fill in the proxy's result fields. Never raises - failures land in proxy.error."""
    try:
        session, kwargs = await _open_session(proxy, cfg)
    except Exception as e:
        proxy.error = f"setup: {e}"
        return proxy
    try:
        exit_ip, latency = await _exit_ip(session, kwargs, cfg)
        proxy.alive = True
        proxy.exit_ip = exit_ip
        proxy.latency_ms = latency
        proxy.anonymous = bool(exit_ip) and exit_ip != real_ip
        if proxy.anonymous and cfg.CHECK_TARGET:
            proxy.targets_ok, proxy.targets_total = await _count_targets(session, kwargs, cfg)
    except Exception as e:
        proxy.error = str(e) or repr(e)
    finally:
        await session.close()
    return proxy


async def validate_all(proxies, real_ip, cfg=config, on_done=None):
    """Test every proxy concurrently (capped by cfg.CONCURRENCY). `on_done(proxy)` is
    called as each one finishes - used to drive the progress bar."""
    semaphore = asyncio.Semaphore(cfg.CONCURRENCY)

    async def run(proxy):
        async with semaphore:
            await check(proxy, real_ip, cfg)
        if on_done:
            on_done(proxy)

    await asyncio.gather(*(run(p) for p in proxies))
    return proxies
