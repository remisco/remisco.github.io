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

pubs = []
for group in data.get("group", []):
    summaries = group.get("work-summary", [])
    if not summaries:
        continue
    w = summaries[0]
    title = ((w.get("title") or {}).get("title") or {}).get("value", "").strip()
    doi = None
    for ext in (w.get("external-ids") or {}).get("external-id", []):
        if ext.get("external-id-type") == "doi":
            doi = ext.get("external-id-value", "").strip().lower()
    if not title or not doi:
        continue
    date = w.get("publication-date") or {}
    def part(k):
        v = (date.get(k) or {}).get("value")
        return int(v) if v else None
    y, m, d = part("year"), part("month"), part("day")
    iso = f"{y:04d}-{m or 1:02d}-{d or 1:02d}" if y else ""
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
