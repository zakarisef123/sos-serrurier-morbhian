/* SOS France Dépannage : menu, premiers gestes, carte, formulaire. Aucun cookie, aucun service externe. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const calme = matchMedia("(prefers-reduced-motion: reduce)");
  document.documentElement.classList.add("js");

  const NS = "http://www.w3.org/2000/svg", sans = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  let donnees;
  const charger = () => donnees ??= fetch("/assets/carte.json").then(r => { if (!r.ok) throw r.status; return r.json(); });

  /* Menu mobile */
  const tiroir = $(".tiroir");
  $(".ouvrir")?.addEventListener("click", () => { tiroir.showModal(); $("input", tiroir).focus(); });
  $(".ouvrir2")?.addEventListener("click", () => { tiroir.showModal(); $(".fermer", tiroir).focus(); });
  const sousmenu = $(".nav__d");
  if (sousmenu) {
    document.addEventListener("click", e => { if (!sousmenu.contains(e.target)) sousmenu.open = false; });
    sousmenu.addEventListener("keydown", e => { if (e.key === "Escape" && sousmenu.open) { sousmenu.open = false; $("summary", sousmenu).focus(); } });
    sousmenu.addEventListener("focusout", e => { if (e.relatedTarget && !sousmenu.contains(e.relatedTarget)) sousmenu.open = false; });
  }

  /* Vidéos : lecture seulement à l'écran, sans aucun bouton (choix de l'entreprise).
     Sur ordinateur, rien ne bouge si les animations sont réduites dans les réglages.
     Si le téléphone refuse la lecture automatique (économie d'énergie), des images animées prennent le relais ;
     la vraie vidéo revient au premier toucher. */
  const mobile = matchMedia("(max-width:700px),(hover:none) and (pointer:coarse)").matches, format = matchMedia("(max-width:700px)").matches ? "-m" : "";
  /* Image du relais : Safari sait lire une vidéo MP4 comme une image, en pleine qualité ; les autres navigateurs reçoivent un WebP animé */
  const VERSION = "?v=2"; let mp4 = !!format;
  const animer = (img, nom) => { const f = e => `/assets/video/${nom}${format}.${e}${VERSION}`; img.onerror = () => { mp4 = false; if (!img.src.includes(".webp")) img.src = f("webp"); }; img.src = f(mp4 ? "mp4" : "webp"); };
  $$("[data-hero],[data-film]").forEach(z => {
    const v = $("video", z), film = z.matches("[data-film]"), img = new Image();
    let arret = calme.matches && !mobile, vue = false, secours = false, garde = 0, etape = () => {};
    v.muted = v.defaultMuted = true; img.className = v.className; img.alt = "";
    const relais = () => { if (secours || arret || !v.paused) return; secours = true; v.removeAttribute("autoplay"); lire(); };
    const lire = () => {
      clearTimeout(garde); const oui = vue && !arret;
      if (secours) { if (oui) { if (!film) animer(img, "hero-anim"); v.after(img); } else img.remove(); etape(oui); return; }
      if (!oui) { v.pause(); return; }
      v.play().catch(e => { if (e.name === "NotAllowedError") relais(); });
      garde = setTimeout(relais, 4000);
    };
    v.addEventListener("playing", () => { clearTimeout(garde); if (secours) { secours = false; img.remove(); etape(false); } });
    /* Visible seulement pendant la lecture ; sur ordinateur, la dernière image reste affichée */
    const voir = oui => v.classList.toggle("joue", oui);
    v.addEventListener("playing", () => voir(true));
    if (mobile) for (const e of ["pause", "emptied", "error"]) v.addEventListener(e, () => voir(false)); else v.addEventListener("seeked", () => voir(true));
    if (!v.paused && v.readyState > 2) voir(true);
    const toucher = () => { if (secours && vue && !arret) v.play().catch(() => {}); };
    document.addEventListener("touchend", toucher, { passive: true }); document.addEventListener("click", toucher);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) lire(); });
    window.addEventListener("pageshow", e => { if (e.persisted) lire(); });
    calme.addEventListener("change", e => { arret = e.matches && !mobile; lire(); });
    new IntersectionObserver(es => { vue = es[es.length - 1].isIntersecting; lire(); }, { rootMargin: "80px" }).observe(z);
    if (!film) return;
    const debuts = [0, 3.75, 7.5, 11.25], fin = 15.6, textes = $$(".film__c li", z), onglets = $$(".film__o button", z); let ici = 0, t0 = 0, tour = 0;
    z.classList.add("anime");
    const barre = p => onglets.forEach((x, k) => x.style.setProperty("--p", k < ici ? 1 : k > ici ? 0 : Math.min(1, Math.max(0, p))));
    const montrer = i => { ici = i; textes.forEach((x, k) => x.classList.toggle("on", k === i)); onglets.forEach((x, k) => k === i ? x.setAttribute("aria-current", "step") : x.removeAttribute("aria-current")); };
    const suivre = () => {
      if (secours) return;
      const s = v.currentTime + .3; let i = 3; while (i && s < debuts[i]) i--; if (i !== ici) montrer(i);
      barre((v.currentTime - debuts[i]) / ((debuts[i + 1] ?? fin) - debuts[i]));
      if (!v.paused) requestAnimationFrame(suivre);
    };
    v.addEventListener("playing", suivre); v.addEventListener("seeked", suivre);
    /* Relais : une image animée par étape, le texte avance au même rythme */
    const plan = i => { montrer(i); animer(img, `etapes-${i + 1}`); t0 = performance.now(); animer(new Image(), `etapes-${(i + 1) % 4 + 1}`); };
    const avancer = () => { const p = (performance.now() - t0) / 4000; barre(p); if (p >= 1) plan((ici + 1) % 4); tour = requestAnimationFrame(avancer); };
    etape = oui => { cancelAnimationFrame(tour); if (oui) { plan(ici); avancer(); } };
    onglets.forEach((x, i) => x.addEventListener("click", () => {
      if (secours && !arret) plan(i); else montrer(i);
      const aller = () => { v.currentTime = debuts[i] + .4; };
      if (v.readyState) aller(); else { v.preload = "auto"; v.addEventListener("loadedmetadata", aller, { once: true }); v.load(); }
      if (!secours) lire();
    }));
  });
  $(".fermer")?.addEventListener("click", () => tiroir.close());
  matchMedia("(min-width:1251px)").addEventListener("change", e => { if (e.matches && tiroir.open) tiroir.close(); });

  /* Champ avec suggestions : liste = [{ nom, aide, cles }] */
  function suggerer(champ, ul, source, choisir, vide) {
    let liste = null, res = [], k = -1; const base = ul.id;
    const fermer = () => { ul.hidden = true; k = -1; champ.setAttribute("aria-expanded", "false"); champ.removeAttribute("aria-activedescendant"); };
    const prendre = x => { champ.value = x.nom; fermer(); choisir(x); };
    const actif = n => { k = (n + res.length) % res.length; [...ul.children].forEach((l, j) => l.setAttribute("aria-selected", j === k)); champ.setAttribute("aria-activedescendant", `${base}-${k}`); ul.children[k].scrollIntoView({ block: "nearest" }); };
    const chercher = () => {
      const q = sans(champ.value).replace(/^st /, "saint "); if (!q || !liste) return fermer();
      const note = c => c.startsWith(q) ? 0 : c.includes(" " + q) ? 1 : c.includes(q) ? 2 : 9;
      res = liste.map(x => [Math.min(...x.cles.map(note)), x]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0]).slice(0, 8).map(x => x[1]);
      ul.replaceChildren(...(res.length ? res : [{ nom: vide }]).map((x, j) => {
        const l = document.createElement("li"); l.textContent = x.nom; if (!res.length) return l;
        const s = document.createElement("span"); s.textContent = x.aide; l.id = `${base}-${j}`; l.setAttribute("role", "option"); l.setAttribute("aria-selected", "false"); l.append(s);
        l.addEventListener("pointerdown", e => e.preventDefault()); l.addEventListener("click", () => prendre(x)); return l;
      })); ul.hidden = false; k = -1; champ.setAttribute("aria-expanded", "true");
    };
    champ.addEventListener("focus", () => liste || source().then(l => { liste = l; if (document.activeElement === champ) chercher(); }).catch(() => {}));
    champ.addEventListener("input", chercher); champ.addEventListener("blur", fermer);
    champ.addEventListener("keydown", e => {
      if (ul.hidden || !res.length || e.isComposing) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); actif(k + (e.key === "ArrowDown" ? 1 : k < 0 ? 0 : -1)); }
      else if (e.key === "Enter") { e.preventDefault(); prendre(res[Math.max(k, 0)]); } else if (e.key === "Escape") { e.preventDefault(); fermer(); }
    });
  }
  const communes = () => charger().then(D => D.communes.map((c, i) => ({ nom: c[0], aide: c[2], cles: [sans(c[0]), c[2]], i, url: `/serrurier/${c[1]}/` })));
  const SUJETS = [
    ["Ouverture de porte", "ouverture-de-porte", "porte claquee|claquee|enferme dehors|cle oubliee|ouvrir porte|cle interieur|dehors|cle cassee"], ["Changement et réparation de serrure", "changement-de-serrure", "serrure|serrure bloquee|cle bloquee|serrure grippee|poignee|cle tourne|a2p|multipoints|garage|portail|boite aux lettres"],
    ["Cylindre (barillet)", "cylindre-barillet", "cylindre|barillet|cles perdues|cles volees|demenagement|cle perdue|double de cle"], ["Blindage de porte", "blindage-de-porte", "blindage|blinder|renforcer|tole|cornieres"], ["Porte blindée", "porte-blindee", "porte blindee|bloc porte|securite"],
    ["Après une effraction", "apres-effraction", "effraction|cambriolage|vol|porte forcee|porte cassee"], ["Verrous et renforts", "verrous-et-renforts", "verrou|judas|entrebailleur|barre de pivot|cave"], ["Rideau métallique", "rideau-metallique", "rideau metallique|rideau de fer|magasin|commerce"],
    ["Coffre-fort", "coffre-fort", "coffre fort|code oublie|combinaison"], ["Contrôle d'accès, serrure connectée", "controle-acces", "controle acces|serrure connectee|digicode|badge|gache electrique|ferme porte|anti panique|boite a cles"],
    ["Urgence", "urgence-serrurier", "urgence|dimanche|week end|nuit"], ["Tarifs", "tarifs", "tarif|prix|cout|combien|devis"],
    ["Mesurer son cylindre", "conseils/mesurer-son-cylindre", "mesurer cylindre|taille cylindre|dimension"], ["Porte claquée : que faire", "conseils/porte-claquee", "que faire porte claquee"], ["Éviter les arnaques", "conseils/eviter-les-arnaques", "arnaque|abus|siret"], ["Questions fréquentes", "faq", "faq|question"], ["Contact", "contact", "contact|telephone|mail"]
  ].map(([nom, u, m]) => ({ nom, aide: "Page", cles: [sans(nom), ...m.split("|")], url: `/${u}/` }));
  $$("[data-cherche]").forEach(z => suggerer($("input", z), $("ul", z), () => communes().then(c => [...SUJETS, ...c], () => SUJETS), x => location.assign(x.url), "Rien trouvé. Essayez « porte claquée » ou « Vannes »."));

  /* Accueil : problème + commune = bonne page */
  const guide = $("[data-guide]");
  if (guide) {
    const v = $("#ou", guide); suggerer(v, $("#ou-l", guide), communes, () => $("[type=submit]", guide).focus(), "Aucune commune du Morbihan à ce nom");
    guide.addEventListener("submit", e => { e.preventDefault(); const b = guide.elements.besoin.value, c = v.value.trim(); location.assign(`/${b}/${c ? "?commune=" + encodeURIComponent(c) : ""}`); });
  }
  const chez = $(".chez"), ville = new URLSearchParams(location.search).get("commune");
  if (chez && ville) communes().then(l => {
    const x = l.find(c => c.cles[0] === sans(ville) || c.cles[1] === ville.trim()); if (!x) return;
    const a = document.createElement("a"); a.href = x.url; a.textContent = `Nous intervenons à ${x.nom}`.replace("à Le ", "au ").replace("à Les ", "aux ").replace("à Île", "à l’Île"); chez.replaceChildren(a); chez.hidden = false;
    $$('a[href^="https://wa.me/"]').forEach(w => { const m = new URL(w.href); m.searchParams.set("text", (m.searchParams.get("text") || "").replace("dans le Morbihan", a.textContent.replace("Nous intervenons ", ""))); w.href = m.href.replaceAll("+", "%20"); });
    $$('a[href^="/contact/?prestation="]').forEach(d => d.href += "&commune=" + encodeURIComponent(x.nom)); const f = $("#f-com"); if (f && !f.value) f.value = x.nom;
  }).catch(() => {});

  /* Prestations : la photo suit la ligne */
  $$("[data-index]").forEach(z => { const v = $$(".index__v>div", z); $$("li a", z).forEach((a, i) => ["pointerenter", "focus"].forEach(t => a.addEventListener(t, () => v.forEach((d, j) => d.classList.toggle("on", i === j))))); });

  /* Premiers gestes (onglets) */
  $$("[data-gestes]").forEach(z => {
    const o = $$("[role=tab]", z), p = $$("[role=tabpanel]", z);
    const voir = (i, focus) => o.forEach((b, k) => {
      b.setAttribute("aria-selected", k === i); b.tabIndex = k === i ? 0 : -1; p[k].hidden = k !== i;
      if (k === i && focus) b.focus();
    });
    z.dataset.pret = ""; voir(0);
    o.forEach((b, i) => {
      b.addEventListener("click", () => {
        voir(i);
        if (innerWidth <= 1000) p[i].scrollIntoView({ block: "nearest", behavior: calme.matches ? "auto" : "smooth" });
      });
      b.addEventListener("keydown", e => {
        const d = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
        if (d) { e.preventDefault(); voir((i + d + o.length) % o.length, true); }
        if (e.key === "Home" || e.key === "End") { e.preventDefault(); voir(e.key === "Home" ? 0 : o.length - 1, true); }
      });
    });
  });

  /* Carte */
  const VILLES = { vannes: 1, lorient: 1, auray: 1, pontivy: 1, ploermel: 1, questembert: 1, gourin: 1, quiberon: 1, "le-palais": 1, sarzeau: 2, hennebont: 2, baud: 2, josselin: 2, guer: 2, "la-gacilly": 2, "la-roche-bernard": 2, groix: 2 };
  const el = (n, a, t) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (t) e.textContent = t; return e; };

  function monter(boite, D) {
    const svg = $("svg", $(".carte__s", boite)), bulle = $(".carte__b", boite), atlas = boite.closest("[data-atlas]");
    const M = D.w * .045, TOUT = { x: -M, y: -M * D.h / D.w, w: D.w + 2 * M, h: (D.w + 2 * M) * D.h / D.w }; let vue = { ...TOUT }, anim, choisi = null, filtre = null;
    const chemins = D.communes.map((c, i) => { const p = el("path", { d: c[8], class: "c", style: `--c:var(--s${c[3]})` }); p.dataset.i = i; svg.append(p); return p; });
    D.secteurs.forEach(d => svg.append(el("path", { d, class: "sec" })));
    const marques = D.communes.flatMap((c, i) => VILLES[c[1]] ? [{ i, n: VILLES[c[1]], c: svg.appendChild(el("circle", { cx: c[4], cy: c[5] })), t: svg.appendChild(el("text", { x: c[4] }, c[0])) }] : []);
    const nom = svg.appendChild(el("text", { visibility: "hidden" }));

    const poser = v => {
      vue = v; svg.setAttribute("viewBox", `${v.x} ${v.y} ${v.w} ${v.h}`);
      const u = v.w / (svg.clientWidth || 600), petit = svg.clientWidth < 520, zoome = v.w < TOUT.w * .98;
      boite.classList.toggle("zoome", zoome);
      marques.forEach(m => {
        const c = D.communes[m.i], vu = !(petit && m.n > 1 && !zoome) && m.i !== choisi;
        m.c.setAttribute("r", 3 * u); m.t.setAttribute("y", c[5] - 9 * u); m.t.style.fontSize = (petit ? 12 : 14) * u + "px";
        m.t.style.display = m.c.style.display = vu ? "" : "none";
      });
      if (choisi !== null) { const c = D.communes[choisi]; nom.setAttribute("x", c[4]); nom.setAttribute("y", c[5] - 9 * u); nom.style.fontSize = 17 * u + "px"; }
    };
    const borner = v => { const w = Math.min(TOUT.w, Math.max(D.w / 9, v.w)), h = w * D.h / D.w; return { w, h, x: Math.min(TOUT.x + TOUT.w - w, Math.max(TOUT.x, v.x)), y: Math.min(TOUT.y + TOUT.h - h, Math.max(TOUT.y, v.y)) }; };
    const aller = v => {
      v = borner(v); cancelAnimationFrame(anim); if (calme.matches) return poser(v);
      const a = vue, t0 = performance.now();
      const pas = t => { const k = Math.min(1, (t - t0) / 520), e = 1 - (1 - k) ** 3, m = q => a[q] + (v[q] - a[q]) * e; poser({ x: m("x"), y: m("y"), w: m("w"), h: m("h") }); if (k < 1) anim = requestAnimationFrame(pas); };
      anim = requestAnimationFrame(pas);
    };
    const centrer = (x, y, w) => aller({ x: x - w / 2, y: y - w * D.h / D.w / 2, w });
    const zoomer = (f, cx = vue.x + vue.w / 2, cy = vue.y + vue.h / 2, direct) => { const w = Math.min(TOUT.w, Math.max(D.w / 9, vue.w * f)), k = w / vue.w, v = { x: cx - (cx - vue.x) * k, y: cy - (cy - vue.y) * k, w }; direct ? (cancelAnimationFrame(anim), poser(borner(v))) : aller(v); };
    const teinter = () => chemins.forEach((p, i) => { const c = D.communes[i]; p.classList.toggle("la", i === choisi); p.classList.toggle("moins", filtre !== null && c[3] !== filtre); });
    const boiteSecteur = s => { let a = 1e9, b = 1e9, c = 0, d = 0; D.communes.forEach((m, i) => { if (m[3] !== s) return; const q = chemins[i].getBBox(); a = Math.min(a, q.x); b = Math.min(b, q.y); c = Math.max(c, q.x + q.width); d = Math.max(d, q.y + q.height); }); const w = Math.max(c - a, (d - b) * D.w / D.h) * 1.1; centrer((a + c) / 2, (b + d) / 2, w); };

    const fiche = atlas && $(".fiche", atlas), infos = atlas && JSON.parse($("#secteurs").textContent), puces = atlas ? $$("[data-s]", atlas) : [];
    const secteur = s => {
      filtre = s; choisi = null; nom.setAttribute("visibility", "hidden"); teinter(); puces.forEach((b, i) => b.setAttribute("aria-pressed", i === s));
      s === null ? aller(TOUT) : boiteSecteur(s);
      if (fiche && s !== null) remplir(infos[s].nom, `${D.communes.filter(c => c[3] === s).length} communes`, infos[s].pannes, `/zones-intervention/${infos[s].slug}/`, "Voir ce secteur");
    };
    const remplir = (t, sous, pannes, href, lien) => {
      const h = document.createElement("h3"), p = document.createElement("p"), u = document.createElement("ul"), a = document.createElement("a");
      h.textContent = t; p.textContent = sous; a.href = href; a.textContent = lien; a.className = "btn btn--clair";
      pannes.forEach(x => { const l = document.createElement("li"), s = document.createElement("span"); s.textContent = x; l.append(s); u.append(l); });
      fiche.replaceChildren(h, p, u, a);
    };
    const choisir = (i, bouger = true) => {
      choisi = i; filtre = null; const c = D.communes[i]; teinter(); puces.forEach(b => b.setAttribute("aria-pressed", false));
      nom.textContent = c[0]; nom.setAttribute("visibility", "visible");
      if (bouger) centrer(c[4], c[5], Math.min(vue.w, D.w / 2.6)); else poser(vue);
      if (fiche) remplir(c[0], `${c[2]}, secteur ${infos[c[3]].nom}`, infos[c[3]].pannes, `/serrurier/${c[1]}/`, `Serrurier : ${c[0]}`);
    };

    /* souris, doigt */
    const pts = new Map(); let bouge = 0, ecart = 0;
    const unite = () => vue.w / svg.clientWidth, lieu = e => { const r = svg.getBoundingClientRect(); return [vue.x + (e.clientX - r.left) * unite(), vue.y + (e.clientY - r.top) * unite()]; };
    svg.addEventListener("pointerdown", e => { pts.set(e.pointerId, e); bouge = 0; ecart = 0; });
    svg.addEventListener("pointermove", e => {
      const av = pts.get(e.pointerId);
      if (av) {
        const dx = e.clientX - av.clientX, dy = e.clientY - av.clientY; bouge += Math.abs(dx) + Math.abs(dy);
        if (pts.size === 2) {
          pts.set(e.pointerId, e); const [a, b] = [...pts.values()], d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
          if (ecart) zoomer(ecart / d, ...lieu({ clientX: (a.clientX + b.clientX) / 2, clientY: (a.clientY + b.clientY) / 2 }), true); ecart = d; return;
        }
        if (bouge > 6 && vue.w < TOUT.w) { cancelAnimationFrame(anim); if (!svg.hasPointerCapture(e.pointerId)) svg.setPointerCapture(e.pointerId); boite.classList.add("tire"); poser(borner({ ...vue, x: vue.x - dx * unite(), y: vue.y - dy * unite() })); }
        pts.set(e.pointerId, e); bulle.hidden = true; return;
      }
      const i = e.target.dataset?.i;
      if (i && e.pointerType === "mouse") {
        const r = svg.getBoundingClientRect(); bulle.textContent = D.communes[i][0]; bulle.hidden = false;
        const x = Math.min(e.clientX - r.left + 14, r.width - bulle.offsetWidth - 4), y = Math.max(e.clientY - r.top - 44, 4); bulle.style.transform = `translate(${x}px,${y}px)`;
      } else bulle.hidden = true;
    });
    const fin = e => { pts.delete(e.pointerId); boite.classList.remove("tire"); ecart = 0; };
    ["pointerup", "pointercancel"].forEach(t => svg.addEventListener(t, fin));
    svg.addEventListener("pointerleave", e => { bulle.hidden = true; if (!svg.hasPointerCapture(e.pointerId)) pts.delete(e.pointerId); });
    svg.addEventListener("click", e => { const i = e.target.dataset?.i; if (!i || bouge > 6) return; atlas ? choisir(+i) : location.assign(`/serrurier/${D.communes[i][1]}/`); });
    svg.addEventListener("wheel", e => { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); zoomer(e.deltaY > 0 ? 1.15 : .87, ...lieu(e), true); }, { passive: false });
    $$("[data-z]", boite).forEach(b => b.addEventListener("click", () => ({ plus: () => zoomer(.6), moins: () => zoomer(1.6), tout: () => aller(TOUT) })[b.dataset.z]()));
    puces.forEach((b, i) => b.addEventListener("click", () => secteur(filtre === i ? null : i)));
    new ResizeObserver(() => poser(vue)).observe(svg);
    poser(TOUT);

    /* recherche */
    if (atlas) {
      const prendre = i => choisir(i);
      suggerer($("#ville", atlas), $("#villes", atlas), communes, x => choisir(x.i), "Aucune commune du Morbihan à ce nom");
      const ici = $(".ici", atlas), dire = t => { const p = document.createElement("p"); p.className = "fiche__v"; p.textContent = t; fiche.replaceChildren(p); };
      if (!navigator.geolocation) ici.hidden = true;
      ici.addEventListener("click", () => { dire("Recherche de votre position…"); navigator.geolocation.getCurrentPosition(({ coords: g }) => {
        const [x0, y0, r] = D.p, pt = svg.createSVGPoint(); pt.x = (g.longitude * Math.PI / 180 - x0) * r; pt.y = (-Math.log(Math.tan(Math.PI / 4 + g.latitude * Math.PI / 360)) - y0) * r;
        const i = chemins.findIndex(p => p.isPointInFill(pt));
        i < 0 ? dire("Vous semblez être en dehors du Morbihan. Tapez le nom de la commune à dépanner.") : prendre(i);
      }, () => dire("Position indisponible. Tapez le nom de votre commune."), { timeout: 9000, maximumAge: 6e5 }); });
    }
    if (boite.dataset.commune) { const i = D.communes.findIndex(c => c[1] === boite.dataset.commune); choisi = i; vue = borner({ x: D.communes[i][4] - D.w / 5, y: D.communes[i][5] - D.h / 5, w: D.w / 2.5 }); choisir(i, false); }
    else if (boite.dataset.secteur) secteur(+boite.dataset.secteur);
  }
  const guet = new IntersectionObserver(es => es.forEach(e => {
    if (!e.isIntersecting) return; guet.unobserve(e.target);
    charger().then(D => monter(e.target, D)).catch(() => { e.target.innerHTML = '<p class="fiche">La carte n’a pas pu se charger. <a href="/zones-intervention/">Voir la liste des communes</a></p>'; });
  }), { rootMargin: "500px" });
  $$("[data-carte]").forEach(b => guet.observe(b));

  /* Formulaire : préremplissage et messages d'erreur */
  const f = $("form[name=demande]");
  if (f) {
    const q = new URLSearchParams(location.search);
    ["prestation", "commune"].forEach(n => { const v = q.get(n); if (v) f.elements[n].value = v; });
    f.noValidate = true;
    const aide = c => $("#" + c.id + "-a") ? " " + c.id + "-a" : "";
    const champs = $$("[required]", f), verif = c => {
      const id = c.id + "-e"; let m = $("#" + id); const ok = c.validity.valid && c.value.trim();
      if (ok) { m?.remove(); c.removeAttribute("aria-invalid"); aide(c) ? c.setAttribute("aria-describedby", aide(c).trim()) : c.removeAttribute("aria-describedby"); return true; }
      if (!m) { m = document.createElement("p"); m.className = "err"; m.id = id; c.after(m); }
      m.textContent = c.value.trim() ? c.dataset.err || "Vérifiez ce champ." : c.dataset.vide || "Ce champ est nécessaire pour vous répondre."; c.setAttribute("aria-invalid", "true"); c.setAttribute("aria-describedby", id + aide(c)); return false;
    };
    champs.forEach(c => { c.addEventListener("blur", () => c.value && verif(c)); c.addEventListener("input", () => c.hasAttribute("aria-invalid") && verif(c)); });
    /* Photos : un seul bouton, images réduites sur l'appareil (Netlify refuse plus de 8 Mo par envoi) */
    const zone = $(".photos", f), cases = $$("[type=file]", zone), liste = $(".photos__l", zone); let photos = [], reduit = 0;
    const choix = document.createElement("input"); Object.assign(choix, { type: "file", accept: "image/*", multiple: true, id: "f-photo", className: "cache" });
    const bouton = document.createElement("label"); bouton.className = "btn btn--clair"; bouton.htmlFor = "f-photo"; bouton.textContent = "Ajouter des photos";
    const etat = document.createElement("p"); etat.className = "photos__e"; etat.setAttribute("role", "status");
    $(".photos__n", zone).hidden = true; liste.before(choix, bouton); liste.after(etat);
    const reduire = async x => {
      const b = await createImageBitmap(x, { imageOrientation: "from-image" }), k = Math.min(1, 1600 / Math.max(b.width, b.height)), c = document.createElement("canvas");
      c.width = b.width * k; c.height = b.height * k; c.getContext("2d").drawImage(b, 0, 0, c.width, c.height);
      const s = await new Promise(r => c.toBlob(r, "image/jpeg", .8)); return new File([s], x.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
    };
    const poser = () => {
      cases.forEach((c, i) => { const d = new DataTransfer(); if (photos[i]) d.items.add(photos[i]); c.files = d.files; });
      $$("img", liste).forEach(i => URL.revokeObjectURL(i.src));
      liste.replaceChildren(...photos.map((x, i) => {
        const l = document.createElement("li"), im = new Image(), b = document.createElement("button"); im.src = URL.createObjectURL(x); im.alt = "Photo " + (i + 1);
        b.type = "button"; b.textContent = "Retirer"; b.setAttribute("aria-label", "Retirer la photo " + (i + 1)); b.onclick = () => { photos.splice(i, 1); etat.textContent = "Photo retirée."; poser(); choix.focus(); }; l.append(im, b); return l;
      }));
      choix.disabled = photos.length >= 3; bouton.hidden = choix.disabled;
    };
    choix.addEventListener("change", async () => {
      const lot = [...choix.files], place = 3 - photos.length; let rate = 0; choix.value = ""; reduit++; etat.textContent = "Préparation des photos…";
      for (const x of lot.slice(0, place)) try { photos.push(await reduire(x)); } catch { rate++; }
      reduit--; poser(); etat.textContent = rate ? "Une image n’a pas pu être lue. Essayez une photo au format JPEG." : lot.length > place ? "Trois photos au maximum : les autres n’ont pas été ajoutées." : "";
    });
    const occupe = o => { const b = $("[type=submit]", f); b.disabled = o; b.textContent = o ? "Envoi en cours…" : "Envoyer ma demande"; };
    /* Envoi : une copie chez Netlify, puis l'e-mail par FormSubmit. Le visiteur reste sur le site. */
    const envoyer = async () => {
      occupe(true);
      const d = new FormData(f), v = n => String(d.get(n) || "").trim(), vers = atob(f.dataset.vers), jointes = photos.filter(Boolean);
      const suite = (url, o) => fetch(url, { method: "POST", signal: AbortSignal.timeout?.(jointes.length ? 45000 : 20000), ...o });
      const copie = suite("/", { body: d }).then(r => r.ok, () => false);
      let mail = Promise.resolve(false);
      if (!v("societe")) {
        const m = {
          _subject: v("subject") + (v("commune") ? ", " + v("commune") : ""), _template: "table", _captcha: "false", _url: f.dataset.page,
          "Nom": v("nom"), "Téléphone": v("telephone"), email: v("email"), "Quand rappeler": v("rappel"), "Adresse": v("adresse"), "Commune": v("commune"), "Logement": v("logement"), "Statut": v("statut"),
          "Besoin": v("prestation") ? f.elements.prestation.selectedOptions[0].textContent : "Pas précisé", "Délai": v("delai"), "Message": v("message"), "Dossier d'assurance": v("assurance") || "Non"
        };
        for (const k in m) if (!m[k]) delete m[k];
        if (jointes.length) {   /* avec photos : envoi classique, le seul que FormSubmit documente pour les pièces jointes */
          const p = new FormData(); for (const k in m) p.append(k, m[k]); jointes.forEach((x, i) => p.append("photo-" + (i + 1), x, `photo-${i + 1}.jpg`));
          mail = suite("https://formsubmit.co/" + vers, { mode: "no-cors", body: p }).then(() => false, () => false);
        } else mail = suite("https://formsubmit.co/ajax/" + vers, { headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(m) }).then(r => r.json()).then(j => String(j.success) === "true", () => false);
      }
      const [a, b] = await Promise.all([copie, mail]);
      if (a || b) { location.assign("/merci/"); return; }
      occupe(false); let x = $("#f-echec"); if (!x) { x = document.createElement("p"); x.id = "f-echec"; x.className = "err"; x.setAttribute("role", "alert"); $("[type=submit]", f).after(x); }
      x.textContent = "L'envoi n'est pas passé. Réessayez dans un instant, ou appelez le 06 30 53 88 35.";
    };
    f.addEventListener("submit", e => {
      if (reduit) { e.preventDefault(); etat.textContent = "Les photos se préparent encore. Renvoyez dans un instant."; return; }
      const faux = champs.filter(c => !verif(c));
      if (faux.length) { e.preventDefault(); faux[0].focus(); return; }
      if (!f.dataset.vers || !f.dataset.page.startsWith("http")) { occupe(true); return; }
      e.preventDefault(); envoyer();
    });
    addEventListener("pageshow", e => { if (e.persisted) { occupe(false); } });
  }
})();
