# Proxy Pool

A small, standalone tool that **fetches fresh free proxies, tests them, and writes a clean
"good" list** any scraper can read. It's deliberately separate from any one scraper, so you
can reuse it everywhere.

```
fetch  ->  dedupe  ->  validate (alive / anonymous / fast / target)  ->  rank  ->  write
```

## What it produces

Everything lands in `output/` (rebuilt every run, git-ignored):

| File | What it is |
|---|---|
| `proxies.txt` | the good list, one `scheme://host:port` per line - **this is what your scrapers read** |
| `proxies.json` | the same proxies with details (protocol, latency, ...) + run stats |
| `report.html` | open in a browser to see the run's numbers and the top proxies |

The `.txt` lines look like `http://197.14.52.3:8080` or `socks5://51.75.1.2:1080` - a scheme
prefix so tools like `requests`, `aiohttp` and Playwright accept them directly.

## What "good" means

Each proxy is tested, all in parallel, for:

1. **Alive** - it actually connects and loads a page (HTTP 200) within the timeout.
2. **Anonymous** - the site sees the *proxy's* IP, not yours (transparent proxies that leak
   your real IP are dropped).
3. **Fast** - latency under `MAX_LATENCY_MS`.
4. **Works on your targets** *(optional)* - it can load the real sites you list in
   `targets.txt` (see below). Neutral site by default (reusable anywhere).

## Setup (once)

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bat
python main.py
```

or just double-click **`Update Proxies.bat`** (it uses `.venv` automatically if present).

Run the tests (no network needed):

```bat
python -m unittest discover -s tests
```

## Using the list in a scraper

```python
with open("output/proxies.txt", encoding="utf-8") as f:
    proxies = [line.strip() for line in f if line.strip()]
# proxies -> ["http://197.14.52.3:8080", "socks5://51.75.1.2:1080", ...]
```

## Target sites (`targets.txt`)

The sites a proxy must be able to load live go in **`targets.txt`** - one URL per line, add
or remove any time (blank lines and `#comments` are ignored). Copy `targets.txt.example` to
`targets.txt` (which is git-ignored, so your real targets stay local) and add your own:

```
https://example.com/
https://another-site.example/
```

You can also point at a target for a single run without editing the file, with the
`PROXY_POOL_TARGET` environment variable.

`TARGET_MODE` in `config.py` decides the rule: `"all"` (default - a proxy must load *every*
listed site) or `"any"` (one is enough). An empty `targets.txt` falls back to a neutral site
(Google), which keeps the list reusable anywhere.

> Testing a real site sends real traffic through it, so run from your own PC and mind that
> site's rate limits.

## Settings

All in `config.py`; each can be overridden with an environment variable for a one-off run:

| Env var | Default | Meaning |
|---|---|---|
| `PROXY_POOL_TARGET` | *(targets.txt)* | One-off: override the file with this single URL |
| `PROXY_POOL_TARGET_MODE` | `all` | `all` = must load every target, `any` = at least one |
| `PROXY_POOL_CHECK_TARGET` | `1` | Set `0` to skip the target check (alive + anonymous only) |
| `PROXY_POOL_TIMEOUT` | `12` | Seconds per request through a proxy |
| `PROXY_POOL_CONCURRENCY` | `200` | How many proxies are tested at once |
| `PROXY_POOL_MAX_LATENCY` | `8000` | Drop proxies slower than this (ms) |
| `PROXY_POOL_LIMIT` | `0` | Only test N proxies (`0` = all); with shuffle on, a random N - handy for a smoke test |
| `PROXY_POOL_SHUFFLE` | `1` | Test in random order so a capped run samples the whole pool; `0` keeps feed order |
| `PROXY_POOL_SEED` | *(none)* | Fix the shuffle to a value for a reproducible run |

## Honest caveats

- **Free proxies are flaky.** Expect a few dozen to a couple hundred good ones out of
  thousands, and a chunk of those die within hours - which is why you re-run this daily.
- **Testing against a real site sends real traffic through it.** Point `PROXY_POOL_TARGET`
  at a site only from your own PC, and mind that site's rate limits.
- Add or remove proxy feeds in `sources.py`; dead feeds are skipped automatically.

## Files

```
main.py        the pipeline + the terminal UI
fetch.py       download feeds + parse lines (parsing is pure/testable)
sources.py     the list of proxy feeds (where raw proxies come from)
targets.txt    the sites to test proxies against (edit any time)
validate.py    async testing (alive / anonymous / fast / targets)
models.py      the Proxy data model + "which are good, in what order"
report.py      build report.html
config.py      all settings
tests/         unit tests for the pure logic
```
