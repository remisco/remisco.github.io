#!/usr/bin/env python3
"""Synchronise la liste des publications depuis ORCID (public, sans clé)."""
import json, urllib.request, pathlib

ORCID = "0009-0005-4260-3955"
ROOT = pathlib.Path(__file__).resolve().parent.parent

req = urllib.request.Request(
    f"https://pub.orcid.org/v3.0/{ORCID}/works",
    headers={"Accept": "application/json", "User-Agent": "remisco.github.io sync"},
)
data = json.load(urllib.request.urlopen(req, timeout=30))

def summary_pub(w):
    title = ((w.get("title") or {}).get("title") or {}).get("value", "").strip()
    doi = None
    for ext in (w.get("external-ids") or {}).get("external-id", []):
        if ext.get("external-id-type") == "doi":
            doi = ext.get("external-id-value", "").strip().lower()
    date = w.get("publication-date") or {}
    def part(k):
        v = (date.get(k) or {}).get("value")
        return int(v) if v else None
    y, m, d = part("year"), part("month"), part("day")
    iso = f"{y:04d}-{m or 1:02d}-{d or 1:02d}" if y else ""
    completeness = sum(x is not None for x in (y, m, d))
    return title, doi, iso, completeness

pubs = []
for group in data.get("group", []):
    # Un même travail peut avoir plusieurs résumés ORCID (sources
    # différentes) : le premier n'a pas toujours DOI ni date complète.
    # On retient le résumé le plus complet, et on complète titre/date
    # depuis les autres résumés du même DOI si besoin.
    candidates = [summary_pub(w) for w in group.get("work-summary", [])]
    candidates = [c for c in candidates if c[0] and c[1]]
    if not candidates:
        continue
    title, doi, iso, _ = max(candidates, key=lambda c: (bool(c[2]), c[3]))
    if not iso:
        iso = next((c[2] for c in candidates if c[1] == doi and c[2]), "")
    pubs.append({"title": title, "doi": doi, "date": iso})

# Dédoublonne par DOI, trie du plus récent au plus ancien
seen, uniq = set(), []
for p in sorted(pubs, key=lambda x: x["date"], reverse=True):
    if p["doi"] not in seen:
        seen.add(p["doi"]); uniq.append(p)

(ROOT / "publications.json").write_text(
    json.dumps({"orcid": ORCID, "publications": uniq}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8")

lines = ["# Rémi Scognamiglio — Publications", "",
         "Page personnelle recensant les publications scientifiques de Rémi Scognamiglio déposées sur Zenodo, avec leurs DOI.", "",
         "- Site : https://remisco.github.io/",
         f"- ORCID : https://orcid.org/{ORCID}", "", "Publications (DOI) :", ""]
lines += [f"- {p['date']} — {p['title']} — https://doi.org/{p['doi']}" for p in uniq]
(ROOT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

lines = ["# Rémi Scognamiglio — Publications", "",
         "> Rémi Scognamiglio is an independent researcher (ORCID 0009-0005-4260-3955) working on AI agents, neural plasticity and multi-agent collaboration. This page lists his scientific publications deposited on Zenodo, each with its DOI.", "",
         f"ORCID: https://orcid.org/{ORCID}", "", "## Publications", ""]
lines += [f"- [{p['title']}](https://doi.org/{p['doi']}) — {p['date']}" for p in uniq]
(ROOT / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

print(f"{len(uniq)} publications synchronisées")

# Régénère la page statique (compteurs, cartes, DOI, métadonnées moteurs)
# pour qu'elle suive publications.json sans JavaScript.
import subprocess, sys
subprocess.run([sys.executable, str(ROOT / "scripts" / "regenerate_index.py")],
               check=True)

# Dans GitHub Actions, le workflow ne committe que publications.json,
# README.md et llms.txt : on committe donc ici l'ensemble, index.html et
# sitemap.xml inclus. Hors Actions (exécution locale), aucun commit.
import os
if os.environ.get("GITHUB_ACTIONS") == "true":
    def git(*args):
        return subprocess.run(["git", "-C", str(ROOT), *args],
                              check=True, capture_output=True, text=True)
    git("add", "--", "publications.json", "README.md", "llms.txt",
        "index.html", "sitemap.xml", "blog")
    if subprocess.run(["git", "-C", str(ROOT), "diff", "--cached", "--quiet"]).returncode:
        git("config", "user.name", "github-actions[bot]")
        git("config", "user.email",
            "41898282+github-actions[bot]@users.noreply.github.com")
        git("commit", "-m", "Sync ORCID publications")
        git("push")
        print("Changements committés et poussés.")
    else:
        print("Aucun changement à committer.")
