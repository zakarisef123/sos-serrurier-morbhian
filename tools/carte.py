#!/usr/bin/env python3
"""Fabrique data/communes.json et assets/carte.json (la carte interactive).

À relancer seulement si les communes ou les secteurs changent :
    curl --compressed -o /tmp/56.geojson 'https://geo.api.gouv.fr/departements/56/communes?fields=nom,code,codesPostaux,population&format=geojson&geometry=contour'
    python3 tools/carte.py /tmp/56.geojson        (demande npx pour mapshaper)
"""
import json, math, re, subprocess, sys, tempfile, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W = 2000  # largeur de la carte, en unités SVG
SECTEURS = [("vannes", ["vannes", "sarzeau", "elven", "grand-champ"]), ("auray", ["auray", "carnac", "quiberon", "belz", "pluvigner", "le-palais"]),
            ("lorient", ["lorient", "hennebont", "guidel", "plouay", "port-louis", "groix"]), ("pontivy", ["pontivy", "gourin", "le-faouet", "baud", "locmine", "guemene-sur-scorff"]),
            ("ploermel", ["ploermel", "josselin", "mauron", "guer", "malestroit"]), ("questembert", ["questembert", "la-roche-bernard", "muzillac", "la-gacilly", "allaire"])]

def slug(n):
    n = unicodedata.normalize("NFD", n.replace("œ", "oe")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", n).strip("-")

def km(a, b):
    p, q = math.radians(a[1]), math.radians(b[1])
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b[0] - a[0]) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))

def anneaux(g):
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    return [r for p in polys for r in p]

def centre(g):
    """Centre de gravité du plus grand anneau."""
    best = (0, None)
    for r in anneaux(g):
        a = cx = cy = 0
        for (x1, y1), (x2, y2) in zip(r, r[1:]):
            k = x1 * y2 - x2 * y1; a += k; cx += (x1 + x2) * k; cy += (y1 + y2) * k
        if abs(a) > abs(best[0]): best = (a, (cx / (3 * a), cy / (3 * a)))
    return best[1]

def main(src):
    g = json.load(open(src))
    for f in g["features"]:
        p = f["properties"]; p["slug"] = slug(p["nom"]); p["c"] = centre(f["geometry"])
    by = {f["properties"]["slug"]: f["properties"] for f in g["features"]}
    for f in g["features"]:
        p = f["properties"]
        dist, p["s"], p["pole"] = min((km(p["c"], by[h]["c"]), i, h) for i, (_, hs) in enumerate(SECTEURS) for h in hs)
        p["km"] = round(dist)
    with tempfile.TemporaryDirectory() as d:
        json.dump(g, open(f"{d}/a.json", "w"))
        run = lambda *a: subprocess.run(["npx", "-y", "mapshaper", *a], check=True, capture_output=True)
        run(f"{d}/a.json", "-simplify", "8%", "keep-shapes", "-clean", "-o", f"{d}/b.json", "format=geojson")
        run(f"{d}/b.json", "-dissolve", "s", "-o", f"{d}/s.json", "format=geojson")
        com, sec = json.load(open(f"{d}/b.json")), json.load(open(f"{d}/s.json"))
    mer = lambda lon, lat: (math.radians(lon), -math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))
    pts = [mer(*q) for f in com["features"] for r in anneaux(f["geometry"]) for q in r]
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    k = W / (x1 - x0)
    pr = lambda q: (round((mer(*q)[0] - x0) * k), round((mer(*q)[1] - y0) * k))
    def d(geo):
        out = ""
        for r in anneaux(geo):
            q = [pr(p) for p in r]
            out += "M%d %dl" % q[0] + " ".join("%d %d" % (b[0] - a[0], b[1] - a[1]) for a, b in zip(q, q[1:-1]) if a != b) + "z"
        return out.replace(" -", "-")
    lignes, data = [], []
    for f in sorted(com["features"], key=lambda f: f["properties"]["slug"]):
        p = f["properties"]; cx, cy = pr(p["c"])
        lignes.append([p["nom"], p["slug"], p["codesPostaux"][0], p["s"], cx, cy, by[p["pole"]]["nom"], p["km"], d(f["geometry"])])
        data.append({"nom": p["nom"], "slug": p["slug"], "cp": p["codesPostaux"], "population": p["population"],
                     "lon": round(p["c"][0], 4), "lat": round(p["c"][1], 4), "km": p["km"], "pole": p["pole"], "secteur": SECTEURS[p["s"]][0]})
    ordre = sorted(sec["features"], key=lambda f: f["properties"]["s"])
    json.dump({"w": W, "h": round((y1 - y0) * k), "p": [x0, y0, k], "secteurs": [d(f["geometry"]) for f in ordre], "communes": lignes},
              open(ROOT / "assets/carte.json", "w"), ensure_ascii=False, separators=(",", ":"))
    json.dump(data, open(ROOT / "data/communes.json", "w"), ensure_ascii=False, indent=0)
    print(len(lignes), "communes")

if __name__ == "__main__": main(sys.argv[1])
