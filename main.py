"""Proxy pool - fetch fresh free proxies, test them, write a clean good-list.

    fetch  ->  dedupe  ->  validate (alive / anonymous / fast / target)  ->  rank  ->  write

Run:    python main.py          (or double-click "Update Proxies.bat" on Windows)
Output: output/proxies.txt      one `scheme://host:port` per line - what your client code reads
        output/proxies.json     the same list with details (latency, protocol, ...)
        output/report.html      open in a browser to see the run's stats
"""
from __future__ import annotations
import asyncio
import json
import os
import random
import sys
from datetime import datetime
from time import perf_counter

import config
import fetch
import report
import validate
from models import select_good
from sources import SOURCES

try:
    from rich.console import Console
    from rich.progress import (BarColumn, MofNCompleteColumn, Progress, TextColumn,
                               TimeRemainingColumn)
    from rich.table import Table
    _console = Console()
    _RICH = True
except ImportError:
    _console = None
    _RICH = False


def say(text, style=None):
    if _RICH:
        _console.print(text, style=style)
    else:
        print(text)


def _check_deps():
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        print("Missing dependencies. Install them first:\n"
              "    pip install -r requirements.txt")
        return False
    return True


def _write_txt(path, good):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(p.url for p in good) + ("\n" if good else ""))


def _write_json(path, good, stats):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"stats": stats, "proxies": [p.to_dict() for p in good]}, f, indent=2)


async def _validate_with_progress(proxies, real_ip):
    if not _RICH:
        done = [0]
        total = len(proxies)

        def tick(_):
            done[0] += 1
            if done[0] % 200 == 0 or done[0] == total:
                print(f"  tested {done[0]}/{total}")

        await validate.validate_all(proxies, real_ip, on_done=tick)
        return

    with Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(), MofNCompleteColumn(), TimeRemainingColumn(),
        console=_console,
    ) as progress:
        task = progress.add_task("Testing proxies", total=len(proxies))
        await validate.validate_all(proxies, real_ip, on_done=lambda _: progress.advance(task))


def _summary(good, stats, paths):
    if not _RICH:
        say(f"\nGood proxies: {stats['good']}  (fetched {stats['fetched']}, "
            f"alive {stats['alive']}, anonymous {stats['anonymous']})")
        for label, path in paths:
            say(f"  {label}: {path}")
        return
    table = Table(title="Proxy pool - results", show_header=False, title_style="bold")
    table.add_row("Fetched (unique)", str(stats["fetched"]))
    table.add_row("Tested", str(stats["tested"]))
    table.add_row("Alive", str(stats["alive"]))
    table.add_row("Anonymous", str(stats["anonymous"]))
    if stats["check_target"]:
        table.add_row("Loaded target", str(stats["target_ok"]))
    table.add_row("[bold green]Good (written)", f"[bold green]{stats['good']}")
    _console.print(table)
    for label, path in paths:
        say(f"  {label}: [cyan]{path}")


async def run():
    if not _check_deps():
        return 1
    started = perf_counter()
    say("Proxy pool", style="bold")

    say(f"Fetching from {len(SOURCES)} feeds ...")
    proxies = await fetch.fetch_all(SOURCES)
    fetched = len(proxies)
    if config.SHUFFLE:
        random.Random(config.SEED).shuffle(proxies)
    if config.LIMIT:
        proxies = proxies[:config.LIMIT]
    note = f" (testing a random {len(proxies)})" if config.LIMIT else ""
    say(f"  {fetched} unique proxies{note}")
    if not proxies:
        say("No proxies fetched - check your connection or the feeds in sources.py.", style="red")
        return 1

    real_ip = await validate.get_real_ip()
    say(f"  your IP: {report.mask_ip(real_ip)}  (proxies that echo this are transparent -> dropped)")
    if config.CHECK_TARGET:
        say(f"  targets: {len(config.TARGETS)} site(s), must pass '{config.TARGET_MODE}' "
            f"({', '.join(config.TARGETS)})")
    else:
        say("  targets: check disabled (alive + anonymous only)")

    await _validate_with_progress(proxies, real_ip)
    good = select_good(proxies, config.MAX_LATENCY_MS, config.CHECK_TARGET, config.TARGET_MODE)

    stats = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "duration_s": int(perf_counter() - started),
        "fetched": fetched,
        "tested": len(proxies),
        "alive": sum(p.alive for p in proxies),
        "anonymous": sum(p.anonymous for p in proxies),
        "target_ok": sum(1 for p in proxies if p.targets_total and p.target_pass(config.TARGET_MODE, True)),
        "good": len(good),
        "check_target": config.CHECK_TARGET,
        "target_mode": config.TARGET_MODE,
        "targets": config.TARGETS,
        "real_ip": report.mask_ip(real_ip),
    }

    os.makedirs(config.OUTPUT_DIR, exist_ok=True)
    _write_txt(config.TXT_FILE, good)
    _write_json(config.JSON_FILE, good, stats)
    report.write_report(config.REPORT_FILE, good, stats)

    _summary(good, stats, [
        ("list ", config.TXT_FILE),
        ("json ", config.JSON_FILE),
        ("report", config.REPORT_FILE),
    ])
    return 0


def main():
    # On Windows the default Proactor loop logs harmless but noisy "WinError 10022"
    # tracebacks when many proxy sockets drop at once. The Selector loop doesn't; aiohttp
    # works fine on it, and our concurrency stays well under its 512-socket limit.
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        sys.exit(asyncio.run(run()))
    except KeyboardInterrupt:
        print("\nStopped.")
        sys.exit(130)


if __name__ == "__main__":
    main()
