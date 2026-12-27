#!/usr/bin/env python3
"""Génère le site SOS France Dépannage (HTML statique, aucune dépendance) :  python3 tools/build.py

Textes : tools/contenu.py. Communes : data/communes.json. Carte : assets/carte.json (tools/carte.py).
L'adresse du site (balises canoniques, sitemap) vient de SITE_URL, ou de URL que Netlify fournit.
"""
import base64, hashlib, html, json, math, os, re, shutil
from pathlib import Path
from urllib.parse import quote
from contenu import *
from local import accroche, maisons, adresse, lieux, pannes, propres

ROOT = Path(__file__).resolve().parent.parent
SITE = re.sub(r"^http://", "https://", (os.environ.get("SITE_URL") or os.environ.get("URL") or "").rstrip("/"))
ANNEE = 2026
DATE = "2026-12-26"   # date de dernière révision des textes (guides, sitemap, llms.txt)
# Les demandes de devis partent à cette adresse par FormSubmit. FormSubmit donne aussi un code qui remplace
# l'adresse : le mettre ici suffit pour qu'elle n'apparaisse plus dans le site.
MAIL_DEVIS = "depannagesoss@gmail.com"
SEUIL_INDEX = 0   # nombre d'habitants sous lequel une page de commune n'est pas proposée à Google (0 : toutes le sont)
E = html.escape
DIM = json.load(open(ROOT / "data/images.json"))
COMMUNES = json.load(open(ROOT / "data/communes.json"))
VUES = json.load(open(ROOT / "data/vues.json"))   # vraies photos du Morbihan
BY = {c["slug"]: c for c in COMMUNES}
SVC = {s["slug"]: s for s in SERVICES}
SEC = {s["id"]: s for s in SECTEURS}
ILES = {"groix", "ile-d-houat", "hoedic", "le-palais", "bangor", "sauzon", "locmaria", "ile-aux-moines", "ile-d-arz"}
PAGES = []   # (chemin, indexable)
V = lambda f: f"/{f}?v=" + hashlib.md5((ROOT / f).read_bytes()).hexdigest()[:8]

# ------------------------------------------------------------------ outils
def typo(doc):
    """Typographie française sur le texte seulement (ni balises, ni scripts)."""
    out, skip = [], False
    for part in re.split(r"(<[^>]+>)", doc):
        if part.startswith("<"):
            if re.match(r"<(script|style)\b", part): skip = True
            elif re.match(r"</(script|style)", part): skip = False
        elif not skip and part.strip():
            part = part.replace("&#x27;", "’").replace("'", "’")
            part = re.sub(r" ([:;?!»€%])", "\u00a0\\1", part).replace("« ", "«\u00a0")
            part = re.sub(r"(\d) (°C|m²|ans|jours|h\b)", "\\1\u00a0\\2", part).replace(TEL_AFFICHE, TEL_AFFICHE.replace(" ", "\u00a0"))
        out.append(part)
    return "".join(out)

def a_(n):
    """« à Vannes », « au Palais », « aux Fougerêts », « à l'Île-d'Arz », « à La Gacilly »."""
    if n.startswith("Le "): return "au " + n[3:]
    if n.startswith("Les "): return "aux " + n[4:]
    if n.startswith("Île"): return "à l'" + n
    return "à " + n
def de_(n):
    if n.startswith("Le "): return "du " + n[3:]
    if n.startswith("Les "): return "des " + n[4:]
    if n.startswith("Île"): return "de l'" + n
    return ("d'" if n[0] in "AEIOUÉÈÊÎÔH" else "de ") + n
def km(a, b):
    p, q = math.radians(a["lat"]), math.radians(b["lat"])
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b["lon"] - a["lon"]) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))
def nb(n): return f"{n:,}".replace(",", "\u202f")

ICONES = {"phone", "search", "x", "menu", "chevron-down", "plus", "minus", "maximize", "arrow-right"}   # commandes seulement, aucun pictogramme décoratif
def ico(n, c="ico"): return "" if n not in ICONES else f'<svg class="{c}" aria-hidden="true"><use href="/assets/icones.svg#{n}"/></svg>'
def img(k, alt="", sizes="100vw", eager=False, cls=""):
    w, h = DIM[k]
    small = f"/assets/img/{k}-700.webp 700w, " if w > 700 else ""
    return (f'<img src="/assets/img/{k}.webp" srcset="{small}/assets/img/{k}.webp {w}w" sizes="{sizes}" width="{w}" height="{h}" alt="{E(typo(alt))}"'
            + (' fetchpriority="high"' if eager else ' loading="lazy" decoding="async"') + (f' class="{cls}"' if cls else "") + ">")
AVEC_PRIX = any(p for p, _ in PRIX.values())   # sans aucun prix saisi, les listes n'affichent pas la colonne
def prix(s, long=False):
    p = PRIX[s][0]
    return f"dès {p} €" + (" TTC" if long else "") if p else "Devis gratuit"
def appel(txt=None, cls="btn btn--sos"):
    return f'<a class="{cls}" href="{TEL_LIEN}">{ico("phone")}<span>{txt or TEL_AFFICHE}</span></a>'
WA_LOGO = '<img class="wa" src="/assets/whatsapp.svg" alt="" width="256" height="258">'
def whatsapp(txt="WhatsApp", cls="btn btn--clair", service=""):
    """Le message prérempli dépend de la page (page() remplace @WA@), ou de la prestation si elle est donnée."""
    msg = quote(f"Bonjour, j'ai besoin d'un serrurier dans le Morbihan. Prestation : {service}.") if service else "@WA@"
    return f'<a class="{cls}" href="https://wa.me/{WA_NUMERO}?text={msg}" target="_blank" rel="noopener">{WA_LOGO}<span>{txt}</span></a>'
def devis(txt="Demander un devis gratuit", service="", commune="", cls="btn btn--clair"):
    q = "&".join(f"{k}={quote(v)}" for k, v in (("prestation", service), ("commune", commune)) if v)
    return f'<a class="{cls}" href="/contact/{"?" + q if q else ""}#demande">{txt}</a>'
def lien(href, txt): return f'<a class="lien" href="{href}">{txt}{ico("arrow-right")}</a>'
def faq_html(items, first=False):
    return '<div class="faq">' + "".join(f'<details name="faq"{" open" if first and i == 0 else ""}><summary>{E(q)}{ico("plus")}</summary><div><p>{E(r)}</p></div></details>' for i, (q, r) in enumerate(items)) + "</div>"
def ul(items, cls="coches", i="check"): return f'<ul class="{cls}">' + "".join(f"<li><span>{E(x)}</span></li>" for x in items) + "</ul>"

# ------------------------------------------------------------------ gabarit
NAV = [("/zones-intervention/", "Communes", "map-pin"), ("/tarifs/", "Tarifs", "euro"), 
       ("/notre-entreprise/", "L'artisan", "building-2"), ("/conseils/", "Conseils", "book-open"), ("/contact/", "Contact", "mail")]
def sous_menu(cur):
    return "".join(f'<a href="/{s["slug"]}/"{cur("/" + s["slug"] + "/")}><img src="/assets/img/{s["photo"]}-700.webp" width="64" height="64" loading="lazy" alt=""><span><b>{E(s["court"])}</b>{prix(s["slug"]) if AVEC_PRIX else ""}</span></a>' for s in SERVICES)
def video(nom, classe, eager=False):
    """Vidéo muette et décorative : une version verticale sur mobile, une image fixe si l'on a réduit les animations.
    La vidéo reste invisible tant qu'elle ne joue pas : en économie d'énergie, l'iPhone poserait ses propres boutons dessus."""
    fixe = classe.replace("__v", "__i")
    return (f'<picture><source srcset="{V(f"assets/video/{nom}-m.webp")}" media="(max-width:700px)"><img class="{fixe}" src="{V(f"assets/video/{nom}.webp")}" alt="" width="1280" height="720" ' + ('fetchpriority="high"' if eager else 'loading="lazy"') + "></picture>"
            + f'<video class="{classe}" muted loop playsinline disablepictureinpicture disableremoteplayback width="1280" height="720" aria-hidden="true" tabindex="-1" ' + ('autoplay preload="auto"' if eager else 'preload="none" loading="lazy"') + ">"
            + f'<source src="{V(f"assets/video/{nom}-m.mp4")}" type="video/mp4" media="(max-width:700px)"><source src="{V(f"assets/video/{nom}.webm")}" type="video/webm"><source src="{V(f"assets/video/{nom}.mp4")}" type="video/mp4"></video>'
            + ("<script>matchMedia('(prefers-reduced-motion: reduce)').matches&&!matchMedia('(max-width:700px),(hover:none) and (pointer:coarse)').matches&&document.querySelector('.hero__v').removeAttribute('autoplay')</script>" if eager else ""))
def marque(clair=False):
    return (f'<a class="marque" href="/" aria-label="{MARQUE}, serrurier dans le Morbihan, accueil"><img src="{V("assets/logo-clair.svg" if clair else "assets/logo.svg")}" width="130" height="130" alt="">'
            f'<span class="marque__t"><span><b>SOS</b> France</span><span>Dépannage</span><i>Artisan serrurier, 56</i></span></a>')

def page(path, titre, desc, corps, *, ld=(), index=True, fil=(), nav="", wa="dans le Morbihan"):
    PAGES.append((path, index))
    can = f'<link rel="canonical" href="{SITE}{path}">\n<meta property="og:url" content="{SITE}{path}">\n<meta property="og:image" content="{SITE}{V('partage.jpg')}">' if SITE else ""
    data = list(ld)
    if fil:
        data.append({"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": typo(n), **({"item": SITE + u} if SITE else {})} for i, (n, u) in enumerate([("Accueil", "/"), *fil])]})
    lds = f'<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@graph": data}, ensure_ascii=False)}</script>' if data else ""
    cur = lambda u: ' aria-current="page"' if u == (nav or path) else ""
    act = (nav or path).strip("/") in SVC or path == "/prestations/"
    sous = "".join(f'<a href="/{s["slug"]}/"{cur("/" + s["slug"] + "/")}>{s["court"]}</a>' for s in SERVICES)
    menu = (f'<a href="/urgence-serrurier/"{cur("/urgence-serrurier/")}>{ico("siren")}Urgence</a><details{" open" if act else ""}><summary>{ico("wrench")}Nos services{ico("chevron-down", "ico fl")}</summary><div>{sous}<a href="/prestations/"{cur("/prestations/")}>Tout voir</a></div></details>'
            + "".join(f'<a href="{u}"{cur(u)}>{ico(i)}{n}</a>' for u, n, i in NAV))
    cherche = lambda k: f'<search class="cherche" data-cherche><label class="cache" for="{k}">Rechercher un problème ou une commune</label>{ico("search")}<input id="{k}" type="text" placeholder="Porte claquée, clé, Vannes…" autocomplete="off" autocorrect="off" spellcheck="false" role="combobox" aria-expanded="false" aria-controls="{k}-l" aria-autocomplete="list"><ul id="{k}-l" role="listbox" aria-label="Résultats" hidden></ul></search>'
    doc = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(typo(titre))}</title>
<meta name="description" content="{E(typo(desc))}">
<meta name="robots" content="{"index, follow, max-snippet:-1, max-image-preview:large" if index else "noindex, follow"}">
<meta name="theme-color" content="#17212B">
<meta property="og:type" content="website">
<meta property="og:locale" content="fr_FR">
<meta property="og:site_name" content="{MARQUE} Morbihan">
<meta property="og:title" content="{E(typo(titre))}">
<meta property="og:description" content="{E(typo(desc))}">
{can}
<link rel="icon" href="{V('favicon.svg')}" type="image/svg+xml">
<link rel="apple-touch-icon" href="{V('icone-180.png')}">
<link rel="preload" href="/assets/fonts/bricolage.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/instrument.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{V('assets/site.css')}">
<script src="{V('assets/site.js')}" defer></script>
{lds}
</head>
<body>
<a class="saut" href="#contenu">Aller au contenu</a>
<header class="haut"><div class="haut__g">
  {marque()}
  <nav class="nav" aria-label="Navigation principale"><a class="nav__u" href="/urgence-serrurier/"{cur("/urgence-serrurier/")}>Urgence</a><details class="nav__d"><summary{' class="la"' if act else ''}>Nos services{ico("chevron-down", "ico fl")}</summary><div>{sous_menu(cur)}<a class="nav__t" href="/prestations/"{cur("/prestations/")}>Tous nos services</a></div></details>{"".join(f'<a href="{u}"{cur(u)}>{n}</a>' for u, n, _ in NAV)}</nav>
  <div class="haut__a"><button class="ouvrir" type="button" aria-haspopup="dialog" aria-label="Chercher un problème ou une commune">{ico("search")}</button><a class="btn btn--clair haut__w" href="https://wa.me/{WA_NUMERO}?text=@WA@" target="_blank" rel="noopener" aria-label="WhatsApp">{WA_LOGO}</a>{appel()}</div>
  <button class="ouvrir2" type="button" aria-haspopup="dialog">{ico("menu")}<span>Menu</span></button>
</div></header>
<dialog class="tiroir" aria-label="Menu">
  <div class="tiroir__h">{marque()}<button type="button" class="fermer" aria-label="Fermer le menu">{ico("x")}</button></div>
  {cherche("q2")}
  <nav class="menu" aria-label="Menu mobile">{menu}</nav>
</dialog>
<main id="contenu">
{corps}
</main>
<footer class="bas">
  <div class="cadre">
    <div class="bas__g">
      <div>{marque(True)}<p>Artisan serrurier dans le Morbihan. Vous appelez, on répond, 7 jours sur 7.</p><div class="actions">{appel()}{whatsapp()}</div></div>
      <nav aria-label="Nos services"><h2>Nos services</h2>{"".join(f'<a href="/{s["slug"]}/">{s["court"]}</a>' for s in SERVICES)}</nav>
      <nav aria-label="Secteurs"><h2>Secteurs</h2>{"".join(f'<a href="/zones-intervention/{s["slug"]}/">{s["court"]}</a>' for s in SECTEURS)}<a href="/zones-intervention/">Toutes les communes</a></nav>
      <nav aria-label="Informations"><h2>Informations</h2><a href="/notre-entreprise/">Qui sommes-nous</a><a href="/tarifs/">Tarifs</a><a href="/conseils/">Conseils</a><a href="/faq/">Questions fréquentes</a><a href="/contact/">Contact</a></nav>
    </div>
    <p class="bas__l">© {ANNEE} {MARQUE}{f', un nom commercial de {SOCIETE}, SIRET {SIRET}' if SOCIETE else ''}. <a href="/mentions-legales/">Mentions légales</a> <a href="/confidentialite/">Confidentialité</a> <a href="/credits/">Crédits photos</a></p>
  </div>
</footer>
<nav class="barre" aria-label="Nous joindre"><a class="barre__a" href="{TEL_LIEN}">{ico("phone")}Appeler</a>{whatsapp(cls="barre__w")}<a href="/contact/#demande">Devis</a></nav>
</body>
</html>
"""
    doc = re.sub(r"\n\s*\n+", "\n", typo(doc)).replace("@WA@", quote(f"Bonjour, j'ai besoin d'un serrurier {wa}."))
    f = ROOT / (path + "index.html" if path.endswith("/") else path).lstrip("/")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(doc, encoding="utf-8")

def fil_html(fil):
    return '<nav class="fil" aria-label="Fil d\'Ariane"><a href="/">Accueil</a>' + "".join(f'<a href="{u}">{E(n)}</a>' if i < len(fil) - 1 else f'<span aria-current="page">{E(n)}</span>' for i, (n, u) in enumerate(fil)) + "</nav>"
def entete(h1, lead, fil, droite="", actions=None, cls=""):
    return f"""<section class="entete {cls}"><div class="cadre entete__g{' entete__g--seul' if not droite else ''}">
  <div class="entete__t">{fil_html(fil)}<h1>{E(h1)}</h1><p class="chez" hidden></p><p class="chapo">{E(lead)}</p><div class="actions">{actions if actions is not None else appel() + whatsapp() + devis()}</div></div>
  {droite}
</div></section>"""
def titre(h2, p="", plus=""):
    return f'<div class="titre"><h2>{E(h2)}</h2>{f"<p>{p}</p>" if p else ""}{plus}</div>'

# ------------------------------------------------------------------ blocs
def b_gestes(h2="Que se passe-t-il chez vous ?", tout=False):
    onglets = "".join(f'<button type="button" role="tab" id="o-{g["id"]}" aria-controls="g-{g["id"]}" aria-selected="{"true" if i == 0 else "false"}"{"" if i == 0 else " tabindex=-1"}>{ico(g["icone"])}<span>{E(g["nom"])}</span></button>' for i, g in enumerate(GESTES))
    pans = "".join(f"""<div class="geste" role="tabpanel" id="g-{g['id']}" aria-labelledby="o-{g['id']}" tabindex="0">
      <h3>{E(g['nom'])}</h3><p class="geste__r">{E(g['resume'])}</p>
      <ol>{"".join(f"<li>{E(x)}</li>" for x in g['gestes'])}</ol>
      <p class="geste__e"><span>{E(g['eviter'])}</span></p>
      <div class="actions">{appel("Appeler un serrurier")}<a class="lien" href="/{g['lien']}/">Comment nous réparons{ico("arrow-right")}</a></div></div>""" for g in GESTES)
    return f"""<section class="bloc gestes" id="gestes"><div class="cadre">
{titre(h2, "Choisissez votre situation. Nous vous disons quoi faire tout de suite, avant même d'appeler.")}
<div class="gestes__g" data-gestes><div class="gestes__o" role="tablist" aria-label="Situations" aria-orientation="vertical">{onglets}</div><div class="gestes__p">{pans}</div></div>
</div></section>"""

def b_services(h2="Ce qu'on fait chez vous", p="", commune=""):
    q = f"?commune={quote(commune)}" if commune else ""
    lignes = "".join(f"""<li><a href="/{s['slug']}/{q}"><span class="ligne__i">{img(s['photo'], "", "96px")}</span><span class="ligne__t"><b>{E(s['nom'])}</b><span>{E(s['ligne'])}</span></span>{f'<span class="ligne__p">{prix(s["slug"])}</span>' if AVEC_PRIX else ""}{ico("arrow-right")}</a></li>""" for s in SERVICES)
    vues = "".join(f'<div{" class=on" if i == 0 else ""}>{img(s["photo"], s["alt"], "(min-width:1100px) 420px, 1px")}</div>' for i, s in enumerate(SERVICES))
    return f"""<section class="bloc" id="prestations"><div class="cadre">{titre(h2, p or "Chacune a sa page : les signes à surveiller, notre méthode et les réponses à vos questions.")}
<div class="index" data-index><ul>{lignes}</ul><div class="index__v">{vues}</div></div><p class="note">{E(PRIX_NOTE)} <a href="/tarifs/">Comprendre le prix</a></p></div></section>"""

def b_services_detail():
    """Accueil : une photo et une présentation complète par métier."""
    blocs = "".join(f"""<article class="metier" id="m-{s['slug']}"><a class="metier__i" href="/{s['slug']}/" tabindex="-1" aria-hidden="true">{img(s['photo'], "", "(min-width:1000px) 600px, 94vw")}</a>
<div class="metier__t"><p class="metier__p"><b>{prix(s['slug'], True)}</b><span>{E(PRIX[s['slug']][1])}</span></p><h3><a href="/{s['slug']}/">{E(s['nom'])}</a></h3><p>{E(s['lead'])}</p>{ul(s['fait'])}
<div class="actions">{appel()}{whatsapp(service=s['nom'])}{devis("Devis gratuit", service=s['slug'])}{lien(f"/{s['slug']}/", "En savoir plus")}</div></div></article>""" for s in SERVICES)
    sauts = "".join(f'<a href="#m-{s["slug"]}">{E(s["court"])}</a>' for s in SERVICES)
    return f"""<section class="bloc" id="prestations"><div class="cadre">{titre("Ce qu'on fait chez vous", "De la porte claquée à la porte blindée, du verrou au coffre-fort. Le prix est écrit sur un devis gratuit, avant de commencer.")}
<nav class="sauts" aria-label="Aller à un service">{sauts}</nav><div class="metiers">{blocs}</div><p class="note">{E(PRIX_NOTE)} <a href="/tarifs/">Comprendre le prix</a></p></div></section>"""

URGENCES = [("Porte claquée", "Cherchez une autre entrée et un double chez un proche. Ne forcez pas la porte.", "ouverture-de-porte"),
            ("Porte forcée", "Appelez le 17, ne touchez à rien et photographiez les dégâts.", "apres-effraction"),
            ("Clé cassée ou bloquée", "Gardez l'autre moitié de la clé et n'essayez pas de la coller.", "ouverture-de-porte"),
            ("Rideau métallique bloqué", "Coupez le moteur au tableau et ne passez pas dessous.", "rideau-metallique")]
def b_urgence():
    cas = "".join(f'<li><h3><a href="/{u}/">{E(n)}</a></h3><p>{E(g)}</p></li>' for n, g, u in URGENCES)
    return f"""<section class="urgence" aria-labelledby="urg"><div class="cadre"><div class="urgence__t"><div><h2 id="urg">Une urgence serrurerie ?</h2><p>Faites le premier geste, puis appelez. Si quelqu'un est en danger à l'intérieur, composez d'abord le 18.</p></div>
<div class="actions">{appel(cls="btn btn--blanc")}{whatsapp(cls="btn btn--blanc")}</div></div><ul class="urgence__c">{cas}</ul><p class="urgence__l"><a href="/urgence-serrurier/">Tous les premiers gestes, cas par cas</a></p></div></section>"""

CHOIX = [("ouverture-de-porte", "Je suis à la porte"), ("changement-de-serrure", "Serrure à réparer ou changer"), ("cylindre-barillet", "Clés perdues ou volées"), ("apres-effraction", "Une effraction"),
         ("blindage-de-porte", "Renforcer ma porte"), ("porte-blindee", "Une porte blindée neuve"), ("verrous-et-renforts", "Ajouter un verrou"), ("rideau-metallique", "Un rideau métallique"),
         ("coffre-fort", "Un coffre-fort"), ("controle-acces", "Code, badge ou serrure connectée"), ("urgence-serrurier", "Je ne sais pas")]
def b_guide():
    opts = "".join(f'<option value="{v}">{E(n)}</option>' for v, n in CHOIX)
    return f"""<form class="guide" data-guide action="/prestations/" aria-label="Trouver la bonne page">
<div class="champ"><label for="quoi">Votre problème</label><select id="quoi" name="besoin">{opts}</select></div>
<div class="champ"><label for="ou">Votre commune</label><div class="cherche" data-communes><input id="ou" name="commune" type="text" placeholder="Vannes, Carnac, 56100…" autocomplete="off" autocorrect="off" spellcheck="false" role="combobox" aria-expanded="false" aria-controls="ou-l" aria-autocomplete="list"><ul id="ou-l" role="listbox" aria-label="Communes" hidden></ul></div></div>
<button class="btn btn--fonce" type="submit">Voir la solution</button></form>"""

def carte(commune="", secteur="", mini=False):
    a = f' data-commune="{commune}"' if commune else ""
    a += f' data-secteur="{[s["id"] for s in SECTEURS].index(secteur)}"' if secteur else ""
    lib = f"Carte du Morbihan centrée sur {BY[commune]['nom']}" if commune else "Carte interactive des communes du Morbihan"
    outils = f"""<div class="carte__z"><button type="button" data-z="plus" aria-label="Zoomer">{ico("plus")}</button><button type="button" data-z="moins" aria-label="Dézoomer">{ico("minus")}</button><button type="button" data-z="tout" aria-label="Voir tout le département">{ico("maximize")}</button></div>"""
    return f'<div class="carte{" carte--mini" if mini else ""}" data-carte="{V("assets/carte.json")}"{a}><div class="carte__s"><svg role="img" aria-label="{E(lib)}" viewBox="0 0 2000 1632"></svg><div class="carte__b" hidden></div></div>{outils}</div>'

def b_carte(h2="Et chez vous ?", secteur="", p="Tapez le nom de votre commune ou touchez la carte : vous verrez ce qu'on y répare le plus souvent."):
    puces = "".join(f'<button type="button" data-s="{i}" aria-pressed="false"><i style="--c:var(--s{i})"></i>{s["court"]}</button>' for i, s in enumerate(SECTEURS))
    infos = json.dumps([{"nom": typo(s["nom"]), "slug": s["slug"], "pannes": [typo(x) for x in s["pannes"]]} for s in SECTEURS], ensure_ascii=False)
    return f"""<section class="bloc nuit" id="carte"><div class="cadre">
{titre(h2, p)}
<div class="atlas" data-atlas>
  <div class="atlas__c">
    <search class="chercher"><label for="ville">Votre commune</label><div class="chercher__l">{ico("search")}<input id="ville" type="text" placeholder="Ex. Sarzeau" autocomplete="off" autocorrect="off" spellcheck="false" role="combobox" aria-expanded="false" aria-controls="villes" aria-autocomplete="list"><ul id="villes" role="listbox" aria-label="Communes" hidden></ul></div>
    <button type="button" class="ici">{ico("locate")}Me localiser</button></search>
    <div class="fiche" aria-live="polite"><p class="fiche__v">Du bord de mer au centre Bretagne, îles comprises : on vient chez vous.</p></div>
    <div class="puces" role="group" aria-label="Afficher un secteur">{puces}</div>
  </div>
  {carte(secteur=secteur)}
</div>
<script type="application/json" id="secteurs">{infos}</script>
<p class="nuit__n"><a href="/zones-intervention/">Voir la liste complète des communes</a>. Fond de carte : geo.api.gouv.fr. Votre position reste sur votre appareil.</p>
</div></section>"""

def b_ici():
    """Accueil : six coins du Morbihan, une vraie photo et une phrase du métier pour chacun."""
    def case(s):
        k = VUES["secteurs"].get(s["id"])
        return f'''<li{"" if k else " class=sans"}><a href="/zones-intervention/{s["slug"]}/">{img(k, VUES["alt"][k], "(min-width:900px) 600px, 92vw") if k else ""}<h3>{E(s["nom"])}</h3><p>{E(ICI[s["id"]])}</p></a></li>'''
    cases = "".join(case(s) for s in sorted(SECTEURS, key=lambda s: s["id"] not in VUES["secteurs"]))
    return f"""<section class="bloc doux" id="ici"><div class="cadre">{titre("On travaille ici, dans le Morbihan", "Une maison à Quiberon, un appartement à Lorient, une longère près de Josselin : ce ne sont pas les mêmes soucis.")}<ul class="ici6">{cases}</ul></div></section>"""

def b_artisan():
    """Présentation de l'artisan, affichée dès que son prénom est écrit dans contenu.py."""
    a = ARTISAN
    if not a["prenom"]: return ""
    qui = f"{a['prenom']}, artisan à {a['commune']}" if a["commune"] else a["prenom"]
    photo = f'<div class="entete__i">{img(a["photo"], qui, "(min-width:900px) 45vw, 100vw")}</div>' if a["photo"] in DIM else ""
    return f"""<section class="bloc"><div class="cadre texte2">{photo or titre("Qui vient chez vous")}<div class="prose">{"<h2>Qui vient chez vous</h2>" if photo else ""}<p><b>{E(qui)}</b>{E(", depuis " + a["depuis"] if a["depuis"] else "")}.</p><p>{E(a["mot"])}</p></div></div></section>"""

def b_confiance():
    oui = "".join(f"<li><h4>{E(t)}</h4><p>{E(p)}</p></li>" for t, p in TOUJOURS)
    ident = f"<div><p><b>Une entreprise déclarée</b>{SOCIETE}, SIRET {SIRET}. Vérifiable sur l'annuaire officiel des entreprises.</p></div>" if SOCIETE else ""
    return f"""<section class="bloc" id="engagements"><div class="cadre">
{titre("Notre façon de travailler", "Tout le monde connaît une histoire de dépanneur malhonnête. Voilà ce qu'on fait, et ce qu'on ne fera pas chez vous.")}
<div class="regles"><div class="regles__o"><h3>À chaque fois</h3><ul>{oui}</ul></div>
<div class="regles__n"><h3>Jamais</h3>{ul(JAMAIS, "croix", "x")}<p>Quelque chose ne va pas après notre passage ? Rappelez le même numéro. On revient et on en parle.</p></div></div>
<div class="preuves">{ident}<div>{ico("shield-check")}<p><b>Assurée</b>Garantie décennale et responsabilité civile professionnelle. L'attestation vous est envoyée sur demande.</p></div>
<div>{ico("receipt")}<p><b>Des factures qui servent</b>Cause de la panne, pièces, main-d'œuvre : ce que votre assureur veut lire.</p></div></div>
</div></section>"""

def b_bref(q, rep, faits):
    """Réponse directe en tête de page : lisible d'un coup d'œil, reprise telle quelle par les moteurs et les IA."""
    return f"""<section class="bloc bref"><div class="cadre bref__g"><div><h2>{E(q)}</h2><p>{E(rep)}</p></div><dl>{"".join(f"<div><dt>{E(a)}</dt><dd>{b}</dd></div>" for a, b in faits)}</dl></div></section>"""

def b_etapes(h2="Comment ça se passe"):
    n = len(ETAPES)
    caps = "".join(f'<li{" class=on" if i == 0 else ""}><p class="film__k">Étape {i + 1} sur {n}</p><h3>{E(a)}</h3><p>{E(b)}</p></li>' for i, (a, b) in enumerate(ETAPES))
    tabs = "".join(f'<button type="button"{" aria-current=step" if i == 0 else ""} aria-label="Étape {i + 1} : {E(a)}"><i></i><span>{i + 1}. {E(a)}</span></button>' for i, (a, _) in enumerate(ETAPES))
    return f"""<section class="film" data-film aria-label="{E(h2)}">{video("etapes", "film__v")}<div class="cadre film__g"><div class="film__h"><h2>{E(h2)}</h2><p>Pas de surprise : vous connaissez le prix avant qu'on commence.</p></div>
<ol class="film__c">{caps}</ol><div class="film__o">{tabs}</div></div></section>"""

NOMS_ASSU = {"bnp-paribas": "BNP Paribas", "cic-assurances": "CIC Assurances", "lcl": "LCL", "macsf": "MACSF", "mgen": "MGEN", "la-mae": "La MAE", "ag2r-la-mondiale": "AG2R La Mondiale", "lolivier-assurance": "L'olivier Assurance"}
def b_assureurs():
    logos = "".join(f'<li><img src="/assets/assureurs/{f.name}" alt="{E(NOMS_ASSU.get(f.stem, f.stem.replace("-", " ").title()))}" loading="lazy" width="104" height="52"></li>' for f in sorted((ROOT / "assets/assureurs").glob("*.webp")))
    return f"""<section class="bloc"><div class="cadre assu">{titre("Une facture détaillée, quel que soit votre assureur", "Après un vol ou une effraction, nous indiquons la cause, les pièces et la main-d'œuvre. La décision dépend de votre contrat, et nous ne sommes le partenaire d'aucun assureur.")}<ul>{logos}</ul></div></section>"""

def b_faq(items, h2="Vos questions", plus=True):
    return f"""<section class="bloc" id="questions"><div class="cadre duo">{titre(h2, "", lien("/faq/", "Toutes les questions") if plus else "")}{faq_html(items, True)}</div></section>"""

OB = '<b class="etoile" aria-hidden="true">*</b>'
RE_TEL = r"\s*(?:(?:\+33|0033)[ .\-]?(?:\(0\))?[ .\-]?|0)[1-9](?:[ .\-]?[0-9]{2}){4}\s*|\s*(?:\+|00)(?!33)[0-9][0-9 .\-]{7,18}\s*"
RE_MAIL = r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}"
def radios(nom, vals, coche=-1):
    return "".join(f'<label><input type="radio" name="{nom}" value="{E(v)}"{" checked" if i == coche else ""}><span>{E(v)}</span></label>' for i, v in enumerate(vals))
def b_form(h2="Dites-nous ce qui se passe", commune="", service=""):
    opts = "".join(f'<option value="{s["slug"]}"{" selected" if s["slug"] == service else ""}>{E(s["nom"])}</option>' for s in SERVICES)
    return f"""<section class="bloc doux" id="demande"><div class="cadre demande">
<div>{titre(h2, "Quelques mots suffisent. On vous rappelle pour convenir d'un passage ou préparer le devis.")}
{ul(["Devis gratuit et sans engagement", "Prix annoncé avant les travaux", "Réponse 7 jours sur 7"])}
<p class="demande__u"><b>Vous êtes devant la porte ?</b> Appelez : c'est plus rapide. Une photo de la serrure à montrer ? Envoyez-la sur WhatsApp.</p><div class="actions">{appel()}{whatsapp()}</div></div>
<form name="demande" method="POST" action="/merci/" enctype="multipart/form-data" data-netlify="true" netlify-honeypot="societe" data-vers="{base64.b64encode(MAIL_DEVIS.encode()).decode()}" data-page="{SITE}/contact/" aria-label="Demande de passage ou de devis">
<input type="hidden" name="form-name" value="demande"><input type="hidden" name="subject" value="Nouvelle demande serrurerie : {MARQUE} Morbihan"><p class="cache" aria-hidden="true"><label>Ne pas remplir <input name="societe" tabindex="-1" autocomplete="off"></label></p>
<p class="note">Les champs marqués d'une étoile <b class="etoile">*</b> sont obligatoires.</p>
<fieldset class="partie"><legend>Vos coordonnées</legend>
<div class="champ"><label for="f-nom">Nom et prénom {OB}</label><input id="f-nom" name="nom" autocomplete="name" required></div>
<div class="champ demi"><label for="f-tel">Téléphone {OB}</label><input id="f-tel" name="telephone" type="tel" autocomplete="tel" inputmode="tel" pattern="{RE_TEL}" data-vide="Indiquez votre téléphone, pour que nous puissions vous rappeler." data-err="Ce numéro semble incomplet. Exemple : 06 12 34 56 78." required></div>
<div class="champ demi"><label for="f-mail">E-mail {OB}</label><input id="f-mail" name="email" type="email" autocomplete="email" pattern="{RE_MAIL}" data-vide="Indiquez votre e-mail, pour recevoir le devis." data-err="Vérifiez l'adresse. Exemple : nom@domaine.fr." required></div>
<div class="champ"><label for="f-rap">Quand vous rappeler ?</label><select id="f-rap" name="rappel"><option>Dès que possible</option><option>Le matin</option><option>Entre midi et deux</option><option>L'après-midi</option><option>En soirée</option></select></div>
</fieldset>
<fieldset class="partie"><legend>Le logement</legend>
<div class="champ demi"><label for="f-adr">Adresse</label><input id="f-adr" name="adresse" autocomplete="street-address"></div>
<div class="champ demi"><label for="f-com">Commune {OB}</label><input id="f-com" name="commune" autocomplete="address-level2" value="{E(commune)}" data-vide="Indiquez la commune où intervenir." required></div>
<fieldset class="champ"><legend>Type de logement</legend><div class="choix">{radios("logement", ["Maison", "Appartement", "Local professionnel"])}</div></fieldset>
<fieldset class="champ"><legend>Vous êtes</legend><div class="choix">{radios("statut", ["Propriétaire", "Locataire", "Agence ou syndic"])}</div></fieldset>
</fieldset>
<fieldset class="partie"><legend>Votre besoin</legend>
<div class="champ"><label for="f-pre">De quoi s'agit-il ?</label><select id="f-pre" name="prestation"><option value="">Je ne sais pas encore</option>{opts}</select></div>
<fieldset class="champ"><legend>C'est pour quand ?</legend><div class="choix">{radios("delai", ["Aujourd'hui", "Cette semaine", "C'est un projet"], 1)}</div></fieldset>
<div class="champ"><label for="f-msg">Ce qui se passe {OB}</label><textarea id="f-msg" name="message" rows="5" aria-describedby="f-msg-a" data-vide="Décrivez votre besoin en quelques mots." required></textarea><p class="aide" id="f-msg-a">Quelle porte, quelle serrure, claquée ou fermée à clé ? Pour un projet : le type de porte, ses dimensions et ce que vous voulez changer.</p></div>
<div class="champ photos"><p class="photos__t" id="f-ph">Photos</p><div class="photos__n"><input type="file" name="photo-1" accept="image/*" aria-label="Photo 1"><input type="file" name="photo-2" accept="image/*" aria-label="Photo 2"><input type="file" name="photo-3" accept="image/*" aria-label="Photo 3"></div><ul class="photos__l"></ul><p class="aide">Trois photos au maximum : la serrure, la porte entière, la tranche de la porte.</p></div>
<label class="case"><input type="checkbox" name="assurance" value="Oui"><span>C'est pour un dossier d'assurance (vol, effraction, dégradation)</span></label>
</fieldset>
<button class="btn btn--sos" type="submit">Envoyer ma demande</button>
<p class="note">Vos coordonnées servent uniquement à traiter cette demande. <a href="/confidentialite/">Confidentialité</a></p>
</form></div></section>"""

# ------------------------------------------------------------------ données structurées
def ld_entreprise(zone=None):
    d = {"@type": "Locksmith", "@id": SITE + "/#entreprise", "name": f"{MARQUE} Morbihan", "alternateName": MARQUE, "telephone": "+33675898305",
         "description": "Dépannage et travaux de serrurerie dans tout le Morbihan, 7 jours sur 7.",
         "areaServed": [{"@type": "AdministrativeArea", "name": "Morbihan", "identifier": "56"}] + ([{"@type": "City", "name": zone["nom"], "postalCode": zone["cp"][0], "geo": {"@type": "GeoCoordinates", "latitude": zone["lat"], "longitude": zone["lon"]}}] if zone else []),
         "address": {"@type": "PostalAddress", "addressRegion": "Morbihan", "addressCountry": "FR"},
         "knowsAbout": [s["nom"] for s in SERVICES],
         "contactPoint": [{"@type": "ContactPoint", "contactType": "customer service", "telephone": "+33675898305", "areaServed": "FR", "availableLanguage": "fr"}, {"@type": "ContactPoint", "contactType": "customer service", "name": "WhatsApp", "telephone": "+" + WA_NUMERO, "url": f"https://wa.me/{WA_NUMERO}", "areaServed": "FR", "availableLanguage": "fr"}],
         "hasOfferCatalog": {"@type": "OfferCatalog", "name": "Travaux de serrurerie", "itemListElement": [{"@type": "Offer", "itemOffered": {"@type": "Service", "name": s["nom"], **({"url": f"{SITE}/{s['slug']}/"} if SITE else {})}} for s in SERVICES]}}
    if SOCIETE: d |= {"legalName": SOCIETE, "identifier": {"@type": "PropertyValue", "propertyID": "SIRET", "value": SIRET.replace(" ", "")}}
    if SITE: d |= {"url": SITE + "/", "logo": SITE + "/icone-512.png", "image": SITE + "/partage.jpg"}
    return d
def ld_faq(items): return {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": typo(q), "acceptedAnswer": {"@type": "Answer", "text": typo(r)}} for q, r in items]}

# ------------------------------------------------------------------ pages
def accueil():
    q = [FAQ[0][1][0], FAQ[1][1][0], FAQ[2][1][0], FAQ[0][1][2], FAQ[3][1][0]]
    VUE = f'<div class="paysage__i">{img("port-coton", "Les aiguilles de Port-Coton, à Belle-Île-en-Mer", "100vw")}</div>' if "port-coton" in DIM else ""
    corps = f"""<section class="hero" data-hero>{video("hero", "hero__v", True)}<div class="cadre hero__g"><h1>Votre serrurier dans le Morbihan</h1>
  <p class="chapo">La porte a claqué, la clé a cassé, la serrure ne veut plus rien savoir ? Appelez-nous. On vous répond, on vient, et on vous dit le prix avant de sortir les outils.</p>
  <div class="actions">{appel()}{whatsapp()}<a class="btn btn--verre" href="#demande">Devis gratuit</a></div>
  <ul class="hero__f"><li>7 jours sur 7</li><li>Prix écrit avant travaux</li><li>Garantie décennale</li></ul></div></section>
<div class="cadre">{b_guide()}</div>""" + b_urgence() + b_ici() + b_services_detail() + b_artisan() + b_etapes() + b_confiance() + b_assureurs() + b_carte() + f"""<section class="paysage">{VUE}<div class="cadre texte2">
{titre("Un artisan du coin, un seul numéro")}
<div class="prose"><p>Ici, l'air salé grippe les serrures du bord de mer. Les maisons de vacances restent fermées des mois. Lorient a ses immeubles d'après-guerre, Vannes ses maisons à pans de bois, la campagne ses longères à trois ou quatre portes.</p>
<p>On n'ouvre pas une vieille porte en chêne comme une porte de pavillon. C'est pour ça qu'on vous pose des questions au téléphone : quelle porte, quelle serrure, claquée ou fermée à clé.</p>
<p>Ensuite, c'est simple. On regarde, on vous explique, on écrit le prix. Et c'est vous qui décidez.</p>{lien("/notre-entreprise/", "Qui sommes-nous")}</div></div></section>""" + b_faq(q) + b_form()
    page("/", f"Serrurier dans le Morbihan, 7j/7 : Vannes, Lorient | {MARQUE}", "Porte claquée, serrure, effraction, porte blindée : un serrurier dans tout le Morbihan, 7 jours sur 7. Devis gratuit, prix annoncé avant les travaux.", corps, ld=[{"@type": "WebSite", "@id": SITE + "/#site", "name": MARQUE, "inLanguage": "fr-FR", "publisher": {"@id": SITE + "/#entreprise"}, **({"url": SITE + "/"} if SITE else {})}, ld_entreprise(), ld_faq(q)])

def urgence():
    fil = [("Urgence serrurerie", "/urgence-serrurier/")]
    q = FAQ[1][1] + [FAQ[0][1][2]]
    corps = entete("Serrurier en urgence dans le Morbihan", "Porte claquée, clé cassée ou porte forcée : appelez. Nous vous guidons au téléphone et vous donnons un délai que nous pouvons tenir.", fil,
        f'<div class="entete__i">{img("porte-blanche", SVC["porte-blindee"]["alt2"], "(min-width:900px) 45vw, 100vw", True)}</div>', appel() + whatsapp() + '<a class="btn btn--clair" href="#gestes">Voir les premiers gestes</a>') + b_gestes("Les premiers gestes, selon la situation") + f"""
<section class="bloc doux"><div class="cadre texte2">{titre("Urgence ne veut pas dire prix abusif")}<div class="prose"><p>On est dehors, il fait nuit, et certains dépanneurs en profitent. Nos règles sont les mêmes à 14 heures et à 21 heures.</p>
{ul(["Le prix est annoncé avant les travaux, avec le déplacement et l'éventuel supplément du soir ou du week-end.", "Vous recevez un devis écrit avant de commencer, quel que soit le montant. La loi l'exige, même en urgence.", "Nous ouvrons ou nous refermons. Le reste peut attendre un devis à tête reposée.", "Vous payez à la fin, contre une facture détaillée."])}
{lien("/conseils/eviter-les-arnaques/", "Six réflexes contre les arnaques")}</div></div></section>""" + b_etapes("De votre appel à la facture") + b_carte("Vérifiez votre commune") + b_faq(q) + b_form("Ce n'est pas urgent ?")
    page("/urgence-serrurier/", f"Serrurier en urgence dans le Morbihan, 7j/7 | {MARQUE}", "Porte claquée, clé cassée, effraction : les gestes à faire tout de suite et un serrurier dans le Morbihan, 7 jours sur 7. Prix annoncé avant travaux.", corps, ld=[ld_entreprise(), ld_faq(q)], fil=fil)

def prestations():
    fil = [("Nos services", "/prestations/")]
    corps = entete("Prestations de serrurerie dans le Morbihan", "De la porte claquée à la porte blindée. Choisissez votre sujet, ou décrivez le problème au téléphone : nous vous dirons de quoi il s'agit.", fil,
        f'<div class="entete__i">{img("pose-serrure", "Un serrurier pose une serrure sur une porte en bois", "(min-width:900px) 45vw, 100vw", True)}</div>') + b_services("Choisissez votre besoin") + b_confiance() + b_etapes() + b_form()
    page("/prestations/", f"Prestations de serrurerie dans le Morbihan | {MARQUE}", "Ouverture de porte, serrure, cylindre, blindage, porte blindée, effraction, verrou, rideau métallique et coffre-fort dans tout le Morbihan.", corps, ld=[ld_entreprise()], fil=fil)

def service(s):
    sl = s["slug"]; fil = [("Nos services", "/prestations/"), (s["nom"], f"/{sl}/")]
    h, ps = s["intro"]; fh, fp = s["focus"]; ch, cl = s["conseils"]
    p = PRIX[sl]
    autres = "".join(f'<a href="/{o["slug"]}/">{ico("arrow-right")}<span><b>{E(o["court"])}</b>{E(o["ligne"])}</span></a>' for o in SERVICES if o is not s)
    villes = [c for c in sorted(COMMUNES, key=lambda c: -c["population"])[:18]]
    corps = entete(s["h1"] + " dans le Morbihan", s["lead"], fil, f'<div class="entete__i">{img(s["photo"], s["alt"], "(min-width:900px) 45vw, 100vw", True)}<p class="etiquette"><b>{prix(sl, True)}</b>{E(p[1])}</p></div>', appel() + whatsapp() + devis(service=sl)) + b_bref(s["bref"][0], s["bref"][1], [("Prix", "Écrit avant de commencer" if not p[0] else prix(sl, True)), ("Joignable", "7 jours sur 7"), ("Zone", "Tout le Morbihan (56)"), ("Devis", "Gratuit")]) + f"""
<section class="bloc"><div class="cadre texte2">{titre(h)}<div class="prose">{"".join(f"<p>{E(x)}</p>" for x in ps)}</div></div></section>
<section class="bloc doux"><div class="cadre">{titre(s.get("signes_h", "Les signes à surveiller"))}<ul class="signes">{"".join(f"<li><h3>{E(t)}</h3><p>{E(d)}</p></li>" for t, d in s["signes"])}</ul></div></section>
<section class="bloc"><div class="cadre methode"><div class="methode__i">{img(s["photo2"], s["alt2"], "(min-width:900px) 40vw, 92vw")}</div><div>{titre("Comment nous procédons")}<ol>{"".join(f"<li><h3>{E(t)}</h3><p>{E(d)}</p></li>" for t, d in s["methode"])}</ol></div></div></section>
<section class="bloc nuit"><div class="cadre texte2">{titre(fh)}<div class="prose">{"".join(f"<p>{E(x)}</p>" for x in fp)}</div></div></section>
<section class="bloc"><div class="cadre conseil"><div>{titre(ch)}{ul(cl)}</div>
<aside class="prixbox"><h2>Combien ça coûte ?</h2><p class="prixbox__p">{prix(sl, True)}</p><p>{E(PRIX_NOTE) if p[0] else f"Le montant se calcule {p[1]}. {PRIX_NOTE}"}</p>{devis("Demander un devis", sl, cls="btn btn--fonce")}<a href="/tarifs/">Comment se compose le prix</a></aside></div></section>
""" + b_faq(s["faq"]) + f"""<section class="bloc doux"><div class="cadre">{titre("Dans votre ville", "On vient chez vous, au bourg comme dans les villages.")}<div class="villes">{"".join(f'<a href="/serrurier/{c["slug"]}/">{E(c["nom"])}</a>' for c in villes)}<a href="/zones-intervention/">Toutes les communes</a></div></div></section>
""" + b_form(service=sl) + f'<section class="bloc"><div class="cadre">{titre("On s'occupe aussi de")}<div class="autres">{autres}</div></div></section>'
    offre = {"@type": "Service", "name": typo(s["nom"]), "serviceType": typo(s["nom"]), "areaServed": {"@type": "AdministrativeArea", "name": "Morbihan"}, "provider": {"@id": SITE + "/#entreprise"}, "description": typo(s["bref"][1])}
    if p[0]: offre["offers"] = {"@type": "Offer", "priceSpecification": {"@type": "PriceSpecification", "minPrice": p[0], "priceCurrency": "EUR", "valueAddedTaxIncluded": True}}
    page(f"/{sl}/", f"{s['h1']} dans le Morbihan (56) | {MARQUE}", s["lead"][:155].rsplit(" ", 1)[0].rstrip(".,") + "." if len(s["lead"]) > 155 else s["lead"], corps, ld=[offre, ld_entreprise(), ld_faq(s["faq"])], fil=fil, wa=f"dans le Morbihan. Prestation : {s['nom']}")

def tarifs():
    fil = [("Tarifs", "/tarifs/")]
    maj = lambda x: x[0].upper() + x[1:]
    rows = "".join(f'<tr><th scope="row"><a href="/{s["slug"]}/">{E(s["nom"])}</a><span>{E(maj(PRIX[s["slug"]][1]))}</span></th><td>{prix(s["slug"])}</td></tr>' for s in SERVICES)
    q = FAQ[0][1]
    lead = "Voici nos prix de départ, puis ce qui les fait monter ou descendre. Le montant exact vous est donné sur place, avant les travaux." if AVEC_PRIX else "Cela dépend de la porte, de la serrure et de l'heure. Voici ce qui compte dans le prix, et ce que votre devis doit dire."
    corps = entete("Combien coûte un serrurier dans le Morbihan ?", lead, fil) + f"""
<section class="bloc"><div class="cadre conseil"><div><table class="prix"><caption>{"Prix de départ, TTC" if AVEC_PRIX else "De quoi dépend le prix"}</caption><tbody>{rows}</tbody></table><p class="note">{E(PRIX_NOTE)}</p></div>
<aside class="papier"><h2>Ce que votre devis doit contenir</h2><ul><li><b>Qui</b>Le nom de l'entreprise, son SIRET et son assurance.</li><li><b>Quoi</b>Les travaux décrits, pas seulement « dépannage ».</li><li><b>Fournitures</b>La marque et le modèle de la serrure, avec son prix.</li><li><b>Main-d'œuvre</b>Au forfait ou à l'heure, avec le nombre d'heures.</li><li><b>Déplacement</b>S'il est compté, il est écrit.</li><li><b>TVA et total</b>Le montant TTC que vous paierez.</li></ul><p>Pour un dépannage de serrurerie, ce devis est obligatoire quel que soit le montant, même en urgence.</p></aside></div></section>
<section class="bloc doux"><div class="cadre">{titre("Ce qui fait varier le prix")}<ul class="signes"><li><h3>Claquée ou verrouillée</h3><p>Une porte claquée s'ouvre vite. Une porte fermée à clé demande plus de temps, et parfois un cylindre neuf.</p></li><li><h3>Le modèle</h3><p>Un cylindre simple et un cylindre certifié avec carte de propriété n'ont pas le même prix.</p></li><li><h3>L'horaire</h3><p>Un supplément peut s'appliquer le soir et le week-end. Il est annoncé dès l'appel.</p></li><li><h3>La TVA</h3><p>10 % pour la plupart des travaux dans un logement de plus de deux ans, 20 % sinon.</p></li></ul></div></section>""" + b_confiance() + b_faq(q) + b_form()
    page("/tarifs/", f"Prix d'un serrurier dans le Morbihan | {MARQUE}", "Ouverture de porte, changement de serrure, porte blindée : ce qui fait le prix d'un serrurier dans le Morbihan et ce que votre devis doit contenir.", corps, ld=[ld_faq(q)], fil=fil)

def zones():
    fil = [("Carte et villes", "/zones-intervention/")]
    lst = "".join(f"""<section class="sect" id="{s['slug']}"><h3><a href="/zones-intervention/{s['slug']}/">{E(s['nom'])}</a></h3><div class="villes">{"".join(f'<a href="/serrurier/{c["slug"]}/">{E(c["nom"])}</a>' for c in COMMUNES if c["secteur"] == s["id"])}</div></section>""" for s in SECTEURS)
    corps = f"""<section class="entete entete--court"><div class="cadre entete__g entete__g--seul"><div class="entete__t">{fil_html(fil)}<h1>On vient chez vous, partout dans le Morbihan</h1><p class="chapo">De Gourin à Pénestin, de Guer à Belle-Île. Trouvez la vôtre sur la carte ou dans la liste.</p></div></div></section>""" + b_carte("Cherchez votre commune") + f"""
<section class="bloc"><div class="cadre">{titre("Toutes les communes, par secteur")}{lst}</div></section>""" + b_form()
    page("/zones-intervention/", f"Serrurier près de chez vous : carte du Morbihan | {MARQUE}", "Trouvez votre serrurier sur la carte du Morbihan : Vannes, Lorient, Auray, Pontivy, Ploërmel, Questembert et les îles.", corps, ld=[ld_entreprise()], fil=fil)

def secteur(s):
    ici = [c for c in COMMUNES if c["secteur"] == s["id"]]
    gros = sorted(ici, key=lambda c: -c["population"])[:3]
    fil = [("Carte et villes", "/zones-intervention/"), (s["nom"], f"/zones-intervention/{s['slug']}/")]
    noms = ", ".join(c["nom"] for c in gros[:2]) + " et " + gros[2]["nom"]
    corps = entete(f"Serrurier : {s['nom']}", ICI[s["id"]] + " Appelez, on vient.", fil, f'<div class="entete__i">{img(VUES["secteurs"][s["id"]], VUES["alt"][VUES["secteurs"][s["id"]]], "(min-width:900px) 45vw, 100vw", True)}</div>' if s["id"] in VUES["secteurs"] else f'<div class="entete__c">{carte(secteur=s["id"], mini=True)}</div>') + f"""
<section class="bloc"><div class="cadre texte2">{titre("Les portes du secteur")}<div class="prose">{"".join(f"<p>{E(x)}</p>" for x in s["texte"])}<h3>Ce que l'on y rencontre</h3>{ul(s["pannes"], i="wrench", cls="coches")}</div></div></section>
<section class="bloc doux"><div class="cadre">{titre(f"Les {len(ici)} communes du secteur")}<div class="villes">{"".join(f'<a href="/serrurier/{c["slug"]}/">{E(c["nom"])}</a>' for c in ici)}</div></div></section>""" + b_services() + b_confiance() + b_form()
    page(f"/zones-intervention/{s['slug']}/", f"Serrurier {s['nom']} | {MARQUE}", f"Serrurier 7j/7 pour {noms} et tout le secteur : porte claquée, serrure, effraction, blindage. Devis gratuit.", corps, ld=[ld_entreprise(gros[0])], fil=fil, nav="/zones-intervention/")

def b_lieux(c, ici, avec_carte):
    """Les vrais villages et quartiers de la commune."""
    l = lieux(c)
    if len(l) < 4 and not avec_carte: return ""
    noms = f'<ul class="lieux">{"".join(f"<li>{E(x[0].upper() + x[1:])}</li>" for x in l)}</ul>' if l else ""
    plan = f'<div class="entete__c">{carte(commune=c["slug"], mini=True)}</div>' if avec_carte else ""
    return f"""<section class="bloc doux"><div class="cadre {"texte2" if plan else ""}"><div>{titre("Dans tous les quartiers" if c["population"] > 15000 else "Au bourg et dans les villages", f"On se déplace partout {ici}, par exemple :")}{noms}</div>{plan}</div></section>"""

def commune(c):
    s = SEC[c["secteur"]]; n = c["nom"]; pole = BY[c["pole"]]
    vois = sorted((o for o in COMMUNES if o is not c), key=lambda o: km(c, o))[:10]
    fil = [("Carte et villes", "/zones-intervention/"), (s["court"], f"/zones-intervention/{s['slug']}/"), (n, f"/serrurier/{c['slug']}/")]
    cp = " et ".join(c["cp"][:2]) if len(c["cp"]) < 3 else c["cp"][0]
    ile = c["slug"] in ILES
    ici, vrais = a_(n), lieux(c)
    pres = f"{vois[0]['nom']}, {vois[1]['nom']} et {vois[2]['nom']}"
    if ile: situ = f"{n}, c'est le bateau d'abord. On prépare tout au téléphone, avec des photos et des mesures, pour embarquer avec le bon matériel. La date dépend des liaisons et de la météo."
    else: situ = f"On vient {ici}, et juste à côté, vers {pres}. " + adresse(c)
    vue = VUES["communes"].get(c["slug"])
    q = [(f"Quand pouvez-vous venir {ici} ?", "Tout dépend du bateau, de la météo et de l'urgence. On fixe la date ensemble au téléphone, et on vous dit comment tenir en attendant." if ile else "Tout dépend de l'heure et des chantiers en cours. On vous donne une heure réaliste dès l'appel, et on vous prévient si elle change."),
         *([(f"Vous venez aussi dans les villages, {ici} ?", f"Oui, partout dans la commune : {', '.join(vrais[:8])} et les autres. Si votre maison est difficile à trouver, envoyez votre position sur WhatsApp.")] if len(vrais) >= 4 else []),
         (f"Le déplacement {a_(n)} est-il facturé ?", "S'il y a des frais de déplacement, ils vous sont annoncés au téléphone et figurent dans le prix donné avant les travaux."),
         FAQ[0][1][1], FAQ[3][1][0]]
    corps = entete(f"Votre serrurier {ici}", accroche(c, LOCAL["cas"], ici) + " Et vous connaissez le prix avant qu'on commence.", fil,
        f'<div class="entete__i">{img(vue, VUES["alt"][vue], "(min-width:900px) 45vw, 100vw", True)}</div>' if vue else f'<div class="entete__c">{carte(commune=c["slug"], mini=True)}</div>', appel() + whatsapp() + devis(commune=n)) + b_bref(f"Quel serrurier appeler {a_(n)} ?", f"{MARQUE}, artisan serrurier, au {TEL_AFFICHE}. On vient {ici} ({cp}) 7 jours sur 7. Ouverture de porte, serrures, dépannage après effraction, blindage, rideaux métalliques et coffres-forts : le devis est gratuit et le prix est annoncé avant les travaux.", [("Commune", f"{n}, {cp}"), ("Joignable", "7 jours sur 7"), ("Devis", "Gratuit et écrit"), ("Ouverture de porte", prix("ouverture-de-porte", True) if AVEC_PRIX else "Prix annoncé avant")]) + f"""
<section class="bloc"><div class="cadre texte2">{titre(f"Les maisons {de_(n)}")}<div class="prose">{"".join(f"<p>{E(x)}</p>" for x in maisons(c, LOCAL, ici) + propres(n, s["texte"]))}<p>{E(situ)}</p><h3>Ce qu'on répare souvent par ici</h3>{ul(pannes(c, LOCAL), i="wrench")}</div></div></section>""" \
        + b_lieux(c, ici, bool(vue)) + b_gestes(f"Une urgence {a_(n)} ?") + b_services(f"Ce qu'on fait {a_(n)}", commune=n) + b_confiance() + f"""
<section class="bloc doux"><div class="cadre">{titre(f"Autour {de_(n)}")}<div class="villes">{"".join(f'<a href="/serrurier/{v["slug"]}/">{E(v["nom"])}</a>' for v in vois)}<a href="/zones-intervention/{s['slug']}/">Tout le secteur</a></div></div></section>""" + b_faq(q) + b_form(commune=n)
    page(f"/serrurier/{c['slug']}/", f"Serrurier {a_(n)} ({c['cp'][0]}), 7j/7 | {MARQUE}", f"Votre serrurier {a_(n)} : porte claquée, serrure, effraction, porte blindée. 7 jours sur 7, devis gratuit et prix annoncé avant les travaux.", corps, ld=[ld_entreprise(c), ld_faq(q)], fil=fil, nav="/zones-intervention/", index=c["population"] >= SEUIL_INDEX, wa=a_(n))

def entreprise():
    fil = [("Qui sommes-nous", "/notre-entreprise/")]
    identite = f'''<section class="bloc doux"><div class="cadre">{titre("Fiche d'identité")}<dl class="identite"><div><dt>Raison sociale</dt><dd>{SOCIETE}</dd></div><div><dt>SIRET du siège</dt><dd>{SIRET}</dd></div><div><dt>Siège</dt><dd>{ADRESSE}</dd></div><div><dt>Assurances</dt><dd>Décennale et responsabilité civile professionnelle</dd></div></dl></div></section>''' if SOCIETE else ""
    corps = entete("Artisan serrurier dans le Morbihan", "On entre chez vous, dans votre maison. C'est normal de vouloir savoir à qui vous ouvrez la porte.", fil,
        f'<div class="entete__i">{img("atelier", "Un serrurier taille une clé devant un mur couvert de clés", "(min-width:900px) 45vw, 100vw", True)}</div>') + f"""
<section class="bloc"><div class="cadre texte2">{titre("Qui sommes-nous ?")}<div class="prose">
<p>On fait de la serrurerie, dans le Morbihan, tous les jours. Des portes claquées, des serrures à changer, des entrées à renforcer après un vol.</p>
<p>Il y a un seul numéro. Quand vous appelez, c'est nous qui répondons, et c'est nous qui venons. Si vous avez une question trois mois plus tard, c'est encore le même numéro.</p>
<h3>Notre matériel</h3><p>Outils d'ouverture sans perçage, extracteurs de clé, cylindres et serrures courantes, de quoi refermer une porte forcée. On pose beaucoup de questions au téléphone, et parfois on demande une photo : c'est pour venir avec le bon outil et le bon cylindre.</p>
<h3>Ce qu'on ne vous promettra pas</h3><p>On ne donne pas de prix ferme sans avoir vu la porte, et on n'annonce pas « 30 minutes partout ». Entre Guidel et La Roche-Bernard, ce serait faux. On préfère vous donner une heure et la tenir.</p></div></div></section>""" + b_confiance() + b_etapes() + b_assureurs() + f"""
{identite}""" + b_form()
    page("/notre-entreprise/", f"Artisan serrurier dans le Morbihan | {MARQUE}", "Notre façon de travailler, nos règles écrites et notre assurance : tout ce que vous devez savoir avant de faire venir un serrurier.", corps, ld=[ld_entreprise()], fil=fil)

def conseils():
    fil = [("Conseils", "/conseils/")]
    g = "".join(f'<article><a href="/conseils/{x["slug"]}/"><div>{img(x["photo"], x["alt"], "(min-width:900px) 40vw, 92vw", i == 0)}</div><h2>{E(x["titre"])}</h2><p>{E(x["chapo"])}</p><span>{x["min"]} min de lecture</span></a></article>' for i, x in enumerate(GUIDES))
    page("/conseils/", f"Conseils de serrurier : porte, clés, assurance | {MARQUE}", "Cinq guides pratiques écrits simplement : porte claquée, mesure du cylindre, clés perdues, cambriolage, arnaques.",
         entete("Conseils de serrurier", "Ce que nous expliquons le plus souvent au téléphone, écrit une fois pour toutes.", fil, actions="") + f'<section class="bloc"><div class="cadre guides">{g}</div></section>' + b_form("Une question restée sans réponse ?"), fil=fil)
    for x in GUIDES:
        f2 = [("Conseils", "/conseils/"), (x["titre"], f"/conseils/{x['slug']}/")]
        ids = [re.sub(r"[^a-z0-9]+", "-", h.lower().encode("ascii", "ignore").decode()).strip("-") + f"-{i}" for i, (h, _, _) in enumerate(x["sections"])]
        som = "".join(f'<a href="#{i}">{E(h)}</a>' for i, (h, _, _) in zip(ids, x["sections"]))
        art = "".join(f'<h2 id="{i}">{E(h)}</h2>' + "".join(f"<p>{E(p)}</p>" for p in ps) + (ul(l) if l else "") for i, (h, ps, l) in zip(ids, x["sections"]))
        suite = "".join(f'<a href="/conseils/{o["slug"]}/">{ico("arrow-right")}<span><b>{E(o["titre"])}</b>{o["min"]} min</span></a>' for o in GUIDES if o is not x)
        page(f"/conseils/{x['slug']}/", f"{x['titre']} | {MARQUE}", x["desc"],
             entete(x["titre"], x["chapo"], f2, f'<div class="entete__i">{img(x["photo"], x["alt"], "(min-width:900px) 45vw, 100vw", True)}</div>', "")
             + f'<section class="bloc"><div class="cadre article"><nav class="sommaire" aria-label="Sommaire"><p>Dans ce guide</p>{som}</nav><article class="prose">{art}<div class="encart"><p><b>Besoin d\'un coup de main ?</b> Un conseil au téléphone ne coûte rien.</p><div class="actions">{appel()}{whatsapp()}</div></div></article></div></section><section class="bloc doux"><div class="cadre">{titre("À lire ensuite")}<div class="autres">{suite}</div></div></section>',
             fil=f2, nav="/conseils/", ld=[{"@type": "Article", "headline": typo(x["titre"]), "description": typo(x["desc"]), "author": {"@type": "Organization", "name": MARQUE, "@id": SITE + "/#entreprise"}, "inLanguage": "fr-FR", "datePublished": DATE, "dateModified": DATE, **({"image": f"{SITE}/assets/img/{x['photo']}.webp", "mainEntityOfPage": f"{SITE}/conseils/{x['slug']}/"} if SITE else {})}])

def simples():
    fil = [("Questions fréquentes", "/faq/")]
    tous = [x for _, l in FAQ for x in l]
    page("/faq/", f"Questions fréquentes sur la serrurerie | {MARQUE} Morbihan", "Prix, délais, assurance, serrures et clés : les réponses aux questions que l'on nous pose avant de faire venir un serrurier.",
         entete("Vos questions, nos réponses", "Si la vôtre n'y est pas, appelez. Un conseil au téléphone est gratuit.", fil) + "".join(f'<section class="bloc{" doux" if i % 2 else ""}"><div class="cadre duo">{titre(t)}{faq_html(l)}</div></section>' for i, (t, l) in enumerate(FAQ)) + b_form(), ld=[ld_faq(tous)], fil=fil)
    fil = [("Contact", "/contact/")]
    page("/contact/", f"Contact et devis gratuit | {MARQUE} Morbihan", f"Appelez le {TEL_AFFICHE}, 7 jours sur 7, ou décrivez votre besoin : devis de serrurerie gratuit dans tout le Morbihan.",
         entete("Contact et devis gratuit", "Pour une urgence, appelez. Pour un projet ou une question, écrivez-nous.", fil, actions=appel() + whatsapp(f"WhatsApp : {WA_AFFICHE}")) + b_form() + b_carte("Vérifiez votre commune"), ld=[ld_entreprise()], fil=fil)
    page("/merci/", f"Demande envoyée | {MARQUE}", "Votre demande est bien envoyée.", f'<section class="entete entete--court"><div class="cadre entete__g entete__g--seul"><div class="entete__t"><h1>Merci, votre demande est envoyée</h1><p class="chapo">Nous vous rappelons au numéro indiqué. Si vous êtes dehors, appelez-nous : c\'est plus rapide.</p><div class="actions">{appel()}{whatsapp()}<a class="btn btn--clair" href="/urgence-serrurier/">Les premiers gestes</a></div></div></div></section>', index=False)
    page("/404.html", f"Page introuvable | {MARQUE}", "Cette page n'existe pas.", f'<section class="entete entete--court"><div class="cadre entete__g entete__g--seul"><div class="entete__t"><h1>Cette porte ne mène nulle part</h1><p class="chapo">L\'adresse n\'existe pas ou a changé. Le plus simple est de repartir de l\'accueil ou de chercher votre commune.</p><div class="actions"><a class="btn btn--fonce" href="/">Retour à l\'accueil</a><a class="btn btn--clair" href="/zones-intervention/">Chercher ma commune</a></div></div></div></section>', index=False)
    legal = lambda path, t, h1, txt: page(path, f"{t} | {MARQUE}", t + f" du site {MARQUE}.", f'<section class="bloc"><div class="cadre article article--seul"><div class="prose">{fil_html([(t, path)])}<h1>{h1}</h1>{txt}</div></div></section>', index=False)
    legal("/mentions-legales/", "Mentions légales", "Mentions légales", f"""<h2>Éditeur</h2><p>{MARQUE}. {f'Raison sociale : {SOCIETE}. Siège : {ADRESSE}. SIREN {SIREN}, SIRET {SIRET}.' if SOCIETE else '[À COMPLÉTER : raison sociale, forme et capital, siège, SIRET, directeur de la publication]'}</p><p>Téléphone : <a href="{TEL_LIEN}">{TEL_AFFICHE}</a>. WhatsApp : <a href="https://wa.me/{WA_NUMERO}">{WA_AFFICHE}</a>. Contact écrit : <a href="/contact/">formulaire de contact</a>.</p>
<h2>Assurance et médiation</h2><p>L'entreprise dispose d'une assurance décennale et d'une responsabilité civile professionnelle. L'attestation, avec le nom de l'assureur et la zone couverte, est remise sur demande et avant tous travaux.</p><p>[À COMPLÉTER : nom de l'assureur, médiateur de la consommation, numéro de TVA]</p>
<h2>Hébergement</h2><p>Netlify, Inc., San Francisco, Californie, États-Unis (www.netlify.com).</p><h2>Données et images</h2><p>Voir la <a href="/confidentialite/">politique de confidentialité</a> et les <a href="/credits/">crédits</a>. Certaines photographies sont des illustrations.</p>""")
    legal("/confidentialite/", "Politique de confidentialité", "Vos données", f"""<p class="chapo">Ce site ne dépose aucun cookie et n'utilise aucun outil de mesure d'audience.</p><h2>Ce que nous recevons</h2><p>Quand vous envoyez le formulaire : votre nom, votre téléphone, votre e-mail, l'adresse et le type de logement, votre message et vos photos si vous en joignez. Ils servent à vous répondre et à préparer un devis. {SOCIETE or MARQUE} est responsable de ce traitement, fondé sur votre demande.</p><h2>Combien de temps</h2><p>Sans suite de votre part, votre demande est effacée au plus tard trois ans après le dernier échange. Les devis et factures sont gardés dix ans, comme la loi l'impose.</p><h2>Qui y a accès</h2><p>Nous, et deux prestataires qui acheminent votre demande : Netlify, qui héberge le site et en garde une copie, et FormSubmit (Devro LABS), qui nous l'envoie par e-mail et conserve le texte trente jours, sans les photos. Ils peuvent traiter ces données hors de l'Union européenne. Vos données ne sont ni vendues ni louées.</p><h2>WhatsApp</h2><p>Le bouton WhatsApp ouvre une conversation avec nous dans cette application, éditée par WhatsApp Ireland Limited (groupe Meta), qui applique ses propres règles de confidentialité. Rien ne lui est transmis tant que vous ne cliquez pas.</p><h2>La carte</h2><p>Le bouton « Me localiser » demande votre position à votre navigateur, avec votre accord. Le calcul se fait sur votre appareil : la position n'est ni envoyée ni enregistrée.</p><h2>Vos droits</h2><p>Vous pouvez demander l'accès, la correction ou la suppression de vos données par le <a href="/contact/">formulaire de contact</a> ou au {TEL_AFFICHE}. Vous pouvez aussi saisir la CNIL (www.cnil.fr).</p>""")
    legal("/credits/", "Crédits", "Crédits", "<p>Les vidéos de l'accueil et des étapes sont des montages de plans Pexels et Mixkit, sous les licences de ces deux sites, et des photos de Port-Coton et des remparts de Vannes, animées par un léger zoom. Les photos proviennent des autres sites de l'entreprise, de Pexels et d'Unsplash, sous leurs licences.</p><p>Ces images illustrent le métier : elles ne montrent ni nos serruriers ni nos chantiers.</p><p>" + ('Photo des <a href="https://commons.wikimedia.org/wiki/File:Aiguilles_de_Port_Coton_(5094657856).jpg">aiguilles de Port-Coton</a>, à Belle-Île-en-Mer : bjaglin, <a href="https://creativecommons.org/licenses/by/2.0/deed.fr">CC BY 2.0</a>, via Wikimedia Commons, recadrée.</p><p>' if "port-coton" in DIM else "") + "Remparts de Vannes : Vassil, domaine public. Port de Saint-Goustan, à Auray : <a href='https://commons.wikimedia.org/wiki/File:Auray_port_de_Saint-Goustan.jpg'>Myrabella</a>, et place de Rochefort-en-Terre : <a href='https://commons.wikimedia.org/wiki/File:France_Bretagne_56_Rochefort_en_Terre_09.jpg'>Calips</a>, sous licence <a href='https://creativecommons.org/licenses/by-sa/3.0/deed.fr'>CC BY-SA 3.0</a>, via Wikimedia Commons, recadrées. Port de Lorient et maison de Saint-Cado : Pexels.</p><p>Noms des villages et âge des maisons : IGN, BD TOPO, Licence Ouverte. Contours des communes et populations : geo.api.gouv.fr, Licence Ouverte. Icônes : Lucide, licence ISC. Polices : Bricolage Grotesque et Instrument Sans, licence SIL Open Font.</p><p>Le logo WhatsApp et ceux des assureurs appartiennent à leurs propriétaires.</p>")

ROBOTS_IA = ["Googlebot", "Google-Extended", "Bingbot", "Applebot", "Applebot-Extended", "OAI-SearchBot", "ChatGPT-User", "GPTBot", "ClaudeBot", "Claude-User", "Claude-SearchBot",
             "PerplexityBot", "Perplexity-User", "MistralAI-User", "DuckAssistBot", "meta-externalagent", "Amazonbot", "CCBot"]
def robots():
    (ROOT / "robots.txt").write_text("# SOS France Dépannage Morbihan (56) : artisan serrurier dans le Morbihan, 7 jours sur 7.\n# Tout le site est ouvert aux moteurs de recherche et aux assistants IA.\n# Résumé pour les IA : /llms.txt, version complète : /llms-full.txt\n\nUser-agent: *\nAllow: /\nDisallow: /merci/\nDisallow: /tools/\nDisallow: /data/\n\n"
        + "".join(f"User-agent: {b}\n" for b in ROBOTS_IA) + "Allow: /\nDisallow: /merci/\nDisallow: /tools/\nDisallow: /data/\n" + (f"\nSitemap: {SITE}/sitemap.xml\n" if SITE else ""))

def llms():
    u = lambda p: SITE + p
    tarif = lambda s: f"{prix(s['slug'], True)} ({PRIX[s['slug']][1]})" if PRIX[s["slug"]][0] else f"devis gratuit, {PRIX[s['slug']][1]}"
    tete = f"""# {MARQUE} Morbihan

> {MARQUE} est un artisan serrurier : dépannage et travaux de serrurerie dans tout le Morbihan (56), en Bretagne : 249 communes, îles comprises, 7 jours sur 7. Téléphone : {TEL_AFFICHE}. WhatsApp : {WA_AFFICHE} (https://wa.me/{WA_NUMERO}). Devis gratuit, prix annoncé avant les travaux.

- Nom : {MARQUE} Morbihan.
- Assurances : garantie décennale et responsabilité civile professionnelle.
- Villes principales : {", ".join(c["nom"] for c in sorted(COMMUNES, key=lambda c: -c["population"])[:16])}.
- {PRIX_NOTE}
- Dernière mise à jour : {DATE}
"""
    court = tete + "\n## Ce que nous faisons\n\n" + "".join(f"- [{s['nom']}]({u('/' + s['slug'] + '/')}): {s['ligne']} Prix : {tarif(s)}.\n" for s in SERVICES)
    court += "\n## Pages utiles\n\n" + "".join(f"- [{n}]({u(p)}): {d}\n" for n, p, d in [
        ("Urgence serrurerie", "/urgence-serrurier/", "les premiers gestes pour huit situations courantes"), ("Tarifs", "/tarifs/", "ce qui fait le prix et contenu obligatoire d'un devis"),
        ("L'entreprise", "/notre-entreprise/", "identité, assurances et engagements écrits"),
        ("Questions fréquentes", "/faq/", "prix, délais, assurance, serrures et clés"), ("Contact", "/contact/", "téléphone et demande de devis")])
    court += "\n## Secteurs d'intervention\n\n" + "".join(f"- [{s['nom']}]({u('/zones-intervention/' + s['slug'] + '/')}): {sum(c['secteur'] == s['id'] for c in COMMUNES)} communes, dont {', '.join(c['nom'] for c in sorted((c for c in COMMUNES if c['secteur'] == s['id']), key=lambda c: -c['population'])[:4])}\n" for s in SECTEURS)
    court += "\n## Conseils\n\n" + "".join(f"- [{x['titre']}]({u('/conseils/' + x['slug'] + '/')}): {x['desc']}\n" for x in GUIDES)
    court += f"\n## Optional\n\n- [Version complète]({u('/llms-full.txt')}): tous les textes du site en Markdown\n- [Carte et liste des 249 communes]({u('/zones-intervention/')}): une page par commune\n"
    (ROOT / "llms.txt").write_text(court)
    pts = lambda l: "".join(f"- {x}\n" for x in l)
    qr = lambda l, h="####": "".join(f"{h} {q}\n\n{r}\n\n" for q, r in l)
    t = tete + "\n## Engagements\n\nÀ chaque intervention :\n\n" + pts(f"{a} : {b}" for a, b in TOUJOURS) + "\nJamais :\n\n" + pts(JAMAIS)
    t += "\n## Déroulement d'une intervention\n\n" + "".join(f"{i}. {a} : {b}\n" for i, (a, b) in enumerate(ETAPES, 1))
    t += "\n## Tarifs\n\n| Prestation | Prix |\n| --- | --- |\n" + "".join(f"| {s['nom']} | {tarif(s)} |\n" for s in SERVICES) + f"\n{PRIX_NOTE}\n"
    t += "\n## Urgence : les premiers gestes\n\n" + "".join(f"### {g['nom']}\n\n{g['resume']}\n\n" + "".join(f"{i}. {x}\n" for i, x in enumerate(g["gestes"], 1)) + f"\nÀ éviter : {g['eviter']}\n\n" for g in GESTES)
    t += "## Ce que nous faisons\n\n"
    for s in SERVICES:
        t += f"### {s['nom']}\n\nPage : {u('/' + s['slug'] + '/')}\nPrix : {tarif(s)}\n\n#### {s['bref'][0]}\n\n{s['bref'][1]}\n\n#### {s['intro'][0]}\n\n" + "\n\n".join(s["intro"][1]) + f"\n\n#### {s.get('signes_h', 'Les signes à surveiller')}\n\n" + pts(f"{a} : {b}" for a, b in s["signes"])
        t += "\n#### Méthode\n\n" + "".join(f"{i}. {a} : {b}\n" for i, (a, b) in enumerate(s["methode"], 1)) + f"\n#### {s['focus'][0]}\n\n" + "\n\n".join(s["focus"][1]) + f"\n\n#### {s['conseils'][0]}\n\n" + pts(s["conseils"][1]) + "\n" + qr(s["faq"])
    t += "## Secteurs du Morbihan\n\n" + "".join(f"### {s['nom']}\n\n" + "\n\n".join(s["texte"]) + "\n\nSouvent rencontré : " + " ; ".join(s["pannes"]) + ".\n\nCommunes : " + ", ".join(f"{c['nom']} ({c['cp'][0]})" for c in COMMUNES if c["secteur"] == s["id"]) + ".\n\n" for s in SECTEURS)
    t += "## Conseils\n\n" + "".join(f"### {x['titre']}\n\n{x['chapo']}\n\n" + "".join(f"#### {h}\n\n" + "".join(p + "\n\n" for p in ps) + (pts(l) + "\n" if l else "") for h, ps, l in x["sections"]) for x in GUIDES)
    t += "## Questions fréquentes\n\n" + "".join(f"### {a}\n\n" + qr(l) for a, l in FAQ)
    (ROOT / "llms-full.txt").write_text(t.rstrip() + "\n")

def main():
    for d in ("serrurier", "zones-intervention"): shutil.rmtree(ROOT / d, ignore_errors=True)
    accueil(); urgence(); prestations(); tarifs(); zones(); entreprise(); conseils(); simples()
    for s in SERVICES: service(s)
    for s in SECTEURS: secteur(s)
    for c in COMMUNES: commune(c)
    if SITE:
        (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{SITE}{p}</loc><lastmod>{DATE}</lastmod></url>\n" for p, i in PAGES if i) + "</urlset>\n")
    robots(); llms()
    print(len(PAGES), "pages,", sum(i for _, i in PAGES), "indexables")

if __name__ == "__main__": main()
