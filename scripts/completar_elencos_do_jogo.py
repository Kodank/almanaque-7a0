#!/usr/bin/env python3
"""Completa elencos que o jogo público lista e as páginas de temporada não mostram.

O jogo anônimo carrega o manifesto em /u/<competicao>/manifest.<hash>.json
e cada elenco em /squads/<competicao>/<slug>.json. Esses arquivos trazem
nome, posição, camisa e lenda. O campo de força vem ofuscado e não é
importado: este script não desfaz essa proteção.

Uso:
  python3 scripts/completar_elencos_do_jogo.py
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from curl_cffi import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "explorer" / "data"
BASE = "https://7a0.com.br"
COMPS = [
    "champions-league",
    "brasileirao",
    "liga-argentina",
    "bundesliga",
    "premier-league",
    "libertadores",
    "la-liga",
]
SESSION = requests.Session()


def get_json(url: str):
    last = None
    for attempt in range(5):
        time.sleep(0.25)
        try:
            resp = SESSION.get(url, impersonate="safari17_0", timeout=40, headers={"Accept-Language": "pt-BR"})
        except Exception as exc:  # noqa: BLE001
            last = exc
            continue
        if resp.status_code == 200:
            return resp.json()
        last = f"HTTP {resp.status_code}"
    raise RuntimeError(f"{url}: {last}")


def load_comp(cid: str) -> dict:
    raw = (OUT / f"{cid}.js").read_text(encoding="utf-8")
    prefix = "window.S70C=window.S70C||{};window.S70C[" + json.dumps(cid) + "]="
    return json.loads(raw[len(prefix):].rstrip().rstrip(";"))


def save_comp(data: dict) -> None:
    path = OUT / f"{data['id']}.js"
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(
        "window.S70C=window.S70C||{};window.S70C[" + json.dumps(data["id"]) + "]=" + payload + ";\n",
        encoding="utf-8",
    )


SEASON_LABELS = (
    ("liga-profesional-tabla-anual", "Liga Profesional — Tabla anual"),
    ("liga-profesional-apertura", "Liga Profesional — Torneo Apertura"),
    ("liga-profesional-clausura", "Liga Profesional — Torneo Clausura"),
    ("primera-division-copa-de-honor", "Copa de Honor"),
    ("campeonato-metropolitano", "Campeonato Metropolitano"),
    ("campeonato-nacional", "Campeonato Nacional"),
    ("torneo-apertura", "Torneo Apertura"),
    ("torneo-clausura", "Torneo Clausura"),
    ("torneo-inicial", "Torneo Inicial"),
    ("torneo-final", "Torneo Final"),
    ("primera-division", "Primera División"),
    ("torneio-roberto-gomes-pedrosa", "Torneio Roberto Gomes Pedrosa"),
    ("taca-brasil", "Taça Brasil"),
    ("first-division", "First Division"),
)


def season_nome(comp_nome: str, season_id: str) -> str:
    match = re.fullmatch(r"(\d{4}(?:-\d{2})?)(?:-(.+))?", season_id)
    if not match or not match.group(2):
        return f"{comp_nome} {season_id}"
    year, rest = match.group(1), match.group(2)
    for key, label in SEASON_LABELS:
        if rest == key:
            return f"{comp_nome} {label} {year}"
    return f"{comp_nome} {season_id}"


def season_id_for(data: dict, competicao: str, edicao: str) -> str:
    ids = {s["id"] for s in data["seasons"]}
    if edicao in ids:
        return edicao
    candidate = f"{edicao}-{competicao}"
    if candidate in ids:
        return candidate
    # Temporadas com um único torneio no ano usam só o ano.
    year_hits = [sid for sid in ids if sid == edicao or sid.startswith(edicao + "-")]
    if len(year_hits) == 1 and competicao.replace("-", "") in year_hits[0].replace("-", ""):
        return year_hits[0]
    return candidate if candidate not in ids or True else edicao


def ensure_season(data: dict, season_id: str, edicao: str, competicao: str) -> None:
    if any(s["id"] == season_id for s in data["seasons"]):
        return
    year = int(edicao[:4])
    data["seasons"].append({
        "id": season_id,
        "y": year,
        "nome": season_nome(data["nome"], season_id),
        "campeao": "",
        "vice": "",
        "resultado": "",
        "maiorMedia": None,
        "maiorMediaClube": "",
        "lenda": "",
        "lendaNota": None,
        "url": f"{BASE}/competicoes/{data['id']}/{season_id}",
    })
    data["seasons"].sort(key=lambda s: (s["y"], s["id"]))


def complete(cid: str) -> dict:
    data = load_comp(cid)
    versao = get_json(f"{BASE}/api/u/{cid}/versao")["versao"]
    manifest = get_json(f"{BASE}/u/{cid}/manifest.{versao['manifest']}.json")
    have = {(s["t"], s["s"]) for s in data["squads"]}
    teams = {t["c"]: t for t in data["teams"]}
    added = 0
    for item in manifest["index"]:
        season_id = season_id_for(data, item["competicao"], str(item["edicao"]))
        key = (item["equipe"], season_id)
        if key in have:
            continue
        squad = get_json(f"{BASE}/squads/{cid}/{item['slug']}.json")
        ensure_season(data, season_id, str(item["edicao"]), item["competicao"])
        if item["equipe"] not in teams:
            teams[item["equipe"]] = {"c": item["equipe"], "pt": item["equipe"].replace("-", " ").title(), "sigla": ""}
        players = []
        for raw in squad.get("squad") or []:
            positions = [p for p in raw.get("positions") or [] if p]
            row = {
                "i": raw.get("playerId") or raw.get("name"),
                "n": raw.get("name") or "",
                "t": item["equipe"],
                "s": season_id,
                "y": int(str(item["edicao"])[:4]),
                "p": positions or ["MC"],
                "l": 1 if raw.get("legend") else 0,
            }
            if isinstance(raw.get("number"), int):
                row["k"] = raw["number"]
            players.append(row)
        data["players"].extend(players)
        data["squads"].append({
            "t": item["equipe"],
            "s": season_id,
            "y": int(str(item["edicao"])[:4]),
            "n": len(players),
            "lg": sum(1 for p in players if p["l"]),
            "avg": None,
            "mx": None,
            "destaque": None,
            "col": "",
            "url": f"{BASE}/competicoes/{cid}/{season_id}/{item['equipe']}",
        })
        have.add(key)
        added += 1
        print(f"  + {cid} {season_id} {item['equipe']} ({len(players)} jogadores)")
    data["teams"] = sorted(teams.values(), key=lambda t: t["pt"].lower())
    save_comp(data)
    return {"id": cid, "added": added, "squads": len(data["squads"]), "manifest": len(manifest["index"])}


def rewrite_index() -> None:
    index = []
    for cid in COMPS:
        data = load_comp(cid)
        index.append({
            "id": cid,
            "nome": data["nome"],
            "arquivo": f"explorer/data/{cid}.js",
            "elencos": len(data["squads"]),
            "elencosSite": data.get("elencosSite"),
            "temporadas": len(data["seasons"]),
            "jogadores": len(data["players"]),
            "clubes": len(data["teams"]),
            "notasIndividuais": False,
        })
    (OUT / "competicoes.js").write_text(
        "window.S70_COMPS=" + json.dumps(index, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )


def main() -> None:
    report = []
    for cid in COMPS:
        print("==", cid)
        report.append(complete(cid))
    rewrite_index()
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
