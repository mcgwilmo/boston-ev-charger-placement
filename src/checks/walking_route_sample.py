"""Measure real walking distances for a sample of block groups, to set WALK_DETOUR_FACTOR in config.py.

Step 9 uses straight-line distances, which are shorter than walks along streets. This script asks the public
OpenStreetMap walking router (routing.openstreetmap.de, foot profile) for the walking distance from 50 randomly
chosen block groups' demand points (plus the 7 whose straight-line pairs cross the inner harbor) to every candidate
site and every open-to-all station site within 1,200 m in a straight line. Step 9 reads the result to report how
well the configured factor matches.

Run once, after steps 1-9 (it needs their outputs), from the repository root:
    .venv\\Scripts\\python src\\checks\\walking_route_sample.py
It sends about 60 requests, pausing between them; it takes a few minutes. Only map coordinates of block-group
points, candidate sites and stations are sent.

Output: data/raw/osm_walking_route_sample.csv (one row per pair), plus its row in data/raw/download_manifest.csv.
Note: the router also uses ferries, so "walks" between East Boston and the rest of the city are ferry trips.
"""
import csv
import datetime as dt
import json
import sys
import time
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "processing"))
import config  # noqa: E402

ROUTER = "https://routing.openstreetmap.de/routed-foot/table/v1/foot/"
SAMPLE_SIZE, SEED, MAX_STRAIGHT_M = 50, 780, 1200
EAST_BOSTON_TRACTS = ["0501", "0502", "0503", "0504", "0505", "0506", "0507", "0509", "0510", "0511", "0512", "9813"]
OUT = config.RAW / "osm_walking_route_sample.csv"

P = config.PROCESSED
bos = gpd.read_file(P / "bg_boston.gpkg").set_index("GEOID")
cand = gpd.read_file(P / "candidates.gpkg", layer="sites").set_index("site_id")
st = gpd.read_file(P / "stations_boston.gpkg")
st = st[st["open_to_all"]]
site_pts = pd.DataFrame({"lon": st.geometry.x, "lat": st.geometry.y, "site_id": st["site_id"]}).groupby("site_id").mean()
ds = pd.read_parquet(P / "dist_bg_site.parquet")
dt_ = pd.read_parquet(P / "dist_bg_station.parquet")
dt_ = dt_[dt_["open_to_all"]]

rng = np.random.default_rng(SEED)
sample = list(rng.choice(bos.index[bos["pop2020"] > 0].to_numpy(), SAMPLE_SIZE, replace=False))
east = lambda s: s.str[5:9].isin(EAST_BOSTON_TRACTS)
pairs = ds.merge(cand[["GEOID"]].rename(columns={"GEOID": "site_bg"}), left_on="site_id", right_index=True)
harbor = pairs[(pairs["dist_m"] <= MAX_STRAIGHT_M) & (east(pairs["GEOID"]) != east(pairs["site_bg"]))]
harbor_keys = set(zip(harbor["GEOID"], harbor["site_id"]))
sample += [g for g in harbor["GEOID"].unique() if g not in sample]

rows = []
for n, g in enumerate(sample, 1):
    o = bos.loc[g]
    dests = [("candidate_" + r.site_type, r.site_id, cand.loc[r.site_id].geometry.x, cand.loc[r.site_id].geometry.y, r.dist_m)
             for r in ds[(ds["GEOID"] == g) & (ds["dist_m"] <= MAX_STRAIGHT_M)].itertuples()]
    dests += [("station", str(r.station_site_id), site_pts.at[r.station_site_id, "lon"], site_pts.at[r.station_site_id, "lat"], r.dist_m)
              for r in dt_[(dt_["GEOID"] == g) & (dt_["dist_m"] <= MAX_STRAIGHT_M)].itertuples()]
    for k in range(0, len(dests), 90):
        chunk = dests[k:k + 90]
        coords = ";".join([f"{o.demand_lon:.6f},{o.demand_lat:.6f}"] + [f"{x:.6f},{y:.6f}" for _, _, x, y, _ in chunk])
        req = urllib.request.Request(f"{ROUTER}{coords}?sources=0&annotations=distance",
                                     headers={"User-Agent": "course-project-walking-check"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    js = json.load(resp)
                break
            except Exception as e:  # noqa: BLE001
                print(f"  retrying {g}: {e}", flush=True)
                time.sleep(5)
        else:
            raise RuntimeError(f"router failed for {g}")
        for (kind, sid, _, _, sl), wd, w in zip(chunk, js["distances"][0][1:], js["destinations"][1:]):
            rows.append({"GEOID": g, "kind": kind, "dest": sid, "straight_m": sl, "walk_m": wd,
                         "snap_dest_m": w["distance"], "snap_origin_m": js["sources"][0]["distance"],
                         "harbor_pair": (g, sid) in harbor_keys})
        time.sleep(1.2)  # be polite to a free shared service
    print(f"{n}/{len(sample)} {g}: {len(dests)} destinations", flush=True)

pd.DataFrame(rows).to_csv(OUT, index=False)

# Record the file in the download manifest, like the downloader does.
mpath = config.RAW / "download_manifest.csv"
with open(mpath, encoding="utf-8-sig", newline="") as f:
    man = {r["file"]: r for r in csv.DictReader(f)}
man[OUT.name] = {"file": OUT.name, "downloaded_on": dt.date.today().isoformat(), "size_bytes": OUT.stat().st_size,
                 "source": f"{ROUTER} (foot profile, table service; {len(sample)} block groups to sites within "
                           f"{MAX_STRAIGHT_M} m; made by src/checks/walking_route_sample.py)",
                 "note": "walking-distance sample for WALK_DETOUR_FACTOR; depends on processed outputs, not on the downloader"}
with open(mpath, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["file", "downloaded_on", "size_bytes", "source", "note"], quoting=csv.QUOTE_ALL)
    w.writeheader()
    for k in sorted(man):
        w.writerow(man[k])
print(f"Saved {len(rows):,} pairs to {OUT}")
