"""All settings in one place. Every knob can also be overridden with an environment
variable (shown in brackets), so you never have to edit this file for a one-off run."""
from __future__ import annotations
import os

# --- OUTPUT ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
TXT_FILE = os.path.join(OUTPUT_DIR, "proxies.txt")     # the good list your client code reads
JSON_FILE = os.path.join(OUTPUT_DIR, "proxies.json")   # same list + details
REPORT_FILE = os.path.join(OUTPUT_DIR, "report.html")  # open in a browser to see stats

# --- VALIDATION TARGETS ---
# An "echo" endpoint that replies with the IP it saw. Used to prove a proxy is alive and to
# check it isn't leaking your real IP (transparent proxies echo YOUR ip -> dropped).
IP_ECHO_URL = "https://api.ipify.org?format=json"

# Real pages a proxy must be able to load to count as "good". Managed in targets.txt - one
# URL per line, add/remove any time (blank lines and #comments ignored). An empty list
# falls back to the neutral site below. Testing a real site sends real traffic through it,
# so run from your own PC and mind that site's rate limits.
# PROXY_POOL_TARGET, if set, overrides the file with that single URL (handy for a one-off).
NEUTRAL_TARGET = "https://www.google.com/"
TARGETS_FILE = os.path.join(BASE_DIR, "targets.txt")


def load_targets():
    override = os.environ.get("PROXY_POOL_TARGET")  # [PROXY_POOL_TARGET]
    if override:
        return [override]
    try:
        with open(TARGETS_FILE, encoding="utf-8") as f:
            urls = [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    except OSError:
        urls = []
    return urls or [NEUTRAL_TARGET]


TARGETS = load_targets()
# How many targets a proxy must load: "all" = every one, "any" = at least one.
TARGET_MODE = (os.environ.get("PROXY_POOL_TARGET_MODE") or "all").lower()  # [PROXY_POOL_TARGET_MODE]
CHECK_TARGET = os.environ.get("PROXY_POOL_CHECK_TARGET", "1") != "0"  # [PROXY_POOL_CHECK_TARGET]

# --- SPEED / LIMITS ---
# TIMEOUT_S is the WHOLE check (connect + the entire response). CONNECT_TIMEOUT_S caps just
# the "reach the proxy" part (the TCP handshake). This split is the big speed win: ~99% of
# free proxies are dead, and a dead one used to burn the full TIMEOUT_S failing to connect.
# With a short connect budget it's dropped fast, while a GOOD-but-slow proxy still gets the
# full TIMEOUT_S to fetch - so the good list is unharmed. (This is exactly what the most
# popular checker, monosans/proxy-scraper-checker, does: connect_timeout 5s / timeout 10s.)
# Rough run time = total_proxies / CONCURRENCY * CONNECT_TIMEOUT_S, so the connect budget and
# concurrency drive the clock far more than TIMEOUT_S does.
TIMEOUT_S = float(os.environ.get("PROXY_POOL_TIMEOUT") or "12")        # [PROXY_POOL_TIMEOUT] whole check
CONNECT_TIMEOUT_S = float(os.environ.get("PROXY_POOL_CONNECT_TIMEOUT") or "5")  # [PROXY_POOL_CONNECT_TIMEOUT] reach-the-proxy only
# Tested at once. Higher = faster, but every lane is an open socket: on Windows the selector
# event loop caps at 512, and on any OS you're bounded by the open-file limit, so keep it
# comfortably under 512 locally. GitHub (Linux) can push higher via the env var.
CONCURRENCY = int(os.environ.get("PROXY_POOL_CONCURRENCY") or "300")   # [PROXY_POOL_CONCURRENCY] tested at once
MAX_LATENCY_MS = int(os.environ.get("PROXY_POOL_MAX_LATENCY") or "8000")  # [PROXY_POOL_MAX_LATENCY] drop slower
# Cap how many proxies to validate (0 = no cap). Handy for a quick smoke test.
LIMIT = int(os.environ.get("PROXY_POOL_LIMIT") or "0")                 # [PROXY_POOL_LIMIT]
# Test in random order, so a capped run samples the whole pool (not the stale top of the
# feeds). Set PROXY_POOL_SEED to a fixed value for a reproducible shuffle.
SHUFFLE = os.environ.get("PROXY_POOL_SHUFFLE", "1") != "0"             # [PROXY_POOL_SHUFFLE]
SEED = os.environ.get("PROXY_POOL_SEED") or None                       # [PROXY_POOL_SEED]

# A normal desktop Chrome, so the echo/target sites treat us like a browser.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)
