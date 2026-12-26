"""Ce que l'on sait vraiment de chaque commune : villages, âge des maisons, appartements, bord de mer.

Les chiffres et les noms de lieux viennent de l'IGN (BD TOPO), dans data/local.json :
l = villages et quartiers, n = nombre de lieux-dits, a = part des bâtiments par époque (avant 1949, 1949-1974, 1975-1999, depuis 2000),
i = part des logements en immeuble, m = 1 au bord de la mer.
Les phrases propres au métier sont dans contenu.py (LOCAL).
"""
import json
from pathlib import Path

LOC = json.loads((Path(__file__).resolve().parent.parent / "data/local.json").read_text())
VIDE = {"l": [], "n": 0, "a": [0, 0, 0, 0], "i": 0, "m": 0}
EPOQUE = ["d'avant 1949", "des années 1950 à 1975", "des années 1975 à 2000", "d'après 2000"]

def au(l):
    """« au Poulfanc », « à la Garenne », « aux Grées », « à Cantizac »."""
    b = l[0].lower() + l[1:]
    if b.startswith("le "): return "au " + l[3:]
    if b.startswith("les "): return "aux " + l[4:]
    if b.startswith(("la ", "l'")): return "à " + b
    return "à " + l

def part(p):
    if p >= 72: return "trois maisons sur quatre"
    if p >= 63: return "deux maisons sur trois"
    if p >= 57: return "six maisons sur dix"
    if p >= 45: return "une maison sur deux"
    if p >= 37: return "quatre maisons sur dix"
    if p >= 30: return "une maison sur trois"
    return "une maison sur quatre"

def graine(slug): return sum(ord(x) * (i + 3) for i, x in enumerate(slug))

def accroche(c, cas, a_nom):
    """Trois soucis, trois vrais villages de la commune."""
    d = LOC.get(c["slug"], VIDE); g = graine(c["slug"]); k = [cas[(g + i) % len(cas)] for i in range(3)]
    l = d["l"][:3]
    if len(l) == 3: return f"{k[0].capitalize()} {au(l[0])}, {k[1]} {au(l[1])} ou {k[2]} {au(l[2])} : appelez, on vient."
    return f"{k[0].capitalize()}, {k[1]} ou {k[2]} {a_nom} : appelez, on vient."

def maisons(c, t, a_nom):
    """Paragraphes calculés sur les maisons de la commune, avec le conseil du métier."""
    d = LOC.get(c["slug"], VIDE); a = d["a"]; r = []
    if any(a):
        o = sorted(range(4), key=lambda i: -a[i]); un, deux = o[0], o[1]
        r.append(f"{a_nom[0].upper() + a_nom[1:]}, environ {part(a[un])} {'date' if part(a[un]).startswith('une') else 'datent'} {EPOQUE[un]}. {t['epoque'][un]}"
                 + (f" Pour celles {EPOQUE[deux]}, c'est autre chose : {t['aussi'][deux]}" if a[deux] >= 24 else ""))
    if d["i"] >= 30: r.append(t["immeuble"])
    if d["m"]: r.append(t["mer"])
    return r

def adresse(c):
    d = LOC.get(c["slug"], VIDE)
    if d["i"] >= 50: return "Au téléphone, donnez-nous la rue, l'étage et le code de l'immeuble : on perd moins de temps en bas."
    if d["n"] >= 40: return f"La commune compte plus de {(d['n'] - 1) // 10 * 10} villages et lieux-dits. Donnez-nous le nom du vôtre et un repère, ou envoyez votre position sur WhatsApp : on vous trouve plus vite."
    return "Donnez-nous l'adresse et un repère, ou envoyez votre position sur WhatsApp : on vous trouve plus vite."

def pannes(c, t):
    """Ce que l'on répare souvent dans cette commune, d'après l'âge et le type de ses maisons."""
    d = LOC.get(c["slug"], VIDE); p = t["pannes"]; o = sorted(range(4), key=lambda i: -d["a"][i])
    return [p["epoque"][i] for i in o[:2]] + ([p["immeuble"]] if d["i"] >= 30 else []) + ([p["mer"]] if d["m"] else [p["campagne"]] if d["i"] < 30 else [])

def propres(nom, textes):
    """Le texte du secteur, seulement s'il parle de cette commune : le paragraphe s'il commence par elle, sinon la phrase."""
    r = []
    for x in textes:
        if nom in x[:60]: r.append(x); continue
        for ph in x.replace(" ? ", " ?| ").replace(". ", ".| ").split("| "):
            if nom in ph and "bateau" not in ph:
                ph = ph.removeprefix("Autour, "); r.append(ph[0].upper() + ph[1:])
    return r

def lieux(c): return LOC.get(c["slug"], VIDE)["l"]
