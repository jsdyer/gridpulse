"""Collect small, dated public series and render the source view offline."""
import json
import math
import os
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]


class SourceError(ValueError):
    """A safe, public error message."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, headers=None, params=None, body=None, xml=False, limit=6_000_000):
    if params:
        url += "?" + urlencode(params)
    headers = {"User-Agent": "CoolCode source collection (+https://coolcode.ca/)", **(headers or {})}
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers["Content-Type"] = "application/json"
    try:
        with build_opener(NoRedirect).open(Request(url, headers=headers, data=data), timeout=75) as response:
            raw = response.read(limit + 1)
    except HTTPError as exc:
        raise SourceError(f"HTTP {exc.code}") from None
    except (OSError, URLError):
        raise SourceError("connection unavailable") from None
    if not raw or len(raw) > limit:
        raise SourceError("empty or oversized response")
    if xml:
        return raw
    try:
        return json.loads(raw)
    except ValueError:
        raise SourceError("response was not JSON") from None


def number(value):
    try:
        if value is None or isinstance(value, bool):
            raise ValueError
        result = float(value)
        if not math.isfinite(result):
            raise ValueError
        return int(result) if result.is_integer() else result
    except (ValueError, TypeError):
        raise SourceError("unexpected numeric field") from None

SECTION = "market-data"
AESO_CREDIT = {
    "citation": "Alberta Electric System Operator (AESO) · Pool Price Report",
    "source_url": "https://www.aeso.ca/market/market-and-system-reporting/",
    "changes": "Grid Pulse groups hourly pool_price values by Alberta settlement date using begin_datetime_utc. Each complete day shows the arithmetic mean, minimum and maximum in CAD/MWh."
}
DAILY_HEADERS = ["Alberta date", "Mean (CAD/MWh)", "Lowest (CAD/MWh)", "Highest (CAD/MWh)"]
HISTORY_HEADERS = DAILY_HEADERS + ["Last checked (UTC)"]


def price_history(previous, record):
    """Retain one verified summary per settlement date, with its own source check."""
    daily = record["tables"][0]
    if (record["source"] != "aeso" or daily["headers"] != DAILY_HEADERS or len(daily["rows"]) != 7
            or previous and (previous["source"] != "aeso" or previous["headers"] != HISTORY_HEADERS)):
        raise SourceError("unexpected Alberta daily series")
    checked = datetime.fromisoformat(record["checked"])
    if checked.utcoffset() != timedelta(0):
        raise SourceError("expected UTC capture time")
    days = {}
    for group in (previous["rows"] if previous else [], [r + [record["checked"]] for r in daily["rows"]]):
        last = None
        for row in group:
            name, mean, low, high, stamp = row
            day = date.fromisoformat(name)
            if (day.isoformat() != name or (last and day <= last)
                    or not all(type(v) in (int, float) and math.isfinite(v) for v in (mean, low, high))
                    or not low <= mean <= high or datetime.fromisoformat(stamp).utcoffset() != timedelta(0)
                    or datetime.fromisoformat(stamp) > checked):
                raise SourceError("invalid Alberta daily summary")
            days[name] = row
            last = day
    if (date.fromisoformat(daily["rows"][-1][0]) - date.fromisoformat(daily["rows"][0][0])).days != 6:
        raise SourceError("incomplete Alberta price window")
    return dict(source="aeso", attribution=AESO_CREDIT, headers=HISTORY_HEADERS, rows=sorted(days.values()))


def pool_price(settings, key, now):
    from zoneinfo import ZoneInfo
    zone = ZoneInfo("America/Edmonton")
    end = now.astimezone(zone).date() - timedelta(days=3)
    start = end - timedelta(days=6)
    data = request("https://apimgw.aeso.ca/public/poolprice-api/v1.1/price/poolPrice", {"API-KEY": key},
                   {"startDate": start.isoformat(), "endDate": end.isoformat()})
    hours = {}
    for item in data["return"]["Pool Price Report"]:
        stamp = datetime.fromisoformat(item["begin_datetime_utc"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        stamp = stamp.astimezone(timezone.utc)
        if stamp in hours or stamp.minute or stamp.second or stamp.microsecond:
            raise SourceError("invalid or duplicate settlement hour")
        hours[stamp] = number(item["pool_price"])
    daily, latest = [], []
    for i in range(7):
        day = start + timedelta(days=i)
        values = [(h,price) for h,price in sorted(hours.items()) if h.astimezone(zone).date() == day]
        midnight = datetime.combine(day, datetime.min.time(), zone)
        expected = int(((midnight + timedelta(days=1)).timestamp() - midnight.timestamp()) / 3600)
        if len(values) != expected:
            raise SourceError("incomplete Alberta settlement day")
        prices = [value for _,value in values]
        daily.append([day.isoformat(),round(sum(prices)/len(prices),2),min(prices),max(prices)])
        latest = [[hour.strftime("%Y-%m-%d %H:%M"),value] for hour,value in values]
    return [{"title":"Seven days of Alberta wholesale prices", "note":"Each Alberta settlement day shows the simple mean, lowest and highest hourly pool price. Prices exclude retail charges.",
             "headers":DAILY_HEADERS,"rows":daily},
            {"title":"Hourly price on the latest settlement day","note":f"AESO pool prices on {end} in Alberta. Times on this chart are UTC.",
             "headers":["Hour beginning (UTC)","Pool price (CAD/MWh)"],"rows":latest}]


def demand_year(year, key):
    raw = request("https://api.sesit.ca/provincial_demand", params={"key": key, "province": "BC", "year": year})
    records = raw.get("data", raw) if isinstance(raw, dict) else raw
    if isinstance(raw, dict) and "columns" in raw and isinstance(records, list):
        records = [dict(zip(raw["columns"], item, strict=True)) for item in records]
    if not isinstance(records, list):
        raise SourceError("expected provincial demand records")
    months = {}
    for item in records:
        if str(item.get("province", "BC")).upper() not in ("BC", "BRITISH COLUMBIA"):
            raise SourceError("unexpected provincial series")
        t = datetime.fromisoformat(str(item["local_time"]).replace("Z", "+00:00"))
        if t.year != year:
            raise SourceError("unexpected provincial demand year")
        raw_value = item.get("demand_MWh", item.get("demand_mwh"))
        if raw_value is None:
            continue
        mw = number(raw_value)
        if mw <= 0:
            raise SourceError("invalid demand")
        month = t.strftime("%Y-%m")
        months.setdefault(month, []).append((mw, t))
    if len(months) != 12:
        raise SourceError("incomplete provincial demand year")
    rows = []
    for month, vals in sorted(months.items()):
        high = max(x[0] for x in vals)
        t = min(x[1] for x in vals if x[0] == high)
        rows.append([month, high, t.strftime("%b %d, %H:%M"), len(vals)])
    return rows


CODERS_CREDIT = {
    "citation": "Hendriks, R.M., Monroe, J., Cusi, T., Ahnaf, A., Aldana, D., Griffiths, K., Dorman, T., Chhina, A. & McPherson, M. (2023). Canadian Open-Source Database for Energy Research and Systems-Modelling (CODERS)",
    "source_url": "https://cme-emh.ca/en/coders/",
    "licence": "CC BY-NC 4.0",
    "licence_url": "https://creativecommons.org/licenses/by-nc/4.0/",
    "changes": "Grid Pulse filters provincial demand to B.C. and selects the highest hourly value in each local month. Ties use the earliest local hour."
}


def coders(settings, key, now):
    rows = []
    for year in range(settings["bc_start_year"], now.year):
        try:
            rows.extend(demand_year(year, key))
        except (SourceError, ValueError, KeyError, TypeError, AttributeError) as exc:
            reason = str(exc) if isinstance(exc, SourceError) else "incomplete data"
            print(f"CODERS BC {year} unavailable ({reason})")
    if not rows:
        raise SourceError("no complete years")
    return [{"title": "British Columbia’s monthly demand peaks",
             "note": "Highest reported hourly demand in each month, from CODERS, Energy Modelling Hub and SESIT. Times follow the source’s local-time column. Ties show the first hour. Units follow the provincial demand data dictionary.",
             "headers": ["Month", "Peak demand (MW)", "Local time", "Hourly records"], "rows": rows}]


def gas_notices(settings, key, now):
    raw = request("https://iip.gie.eu/api", {"x-key": key}, {"size": 100, "page": 1})
    rows = raw.get("data") if isinstance(raw, dict) else raw
    if not isinstance(rows, list) or not rows:
        raise SourceError("no published notice records returned")
    by_day = {}
    for item in rows:
        fields = {''.join(c for c in k.lower() if c.isalnum()): v for k,v in item.items()}
        stamp = next((fields[k] for k in ("publicationdatetime", "publicationdate", "published", "publishedat", "publisheddate", "publication", "datetimepublished") if fields.get(k)), None)
        if not isinstance(stamp, str):
            # Only machine field names are reported for schema changes.
            names = [k[:32] for k in fields if any(term in k for term in ("date", "time", "publ")) and k.isidentifier()]
            raise SourceError("unknown publication date field (" + ", ".join(names[:12]) + ")")
        day = date.fromisoformat(stamp[:10]).isoformat()
        by_day[day] = by_day.get(day, 0) + 1
    return [{"title": "European gas market notices", "note": f"Publication dates of {len(rows)} notice records returned on the first page of GIE’s Inside Information Platform. A revision can be a separate record. Days at the edge of this sample can be partial.",
             "headers": ["Publication date (UTC)", "Notice records in sample"], "rows": sorted(by_day.items(), reverse=True)}]


READERS = {"aeso": ("AESO_API_KEY", pool_price, 1), "coders": ("CODERS_API_KEY", coders, 90),
           "gie": ("GIE_IIP_API_KEY", gas_notices, 1)}

def is_current(source, checked, now, interval):
    # A late runner one day must not suppress an earlier check the next day.
    previous = datetime.fromisoformat(checked).astimezone(timezone.utc)
    if interval != 1:
        return now - previous < timedelta(days=interval)
    if previous.date() != now.date():
        return False
    if source == "aeso":
        # Settlement days turn over in Alberta, several hours after midnight UTC.
        from zoneinfo import ZoneInfo
        zone = ZoneInfo("America/Edmonton")
        return now.astimezone(zone).date() == previous.astimezone(zone).date()
    return True


def main():
    directory = ROOT / "web" / SECTION
    settings = json.loads((directory / "settings.json").read_text())
    destination = directory / "captures"
    destination.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc)
    for source, (binding, reader, interval) in READERS.items():
        target = destination / (source + ".json")
        if target.exists():
            prior = json.loads(target.read_text())
            if ((source != "aeso" or len(prior["tables"]) == 2)
                    and (source != "coders" or prior.get("requested_years") == [settings["bc_start_year"], now.year - 1])
                    and is_current(source, prior["checked"], now, interval)):
                print(f"{source}: retained current public capture")
                continue
        status_path = destination / (source + "-status.json")
        status = json.loads(status_path.read_text()) if status_path.exists() else {}
        if (status.get("error") and os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
                and is_current(source, status["attempted"], now, interval)
                and now - datetime.fromisoformat(status["attempted"]) < timedelta(hours=12)):
            continue
        if not os.environ.get(binding):
            print(f"::warning::{source}: missing {binding}")
            continue
        try:
            data = reader(settings, os.environ[binding], now)
            if not data or not all(part.get("headers") and part.get("rows") for part in data):
                raise SourceError("no usable public rows")
            record = {"checked": now.isoformat(timespec="seconds"), "source": source, "tables": data}
            if source == "aeso":
                record["attribution"] = AESO_CREDIT
                archive = destination / "aeso-history.json"
                history = price_history(json.loads(archive.read_text()) if archive.exists() else None, record)
        except SourceError as exc:
            error = str(exc)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError) as exc:
            detail = f": {exc.args[0]}" if isinstance(exc, KeyError) and str(exc.args[0]).isidentifier() else ""
            error = f"unexpected {type(exc).__name__}{detail}"
        else:
            error = ""
        if error or status.get("error"):
            status_path.write_text(json.dumps({"attempted": now.isoformat(timespec="seconds"), "error": error}) + "\n")
        if error:
            print(f"::warning::{source}: {error}. Last good capture retained.")
            continue
        if source == "aeso":
            temporary = archive.with_suffix(".tmp")
            temporary.write_text(json.dumps(history, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
            temporary.replace(archive)
        if source == "coders":
            record["attribution"] = CODERS_CREDIT
            record["requested_years"] = [settings["bc_start_year"], now.year - 1]
            if target.exists():
                merged = {r[0]: r for r in prior["tables"][0]["rows"]}
                merged.update({r[0]: r for r in data[0]["rows"]})
                data[0]["rows"] = sorted(merged.values())
        pending = target.with_suffix(".tmp")
        pending.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        pending.replace(target)
        print(f"{source}: verified {sum(len(t['rows']) for t in data)} public rows")


def chart_panel(table, source):
    records = sorted(table["rows"], key=lambda row: row[0])
    columns = list(range(1,4)) if table["headers"][1] == "Mean (CAD/MWh)" else [1]
    header = table["headers"]
    series = {"rows": records, "headers": header, "columns": columns, "source": source, "title": table["title"]}
    payload = json.dumps(series, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    return ('<div class="series-chart"><script type="application/json">' + payload + '</script>'
            '<div class="chart-controls"></div><div class="chart-picture"></div><p class="chart-reading" aria-live="polite"></p>'
            '<p class="chart-range"></p></div>')


def tables(view, source):
    path = view / SECTION / "captures" / (source + ".json")
    state = path.with_name(source + "-status.json")
    attempt = json.loads(state.read_text()) if state.exists() else {}
    note = ""
    if attempt.get("error"):
        note = (f'<p class="datum">The source did not return a verified table on {escape(attempt["attempted"][:10])} UTC. '
                'The collector will retry.</p>')
    if not path.exists():
        return note or '<p class="datum">Awaiting the first verified capture.</p>' 
    record = json.loads(path.read_text())
    text = [note, f'<p class="datum">Source checked {escape(record["checked"][:10])} UTC</p>']
    for table in record["tables"]:
        anchor = ""
        if source == "aeso" and table["headers"] == DAILY_HEADERS:
            archive = json.loads(path.with_name("aeso-history.json").read_text())
            if price_history(archive, record) != archive or record.get("attribution") != AESO_CREDIT:
                raise SourceError("Alberta price archive and capture disagree")
            anchor = ' id="daily-prices"'
            table = dict(archive, title="Daily wholesale prices", note=table["note"])
        text.append(f'<h2{anchor}>{escape(table["title"])}</h2><p>{escape(table["note"])}</p>')
        text.append(chart_panel(table, source))
        text.append('<details><summary>See the underlying figures</summary>')
        text.append('<div class="data-scroll" tabindex="0" role="region" aria-label="Scrollable data table"><table><thead><tr>')
        for header in table["headers"]:
            text.append(f'<th scope="col">{escape(header)}</th>')
        text.append("</tr></thead><tbody>")
        for row in table["rows"]:
            text.append("<tr>")
            for i, value in enumerate(row):
                label = escape(str(value)) if value is not None else "Unavailable"
                text.append(f'<th scope="row">{label}</th>' if i == 0 else f"<td>{label}</td>")
            text.append("</tr>")
        text.append("</tbody></table></div></details>")
    return "".join(text)


def publish_views(site):
    for page in (site / SECTION).rglob("index.html"):
        html = page.read_text()
        for source in READERS:
            marker = f"<!-- capture:{source} -->"
            if marker in html:
                html = html.replace(marker, tables(site, source))
        page.write_text(html)


if __name__ == "__main__":
    main()
