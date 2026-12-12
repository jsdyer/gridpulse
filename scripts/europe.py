"""Keep load observations and day-ahead forecasts in independent, public UTC archives."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
import re
import time
from xml.etree import ElementTree as ET

from source_views import ROOT, SECTION, SourceError, number, request

BASE = ROOT / "web" / SECTION
CAPTURES = BASE / "captures"
AREAS = json.loads((BASE / "europe-areas.json").read_text())
SETTINGS = json.loads((BASE / "settings.json").read_text())
UTC = timezone.utc
DAY = timedelta(days=1)
QUARTER = timedelta(minutes=15)
SOURCES = {"load": "Fraunhofer ISE Energy-Charts.info · public_power/load",
           "forecast": "ENTSO-E Transparency Platform · day-ahead total load 6.1.b"}


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not stamp.tzinfo or stamp.second or stamp.microsecond or stamp.minute % 15:
        raise SourceError("unknown time alignment")
    return stamp.astimezone(UTC)


def hourly_days(samples, start, end):
    """Cover 96 distinct UTC quarters, including on local clock-change dates."""
    days = defaultdict(lambda: [None] * 96)
    incomplete = set()
    for stamp, minutes, value in samples:
        if not start <= stamp < end:
            continue
        day = stamp.date().isoformat()
        if minutes not in (15, 30, 60) or stamp.minute % minutes:
            raise SourceError("unsupported time interval")
        if value is None or number(value) <= 0:
            incomplete.add(day)
            continue
        first = stamp.hour * 4 + stamp.minute // 15
        for slot in range(first, first + minutes // 15):
            if days[day][slot] is not None:
                incomplete.add(day)
            days[day][slot] = number(value)
    return {day: [round(sum(values[i:i+4]) / 4, 1) for i in range(0, 96, 4)]
            for day, values in days.items() if day not in incomplete and None not in values}


def load_days(data, country, start, end):
    license_text = data.get("license", "")
    if not (data.get("country") == country and data.get("unit") == "MW"
            and data.get("endpoint") == "public_power" and data.get("interval_minutes") in (15, 30, 60)
            and license_text.startswith("CC BY 4.0") and "energy-charts.info" in license_text):
        raise SourceError("review country, unit, interval or licence")
    return hourly_days(((timestamp(row["timestamp"]), data["interval_minutes"], row["values"].get("load"))
                        for row in data["data"]), start, end)


def forecast_intervals(raw, zone):
    doc = ET.fromstring(raw)
    if doc.findtext("{*}type") != "A65" or doc.findtext("{*}process.processType") != "A01":
        raise SourceError("no day-ahead load document")
    for series in doc.findall("{*}TimeSeries"):
        if (series.findtext("{*}outBiddingZone_Domain.mRID") != zone or
                series.findtext("{*}quantity_Measure_Unit.name") != "MAW"):
            raise SourceError("unexpected bidding zone or unit")
        stepped = series.findtext("{*}curveType") == "A03"
        for period in series.findall("{*}Period"):
            begin = timestamp(period.findtext("{*}timeInterval/{*}start"))
            stop = timestamp(period.findtext("{*}timeInterval/{*}end"))
            resolution = re.fullmatch(r"PT(15|30|60)M|PT1H", period.findtext("{*}resolution"))
            if not resolution or not timedelta(0) < stop - begin <= 370 * DAY:
                raise SourceError("unknown reporting interval")
            minutes = int(resolution.group(1) or 60)
            step = timedelta(minutes=minutes)
            count, remainder = divmod(stop - begin, step)
            points = period.findall("{*}Point")
            changes = {int(p.findtext("{*}position")): p.findtext("{*}quantity") for p in points}
            if len(changes) != len(points) or remainder or any(not 1 <= i <= count for i in changes):
                raise SourceError("invalid forecast period")
            previous = None
            for i in range(count):
                previous = changes.get(i + 1, previous if stepped else None)
                yield begin + i * step, minutes, previous


def filename(kind, code):
    return CAPTURES / f"europe-{kind}-{code}.json"


def store(kind, code, days, checked):
    if not days:
        raise SourceError("no complete UTC days")
    path = filename(kind, code)
    prior = json.loads(path.read_text())["days"] if path.exists() else {}
    prior.update(days)
    record = {"area": code, "checked": checked, "source": SOURCES[kind],
              "license": "CC BY 4.0", "unit": "MW", "interval": "hour starting at 00 through 23 UTC",
              "days": dict(sorted(prior.items()))}
    # Keep one day per line so incremental updates preserve compact Git history.
    body = json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    temp = path.with_suffix(".tmp")
    temp.write_text(re.sub(r'([,{])("20\d\d-\d\d-\d\d":\[)', r'\1\n\2', body) + "\n")
    temp.replace(path)


def manifest():
    catalog = {}
    for kind in SOURCES:
        catalog[kind] = {}
        for code, area in AREAS.items():
            path = filename(kind, code)
            if path.is_file():
                record = json.loads(path.read_text())
                days = sorted(record["days"])
                catalog[kind][code] = {"name": area["name"], "first": days[0], "last": days[-1],
                                       "count": len(days), "checked": record["checked"]}
        print(f"European {kind}: {len(catalog[kind])} areas with verified hourly data")
    if any(catalog.values()):
        (CAPTURES / "europe.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    return catalog


def forecast_days(zone, token, start, end):
    """Try a shorter initial history once if the annual document times out."""
    try:
        raw = request("https://web-api.tp.entsoe.eu/api", xml=True, limit=15_000_000,
                      params={"securityToken": token, "documentType": "A65", "processType": "A01",
                              "outBiddingZone_Domain": zone, "periodStart": start.strftime("%Y%m%d0000"),
                              "periodEnd": end.strftime("%Y%m%d0000")})
    except SourceError as exc:
        if end - start > 90 * DAY and str(exc) in {"HTTP 502", "HTTP 504", "HTTP 599", "connection unavailable"}:
            return forecast_days(zone, token, end - 90 * DAY, end)
        raise
    return hourly_days(forecast_intervals(raw, zone), start, end)


def collect(kind, code, today, prior, token):
    end = today - (2 * DAY if kind == "load" else timedelta(0))
    lookback = max(1, min(365, SETTINGS["europe_lookback_days"]))
    start = end - lookback * DAY
    if prior:
        start = max(start, timestamp(prior["last"] + "T00:00Z") - 6 * DAY)
    try:
        if kind == "load":
            country = AREAS[code]["country"]
            data = request("https://api.energy-charts.info/v2/public_power",
                           params={"country": country, "start": start.strftime("%Y-%m-%dT00:00Z"),
                                   "end": (end - DAY).strftime("%Y-%m-%dT23:59Z")}, limit=40_000_000)
            days = load_days(data, country, start, end)
        else:
            zone = AREAS[code]["zone"]
            days = forecast_days(zone, token, start, end)
        store(kind, code, days, today.date().isoformat())
        print(f"{kind} {code}: {len(days)} complete days")
    except (ValueError, TypeError, KeyError, AttributeError, ET.ParseError, OverflowError, OSError) as exc:
        # Never print HTTP response bodies, credentials, raw URLs or untrusted XML.
        reason = str(exc) if isinstance(exc, SourceError) else type(exc).__name__
        print(f"{kind} {code}: {reason}. Retaining earlier data.")
        if reason in ("HTTP 401", "HTTP 403", "HTTP 429"):
            return False
    return True


def main():
    CAPTURES.mkdir(exist_ok=True)
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    prior = manifest()
    token = os.environ.get("ENTSOE_SECURITY_TOKEN")
    if token:
        zones = [code for code in AREAS if AREAS[code].get("zone")
                 and prior["forecast"].get(code, {}).get("checked") != today.date().isoformat()]
        # Finish interrupted updates before checking current captures. Never starve
        # the tail of the catalogue on a slow day or repeat the entire first import.
        zones.sort(key=lambda code: prior["forecast"].get(code, {}).get("checked", ""))
        deadline = time.monotonic() + 170
        with ThreadPoolExecutor(max_workers=4) as workers:
            for offset in range(0, len(zones), 4):
                if time.monotonic() >= deadline:
                    break
                batch = [workers.submit(collect, "forecast", code, today, prior["forecast"].get(code), token)
                         for code in zones[offset:offset+4]]
                if not all(job.result() for job in batch):
                    break
                time.sleep(1)
    # Refresh a rotating batch, at most two calls/minute. Pushes reuse country snapshots.
    if os.environ.get("GITHUB_EVENT_NAME") != "push":
        countries = [code for code in AREAS if AREAS[code].get("country")]
        offset = (today.date().toordinal() * SETTINGS["europe_country_batch"]) % len(countries)
        deadline = time.monotonic() + 200
        batch = (countries[offset:] + countries[:offset])[:min(7, SETTINGS["europe_country_batch"])]
        batch = [code for code in batch
                 if prior["load"].get(code, {}).get("checked") != today.date().isoformat()]
        for index, code in enumerate(batch):
            before = time.monotonic()
            if not collect("load", code, today, prior["load"].get(code), None):
                break
            if index + 1 == len(batch) or before + 31 >= deadline or time.monotonic() >= deadline:
                break
            time.sleep(max(0, before + 31 - time.monotonic()))
    manifest()


if __name__ == "__main__":
    main()
