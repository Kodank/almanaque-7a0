#!/usr/bin/env python3
"""Busca o pé preferido na Wikipédia, pela API oficial.

Não acessa o 7a0, Transfermarkt, FBref nem EA. Grava scripts/pe-preferido.csv
e um cache local em /tmp/wiki-pe-cache. Pode retomar de onde parou.

  python3 scripts/buscar_pe_wikipedia.py
"""
from __future__ import annotations

import csv
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "scripts" / "pe-preferido.csv"
CACHE = Path("/tmp/wiki-pe-cache")
UA = "Almanaque7a0/1.0 (https://github.com/Kodank/almanaque-7a0; pesquisa de pe preferido)"
LANGS = ["pt", "en", "es", "de", "it", "fr", "nl"]
DELAY = 0.15

FOOT_FIELDS = {
    "pt": ["pé", "pe"],
    "en": ["foot", "feet", "preferred foot"],
    "es": ["pie", "pierna"],
    "de": ["fuß", "fuss", "spielbein"],
    "it": ["piede"],
    "fr": ["pied"],
    "nl": ["voet", "been"],
}
FOOT_VALUE = {
    "destro": "destro",
    "direito": "destro",
    "direita": "destro",
    "right": "destro",
    "right-footed": "destro",
    "diestro": "destro",
    "derecho": "destro",
    "rechts": "destro",
    "rechtsfuß": "destro",
    "droit": "destro",
    "canhoto": "canhoto",
    "esquerdo": "canhoto",
    "esquerda": "canhoto",
    "left": "canhoto",
    "left-footed": "canhoto",
    "zurdo": "canhoto",
    "izquierdo": "canhoto",
    "mancino": "canhoto",
    "sinistro": "canhoto",
    "gauche": "canhoto",
    "links": "canhoto",
    "ambos": "ambos",
    "ambidestro": "ambos",
    "ambidextro": "ambos",
    "ambidextrous": "ambos",
    "both": "ambos",
    "ambidiestro": "ambos",
    "beidfüßig": "ambos",
    "beidfuessig": "ambos",
    "ambidextre": "ambos",
    "tweebenig": "ambos",
}
POS_WORDS = {
    "ZAG": ["zagueiro", "zaga", "defender", "centre-back", "center-back", "central", "defensa", "zaguero", "verteidiger", "abwehr", "difensore", "défenseur", "defenseur", "verdediger"],
    "PD": ["ponta", "ponta-direita", "extremo", "winger", "ala", "ailier", "flügel", "flugel", "vleugel"],
    "PE": ["ponta", "ponta-esquerda", "extremo", "winger", "ala", "ailier", "flügel", "flugel", "vleugel"],
}
DISAMBIG = ["desambiguação", "desambiguacao", "disambiguation", "desambiguación", "begriffsklärung", "disambigua", "doorverwijspagina"]


def norm(value: str) -> str:
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def load_json_js(path: Path, pattern: str) -> dict:
    text = path.read_text(encoding="utf-8")
    match = re.search(pattern, text, re.S)
    if not match:
        raise SystemExit(f"não li {path}")
    return json.loads(match.group(1))


def api(lang: str, params: dict) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    query = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    url = f"https://{lang}.wikipedia.org/w/api.php?{query}"
    cache_file = CACHE / (lang + "-" + str(abs(hash(url))) + ".json")
    # hash() muda entre processos; use o próprio url codificado.
    cache_file = CACHE / (lang + "-" + re.sub(r"[^a-zA-Z0-9]+", "_", url)[-180:] + ".json")
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cache_file.write_text(json.dumps(data), encoding="utf-8")
            time.sleep(DELAY)
            return data
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return {}


def wiki_url(lang: str, title: str) -> str:
    return f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))


def extract_foot(lang: str, wikitext: str) -> str | None:
    text = wikitext or ""
    low = text.lower()
    if low.startswith("#redirect") or low.startswith("#redirecion"):
        return None
    if not re.search(r"\{\{\s*(info/futebol|info/treinador|infobox football|ficha de futebolista|infobox futebolista)", low):
        return None
    for field in FOOT_FIELDS[lang]:
        match = re.search(r"\|\s*" + re.escape(field) + r"\s*=\s*([^\n|}{]+)", text, re.I)
        if not match:
            continue
        raw = norm(match.group(1))
        for token, foot in FOOT_VALUE.items():
            if re.search(r"\b" + re.escape(norm(token)) + r"\b", raw):
                return foot
    return None


def title_ok(player: dict, title: str) -> bool:
    want = norm(player["nome"])
    got = norm(title)
    if not want or not got:
        return False
    if got == want or got.startswith(want + " "):
        return True
    parts = want.split()
    got_parts = got.split()
    if len(parts) >= 2 and all(part in got_parts for part in parts):
        return True
    # Nome de uma palavra pode estar num título maior, como Lionel Messi.
    # A página ainda precisa citar clube, época e posição.
    if len(parts) == 1 and parts[0] in got_parts:
        return True
    return False


def birth_year(wikitext: str) -> int | None:
    match = re.search(r"(?:nascimento|birth_date|fecha de nacimiento|geburtsdatum|nascita|naissance|geboortedatum)[^\n]{0,80}?((?:18|19|20)\d{2})", wikitext or "", re.I)
    if not match:
        match = re.search(r"\{\{\s*(?:dni|birth date and age|birth date|fecha de nacimiento|date de naissance)[^}]*?((?:18|19|20)\d{2})", wikitext or "", re.I)
    if not match:
        return None
    year = int(match.group(1))
    if 1850 <= year <= 2015:
        return year
    return None


def page_ok(player: dict, wikitext: str, title: str) -> bool:
    blob = norm(title + " " + wikitext)
    if any(mark in norm(title) for mark in DISAMBIG):
        return False
    if norm(title).startswith(("lista ", "list of ", "anexo ", "liste ")):
        return False
    if not re.search(r"\{\{\s*(info/futebol|info/treinador|infobox football|ficha de futebolista|infobox futebolista)", (wikitext or "").lower()):
        return False
    if not title_ok(player, title):
        return False
    place_hit = any(norm(place) and norm(place) in blob for place in player["lugares"])
    if not place_hit:
        return False
    years = set(range(player["ymin"] - 1, player["ymax"] + 2))
    year_hit = any(str(year) in wikitext for year in years)
    if not year_hit:
        return False
    words = []
    for pos in player["pos"]:
        words.extend(POS_WORDS.get(pos, []))
    if words and not any(norm(word) in blob for word in words):
        return False
    born = birth_year(wikitext)
    if born and not (born + 15 <= player["ymax"] and player["ymin"] <= born + 45):
        return False
    return True


def search_player(player: dict) -> dict | None:
    found = []
    query = player["nome"]
    if player["lugares"]:
        query += " " + player["lugares"][0]
    query += " futebol"
    for lang in LANGS:
        data = api(lang, {"action": "query", "list": "search", "srsearch": query, "srlimit": 4})
        hits = ((data.get("query") or {}).get("search") or [])[:3]
        lang_hits = []
        for hit in hits:
            title = hit.get("title") or ""
            if any(mark in norm(title) for mark in DISAMBIG):
                continue
            if not title_ok(player, title):
                continue
            parsed = api(lang, {"action": "parse", "page": title, "prop": "wikitext", "redirects": 1})
            wikitext = ((parsed.get("parse") or {}).get("wikitext") or "")
            if isinstance(wikitext, dict):
                wikitext = wikitext.get("*") or ""
            resolved = (parsed.get("parse") or {}).get("title") or title
            if not page_ok(player, wikitext, resolved):
                continue
            foot = extract_foot(lang, wikitext)
            if not foot:
                continue
            lang_hits.append({
                "pe": foot,
                "lingua": lang,
                "url": wiki_url(lang, resolved),
                "title": resolved,
            })
        titles = {item["title"] for item in lang_hits}
        if len(titles) > 1:
            started = [item for item in lang_hits if norm(item["title"]).startswith(norm(player["nome"]))]
            if len({item["title"] for item in started}) == 1:
                lang_hits = started
            else:
                continue
        if lang_hits:
            found.append(lang_hits[0])
        if found and found[0]["lingua"] == "pt":
            break
        if lang == "pt" and found:
            break
    if not found:
        return None
    chosen = next((item for item in found if item["lingua"] == "pt"), found[0])
    diverged = sorted({item["pe"] for item in found})
    chosen["divergencia"] = ""
    if len(diverged) > 1:
        chosen["divergencia"] = "; ".join(f"{item['lingua']}={item['pe']}" for item in found)
    return chosen


def load_done() -> set[str]:
    if not CSV_PATH.exists():
        return set()
    with CSV_PATH.open(encoding="utf-8", newline="") as handle:
        return {row["id"] for row in csv.DictReader(handle)}


def main() -> int:
    data = {
        "copa": load_json_js(ROOT / "explorer" / "data.js", r"window\.S70\s*=\s*(\{.*\})\s*;?\s*$"),
    }
    names = {
        "copa": {team["c"]: team.get("pt") or team["c"] for team in data["copa"]["teams"]},
    }
    for comp in ["brasileirao", "libertadores", "champions-league", "premier-league", "la-liga", "bundesliga", "liga-argentina"]:
        data[comp] = load_json_js(
            ROOT / "explorer" / "data" / f"{comp}.js",
            r'window\.S70C\["%s"\]\s*=\s*(\{.*\})\s*;?\s*$' % comp,
        )
        names[comp] = {team["c"]: team.get("pt") or team["c"] for team in data[comp]["teams"]}

    overlay = {}
    pe_path = ROOT / "explorer" / "data" / "pe.js"
    if pe_path.exists():
        overlay = json.loads(pe_path.read_text(encoding="utf-8")[len("window.S70P=") : -2])

    import importlib.util
    spec = importlib.util.spec_from_file_location("aplicar_pe", ROOT / "scripts" / "aplicar_pe.py")
    aplicar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aplicar)
    splitter = aplicar.split_module()

    groups = json.loads((ROOT / "explorer" / "data" / "jogadores.js").read_text(encoding="utf-8")[len("window.S70J=") : -2])
    # pessoa = grupo de identidade, ou a própria ficha quando não há ligação
    people: dict[str, dict] = {}
    pub_of = {}
    for group in groups:
        root = group[1]
        for item in group[1:]:
            pub_of[item] = root

    code = {"copa": "c", "brasileirao": "b", "libertadores": "l", "champions-league": "h", "premier-league": "p", "la-liga": "e", "bundesliga": "d", "liga-argentina": "a"}
    by_comp_id = defaultdict(list)
    for comp, src in data.items():
        for player in src["players"]:
            by_comp_id[(comp, player["i"])].append(player)
    split_years = {}
    for (comp, ident), rows in by_comp_id.items():
        clusters = splitter.split_appearances(rows)
        if len(clusters) > 1:
            split_years[(code[comp], ident)] = sorted(min(item["y"] for item in cluster) for cluster in clusters)

    def pub_for(comp: str, player: dict) -> str:
        ident = player["i"]
        years = split_years.get((code[comp], ident), [])
        if not years:
            return code[comp] + ":" + ident
        chosen = years[0]
        for year in years:
            if player["y"] >= year:
                chosen = year
        return f"{code[comp]}:{ident}@{chosen}"

    for comp, src in data.items():
        for player in src["players"]:
            if player.get("f"):
                continue
            if not (set(player.get("p") or []) & {"ZAG", "PD", "PE"}):
                continue
            key = "|".join([comp, player["i"], str(player["y"]), player["t"]])
            if key in overlay:
                continue
            pub = pub_for(comp, player)
            person_id = pub_of.get(pub) or pub
            person = people.setdefault(person_id, {
                "id": person_id,
                "nome": player["n"],
                "ymin": player["y"],
                "ymax": player["y"],
                "lugares": set(),
                "pos": set(),
                "chaves": [],
            })
            if len(player["n"]) > len(person["nome"]):
                person["nome"] = player["n"]
            person["ymin"] = min(person["ymin"], player["y"])
            person["ymax"] = max(person["ymax"], player["y"])
            person["lugares"].add(names[comp].get(player["t"], player["t"]))
            person["pos"].update(set(player.get("p") or []) & {"ZAG", "PD", "PE"})
            person["chaves"].append(key)

    done = load_done()
    new_file = not CSV_PATH.exists()
    handle = CSV_PATH.open("a", encoding="utf-8", newline="")
    writer = csv.DictWriter(handle, fieldnames=["id", "pe", "fonte", "lingua", "url", "chaves", "divergencia", "nome"])
    if new_file:
        writer.writeheader()

    pending = [person for person in people.values() if person["id"] not in done]
    print(f"faltam {len(pending)} jogadores", flush=True)
    found = 0
    for index, person in enumerate(pending, 1):
        person["lugares"] = sorted(person["lugares"])
        person["pos"] = sorted(person["pos"])
        hit = search_player(person)
        if hit:
            writer.writerow({
                "id": person["id"],
                "pe": hit["pe"],
                "fonte": "wikipedia",
                "lingua": hit["lingua"],
                "url": hit["url"],
                "chaves": ";".join(person["chaves"]),
                "divergencia": hit.get("divergencia") or "",
                "nome": person["nome"],
            })
            handle.flush()
            found += 1
        else:
            writer.writerow({
                "id": person["id"],
                "pe": "",
                "fonte": "wikipedia",
                "lingua": "",
                "url": "",
                "chaves": ";".join(person["chaves"]),
                "divergencia": "",
                "nome": person["nome"],
            })
            handle.flush()
        if index % 25 == 0:
            print(f"{index}/{len(pending)} achados {found}", flush=True)
    handle.close()
    print(f"fim: {found} com pé nesta rodada", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
