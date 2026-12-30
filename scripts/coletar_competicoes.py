#!/usr/bin/env python3
"""Coleta elencos públicos das competições de clubes do 7a0.com.br.

Uso:
  python3 scripts/coletar_competicoes.py
  python3 scripts/coletar_competicoes.py --competicao brasileirao
  python3 scripts/coletar_competicoes.py --sem-cache

O site às vezes responde 403 do Cloudflare para clientes simples. O script
usa um navegador personificado (curl_cffi, perfil Safari), pede as páginas
em português, espera entre um pedido e outro e tenta de novo quando falha.

As páginas públicas de elenco de clube mostram posição, camisa e lenda, mas
não a nota de cada jogador. O script grava a média do time e a nota do
destaque, e deixa a nota individual vazia quando ela não está na página.

Dependência:
  pip install curl_cffi
"""
from __future__ import annotations

import argparse
import hashlib
import html as html_lib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

try:
    from curl_cffi import requests
except ImportError:
    sys.stderr.write("Instale a dependência: pip install curl_cffi\n")
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(__file__).resolve().parent / ".cache-7a0"
OUT = ROOT / "explorer" / "data"
BASE = "https://7a0.com.br"

COMPETICOES = [
    {
        "id": "champions-league",
        "nome": "Champions League",
        "url": BASE + "/competicoes/champions-league",
        "elencos_site": 275,
    },
    {
        "id": "brasileirao",
        "nome": "Brasileirão",
        "url": BASE + "/competicoes/brasileirao",
        "elencos_site": 287,
    },
    {
        "id": "liga-argentina",
        "nome": "Campeonato Argentino",
        "url": BASE + "/competicoes/liga-argentina",
        "elencos_site": 339,
    },
    {
        "id": "bundesliga",
        "nome": "Bundesliga",
        "url": BASE + "/competicoes/bundesliga",
        "elencos_site": 264,
    },
    {
        "id": "premier-league",
        "nome": "Premier League",
        "url": BASE + "/competicoes/premier-league",
        "elencos_site": 324,
    },
    {
        "id": "libertadores",
        "nome": "Libertadores",
        "url": BASE + "/competicoes/libertadores",
        "elencos_site": 185,
    },
    {
        "id": "la-liga",
        "nome": "La Liga",
        "url": BASE + "/competicoes/la-liga",
        "elencos_site": 388,
    },
]

POS_OK = {
    "GOL", "ZAG", "LD", "LE", "VOL", "MC", "MD", "ME", "MEI", "PD", "PE", "CA",
}

SESSION = requests.Session()
PAUSE = 0.35
USE_CACHE = True


def log(msg: str) -> None:
    print(msg, flush=True)


def cache_path(url: str) -> Path:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return CACHE / (digest + ".html")


def fetch(url: str) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = cache_path(url)
    if USE_CACHE and path.exists() and path.stat().st_size > 2000:
        text = path.read_text(encoding="utf-8", errors="replace")
        if "Just a moment" not in text and "<title>" in text:
            return text

    last_err = None
    for attempt in range(1, 7):
        time.sleep(PAUSE if attempt == 1 else min(8, PAUSE * (2 ** attempt)))
        try:
            resp = SESSION.get(
                url,
                impersonate="safari17_0",
                timeout=40,
                headers={
                    "Accept": "text/html,application/xhtml+xml",
                    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5",
                },
            )
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            log(f"  tentativa {attempt} falhou em {url}: {exc}")
            continue
        text = resp.text or ""
        if resp.status_code == 200 and "Just a moment" not in text and len(text) > 2000:
            path.write_text(text, encoding="utf-8")
            return text
        last_err = f"HTTP {resp.status_code} ({len(text)} bytes)"
        log(f"  tentativa {attempt} em {url}: {last_err}")
    raise RuntimeError(f"Não consegui baixar {url}: {last_err}")


def visible_text(fragment: str) -> str:
    fragment = re.sub(r"<script[\s\S]*?</script>", " ", fragment)
    fragment = re.sub(r"<style[\s\S]*?</style>", " ", fragment)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    fragment = html_lib.unescape(fragment)
    return re.sub(r"\s+", " ", fragment).strip()


def first_h1(page: str) -> str:
    match = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    return visible_text(match.group(1)) if match else ""


def lead_text(page: str) -> str:
    match = re.search(r'<p class="legal-p doc-lead">(.*?)</p>', page, re.S)
    if match:
        return visible_text(match.group(1))
    text = visible_text(page)
    return text


def season_year(season_id: str) -> int:
    match = re.search(r"(19|20)\d{2}", season_id)
    if not match:
        raise ValueError("temporada sem ano: " + season_id)
    return int(match.group(0))


def parse_number(raw: str):
    raw = raw.strip().replace(".", "").replace(",", ".")
    if not raw:
        return None
    if "." in raw:
        return float(raw)
    return int(raw)


def competition_season_ids(comp_id: str, page: str) -> list[str]:
    found = []
    seen = set()
    pattern = rf'href="(?:https://7a0\.com\.br)?/competicoes/{re.escape(comp_id)}/([^"/?#]+)"'
    for season_id in re.findall(pattern, page):
        if season_id in seen:
            continue
        seen.add(season_id)
        found.append(season_id)
    return found


def sitemap_season_ids(comp_id: str) -> list[str]:
    url = f"{BASE}/sitemaps/u-{comp_id}.xml"
    try:
        xml = fetch(url)
    except Exception as exc:  # noqa: BLE001
        log(f"  sitemap indisponível ({exc})")
        return []
    ids = []
    seen = set()
    pattern = rf"https://7a0\.com\.br/competicoes/{re.escape(comp_id)}/([^/<]+)\s*<"
    # the saved sitemap text may be plain URLs rather than XML tags
    for season_id in re.findall(
        rf"https://7a0\.com\.br/competicoes/{re.escape(comp_id)}/([^\s<]+)", xml
    ):
        season_id = season_id.strip().rstrip("/")
        if "/" in season_id or season_id in seen:
            continue
        seen.add(season_id)
        ids.append(season_id)
    return ids


def parse_season_cards(comp_id: str, season_id: str, page: str) -> list[dict]:
    cards = []
    pattern = (
        rf'href="(?:https://7a0\.com\.br)?/competicoes/{re.escape(comp_id)}/'
        rf'{re.escape(season_id)}/([^"/?#]+)"[^>]*>(.*?)</a>'
    )
    seen = set()
    for slug, inner in re.findall(pattern, page, re.S):
        if slug in seen:
            continue
        seen.add(slug)
        text = visible_text(inner)
        place = ""
        if "·" in text:
            left, place = text.rsplit("·", 1)
            text = left.strip()
            place = place.strip()
        sigla = ""
        nome = text
        parts = text.split(" ", 1)
        if len(parts) == 2 and parts[0].isupper() and 2 <= len(parts[0]) <= 6:
            sigla, nome = parts
        cards.append(
            {
                "slug": slug,
                "sigla": sigla,
                "nome": nome,
                "colocacao": place,
                "url": f"{BASE}/competicoes/{comp_id}/{season_id}/{slug}",
            }
        )
    return cards


def flight_player_ids(page: str) -> list[str]:
    match = re.search(r'self\.__next_f\.push\(\[1,"(.*)"\]\)\s*</script>', page, re.S)
    if not match:
        return []
    try:
        decoded = json.loads('"' + match.group(1) + '"')
    except json.JSONDecodeError:
        return []
    return re.findall(r'\["\$","li","([^"]+)"', decoded)


def parse_players(page: str) -> list[dict]:
    block = re.search(r'<ol class="elenco-cartas">(.*?)</ol>', page, re.S)
    if not block:
        return []
    ids = flight_player_ids(page)
    players = []
    items = re.findall(r"<li[^>]*>(.*?)</li>", block.group(1), re.S)
    for index, item in enumerate(items):
        num_match = re.search(r'<span class="num">([^<]*)</span>', item)
        shirt = visible_text(num_match.group(1)) if num_match else ""
        chips = [visible_text(c) for c in re.findall(r'<span class="chip">(.*?)</span>', item, re.S)]
        positions = []
        for chip in chips:
            for pos in re.split(r"\s*·\s*", chip):
                pos = pos.strip().upper()
                if pos in POS_OK and pos not in positions:
                    positions.append(pos)
        legend = 1 if re.search(r'class="badge"', item) else 0
        name_html = re.sub(r'<span class="num">.*?</span>', " ", item)
        name_html = re.sub(r'<span class="chip">.*?</span>', " ", name_html)
        name_html = re.sub(r'<span class="badge">.*?</span>', " ", name_html)
        name = visible_text(name_html)
        player_id = ids[index] if index < len(ids) else slugify(name)
        shirt_num = None
        if shirt.isdigit():
            shirt_num = int(shirt)
        players.append(
            {
                "i": player_id,
                "n": name,
                "k": shirt_num,
                "p": positions or ["MC"],
                "l": legend,
            }
        )
    return players


def slugify(name: str) -> str:
    norm = unicodedata.normalize("NFD", name)
    norm = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    norm = norm.lower()
    norm = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")
    return norm or "jogador"


def parse_squad_page(page: str) -> dict:
    lead = lead_text(page)
    avg = None
    avg_match = re.search(r"força média do time é ([0-9]+(?:,[0-9]+)?)", lead, re.I)
    if avg_match:
        avg = float(avg_match.group(1).replace(",", "."))
    standout = None
    standout_note = None
    star = re.search(r"destaque é ([^,]+), com força ([0-9]+)", lead, re.I)
    if star:
        standout = star.group(1).strip()
        standout_note = int(star.group(2))
    place = ""
    place_match = re.search(r"como ([^,]+), com \d+ jogadores", lead, re.I)
    if place_match:
        place = place_match.group(1).strip()
    title = first_h1(page)
    return {
        "titulo": title,
        "avg": avg,
        "destaque": standout,
        "destaque_nota": standout_note,
        "colocacao_texto": place,
        "lead": lead,
        "players": parse_players(page),
    }


def parse_season_page(page: str) -> dict:
    lead = lead_text(page)
    champ = vice = ""
    # "o título ficou com Flamengo, primeiro colocado ... à frente de Palmeiras"
    # "o título ficou com Paris Saint-Germain, que venceu Arsenal na decisão"
    match = re.search(r"título ficou com ([^,]+)", lead)
    if match:
        champ = match.group(1).strip()
    match = re.search(r"que venceu ([^,]+?) na decisão", lead)
    if match:
        vice = match.group(1).strip()
    match = re.search(r"à frente de ([^,]+)", lead)
    if match and not vice:
        vice = match.group(1).strip()
    match = re.search(r"com ([^,]+?) em segundo", lead)
    if match and not vice:
        vice = match.group(1).strip()
    avg = None
    avg_match = re.search(r"maior força média é o de ([^,]+), com ([0-9]+(?:,[0-9]+)?)", lead)
    top_club = ""
    if avg_match:
        top_club = avg_match.group(1).strip()
        avg = float(avg_match.group(2).replace(",", "."))
    legend = ""
    legend_note = None
    leg = re.search(r"lenda de maior força é ([^(]+)\(([^)]+)\), com ([0-9]+)", lead)
    if leg:
        legend = f"{leg.group(1).strip()} ({leg.group(2).strip()})"
        legend_note = int(leg.group(3))
    squads_match = re.search(r"(\d+) elencos desta edição", lead)
    return {
        "titulo": first_h1(page),
        "campeao": champ,
        "vice": vice,
        "resultado": lead,
        "maior_media_clube": top_club,
        "maior_media": avg,
        "lenda": legend,
        "lenda_nota": legend_note,
        "elencos_anunciados": int(squads_match.group(1)) if squads_match else None,
    }


def collect_competition(comp: dict) -> dict:
    log(f"\n== {comp['nome']} ==")
    page = fetch(comp["url"])
    season_ids = competition_season_ids(comp["id"], page)
    for extra in sitemap_season_ids(comp["id"]):
        if extra not in season_ids:
            season_ids.append(extra)
            log(f"  temporada só no mapa: {extra}")
    log(f"  temporadas encontradas: {len(season_ids)}")

    teams = {}
    seasons = []
    squads = []
    players = []
    notes_found = 0

    for season_id in season_ids:
        season_url = f"{BASE}/competicoes/{comp['id']}/{season_id}"
        season_page = fetch(season_url)
        meta = parse_season_page(season_page)
        cards = parse_season_cards(comp["id"], season_id, season_page)
        if meta["elencos_anunciados"] is not None and meta["elencos_anunciados"] != len(cards):
            log(
                f"  aviso {season_id}: página diz {meta['elencos_anunciados']} elencos, "
                f"achei {len(cards)} links"
            )
        year = season_year(season_id)
        seasons.append(
            {
                "id": season_id,
                "y": year,
                "nome": meta["titulo"] or season_id,
                "campeao": meta["campeao"],
                "vice": meta["vice"],
                "resultado": meta["resultado"],
                "maiorMedia": meta["maior_media"],
                "maiorMediaClube": meta["maior_media_clube"],
                "lenda": meta["lenda"],
                "lendaNota": meta["lenda_nota"],
                "url": season_url,
            }
        )
        for card in cards:
            squad_page = fetch(card["url"])
            parsed = parse_squad_page(squad_page)
            if any(p.get("o") is not None for p in parsed["players"]):
                notes_found += 1
            club_id = card["slug"]
            if club_id not in teams:
                teams[club_id] = {
                    "c": club_id,
                    "pt": card["nome"] or parsed["titulo"],
                    "sigla": card["sigla"],
                }
            elif card["sigla"] and not teams[club_id].get("sigla"):
                teams[club_id]["sigla"] = card["sigla"]
            squad_players = parsed["players"]
            legends = sum(1 for p in squad_players if p["l"])
            squads.append(
                {
                    "t": club_id,
                    "s": season_id,
                    "y": year,
                    "n": len(squad_players),
                    "lg": legends,
                    "avg": parsed["avg"],
                    "mx": parsed["destaque_nota"],
                    "destaque": parsed["destaque"],
                    "col": card["colocacao"] or parsed["colocacao_texto"],
                    "url": card["url"],
                }
            )
            for player in squad_players:
                row = {
                    "i": player["i"],
                    "n": player["n"],
                    "t": club_id,
                    "s": season_id,
                    "y": year,
                    "p": player["p"],
                    "l": player["l"],
                }
                if player["k"] is not None:
                    row["k"] = player["k"]
                players.append(row)
        log(f"  {season_id}: {len(cards)} elencos")

    team_list = sorted(teams.values(), key=lambda t: t["pt"].lower())
    seasons.sort(key=lambda s: (s["y"], s["id"]))
    return {
        "id": comp["id"],
        "nome": comp["nome"],
        "url": comp["url"],
        "elencosSite": comp["elencos_site"],
        "notasIndividuais": notes_found > 0,
        "teams": team_list,
        "seasons": seasons,
        "squads": squads,
        "players": players,
    }


def write_competition(data: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{data['id']}.js"
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(
        "window.S70C=window.S70C||{};window.S70C["
        + json.dumps(data["id"])
        + "]="
        + payload
        + ";\n",
        encoding="utf-8",
    )
    return path


def write_index(collected: list[dict]) -> None:
    index = []
    for data in collected:
        index.append(
            {
                "id": data["id"],
                "nome": data["nome"],
                "arquivo": f"explorer/data/{data['id']}.js",
                "elencos": len(data["squads"]),
                "elencosSite": data["elencosSite"],
                "temporadas": len(data["seasons"]),
                "jogadores": len(data["players"]),
                "clubes": len(data["teams"]),
                "notasIndividuais": data["notasIndividuais"],
            }
        )
    path = OUT / "competicoes.js"
    path.write_text(
        "window.S70_COMPS=" + json.dumps(index, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )


def main() -> int:
    global USE_CACHE, PAUSE
    parser = argparse.ArgumentParser(description="Coleta competições de clubes do 7a0")
    parser.add_argument("--competicao", help="Coleta só uma competição (id)")
    parser.add_argument("--sem-cache", action="store_true", help="Ignora o cache local de HTML")
    parser.add_argument("--pausa", type=float, default=0.35, help="Pausa entre pedidos, em segundos")
    args = parser.parse_args()
    USE_CACHE = not args.sem_cache
    PAUSE = max(0.15, args.pausa)

    chosen = COMPETICOES
    if args.competicao:
        chosen = [c for c in COMPETICOES if c["id"] == args.competicao]
        if not chosen:
            log("Competição desconhecida: " + args.competicao)
            return 1

    collected = []
    report = []
    for comp in chosen:
        data = collect_competition(comp)
        path = write_competition(data)
        size = path.stat().st_size
        diff = len(data["squads"]) - comp["elencos_site"]
        log(
            f"  gravado {path.relative_to(ROOT)} · {len(data['squads'])} elencos "
            f"(site: {comp['elencos_site']}, diferença {diff:+d}) · {size} bytes"
        )
        collected.append(data)
        report.append(
            {
                "id": comp["id"],
                "elencos": len(data["squads"]),
                "elencosSite": comp["elencos_site"],
                "temporadas": len(data["seasons"]),
                "jogadores": len(data["players"]),
                "arquivo": str(path.relative_to(ROOT)),
                "bytes": size,
                "notasIndividuais": data["notasIndividuais"],
            }
        )

    # Keep index complete when collecting a single competition.
    if args.competicao:
        existing = []
        for comp in COMPETICOES:
            path = OUT / f"{comp['id']}.js"
            if not path.exists():
                continue
            raw = path.read_text(encoding="utf-8")
            marker = "window.S70C[" + json.dumps(comp["id"]) + "]="
            if marker not in raw:
                continue
            payload = raw.split(marker, 1)[1].rstrip().rstrip(";")
            existing.append(json.loads(payload))
        write_index(existing)
    else:
        write_index(collected)

    report_path = ROOT / "scripts" / "ultima-coleta.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("\nRelatório: " + str(report_path.relative_to(ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
