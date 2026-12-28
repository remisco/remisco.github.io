#!/usr/bin/env python3
"""Génère le blog trilingue (fr défaut, en, es) depuis publications.json.

Chaque travail distinct synchronisé depuis ORCID obtient un article dans
chaque langue. Le contenu rédigé vit dans blog_content.json (clé = DOI).
Un travail nouveau sans contenu rédigé reçoit une page fidèle aux
métadonnées synchronisées (titre, date, DOI), marquée « à enrichir » :
aucun résumé n'est inventé. Idempotent : un fichier inchangé n'est pas
réécrit. Écrit aussi sitemap.xml (accueil + blog + articles, hreflang).
"""
import html
import json
import pathlib
import re
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://remisco.github.io"
LANGS = ["fr", "en", "es"]
# DOI de version doublonnant un DOI toutes versions déjà présent.
VERSION_DOIS = {"10.5281/zenodo.25334619": "10.5281/zenodo.25334618"}


# Étiquettes de sujet : slug -> libellés fr/en/es. Reliées entre articles.
TAGS = {
 "agents-ia": {"fr": "Agents IA", "en": "AI agents", "es": "Agentes de IA"},
 "collaboration-multi-agents": {"fr": "Collaboration multi-agents", "en": "Multi-agent collaboration", "es": "Colaboración multiagente"},
 "provenance-tracabilite": {"fr": "Provenance et traçabilité", "en": "Provenance and traceability", "es": "Procedencia y trazabilidad"},
 "cfp": {"fr": "CFP", "en": "CFP", "es": "CFP"},
 "sr-rnn": {"fr": "SR-RNN", "en": "SR-RNN", "es": "SR-RNN"},
 "resilience-lesion": {"fr": "Résilience et lésion", "en": "Resilience and lesion", "es": "Resiliencia y lesión"},
 "homeostasie": {"fr": "Homéostasie", "en": "Homeostasis", "es": "Homeostasis"},
 "conscience-fonctionnelle": {"fr": "Conscience fonctionnelle", "en": "Functional consciousness", "es": "Conciencia funcional"},
 "auto-amelioration": {"fr": "Auto-amélioration", "en": "Self-improvement", "es": "Automejora"},
 "bioacoustique": {"fr": "Bioacoustique", "en": "Bioacoustics", "es": "Bioacústica"},
 "fractal": {"fr": "Fractal", "en": "Fractal", "es": "Fractal"},
 "preprint": {"fr": "Preprint", "en": "Preprint", "es": "Preprint"},
}
ARTICLE_TAGS = {
 "10.5281/zenodo.25640440": ["agents-ia", "collaboration-multi-agents", "provenance-tracabilite"],
 "10.5281/zenodo.25334618": ["agents-ia", "collaboration-multi-agents", "provenance-tracabilite"],
 "10.5281/zenodo.25184029": ["agents-ia", "collaboration-multi-agents", "provenance-tracabilite"],
 "10.5281/zenodo.25166446": ["agents-ia", "collaboration-multi-agents", "provenance-tracabilite"],
 "10.5281/zenodo.24664148": ["agents-ia", "auto-amelioration"],
 "10.5281/zenodo.24355442": ["bioacoustique", "fractal"],
 "10.5281/zenodo.20173427": ["sr-rnn", "homeostasie", "fractal"],
 "10.5281/zenodo.20129339": ["sr-rnn", "resilience-lesion", "fractal"],
 "10.5281/zenodo.19980200": ["cfp", "sr-rnn", "conscience-fonctionnelle", "resilience-lesion"],
 "10.5281/zenodo.19959143": ["cfp", "resilience-lesion", "agents-ia"],
 "10.5281/zenodo.19951545": ["cfp", "homeostasie", "resilience-lesion", "fractal"],
 "10.5281/zenodo.19871562": ["cfp", "conscience-fonctionnelle", "agents-ia"],
}
def tags_for(pub, content):
    tags = content.get("tags") or ARTICLE_TAGS.get(pub["doi"])
    if tags:
        return [t for t in tags if t in TAGS]
    # Nouveau travail sans étiquettes rédigées : déduction prudente du titre.
    title = pub["title"].lower()
    out = []
    for needle, tag in [("agent", "agents-ia"), ("cfp", "cfp"),
                        ("sr-rnn", "sr-rnn"), ("lesion", "resilience-lesion"),
                        ("homeostat", "homeostasie"), ("fractal", "fractal"),
                        ("conscious", "conscience-fonctionnelle")]:
        if needle in title and tag not in out:
            out.append(tag)
    return out or ["preprint"]

UI = {
    "fr": {"blog": "Blog", "pubs": "Publications", "back": "← Blog",
           "intro": "Chaque travail expliqué en mots simples : le sujet, ce qui est prouvé, ce qui ne l'est pas, et le DOI pour citer le texte complet. Les preprints sont des dépôts publics non relus par les pairs.",
           "original": "Titre original", "full": "Le texte complet",
           "preprint": "Preprint déposé sur Zenodo, non relu par les pairs.",
           "todo": "Article à enrichir : résumé rédigé en préparation. En attendant, cette page reprend fidèlement les métadonnées synchronisées depuis ORCID (titre, date, DOI), sans résumé inventé.",
           "todo_summary": "Nouvelle publication synchronisée depuis ORCID. Résumé rédigé à venir ; voir le texte complet via le DOI.",
           "author": "Rémi Scognamiglio", "tags": "Sujets", "related": "Articles liés", "tag_intro": "Articles du blog sur ce sujet."},
    "en": {"blog": "Blog", "pubs": "Publications", "back": "← Blog",
           "intro": "Each work explained in plain words: the subject, what is proven, what is not, and the DOI to cite the full text. Preprints are public deposits that have not been peer reviewed.",
           "original": "Original title", "full": "The full text",
           "preprint": "Preprint deposited on Zenodo, not peer reviewed.",
           "todo": "Article to be enriched: a written summary is in preparation. Meanwhile, this page faithfully reproduces the metadata synced from ORCID (title, date, DOI), with no invented summary.",
           "todo_summary": "New publication synced from ORCID. Written summary to come; see the full text via the DOI.",
           "author": "Rémi Scognamiglio", "tags": "Topics", "related": "Related articles", "tag_intro": "Blog articles on this topic."},
    "es": {"blog": "Blog", "pubs": "Publicaciones", "back": "← Blog",
           "intro": "Cada trabajo explicado en palabras sencillas: el tema, lo que está probado, lo que no, y el DOI para citar el texto completo. Los preprints son depósitos públicos sin revisión por pares.",
           "original": "Título original", "full": "El texto completo",
           "preprint": "Preprint depositado en Zenodo, sin revisión por pares.",
           "todo": "Artículo por enriquecer: se está preparando un resumen redactado. Mientras tanto, esta página reproduce fielmente los metadatos sincronizados desde ORCID (título, fecha, DOI), sin resumen inventado.",
           "todo_summary": "Nueva publicación sincronizada desde ORCID. Resumen redactado próximamente; véase el texto completo mediante el DOI.",
           "author": "Rémi Scognamiglio", "tags": "Temas", "related": "Artículos relacionados", "tag_intro": "Artículos del blog sobre este tema."},
}

CSS = ("body{font-family:system-ui,-apple-system,sans-serif;max-width:760px;"
       "margin:40px auto;padding:0 20px;line-height:1.7;background:#fbfcfd;"
       "color:#16202e;color-scheme:light}"
       "a{color:#1d5fae}time,.muted{color:#5a6a7a}"
       "nav.langs a{margin-right:10px}nav.langs a[aria-current]{font-weight:700;"
       "text-decoration:none;color:#16202e}"
       "article{border-top:1px solid #dde5ec;padding:18px 0}"
       ".tags a{display:inline-block;background:#e8f0f8;border:1px solid #c4d6e8;border-radius:999px;padding:2px 12px;margin:2px 4px 2px 0;text-decoration:none;font-size:.92em}"
       ".todo{background:#fff8e6;border:1px solid #e8d9a8;border-radius:8px;"
       "padding:12px 16px}")


def esc(s):
    return html.escape(s or "", quote=True)


def slugify(title, doi):
    s = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.lower()).strip("-")
    words = s.split("-")[:8]
    slug = "-".join(w for w in words if w) or "publication"
    return f"{slug}-{doi.rsplit('.', 1)[-1][-6:]}"


def prefix(lang):
    return "" if lang == "fr" else f"{lang}/"


def article_url(lang, slug):
    return f"{BASE}/blog/{prefix(lang)}{slug}/"


def blog_url(lang):
    return f"{BASE}/blog/{prefix(lang)}"



def tag_url(lang, tag):
    return f"{BASE}/blog/{prefix(lang)}tags/{tag}/"

def tags_html(pub, content, lang):
    tags = tags_for(pub, content)
    if not tags:
        return ""
    links = "".join(
        f'<a href="{tag_url(lang, t)}" rel="tag">{esc(TAGS[t][lang])}</a>'
        for t in tags)
    return f'<p class="tags" aria-label="{esc(UI[lang]["tags"])}">{links}</p>'

def tag_cloud(entries, lang):
    used = []
    for pub, content in entries:
        for t in tags_for(pub, content):
            if t not in used:
                used.append(t)
    links = "".join(
        f'<a href="{tag_url(lang, t)}" rel="tag">{esc(TAGS[t][lang])}</a>'
        for t in used)
    return (f'<nav class="tags" aria-label="{esc(UI[lang]["tags"])}">'
            f'<strong>{esc(UI[lang]["tags"])}</strong> : {links}</nav>')

def hreflang_links(url_for):
    out = [f'<link rel="alternate" hreflang="{l}" href="{url_for(l)}">'
           for l in LANGS]
    out.append(f'<link rel="alternate" hreflang="x-default" href="{url_for("fr")}">')
    return "".join(out)


def lang_nav(lang, url_for):
    labels = {"fr": "Français", "en": "English", "es": "Español"}
    links = []
    for l in LANGS:
        cur = ' aria-current="true"' if l == lang else ""
        links.append(f'<a href="{url_for(l)}" hreflang="{l}"{cur}>{labels[l]}</a>')
    return '<nav class="langs" aria-label="Language">' + "".join(links) + "</nav>"


def write_if_changed(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def distinct_pubs(data):
    present = {(p.get("doi") or "").strip().lower()
               for p in data.get("publications", [])}
    pubs, seen_doi, seen_title = [], set(), set()
    for p in data.get("publications", []):
        doi = (p.get("doi") or "").strip().lower()
        title = (p.get("title") or "").strip()
        if not doi or not title or doi in seen_doi:
            continue
        if doi in VERSION_DOIS and VERSION_DOIS[doi] in present:
            continue
        key = re.sub(r"\W+", " ", title.lower()).strip()
        if key in seen_title:
            continue
        seen_doi.add(doi); seen_title.add(key)
        pubs.append({"title": title, "doi": doi,
                     "date": (p.get("date") or "").strip()})
    pubs.sort(key=lambda p: p["date"], reverse=True)
    return pubs


def article_page(pub, content, lang, entries=()):
    ui = UI[lang]
    slug = content["slug"]
    loc = content.get(lang) or {}
    title = loc.get("title") or pub["title"]
    summary = loc.get("summary") or ui["todo_summary"]
    paras = loc.get("paragraphs") or []
    url = article_url(lang, slug)
    ld = {"@context": "https://schema.org", "@type": "Article",
          "headline": title, "datePublished": pub["date"] or None,
          "inLanguage": lang, "url": url, "keywords": [TAGS[t][lang] for t in tags_for(pub, content)],
          "author": {"@type": "Person", "name": "Rémi Scognamiglio",
                     "@id": "https://orcid.org/0009-0005-4260-3955",
                     "sameAs": ["https://orcid.org/0009-0005-4260-3955",
                                "https://github.com/remisco"]},
          "about": {"@type": "ScholarlyArticle", "name": pub["title"],
                    "identifier": {"@type": "PropertyValue",
                                   "propertyID": "DOI", "value": pub["doi"]},
                    "url": f"https://doi.org/{pub['doi']}"}}
    body = [f"<p>{esc(summary)}</p>"]
    if paras:
        body += [f"<p>{esc(p)}</p>" for p in paras]
    else:
        body.append(f'<p class="todo">{esc(ui["todo"])}</p>')

    my_tags = set(tags_for(pub, content))
    related = [(q, c) for q, c in entries
               if q["doi"] != pub["doi"] and my_tags & set(tags_for(q, c))][:3]
    related_html = ""
    if related:
        items = "".join(
            f'<li><a href="{article_url(lang, c["slug"])}">'
            f'{esc((c.get(lang) or {}).get("title") or q["title"])}</a></li>'
            for q, c in related)
        related_html = f"<h2>{ui['related']}</h2><ul>{items}</ul>"
    date_html = (f'<time datetime="{esc(pub["date"])}">{esc(pub["date"])}</time>'
                 if pub["date"] else "")
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>{esc(title)} — Rémi Scognamiglio</title>
<meta name="description" content="{esc(summary[:300])}">
<meta name="author" content="Rémi Scognamiglio">
<meta name="keywords" content="{esc(", ".join(TAGS[t][lang] for t in tags_for(pub, content)))}">
<link rel="canonical" href="{url}">{hreflang_links(lambda l: article_url(l, slug))}
<meta property="og:type" content="article"><meta property="og:url" content="{url}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(summary[:300])}">
<meta property="og:image" content="https://github.com/remisco.png">
<meta name="twitter:card" content="summary"><meta name="robots" content="index, follow">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>{CSS}</style></head><body>
<p><a href="{blog_url(lang)}">{ui['back']}</a> · <a href="{BASE}/">{ui['pubs']}</a></p>
{lang_nav(lang, lambda l: article_url(l, slug))}
<article>{date_html}<h1>{esc(title)}</h1>
{tags_html(pub, content, lang)}{''.join(body)}{related_html}
<h2>{ui['full']}</h2>
<p><em>{esc(pub['title'])}</em></p>
<p>{ui['preprint']}<br>DOI : <a href="https://doi.org/{esc(pub['doi'])}">https://doi.org/{esc(pub['doi'])}</a><br>
ORCID : <a href="https://orcid.org/0009-0005-4260-3955">0009-0005-4260-3955</a></p>
</article></body></html>
"""


def blog_index(entries, lang):
    ui = UI[lang]
    items = []
    for pub, content in entries:
        loc = content.get(lang) or {}
        title = loc.get("title") or pub["title"]
        summary = loc.get("summary") or ui["todo_summary"]
        items.append(
            f'<article><time datetime="{esc(pub["date"])}">{esc(pub["date"])}</time>'
            f'<h2><a href="{article_url(lang, content["slug"])}">{esc(title)}</a></h2>'
            f"<p>{esc(summary)}</p>{tags_html(pub, content, lang)}</article>")
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>{ui['blog']} — Rémi Scognamiglio</title>
<meta name="description" content="{esc(ui['intro'][:300])}">
<link rel="canonical" href="{blog_url(lang)}">{hreflang_links(blog_url)}
<meta property="og:type" content="website"><meta property="og:url" content="{blog_url(lang)}">
<meta property="og:title" content="{ui['blog']} — Rémi Scognamiglio">
<meta property="og:description" content="{esc(ui['intro'][:300])}">
<meta property="og:image" content="https://github.com/remisco.png">
<meta name="twitter:card" content="summary"><meta name="robots" content="index, follow">
<style>{CSS}</style></head><body>
<p><a href="{BASE}/">← {ui['pubs']}</a></p>
{lang_nav(lang, blog_url)}
<h1>{ui['blog']}</h1><p>{esc(ui['intro'])}</p>{tag_cloud(entries, lang)}
{''.join(items)}
</body></html>
"""



def tag_page(tag, entries, lang):
    ui = UI[lang]
    label = TAGS[tag][lang]
    items = []
    for pub, content in entries:
        if tag not in tags_for(pub, content):
            continue
        loc = content.get(lang) or {}
        title = loc.get("title") or pub["title"]
        summary = loc.get("summary") or ui["todo_summary"]
        items.append(
            f'<article><time datetime="{esc(pub["date"])}">{esc(pub["date"])}</time>'
            f'<h2><a href="{article_url(lang, content["slug"])}">{esc(title)}</a></h2>'
            f"<p>{esc(summary)}</p>{tags_html(pub, content, lang)}</article>")
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>{esc(label)} — {ui['blog']} — Rémi Scognamiglio</title>
<meta name="description" content="{esc(ui['tag_intro'])} {esc(label)}">
<meta name="keywords" content="{esc(label)}">
<link rel="canonical" href="{tag_url(lang, tag)}">{hreflang_links(lambda l: tag_url(l, tag))}
<meta property="og:type" content="website"><meta property="og:url" content="{tag_url(lang, tag)}">
<meta property="og:title" content="{esc(label)} — {ui['blog']}">
<meta name="robots" content="index, follow">
<style>{CSS}</style></head><body>
<p><a href="{blog_url(lang)}">{ui['back']}</a> · <a href="{BASE}/">{ui['pubs']}</a></p>
{lang_nav(lang, lambda l: tag_url(l, tag))}
<h1>{esc(label)}</h1><p>{esc(ui['tag_intro'])}</p>
{tag_cloud(entries, lang)}
{''.join(items)}
</body></html>
"""

def sitemap(entries):
    urls = [(f"{BASE}/", None, "1.0")]
    for lang in LANGS:
        urls.append((blog_url(lang), blog_url, "0.8"))
    for pub, content in entries:
        slug = content["slug"]
        for lang in LANGS:
            urls.append((article_url(lang, slug),
                         lambda l, s=slug: article_url(l, s), "0.8"))
    used_tags = []
    for pub, content in entries:
        for t in tags_for(pub, content):
            if t not in used_tags:
                used_tags.append(t)
    for tag in used_tags:
        for lang in LANGS:
            urls.append((tag_url(lang, tag),
                         lambda l, t=tag: tag_url(l, t), "0.6"))
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    lastmod = max((p["date"] for p, _ in entries if p["date"]), default="")
    for loc, alt_for, prio in urls:
        out.append("  <url>")
        out.append(f"    <loc>{loc}</loc>")
        if alt_for:
            for l in LANGS:
                out.append(f'    <xhtml:link rel="alternate" hreflang="{l}" '
                           f'href="{alt_for(l)}"/>')
            out.append(f'    <xhtml:link rel="alternate" hreflang="x-default" '
                       f'href="{alt_for("fr")}"/>')
        if lastmod:
            out.append(f"    <lastmod>{lastmod}</lastmod>")
        out.append(f"    <priority>{prio}</priority>")
        out.append("  </url>")
    out.append("</urlset>")
    return "\n".join(out) + "\n"


def main(root=ROOT):
    data = json.loads((root / "publications.json").read_text(encoding="utf-8"))
    content_path = root / "scripts" / "blog_content.json"
    curated = {}
    if content_path.exists():
        curated = json.loads(content_path.read_text(encoding="utf-8"))
    entries = []
    for pub in distinct_pubs(data):
        content = dict(curated.get(pub["doi"]) or {})
        content.setdefault("slug", slugify(pub["title"], pub["doi"]))
        entries.append((pub, content))
    changed = 0
    for lang in LANGS:
        changed += write_if_changed(
            root / "blog" / prefix(lang) / "index.html",
            blog_index(entries, lang))
        for pub, content in entries:
            changed += write_if_changed(
                root / "blog" / prefix(lang) / content["slug"] / "index.html",
                article_page(pub, content, lang, entries))
    used_tags = []
    for pub, content in entries:
        for t in tags_for(pub, content):
            if t not in used_tags:
                used_tags.append(t)
    for lang in LANGS:
        for tag in used_tags:
            changed += write_if_changed(
                root / "blog" / prefix(lang) / "tags" / tag / "index.html",
                tag_page(tag, entries, lang))
    changed += write_if_changed(root / "sitemap.xml", sitemap(entries))
    print(f"blog : {len(entries)} articles x {len(LANGS)} langues, "
          f"{changed} fichier(s) mis à jour.")
    return entries


if __name__ == "__main__":
    main()
