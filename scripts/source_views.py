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


def request(url, headers=None, params=None, body=None, xml=False):
    if params:
        url += "?" + urlencode(params)
    headers = {"User-Agent": "CoolCode source collection (+https://coolcode.ca/)", **(headers or {})}
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers["Content-Type"] = "application/json"
    try:
        with build_opener(NoRedirect).open(Request(url, headers=headers, data=data), timeout=75) as response:
            raw = response.read(6_000_001)
    except HTTPError as exc:
        raise SourceError(f"HTTP {exc.code}") from None
    except (OSError, URLError):
        raise SourceError("connection unavailable") from None
    if not raw or len(raw) > 6_000_000:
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
        if stamp in hours:
            raise SourceError("duplicate settlement hour")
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
             "headers":["Alberta date","Mean (CAD/MWh)","Lowest (CAD/MWh)","Highest (CAD/MWh)"],"rows":daily},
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


def european_load(settings, key, now):
    import xml.etree.ElementTree as ET
    from re import fullmatch
    start = (now - timedelta(days=3)).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    zone = settings["nl_zone"]
    params = {"securityToken": key, "documentType": "A65", "processType": "A16",
                  "outBiddingZone_Domain": zone, "periodStart": start.strftime("%Y%m%d%H%M"), "periodEnd": end.strftime("%Y%m%d%H%M")}
    try:
        raw = request("https://web-api.tp.entsoe.eu/api", params=params, xml=True)
    except SourceError as exc:
        if str(exc) in {"HTTP 502", "HTTP 503", "HTTP 504", "HTTP 599", "connection unavailable"}:
            print("::warning::ENTSO-E gateway unavailable. Checking the separately attributed Energy-Charts load series.")
            return energy_charts_load(start, end)
        raise
    doc = ET.fromstring(raw)
    values = {}
    for series in doc.findall("./{*}TimeSeries"):
        if series.findtext("{*}outBiddingZone_Domain.mRID") not in (None, zone) or series.findtext("{*}quantity_Measure_Unit.name") != "MAW":
            raise SourceError("unexpected zone or unit")
        for period in series.findall("{*}Period"):
            begin = datetime.fromisoformat(period.findtext("{*}timeInterval/{*}start").replace("Z", "+00:00"))
            stop = datetime.fromisoformat(period.findtext("{*}timeInterval/{*}end").replace("Z", "+00:00"))
            resolution = fullmatch(r"PT(15|30|60)M|PT1H", period.findtext("{*}resolution"))
            if not resolution:
                raise SourceError("unknown reporting interval")
            step = timedelta(minutes=int(resolution.group(1) or 60))
            points = period.findall("{*}Point")
            changes = {int(p.findtext("{*}position")): number(p.findtext("{*}quantity")) for p in points}
            if len(changes) != len(points):
                raise SourceError("duplicate quantity position")
            previous = None
            for i in range(int((stop-begin)/step)):
                when = begin + i*step
                value = changes.get(i+1, previous if series.findtext("{*}curveType") == "A03" else None)
                previous = value
                if start <= when < end:
                    if value is None or value < 0 or when in values:
                        raise SourceError("missing or repeated interval")
                    values[when] = (value, step.total_seconds()/60)
    rows = []
    for hour in range(24):
        points = [v for t, v in values.items() if t.hour == hour]
        if sum(minutes for _, minutes in points) != 60:
            raise SourceError("incomplete UTC day")
        rows.append([f"{hour:02d}:00", round(sum(v*m for v, m in points)/60, 1)])
    return [{"title": "Netherlands · actual total electrical load", "note": f"ENTSO-E Transparency Platform, {start:%Y-%m-%d} UTC. Average load per hour, weighted by interval duration.",
             "headers": ["Hour beginning (UTC)", "Actual load (MW)"], "rows": rows}]


def energy_charts_load(start, end):
    # Energy-Charts adjusts the Dutch load with Statistics Netherlands. Preserve that series identity.
    data = request("https://api.energy-charts.info/v2/public_power", params={"country": "nl",
                   "start": start.date().isoformat(), "end": end.date().isoformat()})
    licence = data.get("license", "")
    if not (data.get("country") == "nl" and data.get("unit") == "MW" and data.get("interval_minutes") == 15
            and licence.startswith("CC BY 4.0") and "energy-charts.info" in licence):
        raise SourceError("review the Energy-Charts source, units or licence")
    values = {}
    for record in data["data"]:
        when = datetime.fromisoformat(record["timestamp"]).astimezone(timezone.utc)
        if start <= when < end:
            value = number(record["values"]["load"])
            if when in values or value < 0:
                raise SourceError("invalid Energy-Charts load interval")
            values[when] = value
    ordered = [start + timedelta(minutes=15*i) for i in range(96)]
    if set(values) != set(ordered):
        raise SourceError("incomplete Energy-Charts day")
    rows = [[f"{hour:02d}:00", round(sum(values[t] for t in ordered[4*hour:4*hour+4])/4, 1)]
            for hour in range(24)]
    return [{"title": "Netherlands · Energy-Charts adjusted load", "source": "Fraunhofer ISE Energy-Charts",
             "note": f"{start:%Y-%m-%d} UTC. Energy-Charts.info (Fraunhofer ISE) adjusts ENTSO-E figures using Statistics Netherlands data. CoolCode averaged each four quarter-hours; CC BY 4.0. The direct ENTSO-E service was unavailable at collection.",
             "headers": ["Hour beginning (UTC)", "Adjusted load (MW)"], "rows": rows}]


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
           "entsoe": ("ENTSOE_SECURITY_TOKEN", european_load, 1), "gie": ("GIE_IIP_API_KEY", gas_notices, 1)}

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
                    and now - datetime.fromisoformat(prior["checked"]) < timedelta(days=interval)):
                print(f"{source}: retained current public capture")
                continue
        status_path = destination / (source + "-status.json")
        status = json.loads(status_path.read_text()) if status_path.exists() else {}
        if status.get("error") and now - datetime.fromisoformat(status["attempted"]) < timedelta(hours=12):
            continue
        if not os.environ.get(binding):
            print(f"::warning::{source}: missing {binding}")
            continue
        try:
            data = reader(settings, os.environ[binding], now)
            if not data or not all(part.get("headers") and part.get("rows") for part in data):
                raise SourceError("no usable public rows")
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
        record = {"checked": now.isoformat(timespec="seconds"), "source": source, "tables": data}
        if source == "coders":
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
        text.append(f'<h2>{escape(table["title"])}</h2><p>{escape(table["note"])}</p>')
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
