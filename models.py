"""The Proxy data model and the pure "which proxies are good + in what order" logic.
No network, no files - so it's trivially unit-tested."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class Proxy:
    host: str
    port: int
    protocol: str  # "http", "https", "socks4" or "socks5"

    # Filled in by validate.py:
    alive: bool = False
    anonymous: bool = False
    exit_ip: str | None = None
    latency_ms: int | None = None
    targets_ok: int = 0      # how many target sites it managed to load
    targets_total: int = 0   # how many target sites were tested (0 = not tested)
    error: str | None = None

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def url(self) -> str:
        return f"{self.protocol}://{self.host}:{self.port}"

    @property
    def key(self) -> tuple:
        return (self.host, self.port, self.protocol)

    def target_pass(self, mode: str, require_target: bool) -> bool:
        """Did it satisfy the target rule? 'all' = loaded every target site, 'any' = at
        least one. Not-tested (targets_total 0) never blocks on its own."""
        if not require_target or self.targets_total == 0:
            return True
        if mode == "any":
            return self.targets_ok >= 1
        return self.targets_ok >= self.targets_total

    def is_good(self, max_latency_ms: int, require_target: bool, target_mode: str = "all") -> bool:
        """Kept only if alive, not transparent (anonymous), fast enough, and - when target
        checking is on - it satisfies the target rule."""
        if not (self.alive and self.anonymous):
            return False
        if self.latency_ms is None or self.latency_ms > max_latency_ms:
            return False
        return self.target_pass(target_mode, require_target)

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "host": self.host,
            "port": self.port,
            "protocol": self.protocol,
            "latency_ms": self.latency_ms,
            "anonymous": self.anonymous,
            "targets_ok": self.targets_ok,
            "targets_total": self.targets_total,
        }


def select_good(proxies, max_latency_ms: int, require_target: bool, target_mode: str = "all"):
    """The good proxies, best first: most targets passed first, then fastest."""
    good = [p for p in proxies if p.is_good(max_latency_ms, require_target, target_mode)]
    good.sort(key=lambda p: (-p.targets_ok, p.latency_ms if p.latency_ms is not None else 10 ** 9))
    return good
