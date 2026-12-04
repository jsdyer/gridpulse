"""Capture public BC, Nova Scotia and PEI electricity observations."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
BC = ("https://www.bchydro.com/content/dam/BCHydro/customer-portal/documents/corporate/suppliers/"
      "transmission-system/balancing_authority_load_data/CurrentHourlyBALoad.xls")
NS = "https://resourcesprd-nspower.aws.silvertech.net/oasis/current_report.shtml"
PE = "https://energy.reinvented.net/pei-energy/govpeca/get-govpeca-json.php"


def read(url):
    with urlopen(Request(url, headers={"User-Agent": "CoolCode Grid Pulse"}), timeout=30) as response:
        return response.read(1_000_001)


def bc_series():
    import xlrd
    sheet = xlrd.open_workbook(file_contents=read(BC)).sheet_by_index(0)
    if [cell.strip() for cell in sheet.row_values(4)] != ["Date", "HE", "Control Area Load"]:
        raise ValueError("BC Hydro workbook headers changed")
    observations = {}
    for i in range(5, sheet.nrows):
        date, hour_ending, value = sheet.row_values(i)
        day = datetime.strptime(date, "%m/%d/%Y").date().isoformat()
        if not isinstance(hour_ending, float) or not hour_ending.is_integer() or not 1 <= hour_ending <= 24:
            raise ValueError("Unexpected BC Hydro hour ending")
        if isinstance(value, float):
            observations[f"{day} HE {int(hour_ending):02d}"] = (value,)
    if len(observations) < 24:
        raise ValueError("Too few BC Hydro observations")
    return {"id": "bc", "name": "British Columbia", "source": BC, "publisher": "BC Hydro",
            "note": "Control area load. HE is the hour-ending label from the BC Hydro workbook.",
            "columns": ["Control area load (MW)"], "rows": sorted(observations.items())}


class TableRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.row = None
        self.cell = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag == "td" and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def historic_peaks(markup, report_day):
    # Parse only the historic table. The following forecast uses identical columns.
    match = re.search(r"Five Day Historic Peak Demand.*?(<table\b.*?</table>)", markup, re.I | re.S)
    if not match:
        raise ValueError("Missing historical peak table")
    table = TableRows()
    table.feed(match[1])
    peaks = []
    for row in table.rows:
        if len(row) != 2 or not re.match(r"^\d{1,2}-", row[0]):
            continue
        stamp = datetime.strptime(row[0], "%d-%b-%y %H:%M").isoformat(timespec="minutes")
        value = float(row[1].replace(",", ""))
        if stamp[:10] >= report_day or not 0 <= value < float("inf"):
            raise ValueError("Invalid historic peak")
        peaks.append([stamp, [value]])
    if not peaks:
        raise ValueError("No historical peaks")
    return peaks


def ns_series():
    markup = read(NS).decode("utf-8")
    stamp = re.search(r"Last Updated:\s*<i>([^<]+)</i>", markup)
    if not stamp:
        raise ValueError("Nova Scotia Power observation timestamp is missing")
    checked = datetime.strptime(stamp[1], "%d-%b-%y %H:%M").isoformat(timespec="minutes")
    table = TableRows()
    table.feed(markup)
    values = {row[0]: float(row[1]) for row in table.rows if len(row) == 2 and row[0] in {"Net Load", "Wind Generation"}}
    return {"id": "ns", "name": "Nova Scotia", "source": NS, "publisher": "Nova Scotia Power",
            "note": "Two-minute averages. The time is the operator’s published local clock time.",
            "columns": ["Net load (MW)", "Wind generation (MW)"],
            "peaks": historic_peaks(markup, checked[:10]),
            "rows": [[checked, [values["Net Load"], values["Wind Generation"]]]]}


def pe_series():
    body = json.loads(read(PE))
    checked = datetime.fromtimestamp(int(body["updatetime"]), UTC).isoformat(timespec="minutes")
    return {"id": "pe", "name": "Prince Edward Island", "source": PE, "publisher": "Prince Edward Island Electricity Data",
            "note": "Unofficial mirror of provincial data. On-island wind includes wind exported to other grids.",
            "columns": ["On-island load (MW)", "On-island wind (MW)"],
            "rows": [[checked, [float(body["on-island-load"]), float(body["on-island-wind"])]]]}


def main():
    path = ROOT / "web/data/series.json"
    previous = {}
    if path.exists():
        previous = {item["id"]: item for item in json.loads(path.read_text())["series"]}
    with ThreadPoolExecutor(3) as pool:
        series = list(pool.map(lambda get: get(), (bc_series, ns_series, pe_series)))
    for item in series:
        # Preserve prior observations under their actual source labels.
        earlier = dict(previous.get(item["id"], {}).get("rows", []))
        earlier.update(dict(item["rows"]))
        item["rows"] = sorted(earlier.items())[-2200:]
    contents = {"captured": datetime.now(UTC).isoformat(), "series": series}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(contents, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")
    tmp.replace(path)
    print([(item["id"], len(item["rows"])) for item in series])


if __name__ == "__main__":
    main()
