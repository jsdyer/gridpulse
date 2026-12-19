"""Publish electricity histories only for sources with more than one observation day."""
from collections import defaultdict
from html import escape
import json
from statistics import mean
from urllib.parse import urlencode

from regional_pages import add_regions
from atlantic_pages import guide as atlantic_guide
from hydro_case import PATH as HYDRO_CASE_URL
from result_pages import link, publish, slug, table


def publish_profiles(stage, tool):
    edition = json.loads((stage / "data/series.json").read_text())
    records = []
    for series in edition["series"]:
        if series.get("archive"):
            records.append(atlantic_guide(stage, tool, series))
            continue
        days = defaultdict(list)
        for timestamp, readings in series["rows"]:
            if isinstance(readings[0], (int, float)):
                days[timestamp[:10]].append((timestamp, readings[0]))
        if len(days) < 2:
            continue
        dates = sorted(days)
        peak_time, peak = max((reading for readings in days.values() for reading in readings), key=lambda pair: pair[1])
        name = series["name"]
        n = sum(map(len, days.values()))
        title = f"{name} electricity demand history"
        intro = (f"{name} has {n:,} reported {series['columns'][0].removesuffix(' (MW)').lower()} measurements "
                 f"from {dates[0]} to {dates[-1]}. The highest reported observation was {peak:,.1f} MW at {peak_time}.")
        rows = []
        for date in reversed(dates):
            samples = [value for _, value in days[date]]
            rows.append((date, len(samples), f"{min(samples):,.1f}", f"{mean(samples):,.1f}", f"{max(samples):,.1f}"))
        body = table(series["columns"][0] + " by observation date", ("Date", "Samples", "Min MW", "Sample mean MW", "Max MW"), rows)
        body += (f"<p>{escape(series['note'])} The mean uses the reported samples on that date. The table distinguishes "
                 f"the sample count from a full day of observations. Retrieved {escape(edition['captured'][:10])} UTC.</p>")
        query = urlencode({"series": series["id"], "date": peak_time[:10]})
        body += '<p>' + link(tool["url"] + "?" + query, "Explore the day of the highest reported demand") + ' · ' + link(series["source"], series["publisher"] + " original data") + '</p>'
        body += '<p>' + link("/gridreceipt/", "Compare Ontario electricity demand with its forecast") + '</p>'
        records.append((slug(name), title, title, intro, body))
    records = add_regions(stage, tool, records)
    publish(stage, tool, "records", "Electricity by province and territory",
            "Every region has monthly electricity supply. Selected operators also publish hourly demand or local snapshots. Open a region for its dates, units and source.", records,
            '<p>' + link(tool["url"], "Explore all regions in Grid Pulse") + '</p>',
            extra_urls=["https://coolcode.ca/gridpulse/", "https://coolcode.ca/gridpulse/carbon/", "https://coolcode.ca/gridpulse/monthly-generation/", "https://coolcode.ca/gridpulse/monthly-generation/ontario/", HYDRO_CASE_URL]
            + ["https://coolcode.ca/gridpulse/" + name + "/" for name in ("finland", "france") if (stage / name / "index.html").exists()]
            + (["https://coolcode.ca/gridpulse/generation-mix/"] if (stage / "generation-mix/index.html").exists() else [])
            + (["https://coolcode.ca/gridpulse/ontario-transmission-rates/"]
               if (stage / "ontario-transmission-rates/index.html").exists() else [])
            + (["https://coolcode.ca/gridpulse/ontario-five-peaks/"] if (stage / "ontario-five-peaks/index.html").exists() else []))
