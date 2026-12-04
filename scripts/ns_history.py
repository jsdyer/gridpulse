"""Pack completed NS Power years with the same reporting-date convention as 2025."""
from datetime import UTC, datetime
from html import unescape
import json
import re
from urllib.parse import urljoin, urlsplit

from atlantic_power import FOLDER, NS_REPORT, get, ns_hourly, write


def capture(year):
    page = get(NS_REPORT, 3_000_000).decode()
    links = [urljoin(NS_REPORT, unescape(x)) for x in re.findall(r'href="([^"]+)"', page)]
    url = next(x for x in links if urlsplit(x).hostname == "www.nspower.ca"
               and re.search(fr"/{year}[^/]*hourly[^/]*\.csv$", urlsplit(x).path, re.I))
    rows = ns_hourly(get(url, 5_000_000))
    days = {}
    for stamp, (value,) in rows:
        day, hour = stamp.split(" HE ")
        if not day.startswith(str(year)):
            raise ValueError("Unexpected reporting year")
        days.setdefault(day, [None]*24)[int(hour)-1] = value
    if len(days) < 365 or len(rows) < 8700:
        raise ValueError("Incomplete historical file")
    write(FOLDER / f"ns-history-{year}.json", dict(source=url, checked_at=datetime.now(UTC).isoformat(), days=days))


def extend(folder, archive):
    rows = dict(archive["rows"])
    archive["annualFiles"] = []
    for path in sorted(folder.glob("ns-history-*.json")):
        data = json.loads(path.read_text())
        archive["annualFiles"].append(dict(year=path.stem[-4:], source=data["source"], checked_at=data["checked_at"]))
        for day, values in data["days"].items():
            if len(values) != 24:
                raise ValueError("Expected 24 hour slots")
            for hour, value in enumerate(values, 1):
                if value is not None:
                    rows.setdefault(f"{day} HE {hour:02}", [value])
    archive["rows"] = sorted(rows.items())
    archive["note"] = ("Net load measures electricity demand within Nova Scotia. HE means hour ending. HE 24 closes the reporting day. "
                       "Identical readings at a repeated clock hour appear once. Blank hours stay absent. "
                       "Nova Scotia Power reports lost data on April 1–25, 2025. The annual files can lag by several months.")


if __name__ == "__main__":
    for year in (2022, 2023, 2024):
        capture(year)
