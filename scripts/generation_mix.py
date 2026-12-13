"""Collect complete calendar months from five electricity publishers."""
from calendar import monthrange
from collections import defaultdict
import argparse
import csv
from datetime import datetime, timezone
from io import StringIO
import json
import math
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from atlantic_power import REGIONS
from national import MIX, TOTAL, SOURCE

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web/generation-mix/series.json"
SPAIN = ("https://apidatos.ree.es/en/datos/generacion/estructura-generacion"
         "?start_date={year}-01-01T00:00&end_date={end}T23:59&time_trunc=month")
BRAZIL = ("https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/"
          "balanco_energia_subsistema_ho/BALANCO_ENERGIA_SUBSISTEMA_{year}.csv")
BRAZIL_SOURCE = "https://dados.ons.org.br/dataset/balanco-energia-subsistema"
TECHNOLOGIES = {"10288": "hydro", "10291": "wind", "1458": "pv",
                "1459": "thermal_solar", "10296": "total"}
COLUMNS = {"hydro": "val_gerhidraulica", "wind": "val_gereolica",
           "solar": "val_gersolar", "thermal": "val_gertermica"}


DENMARK = ("https://api.energidataservice.dk/dataset/ProductionConsumptionSettlement/download"
           "?format=csv&start={year}-01-01&end={end}&limit=0")
ENERGINET = "https://www.energidataservice.dk/tso-electricity/ProductionConsumptionSettlement"
OFFSHORE_DK = ("OffshoreWindLt100MW_MWh", "OffshoreWindGe100MW_MWh")
ONSHORE_DK = ("OnshoreWindLt50kW_MWh", "OnshoreWindGe50kW_MWh")
WIND_DK = (*OFFSHORE_DK, *ONSHORE_DK)
SOLAR_DK = ("SolarPowerLt10kW_MWh", "SolarPowerGe10Lt40kW_MWh", "SolarPowerGe40kW_MWh",
            "SolarPowerSelfConMWh")
BASE_DK = ("CentralPowerMWh", "LocalPowerMWh", "HydroPowerMWh", *WIND_DK, *SOLAR_DK)
GERMANY = "https://www.smard.de/app/chart_data/{key}/DE/{key}_DE_month_{epoch}.json"
SMARD = "https://www.smard.de/en/downloadcenter/download-market-data/"
# Actual net generation only. Keep pumped storage in total, separate from natural hydro.
DE_FIELDS = {1223: "lignite", 1224: "nuclear", 1225: "offshore", 1226: "hydro",
             1227: "other conventional", 1228: "other renewable", 4066: "biomass",
             4067: "onshore", 4068: "solar", 4069: "hard coal", 4070: "pumped storage",
             4071: "gas"}
NATIONAL = ("ca", "es", "br", "dk", "de")


def month(total, hydro=None, wind=None, solar=None, *, onshore=None, offshore=None):
    values = dict(total=total, hydro=hydro, wind=wind, solar=solar)
    if onshore is not None or offshore is not None:
        # The components are rounded to 0.001 MWh after summing. Allow one
        # unit at that precision when checking already rounded saved rows.
        if (None in (wind, onshore, offshore)
                or abs(onshore + offshore - wind) > 0.001001):
            raise ValueError("Wind components do not reconcile")
        values.update(onshore=onshore, offshore=offshore)
    if not total or any(v is not None and (not math.isfinite(v) or v < 0 or v > total)
                        for v in values.values()):
        raise ValueError("Invalid electricity mix")
    return {k: round(v, 3) if v is not None else None for k, v in values.items()}


def canadian(doc, end):
    places = {"ca": "Canada", **REGIONS}
    reverse = {name: key for key, name in places.items()}
    sources = {TOTAL: "total", **{MIX[k]: k.lower() for k in ("Hydro", "Solar", "Wind")}}
    by_place = {k: {"name": name, "months": {}, "source": SOURCE, "publisher": "Statistics Canada",
                    "checked": doc["checked"]} for k, name in places.items()}
    measures = defaultdict(dict)
    for kind, area, stamp, value, flag, _ in doc["rows"]:
        if area in reverse and kind in sources and stamp < end:
            values = measures[reverse[area], stamp]
            if sources[kind] in values:
                raise ValueError("Duplicate Statistics Canada entry")
            values[sources[kind]] = value
    for (key, stamp), values in sorted(measures.items()):
        total = values.get("total")
        if total and total > 0:
            # Some older PEI wind figures exceed net generation. Never cap them at 100%.
            valid = {k: v for k, v in values.items() if v is not None and 0 <= v <= total}
            by_place[key]["months"][stamp] = month(**valid)
    if not all(p["months"] for p in by_place.values()):
        raise ValueError("Incomplete Statistics Canada geography")
    return by_place


def spanish(doc, year, end):
    # Keep local calendar labels. A UTC conversion moves month starts into the prior month.
    dates = {}
    values = defaultdict(dict)
    for item in doc["included"]:
        name = TECHNOLOGIES.get(item["id"])
        if not name:
            continue
        attr = item["attributes"]
        dates[name] = datetime.fromisoformat(attr["last-update"]).date().isoformat()
        for row in attr["values"]:
            stamp = row["datetime"][:7]
            if stamp >= end:
                continue
            if not stamp.startswith(f"{year}-") or name in values[stamp]:
                raise ValueError("Duplicate or misplaced Red Eléctrica observation")
            values[stamp][name] = row["value"]
    out = {}
    for stamp, r in sorted(values.items()):
        if all(r.get(n) is not None for n in TECHNOLOGIES.values()):
            out[stamp] = month(r["total"], r["hydro"], r["wind"], r["pv"] + r["thermal_solar"])
    if not out:
        raise ValueError("No complete REData months")
    return out, dates


def brazilian(text, year, end):
    # The national row already includes all interconnected subsystems.
    readings = defaultdict(dict)
    for row in csv.DictReader(StringIO(text), delimiter=";"):
        if row["id_subsistema"].strip() != "SIN":
            continue
        dt = datetime.fromisoformat(row["din_instante"])
        stamp = row["din_instante"][:7]
        if stamp >= end:
            continue
        if dt.year != year or dt.minute or dt.second or dt in readings[stamp]:
            raise ValueError("Duplicate or misplaced ONS interval")
        if not all(row[col] for col in COLUMNS.values()):
            continue
        readings[stamp][dt] = {k: float(row[col]) for k, col in COLUMNS.items()}
    out = {}
    for stamp, data in sorted(readings.items()):
        if len(data) != 24 * monthrange(year, int(stamp[-2:]))[1]:
            # Includes clock-change gaps and months with missing solar telemetry.
            continue
        totals = {k: math.fsum(r[k] for r in data.values()) for k in COLUMNS}
        if any(v < 0 or not math.isfinite(v) for v in totals.values()):
            raise ValueError("Invalid ONS generation")
        out[stamp] = month(math.fsum(totals.values()), totals["hydro"], totals["wind"], totals["solar"])
    if not out:
        raise ValueError("No complete ONS months")
    return out


def danish(text, year, end):
    # A DK hour repeats in autumn and disappears in spring. Identify hours in UTC,
    # then check that each local month has both price areas in every real hour.
    zone = ZoneInfo("Europe/Copenhagen")
    hours = defaultdict(set)
    values = defaultdict(lambda: defaultdict(list))
    fields = list(BASE_DK)
    if year >= 2020:
        fields.append("CommercialPowerMWh")
    if year >= 2021:
        fields.append("UnknownProdMWh")
    for row in csv.DictReader(StringIO(text), delimiter=";"):
        dt = datetime.fromisoformat(row["HourUTC"]).replace(tzinfo=timezone.utc)
        local = dt.astimezone(zone)
        stamp = local.strftime("%Y-%m")
        if stamp >= end:
            continue
        area = row["PriceArea"]
        key = (dt, area)
        if (local.year != year or dt.minute or dt.second or dt.microsecond
                or local.replace(tzinfo=None) != datetime.fromisoformat(row["HourDK"])
                or area not in ("DK1", "DK2") or key in hours[stamp]):
            raise ValueError("Duplicate or misplaced Energinet hour")
        if not all(row[k] for k in fields):
            continue
        hours[stamp].add(key)
        for k in fields:
            value = float(row[k].replace(",", "."))
            if not math.isfinite(value):
                raise ValueError("Nonfinite Energinet reading")
            values[stamp][k].append(value)
    out = {}
    for stamp, data in sorted(values.items()):
        first = datetime.fromisoformat(stamp + "-01").replace(tzinfo=zone)
        after = datetime(year + int(first.month == 12), first.month % 12 + 1, 1, tzinfo=zone)
        if len(hours[stamp]) != 2 * (after.timestamp() - first.timestamp()) / 3600:
            continue
        # Take signed corrections as supplied, including estimates of solar self-use.
        sums = {k: math.fsum(column) for k, column in data.items()}
        out[stamp] = month(math.fsum(sums.values()), sums["HydroPowerMWh"],
                           math.fsum(sums[k] for k in WIND_DK),
                           math.fsum(sums[k] for k in SOLAR_DK) if year >= 2014 else None,
                           onshore=math.fsum(sums[k] for k in ONSHORE_DK),
                           offshore=math.fsum(sums[k] for k in OFFSHORE_DK))
    if not out:
        raise ValueError("No complete Energinet months")
    return out


def german(fetch, year, end):
    zone = ZoneInfo("Europe/Berlin")
    epoch = int(datetime(year, 1, 1, tzinfo=zone).timestamp()) * 1000
    urls = {label: GERMANY.format(key=key, epoch=epoch) for key, label in DE_FIELDS.items()
            if label != "nuclear" or year <= 2023}
    values = defaultdict(dict)
    for label, url in urls.items():
        for timestamp, mwh in json.loads(fetch(url))["series"]:
            local = datetime.fromtimestamp(timestamp / 1000, zone)
            stamp = local.strftime("%Y-%m")
            if stamp >= end:
                continue
            row = values[stamp]
            if local != datetime(year, local.month, 1, tzinfo=zone) or label in row:
                raise ValueError("Duplicate or misplaced SMARD month")
            if mwh is not None and (not math.isfinite(mwh) or mwh < 0):
                raise ValueError("Invalid SMARD reading")
            row[label] = mwh
    out = {}
    for stamp, row in sorted(values.items()):
        if all(row.get(k) is not None for k in urls):
            out[stamp] = month(math.fsum(row.values()), row["hydro"],
                               row["offshore"] + row["onshore"], row["solar"],
                               onshore=row["onshore"], offshore=row["offshore"])
    if not out:
        raise ValueError("No complete SMARD months")
    return out, urls


def get(url):
    request = Request(url, headers={"User-Agent": "GridPulse/1.0 (+https://coolcode.ca/gridpulse/)"})
    with urlopen(request, timeout=90) as response:
        data = response.read(12_000_001)
    if len(data) > 12_000_000:
        raise ValueError("Unexpected response size")
    return data.decode("utf-8-sig")


def gather(canada, previous, at, fetch=get):
    end = at.strftime("%Y-%m")
    places = canadian(canada, end)
    prior = previous.get("places", {})
    # The first full four-technology ONS hours start in mid-2015.
    for key, label, first, source, publisher in [
        ("es", "Spain", 2008, "https://www.ree.es/", "Red Eléctrica de España"),
        ("br", "Brazil · interconnected grid", 2015, BRAZIL_SOURCE,
         "Operador Nacional do Sistema Elétrico (ONS) · CC BY"),
        ("dk", "Denmark", 2008, ENERGINET, "Energinet · CC BY 4.0"),
        ("de", "Germany", 2015, SMARD, "Bundesnetzagentur | SMARD.de · CC BY 4.0"),
    ]:
        old = prior.get(key, {})
        series = places[key] = {"name": label, "source": source, "publisher": publisher,
                                "months": dict(old.get("months", {})), "editions": dict(old.get("editions", {}))}
        for year in range(first, at.year + int(at.month > 1)):
            # The first full January of DK settlement data is available in mid-February.
            if key == "dk" and year == at.year and at.month == 2 and at.day <= 16:
                continue
            if year < at.year - 1 and str(year) in series["editions"]:
                continue
            if key == "es":
                m = 12 if year < at.year else at.month - 1
                last = f"{year}-{m:02d}-{monthrange(year, m)[1]:02d}"
                url = SPAIN.format(year=year, end=last)
                rows, updates = spanish(json.loads(fetch(url)), year, end)
                edition = {"updated": updates}
            elif key == "dk":
                until = min(end, f"{year+1}-01") + "-01"
                url = DENMARK.format(year=year, end=until)
                rows = danish(fetch(url), year, end)
                edition = {}
            elif key == "de":
                rows, inputs = german(fetch, year, end)
                url = SMARD
                edition = {"inputs": inputs}
            else:
                url = BRAZIL.format(year=year)
                rows = brazilian(fetch(url), year, end)
                edition = {}
            old_dates = {d for d in series["months"] if d.startswith(f"{year}-")}
            if old_dates.difference(rows):
                raise ValueError(f"{label} {year} lost previously published months")
            series["months"].update(rows)
            series["editions"][str(year)] = {**edition, "url": url, "checked": at.date().isoformat()}
    for key, p in prior.items():
        if set(p["months"]).difference(places[key]["months"]):
            raise ValueError(f"{key} lost dates")
    if not set.intersection(*(set(places[k]["months"]) for k in NATIONAL)):
        raise ValueError("No overlapping generation months")
    return {"unit": "MWh", "checked_at": at.isoformat(timespec="seconds"), "places": places}


def publish(doc, path=OUT):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n")
    shared = set.intersection(*(set(doc["places"][k]["months"]) for k in NATIONAL))
    status = {"checked_at": doc["checked_at"], "measurements": len(shared),
              "latest_shared_month": max(shared)}
    summary = path.with_name("status.json")
    summary.with_suffix(".tmp").write_text(json.dumps(status) + "\n")
    temp.replace(path)
    summary.with_suffix(".tmp").replace(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backfill", action="store_true", help="Recheck all years")
    args = parser.parse_args()
    previous = json.loads(OUT.read_text()) if OUT.exists() else {}
    if args.backfill:
        for place in previous.get("places", {}).values():
            place.pop("editions", None)
    data = json.loads((ROOT / "web/monthly-generation/records.json").read_text())
    publish(gather(data, previous, datetime.now(timezone.utc)))
