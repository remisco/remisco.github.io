#!/usr/bin/env python3
"""Régénère les parties statiques de index.html depuis publications.json.

Objectif : à chaque synchronisation ORCID, les compteurs, cartes, liste
citable, métadonnées de citation, JSON-LD et descriptions vues par les
moteurs (sans JavaScript) restent alignés sur publications.json.

Le reste de la page (design, textes éditoriaux, traductions) n'est pas touché.
Idempotent : sans changement de publications, aucun fichier n'est réécrit
(la date de vérification du pied de page ne provoque pas de commit quotidien).
"""
import datetime
import html
import json
import pathlib
import re
import sys

try:
    from zoneinfo import ZoneInfo
    TODAY = datetime.datetime.now(ZoneInfo("Europe/Paris")).date()
except Exception:  # pragma: no cover
    TODAY = datetime.date.today()

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
SITEMAP = ROOT / "sitemap.xml"
PUBS_JSON = ROOT / "publications.json"

# Thème éditorial des publications connues. Une nouvelle publication est
# classée par mots-clés du titre ; à défaut, elle va dans « autres », créée
# automatiquement, plutôt que d'être rangée dans un thème faux.
KNOWN_THEMES = {
    "10.5281/zenodo.25334618": "agents",
    "10.5281/zenodo.25184029": "agents",
    "10.5281/zenodo.25166446": "agents",
    "10.5281/zenodo.24664148": "srrnn",
    "10.5281/zenodo.20173427": "srrnn",
    "10.5281/zenodo.20129339": "srrnn",
    "10.5281/zenodo.19980200": "srrnn",
    "10.5281/zenodo.19959143": "srrnn",
    "10.5281/zenodo.19951545": "srrnn",
    "10.5281/zenodo.19871562": "srrnn",
    "10.5281/zenodo.24355442": "baleine",
}
THEME_ORDER = ["agents", "srrnn", "baleine", "autres"]
# DOI de version doublant un DOI toutes versions déjà affiché : déduplication
# à l'affichage seulement, publications.json et ORCID ne sont pas modifiés.
VERSION_DOIS = {"10.5281/zenodo.25334619": "10.5281/zenodo.25334618"}

WORDS = {
    "fr": ["zéro", "une", "deux", "trois", "quatre", "cinq", "six", "sept",
           "huit", "neuf", "dix", "onze", "douze", "treize", "quatorze",
           "quinze", "seize", "dix-sept", "dix-huit", "dix-neuf", "vingt"],
    "en": ["zero", "one", "two", "three", "four", "five", "six", "seven",
           "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
           "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"],
    "it": ["zero", "una", "due", "tre", "quattro", "cinque", "sei", "sette",
           "otto", "nove", "dieci", "undici", "dodici", "tredici", "quattordici",
           "quindici", "sedici", "diciassette", "diciotto", "diciannove", "venti"],
    "es": ["cero", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete",
           "ocho", "nueve", "diez", "once", "doce", "trece", "catorce",
           "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve", "veinte"],
}
MONTHS = {
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre"],
    "en": ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
    "it": ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
           "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
           "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
}
MONTHS_SHORT = {
    "fr": ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
           "sept.", "oct.", "nov.", "déc."],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
           "Oct", "Nov", "Dec"],
    "it": ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set",
           "ott", "nov", "dic"],
    "es": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep",
           "oct", "nov", "dic"],
}


def word(lang, n, capital=False):
    w = WORDS[lang][n] if 0 <= n < len(WORDS[lang]) else str(n)
    return w.capitalize() if capital else w


def parse_date(s):
    try:
        return datetime.date.fromisoformat((s or "").strip())
    except ValueError:
        return None


def classify(pub):
    if pub["doi"] in KNOWN_THEMES:
        return KNOWN_THEMES[pub["doi"]]
    t = pub["title"].lower()
    if any(k in t for k in ("baleine", "humpback", "whale", "iaaft")):
        return "baleine"
    if any(k in t for k in ("sr-rnn", "cfp", "conscious fractal",
                            "recursive self-improvement", "homeostatic",
                            "neural network", "réseaux récurrents",
                            "plasticité neuronale", "neural plasticity")):
        return "srrnn"
    if any(k in t for k in ("agent", "muse", "dot", "flag circuit",
                            "multi-agent", "collaboration")):
        return "agents"
    return "autres"


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def range_label(lang, lo, hi):
    """« avril à décembre 2026 », « avril 2026 à janvier 2027 », etc."""
    if not lo or not hi:
        return ""
    mlo, mhi = MONTHS[lang][lo.month - 1], MONTHS[lang][hi.month - 1]
    if lo.year == hi.year:
        if lo.month == hi.month:
            return f"{mlo} {lo.year}"
        if lang == "fr":
            prep = "d'" if mlo[0] in "ao" else "de "
            return f"{prep}{mlo} à {mhi} {lo.year}"
        if lang == "en":
            return f"{mlo} to {mhi} {lo.year}"
        if lang == "it":
            return f"da {mlo} a {mhi} {lo.year}"
        return f"de {mlo} a {mhi} de {lo.year}"
    if lang == "fr":
        prep = "d'" if mlo[0] in "ao" else "de "
        return f"{prep}{mlo} {lo.year} à {mhi} {hi.year}"
    if lang == "en":
        return f"{mlo} {lo.year} to {mhi} {hi.year}"
    if lang == "it":
        return f"da {mlo} {lo.year} a {mhi} {hi.year}"
    return f"de {mlo} de {lo.year} a {mhi} de {hi.year}"


def short_range(lang, lo, hi):
    if not lo or not hi:
        return ""
    a = MONTHS[lang][lo.month - 1]
    b = MONTHS[lang][hi.month - 1]
    if lang == "en":
        a, b = a, b
    return f"{a} — {b}" if lo.year == hi.year else f"{a} {lo.year} — {b} {hi.year}"


def card(pub, theme):
    d = pub["_date"]
    doi = esc(pub["doi"])
    title = esc(pub["title"])
    if d:
        fr_day = "1<sup>er</sup>" if d.day == 1 else str(d.day)
        time_html = (
            f'<time datetime="{d.isoformat()}"><span class="y">{d.year}</span>'
            f'<span data-i18n="fr" lang="fr">{fr_day} {MONTHS_SHORT["fr"][d.month-1]}</span>'
            f'<span data-i18n="en" lang="en" hidden>{MONTHS_SHORT["en"][d.month-1]} {d.day}</span>'
            f'<span data-i18n="it" lang="it" hidden>{d.day} {MONTHS_SHORT["it"][d.month-1]}</span>'
            f'<span data-i18n="es" lang="es" hidden>{d.day} {MONTHS_SHORT["es"][d.month-1]}</span></time>'
        )
    else:
        time_html = (
            '<time><span class="y">—</span>'
            '<span data-i18n="fr" lang="fr">sans date</span>'
            '<span data-i18n="en" lang="en" hidden>undated</span>'
            '<span data-i18n="it" lang="it" hidden>senza data</span>'
            '<span data-i18n="es" lang="es" hidden>sin fecha</span></time>'
        )
    version_note = ""
    if doi == "10.5281/zenodo.25334618":
        version_note = ('<span class="zenodo" data-doi="10.5281/zenodo.25334619">'
                        '<span data-i18n="fr" lang="fr">DOI toutes versions ; version '
                        '10.5281/zenodo.25334619</span>'
                        '<span data-i18n="en" lang="en" hidden>All-versions DOI; version '
                        '10.5281/zenodo.25334619</span>'
                        '<span data-i18n="it" lang="it" hidden>DOI di tutte le versioni; versione '
                        '10.5281/zenodo.25334619</span>'
                        '<span data-i18n="es" lang="es" hidden>DOI de todas las versiones; versión '
                        '10.5281/zenodo.25334619</span></span>')
    return f"""    <li class="pub" data-theme="{theme}">
      {time_html}
      <div>
        <h3><a href="https://doi.org/{doi}" target="_blank" rel="noopener">{title}</a></h3>
        <div class="doi-row">
          <a class="doi" href="https://doi.org/{doi}" target="_blank" rel="noopener">https://doi.org/{doi}</a>
          <button class="copy" data-doi="{doi}"><span data-i18n="fr" lang="fr">Copier le DOI</span><span data-i18n="en" lang="en" hidden>Copy DOI</span><span data-i18n="it" lang="it" hidden>Copia il DOI</span><span data-i18n="es" lang="es" hidden>Copiar el DOI</span></button>
          {version_note}
          <span class="zenodo"><span data-i18n="fr" lang="fr">Fiche Zenodo</span><span data-i18n="en" lang="en" hidden>Zenodo record</span><span data-i18n="it" lang="it" hidden>Scheda Zenodo</span><span data-i18n="es" lang="es" hidden>Ficha de Zenodo</span></span>
        </div>
      </div>
    </li>"""


AUTRES_SECTION = """
<section data-theme="autres" aria-labelledby="t-autres">
  <div class="sec-head">
    <span class="sec-num">04</span>
    <h2 id="t-autres"><span data-i18n="fr" lang="fr">Autres publications</span><span data-i18n="en" lang="en" hidden>Other publications</span><span data-i18n="it" lang="it" hidden>Altre pubblicazioni</span><span data-i18n="es" lang="es" hidden>Otras publicaciones</span></h2>
    <p class="sec-note"><span data-i18n="fr" lang="fr">Publications synchronisées depuis ORCID, en attente de classement thématique.</span><span data-i18n="en" lang="en" hidden>Publications synced from ORCID, awaiting thematic classification.</span><span data-i18n="it" lang="it" hidden>Pubblicazioni sincronizzate da ORCID, in attesa di classificazione tematica.</span><span data-i18n="es" lang="es" hidden>Publicaciones sincronizadas desde ORCID, en espera de clasificación temática.</span></p>
  </div>
  <ol class="pubs">
__CARDS__
  </ol>
</section>
"""

AUTRES_CHIP = ('<button class="chip" data-filter="autres" aria-pressed="false">'
               '<span data-i18n="fr" lang="fr">Autres</span>'
               '<span data-i18n="en" lang="en" hidden>Other</span>'
               '<span data-i18n="it" lang="it" hidden>Altre</span>'
               '<span data-i18n="es" lang="es" hidden>Otras</span></button>\n    ')


def sub_required(pattern, repl, s, label, flags=0):
    s2, n = re.subn(pattern, repl, s, count=1, flags=flags)
    if n == 0:
        raise SystemExit(f"Motif introuvable dans index.html : {label}")
    return s2


def generate(src, pubs, footer_date):
    n = len(pubs)
    dated = [p["_date"] for p in pubs if p["_date"]]
    lo, hi = (min(dated), max(dated)) if dated else (None, None)
    themes_present = [t for t in THEME_ORDER if any(p["_theme"] == t for p in pubs)]
    nthemes = len(themes_present)
    s = src

    # --- URL canonique et partage ---
    for pat, tag in [
        (r'<link rel="canonical"[^>]*>', '<link rel="canonical" href="https://remisco.github.io/">'),
        (r'<meta property="og:url"[^>]*>', '<meta property="og:url" content="https://remisco.github.io/">'),
        (r'<meta property="og:image"[^>]*>', '<meta property="og:image" content="https://github.com/remisco.png">'),
        (r'<meta name="twitter:image"[^>]*>', '<meta name="twitter:image" content="https://github.com/remisco.png">'),
    ]:
        if re.search(pat, s):
            s = re.sub(pat, tag, s, count=1)
        else:
            s = sub_required(r'(<meta property="og:type"[^>]*>\n)',
                             lambda m, t=tag: m.group(1) + t + "\n", s, "canonical/og")
    # --- Métadonnées moteurs (description / Open Graph / Twitter) ---
    rng_fr = range_label("fr", lo, hi)
    desc_fr = ("Publications de Rémi Scognamiglio, chercheur indépendant, archivées "
               "sur Zenodo : collaboration entre agents IA, réseaux récurrents "
               f"auto-référentiels (SR-RNN) et étude exploratoire sur la baleine à bosse. "
               f"{word('fr', n, True)} DOI, {rng_fr}.")
    s = sub_required(r'(<meta name="description" content=")[^"]*(")',
                     lambda m: m.group(1) + esc(desc_fr) + m.group(2), s, "meta description")
    s = sub_required(r'(<meta property="og:description" content=")[^"]*(")',
                     lambda m: m.group(1) + esc(
                         f"{word('fr', n, True)} publications archivées sur Zenodo, "
                         "avec DOI. ORCID 0009-0005-4260-3955.") + m.group(2),
                     s, "og:description")
    s = sub_required(r'(<meta name="twitter:description" content=")[^"]*(")',
                     lambda m: m.group(1) + esc(
                         f"{word('fr', n, True)} publications de Rémi Scognamiglio "
                         "archivées sur Zenodo, avec DOI. ORCID 0009-0005-4260-3955.")
                     + m.group(2), s, "twitter:description")

    # --- Métadonnées de citation, une série par publication ---
    blocks = []
    for p in pubs:
        d = p["_date"]
        blocks.append(
            f'<meta name="citation_title" content="{esc(p["title"])}">\n'
            '<meta name="citation_author" content="Rémi Scognamiglio">\n'
            f'<meta name="citation_doi" content="{esc(p["doi"])}">\n'
            + (f'<meta name="citation_publication_date" '
               f'content="{d.year:04d}/{d.month:02d}/{d.day:02d}">\n' if d else "")
            + f'<meta name="citation_abstract_html_url" '
              f'content="https://doi.org/{esc(p["doi"])}">'
        )
    s = sub_required(
        r'(<!-- Métadonnées de citation \(une série par publication\) -->\n)'
        r'(?:<meta name="citation_[^>]*>\n?)+',
        lambda m: m.group(1) + "\n".join(blocks) + "\n",
        s, "citation metas")

    # --- JSON-LD : ItemList régénérée, Person/ProfilePage préservés ---
    m = re.search(r'(<script type="application/ld\+json">\n)(.*?)(\n</script>)',
                  s, re.S)
    if not m:
        raise SystemExit("JSON-LD introuvable dans index.html")
    data = json.loads(m.group(2))
    old_lang = {}
    for node in data.get("@graph", []):
        if node.get("@type") == "ItemList":
            for el in node.get("itemListElement", []):
                item = el.get("item", {})
                doi = (item.get("identifier") or {}).get("value")
                if doi and item.get("inLanguage"):
                    old_lang[doi] = item["inLanguage"]
    items = []
    for i, p in enumerate(pubs, 1):
        item = {
            "@type": "ScholarlyArticle",
            "headline": p["title"],
            "name": p["title"],
            "author": {"@id": "https://orcid.org/0009-0005-4260-3955"},
        }
        if p["_date"]:
            item["datePublished"] = p["_date"].isoformat()
        item["inLanguage"] = old_lang.get(
            p["doi"], "fr" if p["_theme"] == "baleine" else "en")
        item["identifier"] = {"@type": "PropertyValue", "propertyID": "DOI",
                              "value": p["doi"]}
        item["url"] = f"https://doi.org/{p['doi']}"
        item["sameAs"] = f"https://doi.org/{p['doi']}"
        item["publisher"] = {"@type": "Organization", "name": "Zenodo"}
        items.append({"@type": "ListItem", "position": i, "item": item})
    for node in data.get("@graph", []):
        if node.get("@type") == "Person":
            node["url"] = "https://remisco.github.io/"
            same = node.setdefault("sameAs", [])
            for u in ("https://orcid.org/0009-0005-4260-3955",
                      "https://github.com/remisco"):
                if u not in same:
                    same.append(u)
        if node.get("@type") == "ProfilePage":
            node["url"] = "https://remisco.github.io/"
        if node.get("@type") == "ItemList":
            node["numberOfItems"] = n
            node["itemListElement"] = items
    ld = json.dumps(data, ensure_ascii=False, indent=1)
    s = s[:m.start()] + m.group(1) + ld + m.group(3) + s[m.end():]

    # --- Accroche (compteurs + période, 4 langues) ---
    lede = (
        '<p class="lede">'
        f'<span data-i18n="fr" lang="fr">Cette page recense <strong>{word("fr", n)} '
        f'publications archivées sur Zenodo</strong>, {rng_fr}, regroupées par thème '
        'et présentées de la plus récente à la plus ancienne au sein de chaque thème. '
        'Chaque DOI renvoie à la fiche Zenodo correspondante, où le document peut '
        'être consulté et cité.</span>'
        f'<span data-i18n="en" lang="en" hidden>This page lists <strong>{word("en", n)} '
        f'publications archived on Zenodo</strong>, from {range_label("en", lo, hi)}, '
        'grouped by theme and presented from the most recent to the oldest within '
        'each theme. Each DOI links to the corresponding Zenodo record, where the '
        'document can be viewed and cited.</span>'
        f'<span data-i18n="it" lang="it" hidden>Questa pagina elenca <strong>'
        f'{word("it", n)} pubblicazioni archiviate su Zenodo</strong>, '
        f'{range_label("it", lo, hi)}, raggruppate per tema e presentate dalla più '
        'recente alla più vecchia all\'interno di ciascun tema. Ogni DOI rimanda alla '
        'scheda Zenodo corrispondente, dove il documento può essere consultato e '
        'citato.</span>'
        f'<span data-i18n="es" lang="es" hidden>Esta página reúne <strong>'
        f'{word("es", n)} publicaciones archivadas en Zenodo</strong>, '
        f'{range_label("es", lo, hi)}, agrupadas por tema y presentadas de la más '
        'reciente a la más antigua dentro de cada tema. Cada DOI enlaza con la ficha '
        'correspondiente de Zenodo, donde el documento puede consultarse y citarse.</span></p>'
    )
    s = sub_required(r'<p class="lede">.*?</p>', lambda _: lede, s, "lede", re.S)

    # --- Statistiques ---
    s = sub_required(r'(<div class="stat"><b>)\d+(</b><span><span data-i18n="fr" '
                     r'lang="fr">publications avec DOI</span>)',
                     lambda m: f"{m.group(1)}{n}{m.group(2)}", s, "stat publications")
    s = sub_required(r'(<div class="stat"><b>)\d+(</b><span><span data-i18n="fr" '
                     r'lang="fr">thèmes de recherche</span>)',
                     lambda m: f"{m.group(1)}{nthemes}{m.group(2)}", s, "stat thèmes")
    years = (str(lo.year) if lo.year == hi.year else f"{lo.year}–{hi.year}") if lo else "—"
    s = sub_required(
        r'<div class="stat"><b>\d{4}(?:–\d{4})?</b><span><span data-i18n="fr" lang="fr">[^<]*</span>'
        r'<span data-i18n="en" lang="en" hidden>[^<]*</span>'
        r'<span data-i18n="it" lang="it" hidden>[^<]*</span>'
        r'<span data-i18n="es" lang="es" hidden>[^<]*</span></span></div>',
        lambda _: (f'<div class="stat"><b>{years}</b><span>'
                   f'<span data-i18n="fr" lang="fr">{short_range("fr", lo, hi)}</span>'
                   f'<span data-i18n="en" lang="en" hidden>{short_range("en", lo, hi)}</span>'
                   f'<span data-i18n="it" lang="it" hidden>{short_range("it", lo, hi)}</span>'
                   f'<span data-i18n="es" lang="es" hidden>{short_range("es", lo, hi)}</span>'
                   '</span></div>'),
        s, "stat période")

    # --- Cartes par thème ---
    for theme in THEME_ORDER:
        cards = "\n".join(card(p, theme) for p in pubs if p["_theme"] == theme)
        pat = (r'(<section data-theme="' + theme + r'"[^>]*>.*?<ol class="pubs">\n)'
               r'.*?(  </ol>)')
        if re.search(pat, s, re.S):
            s = sub_required(pat,
                             lambda m, c=cards: m.group(1) + (c + "\n" if c else "") + m.group(2),
                             s, f"cartes {theme}", re.S)
        elif cards:
            section = AUTRES_SECTION.replace("__CARDS__", cards)
            s = sub_required(r'(<p class="empty" id="empty">)',
                             lambda m: section + "\n" + m.group(1),
                             s, "section autres")
            if 'data-filter="autres"' not in s:
                s = sub_required(r'(<p class="count" id="count")',
                                 lambda m: AUTRES_CHIP + m.group(1), s, "chip autres")

    # --- Résumé : compteurs et nombre de thèmes ---
    s = re.sub(r'(Ses )\w+( publications archivées sur Zenodo)',
               lambda m: m.group(1) + word("fr", n) + m.group(2), s, count=1)
    s = re.sub(r'(His )\w+( publications archived on Zenodo)',
               lambda m: m.group(1) + word("en", n) + m.group(2), s, count=1)
    s = re.sub(r'(Le sue )\w+( pubblicazioni archiviate su Zenodo)',
               lambda m: m.group(1) + word("it", n) + m.group(2), s, count=1)
    s = re.sub(r'(Sus )\w+( publicaciones archivadas en Zenodo)',
               lambda m: m.group(1) + word("es", n) + m.group(2), s, count=1)
    s = re.sub(r'(portent sur )\w+( thèmes)',
               lambda m: m.group(1) + word("fr", nthemes) + m.group(2), s, count=1)
    s = re.sub(r'(cover )\w+( themes)',
               lambda m: m.group(1) + word("en", nthemes) + m.group(2), s, count=1)
    s = re.sub(r'(riguardano )\w+( temi)',
               lambda m: m.group(1) + word("it", nthemes) + m.group(2), s, count=1)
    s = re.sub(r'(tratan )\w+( temas)',
               lambda m: m.group(1) + word("es", nthemes) + m.group(2), s, count=1)
    if lo and hi and lo.year != hi.year:
        yr = f"{lo.year}–{hi.year}"
        s = re.sub(r'(archivées sur Zenodo en )\d{4}(?:–\d{4})?',
                   lambda m: m.group(1) + yr, s, count=1)
        s = re.sub(r'(archived on Zenodo in )\d{4}(?:–\d{4})?',
                   lambda m: m.group(1) + yr, s, count=1)
        s = re.sub(r'(archiviate su Zenodo nel )\d{4}(?:–\d{4})?',
                   lambda m: m.group(1) + yr, s, count=1)
        s = re.sub(r'(archivadas en Zenodo en )\d{4}(?:–\d{4})?',
                   lambda m: m.group(1) + yr, s, count=1)

    # --- Liste citable, plus récente d'abord ---
    lis = []
    for p in pubs:
        d = p["_date"]
        when = (f' <time datetime="{d.isoformat()}">({d.isoformat()})</time>'
                if d else "")
        lis.append(f'      <li><span class="t">{esc(p["title"])}</span>{when} — '
                   f'<a href="https://doi.org/{esc(p["doi"])}" target="_blank" '
                   f'rel="noopener">https://doi.org/{esc(p["doi"])}</a></li>')
    s = sub_required(r'(<ol class="citable">\n).*?(  </ol>)',
                     lambda m: m.group(1) + "\n".join(lis) + "\n" + m.group(2),
                     s, "liste citable", re.S)

    # --- Pied de page : date de vérification ---
    fd = footer_date
    s = re.sub(r'(Liste vérifiée via ORCID le )\d+ \w+ \d{4}',
               lambda m: f"{m.group(1)}{fd.day} {MONTHS['fr'][fd.month-1]} {fd.year}",
               s, count=1)
    s = re.sub(r'(List verified via ORCID on )\d+ \w+ \d{4}',
               lambda m: f"{m.group(1)}{fd.day} {MONTHS['en'][fd.month-1]} {fd.year}",
               s, count=1)
    s = re.sub(r'(Elenco verificato tramite ORCID il )\d+ \w+ \d{4}',
               lambda m: f"{m.group(1)}{fd.day} {MONTHS['it'][fd.month-1]} {fd.year}",
               s, count=1)
    s = re.sub(r'(Lista verificada mediante ORCID el )\d+ de \w+ de \d{4}',
               lambda m: f"{m.group(1)}{fd.day} de {MONTHS['es'][fd.month-1]} de {fd.year}",
               s, count=1)

    # --- Descriptions JavaScript (changement de langue) ---
    descs = {
        "fr": desc_fr,
        "en": ("Publications by Rémi Scognamiglio, independent researcher, archived "
               "on Zenodo: collaboration between AI agents, self-referential "
               "recurrent networks (SR-RNN) and an exploratory study of the "
               f"humpback whale. {word('en', n, True)} DOIs, {range_label('en', lo, hi)}."),
        "it": ("Pubblicazioni di Rémi Scognamiglio, ricercatore indipendente, "
               "archiviate su Zenodo: collaborazione tra agenti IA, reti ricorrenti "
               "auto-referenziali (SR-RNN) e studio esplorativo sulla balena "
               f"megattera. {word('it', n, True)} DOI, {range_label('it', lo, hi)}."),
        "es": ("Publicaciones de Rémi Scognamiglio, investigador independiente, "
               "archivadas en Zenodo: colaboración entre agentes de IA, redes "
               "recurrentes autorreferenciales (SR-RNN) y estudio exploratorio sobre "
               f"la ballena jorobada. {word('es', n, True)} DOI, {range_label('es', lo, hi)}."),
    }
    # Remplace chaque desc:'...' / desc:"..." dans l'ordre fr, en, it, es.
    found = list(re.finditer(r"desc:(['\"])(.*?)\1,", s))
    if len(found) != 4:
        raise SystemExit(f"Descriptions JS attendues : 4, trouvées : {len(found)}")
    for lang, m in reversed(list(zip(["fr", "en", "it", "es"], found))):
        quote = '"' if lang == "fr" else "'"
        text = descs[lang].replace(quote, "\\" + quote)
        s = s[:m.start()] + f"desc:{quote}{text}{quote}," + s[m.end():]
    return s


def existing_footer_date(src):
    m = re.search(r'Liste vérifiée via ORCID le (\d+) (\w+) (\d{4})', src)
    if not m:
        return TODAY
    try:
        return datetime.date(int(m.group(3)),
                             MONTHS["fr"].index(m.group(2)) + 1,
                             int(m.group(1)))
    except ValueError:
        return TODAY


def main():
    data = json.loads(PUBS_JSON.read_text(encoding="utf-8"))
    src = INDEX.read_text(encoding="utf-8")

    # Dates déjà connues dans la page (cartes) : filet si ORCID renvoie une
    # date vide pour une publication déjà affichée.
    known_dates = {}
    for m in re.finditer(r'<time datetime="([\d-]+)">.*?<button class="copy" '
                         r'data-doi="([^"]+)"', src, re.S):
        known_dates[m.group(2)] = parse_date(m.group(1))

    present = {(p.get("doi") or "").strip().lower()
               for p in data.get("publications", [])}
    pubs, seen = [], set()
    for p in data.get("publications", []):
        doi = (p.get("doi") or "").strip().lower()
        title = (p.get("title") or "").strip()
        if not doi or not title or doi in seen:
            continue
        if doi in VERSION_DOIS and VERSION_DOIS[doi] in present:
            continue
        seen.add(doi)
        pub = {"title": title, "doi": doi,
               "_date": parse_date(p.get("date")) or known_dates.get(doi)}
        pub["_theme"] = classify(pub)
        pubs.append(pub)
    # Plus récente d'abord ; sans date en dernier, ordre stable.
    pubs.sort(key=lambda p: (p["_date"] is not None, p["_date"] or datetime.date.min),
              reverse=True)
    if not pubs:
        raise SystemExit("Aucune publication dans publications.json : page inchangée.")

    candidate = generate(src, pubs, existing_footer_date(src))
    if candidate == src:
        print(f"index.html déjà à jour ({len(pubs)} publications).")
        return 0
    out = generate(src, pubs, TODAY)
    INDEX.write_text(out, encoding="utf-8")
    home_lastmod = max((p["_date"] for p in pubs if p["_date"]),
                       default=TODAY).isoformat()
    SITEMAP.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        '  <url>\n    <loc>https://remisco.github.io/</loc>\n'
        f'    <lastmod>{home_lastmod}</lastmod>\n'
        '    <changefreq>monthly</changefreq>\n    <priority>1.0</priority>\n  </url>\n'
        '  <url>\n    <loc>https://remisco.github.io/blog/</loc>\n'
        '    <lastmod>2026-12-28</lastmod>\n'
        '    <changefreq>weekly</changefreq>\n    <priority>0.8</priority>\n  </url>\n'
        '  <url>\n    <loc>https://remisco.github.io/blog/drapeaux-persistants-agents-ia/</loc>\n'
        '    <lastmod>2026-12-28</lastmod>\n'
        '    <changefreq>monthly</changefreq>\n    <priority>0.8</priority>\n  </url>\n'
        '</urlset>\n', encoding="utf-8")
    print(f"index.html régénéré : {len(pubs)} publications statiques.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
