"""Rank ports by container port calls (IMF PortWatch), for the website map.

Writes data/clean/port_ranking.csv: portname, country, container calls over the last full year.
Run by hand (workflow port_ranking.yml) when the map's port list needs a refresh.
"""
import json, time, sys
from pathlib import Path
import requests

URL = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Ports_Data/FeatureServer/0/query"
year = int(sys.argv[1]) if len(sys.argv) > 1 else 2025
params = {
    "where": f"year={year}",
    "outStatistics": json.dumps([{"statisticType": "sum", "onStatisticField": "portcalls_container", "outStatisticFieldName": "calls"}]),
    "groupByFieldsForStatistics": "portname,country",
    "orderByFields": "calls DESC",
    "resultRecordCount": 600,
    "f": "json",
}
for attempt in range(4):
    js = requests.get(URL, params=params, timeout=120).json()
    if js.get("error", {}).get("code") == 429:
        time.sleep(65); continue
    break
if "error" in js:
    raise SystemExit(js["error"])
rows = [f["attributes"] for f in js["features"]]
out = Path("data/clean/port_ranking.csv")
with out.open("w", encoding="utf-8") as f:
    f.write("rank,portname,country,container_calls_%d\n" % year)
    for i, r in enumerate(rows, 1):
        f.write(f'{i},"{r["portname"]}","{r["country"]}",{int(r["calls"] or 0)}\n')
print(f"{len(rows)} ports written to {out}")
