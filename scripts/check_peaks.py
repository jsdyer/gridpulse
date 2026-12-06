"""Flag revisions for editorial review without replacing the historical example."""
import json
import urllib.request

PEAKS = "https://www.ieso.ca/Sector-Participants/Settlements/Global-Adjustment-and-Peak-Demand-Factor"
COSTS = "https://www.ieso.ca/ieso/api/table/data?source=E3A22367700F4D53BD56345DE11CF1BD&ctx=0382C389-4FA1-41C4-8134-578A183C2181"


def check(page, table):
    if not all(s in page for s in ("2026", "2027", "23,845.600", "24,116.452", "24,600.740", "24,897.773", "24,856.712")):
        raise ValueError("Review the published five peak hours")
    totals, = (r["Cells"] for r in table[0]["TableRows"] if r["Cells"][0]["Value"] == "Total GA (M$)")
    if [c["Value"] for c in totals[7:11]] != ["460.55", "486.70", "611.51", "576.33"]:
        raise ValueError("Review July through October 2026 in the IESO cost table")


if __name__ == "__main__":
    try:
        with urllib.request.urlopen(PEAKS, timeout=30) as response:
            page = response.read().decode()
        with urllib.request.urlopen(COSTS, timeout=30) as response:
            check(page, json.load(response))
        print("The five totals and four cost cells match the dated example.")
    except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
        print(f"::warning::Check Ontario five peaks sources manually. Keeping dated example. {exc}")
