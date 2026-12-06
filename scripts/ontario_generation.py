"""Render a dated Ontario comparison from the same StatCan rows as the explorer."""
from html import escape
import json
from urllib.parse import urlencode

BASE = "https://coolcode.ca/gridpulse/"
ROUTE = "monthly-generation/ontario/"
RECEIPT = "https://coolcode.ca/gridreceipt/results/ontario-electricity-demand-forecast/"
TOTAL = "Total all types of electricity generation"


def render(root):
    data = json.loads((root / "monthly-generation/records.json").read_text())
    jurisdiction = [r for r in data["rows"] if r[1] == "Ontario"]
    month = max(r[2] for r in jurisdiction if r[0] == TOTAL and r[3] is not None)
    previous = str(int(month[:4]) - 1) + month[4:]
    baseline = {r[0]:r[3] for r in jurisdiction if r[2] == previous}
    current = [r for r in jurisdiction if r[2] == month]
    total = next(r[3] for r in current if r[0] == TOTAL)
    rows = ""
    for series, _, _, amount, flag, share in current:
        prior = baseline.get(series)
        before = f"{prior:,.0f}" if prior is not None else "Unavailable"
        share_text = f"{share:,.2f}%" if share is not None else "Unavailable"
        rows += (f'<tr><th scope="row">{escape(series)}</th><td>{amount:,.0f}</td><td>{share_text}</td>'
                 f'<td>{before}</td><td>{escape(flag) or "—"}</td></tr>')
    canonical = BASE + ROUTE
    search = "../?" + escape(urlencode({"facet":"Ontario","q":month}))
    html = f'''<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ontario electricity generation by source and month · Grid Pulse</title><meta name="description" content="Compare Ontario’s monthly electricity generation by source, including reported megawatt hours, shares and the same month a year earlier."><link rel="canonical" href="{canonical}"><link rel="stylesheet" href="../style.css"><link rel="icon" href="../../transmission/tower.svg"></head>
<body><header><a href="https://coolcode.ca/">CoolCode.ca</a><a href="../../">Grid Pulse</a></header><main><h1>Ontario electricity generation by source</h1>
<p class="intro">Ontario produced <strong>{total:,} MWh</strong> of electricity in {month}, the latest Ontario total in this Statistics Canada snapshot. Compare the reported generation series with {previous}.</p>
<p><small>No CoolCode account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></small></p>
<div class="scroll"><table><caption>Electricity generated in Ontario, {month} and {previous}</caption><thead><tr><th scope="col">Generation series</th><th scope="col">{month} (MWh)</th><th scope="col">Share of total</th><th scope="col">{previous} (MWh)</th><th scope="col">StatCan flag ({month})</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>The total includes all types. Some fuel and turbine series overlap, so adding these rows would double-count generation. Shares use the official Ontario total in the same month.</p>
<p><a href="{search}">Select a different province, month or source</a> · <a href="https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510001501">Statistics Canada table 25-10-0015-01</a>. Source checked {escape(data["checked"])}.</p>
<h2>Ontario’s hourly demand</h2><p>Monthly generation measures energy produced in megawatt hours (MWh). Grid Receipt compares hourly average demand with IESO’s forecast in megawatts (MW).</p>
<p><a href="{RECEIPT}">Compare the IESO demand forecast with reported demand</a>.</p><p><a href="../../ontario-transmission-rates/">How much can one hour change a factory’s transmission bill?</a> Try Ontario’s 2026 rates.</p><p><a href="../../ontario-five-peaks/">Can five hours change a factory’s Global Adjustment by $1.3 million?</a></p></main><footer><a href="https://coolcode.ca/report/?tool=gridpulse">Report an issue</a></footer><script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script></body></html>'''
    target = root / ROUTE
    target.mkdir(parents=True, exist_ok=True)
    (target / "index.html").write_text(html)
