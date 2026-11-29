"""Build report.html from the validated proxies and run stats. Pure string building
(plus one file write), so the HTML can be unit-tested."""
from __future__ import annotations
import html
import os


def mask_ip(ip):
    """Hide the last two octets so the report can be shared without leaking your IP."""
    if not ip:
        return "unknown"
    parts = ip.split(".")
    return f"{parts[0]}.{parts[1]}.x.x" if len(parts) == 4 else ip


def _card(label, value, highlight=False):
    cls = "card hl" if highlight else "card"
    return f'<div class="{cls}"><div class="num">{value}</div><div class="lbl">{html.escape(label)}</div></div>'


def build_html(good, stats):
    """`good` = ranked good proxies, `stats` = the dict main.py assembles."""
    cards = [
        _card("Fetched", stats.get("fetched", 0)),
        _card("Tested", stats.get("tested", 0)),
        _card("Alive", stats.get("alive", 0)),
        _card("Anonymous", stats.get("anonymous", 0)),
    ]
    mode = stats.get("target_mode", "all")
    if stats.get("check_target"):
        cards.append(_card("Passed targets", stats.get("target_ok", 0)))
    cards.append(_card("Good", stats.get("good", 0), highlight=True))

    rows = []
    for proxy in good[:200]:
        if proxy.targets_total == 0:
            target = '<span class="muted">not tested</span>'
        else:
            passed = proxy.targets_ok >= 1 if mode == "any" else proxy.targets_ok >= proxy.targets_total
            cls = "ok" if passed else "no"
            target = f'<span class="{cls}">{proxy.targets_ok}/{proxy.targets_total}</span>'
        rows.append(
            f"<tr><td>{html.escape(proxy.address)}</td><td>{html.escape(proxy.protocol)}</td>"
            f"<td>{proxy.latency_ms} ms</td>"
            f'<td>{"yes" if proxy.anonymous else "no"}</td><td>{target}</td></tr>'
        )
    extra = f'<p class="muted">Showing the top 200 of {len(good)} good proxies.</p>' if len(good) > 200 else ""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Proxy Pool - {html.escape(str(stats.get("generated_at", "")))}</title>
<style>
  :root {{ color-scheme: light dark; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; margin: 0;
         background: Canvas; color: CanvasText; }}
  .wrap {{ max-width: 880px; margin: 0 auto; padding: 32px 20px 64px; }}
  h1 {{ margin: 0 0 4px; font-size: 1.6rem; }}
  .sub {{ color: #8a8f98; margin: 0 0 24px; font-size: .9rem; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
            gap: 12px; margin-bottom: 28px; }}
  .card {{ border: 1px solid #8884; border-radius: 12px; padding: 16px; text-align: center; }}
  .card.hl {{ border-color: #2e8b57; background: #2e8b5718; }}
  .num {{ font-size: 1.7rem; font-weight: 700; }}
  .lbl {{ font-size: .8rem; color: #8a8f98; margin-top: 4px; }}
  .meta {{ font-size: .85rem; color: #8a8f98; margin-bottom: 20px; }}
  .meta code {{ color: CanvasText; }}
  table {{ width: 100%; border-collapse: collapse; font-size: .9rem; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #8883; }}
  th {{ color: #8a8f98; font-weight: 600; }}
  td:first-child {{ font-family: ui-monospace, Menlo, Consolas, monospace; }}
  .ok {{ color: #2e8b57; }} .no {{ color: #c0392b; }} .muted {{ color: #8a8f98; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Proxy Pool</h1>
  <p class="sub">Generated {html.escape(str(stats.get("generated_at", "")))} &middot;
     took {stats.get("duration_s", 0)}s &middot; your IP {html.escape(str(stats.get("real_ip", "unknown")))}</p>
  <div class="cards">{"".join(cards)}</div>
  <p class="meta">Targets ({"disabled" if not stats.get("check_target") else html.escape(mode) + " must pass"}):
     <code>{html.escape(", ".join(stats.get("targets", [])) or "none")}</code></p>
  {extra}
  <table>
    <thead><tr><th>Proxy</th><th>Protocol</th><th>Latency</th><th>Anonymous</th><th>Target</th></tr></thead>
    <tbody>{"".join(rows) or '<tr><td colspan="5" class="muted">No good proxies this run.</td></tr>'}</tbody>
  </table>
</div>
</body>
</html>
"""


def write_report(path, good, stats):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_html(good, stats))
