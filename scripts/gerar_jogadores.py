#!/usr/bin/env python3
"""Gera o índice de identidade dos jogadores entre competições.

Lê a Copa em explorer/data.js e as competições de clube em
explorer/data/<competicao>.js. Não acessa o 7a0.

O mesmo identificador `i` em arquivos diferentes une o jogador quando
os nomes combinam, inclusive abreviações como "P. Rossi" e "Paolo Rossi".
Identificadores diferentes só se juntam quando o nome normalizado é o
mesmo, ou uma abreviação clara, e ano e posição batem. Na dúvida, os
jogadores ficam separados.

  python3 scripts/gerar_jogadores.py
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "explorer" / "data" / "jogadores.js"
REPORT = ROOT / "scripts" / "jogadores-relatorio.json"

CLUBS = [
    "brasileirao",
    "libertadores",
    "champions-league",
    "premier-league",
    "la-liga",
    "bundesliga",
    "liga-argentina",
]

COMP_NOME = {
    "copa": "Copa do Mundo",
    "brasileirao": "Brasileirão",
    "libertadores": "Libertadores",
    "champions-league": "Champions League",
    "premier-league": "Premier League",
    "la-liga": "La Liga",
    "bundesliga": "Bundesliga",
    "liga-argentina": "Campeonato Argentino",
}

EXAMPLES = {
    "Messi": "lionel-messi",
    "Cristiano Ronaldo": "cristiano-ronaldo",
    "Arrascaeta": "giorgian-de-arrascaeta",
    "Pelé": "pele",
    "Di Stéfano": "alfredo-di-stefano",
    "Neymar": "neymar",
}


def norm(value: str) -> str:
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.lower().replace(".", " ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(value: str) -> list[str]:
    return norm(value).split()


def names_compatible(a: str, b: str) -> bool:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    short, long = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if long[-len(short) :] == short or long[: len(short)] == short:
        return True
    if len(short[0]) == 1 and long[0].startswith(short[0]) and short[1:] == long[-len(short[1 :]) :]:
        return True
    if len(short) >= 2:
        index = 0
        for token in long:
            if index < len(short) and (token == short[index] or token.startswith(short[index])):
                index += 1
        if index == len(short):
            return True
    return False


def load_json_js(path: Path, pattern: str) -> dict:
    text = path.read_text(encoding="utf-8")
    match = re.search(pattern, text, re.S)
    if not match:
        raise SystemExit(f"não li {path}")
    return json.loads(match.group(1))


def load_all() -> dict:
    data = {
        "copa": load_json_js(ROOT / "explorer" / "data.js", r"window\.S70\s*=\s*(\{.*\})\s*;?\s*$"),
    }
    for comp in CLUBS:
        data[comp] = load_json_js(
            ROOT / "explorer" / "data" / f"{comp}.js",
            r'window\.S70C\["%s"\]\s*=\s*(\{.*\})\s*;?\s*$' % comp,
        )
    return data


class Union:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def add(self, key: str) -> None:
        self.parent.setdefault(key, key)

    def find(self, key: str) -> str:
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def year_gap(a: dict, b: dict) -> int:
    if a["ymax"] < b["ymin"]:
        return b["ymin"] - a["ymax"]
    if b["ymax"] < a["ymin"]:
        return a["ymin"] - b["ymax"]
    return 0


def positions_ok(a: dict, b: dict) -> bool:
    return bool(a["pos"] & b["pos"])


def main() -> int:
    data = load_all()
    records: dict[str, dict] = {}
    appearances: dict[str, list] = defaultdict(list)

    for comp, src in data.items():
        teams = {team["c"]: team.get("pt") or team["c"] for team in src["teams"]}
        squads = {}
        for squad in src.get("squads") or []:
            key = (squad["t"], squad["y"] if comp == "copa" else squad.get("s"))
            squads[key] = squad
        for player in src["players"]:
            key = comp + "|" + player["i"]
            season = str(player["y"]) if comp == "copa" else str(player.get("s") or player["y"])
            squad = squads.get((player["t"], player["y"] if comp == "copa" else player.get("s")))
            appearances[key].append(
                {
                    "c": comp,
                    "cn": COMP_NOME[comp],
                    "i": player["i"],
                    "n": player["n"],
                    "t": player["t"],
                    "tn": teams.get(player["t"], player["t"]),
                    "s": season,
                    "y": player["y"],
                    "p": player.get("p") or [],
                    "k": player.get("k") or 0,
                    "o": player.get("o"),
                    "l": 1 if player.get("l") else 0,
                    "u": (squad or {}).get("url") or "",
                }
            )
            rec = records.get(key)
            if not rec:
                records[key] = {
                    "key": key,
                    "comp": comp,
                    "i": player["i"],
                    "names": {player["n"]},
                    "ymin": player["y"],
                    "ymax": player["y"],
                    "pos": set(player.get("p") or []),
                }
            else:
                rec["names"].add(player["n"])
                rec["ymin"] = min(rec["ymin"], player["y"])
                rec["ymax"] = max(rec["ymax"], player["y"])
                rec["pos"].update(player.get("p") or [])

    union = Union()
    for key in records:
        union.add(key)

    ambiguous = []
    by_id: dict[str, list[str]] = defaultdict(list)
    for key, rec in records.items():
        by_id[rec["i"]].append(key)

    for ident, keys in by_id.items():
        if len(keys) < 2:
            continue
        base = keys[0]
        for other in keys[1:]:
            names_a = records[base]["names"]
            names_b = records[other]["names"]
            if any(names_compatible(a, b) for a in names_a for b in names_b):
                union.union(base, other)
            else:
                ambiguous.append(
                    {
                        "motivo": "mesmo identificador com nomes incompatíveis",
                        "id": ident,
                        "lados": [
                            {"chave": base, "nomes": sorted(names_a)},
                            {"chave": other, "nomes": sorted(names_b)},
                        ],
                    }
                )

    # Nome igual ou abreviação, só quando o par é único e ano/posição batem.
    by_name: dict[str, list[str]] = defaultdict(list)
    by_tail: dict[str, list[str]] = defaultdict(list)
    for key, rec in records.items():
        for name in rec["names"]:
            by_name[norm(name)].append(key)
            parts = tokens(name)
            if parts:
                by_tail[parts[-1]].append(key)

    checked = set()
    for key, rec in records.items():
        candidates = set()
        for name in rec["names"]:
            for other in by_name.get(norm(name), []):
                if other != key:
                    candidates.add(other)
            parts = tokens(name)
            if len(parts) >= 2:
                for other_key in by_tail.get(parts[-1], []):
                    if other_key == key:
                        continue
                    other = records[other_key]
                    if any(names_compatible(name, other_name) for other_name in other["names"]):
                        candidates.add(other_key)
        root = union.find(key)
        viable = []
        for other in candidates:
            if union.find(other) == root:
                continue
            if records[other]["comp"] == rec["comp"]:
                continue
            other_rec = records[other]
            if not any(names_compatible(a, b) for a in rec["names"] for b in other_rec["names"]):
                continue
            if not positions_ok(rec, other_rec):
                continue
            if year_gap(rec, other_rec) > 6:
                continue
            viable.append(other)
        pair_key = tuple(sorted([key, *viable]))
        if not viable or pair_key in checked:
            continue
        checked.add(pair_key)
        roots = {union.find(item) for item in viable}
        if len(viable) == 1 and len(roots) == 1:
            union.union(key, viable[0])
        elif viable:
            ambiguous.append(
                {
                    "motivo": "nome parecido com mais de um jogador",
                    "chave": key,
                    "nomes": sorted(rec["names"]),
                    "candidatos": [
                        {"chave": item, "nomes": sorted(records[item]["names"]), "anos": [records[item]["ymin"], records[item]["ymax"]]}
                        for item in viable
                    ],
                }
            )

    groups: dict[str, list[str]] = defaultdict(list)
    for key in records:
        groups[union.find(key)].append(key)

    people = {}
    by_key = {}
    linked = 0
    for root, keys in groups.items():
        keys = sorted(keys)
        counts = defaultdict(int)
        for key in keys:
            counts[records[key]["i"]] += 1
        person_id = sorted(counts, key=lambda item: (-counts[item], item))[0]
        if person_id in people:
            person_id = root.replace("|", "-")
        names = set()
        comps = set()
        for key in keys:
            by_key[key] = person_id
            names.update(records[key]["names"])
            comps.add(records[key]["comp"])
        display = sorted(names, key=lambda name: (-len(name), name))[0]
        people[person_id] = {"n": display, "k": keys}
        if len(comps) > 1:
            linked += 1

    payload = {"byKey": by_key, "people": people}
    OUT.write_text(
        "window.S70J=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )

    examples = {}
    for label, ident in EXAMPLES.items():
        person = people.get(ident)
        if not person:
            # pode ter mudado de id
            found = None
            for key, pid in by_key.items():
                if key.endswith("|" + ident):
                    found = people[pid]
                    person = found
                    break
        if not person:
            examples[label] = {"ok": False, "motivo": "não encontrado"}
            continue
        clubs = []
        comps = []
        apps = 0
        for key in person["k"]:
            rows = appearances[key]
            apps += len(rows)
            for row in rows:
                comps.append(row["cn"])
                clubs.append(row["cn"] + " · " + row["tn"])
        examples[label] = {
            "ok": True,
            "nome": person["n"],
            "aparicoes": apps,
            "competicoes": sorted(set(comps)),
            "clubes": sorted(set(clubs)),
        }

    report = {
        "jogadores": len(people),
        "chaves": len(by_key),
        "ligadosEntreCompeticoes": linked,
        "ambiguos": len(ambiguous),
        "casosAmbiguos": ambiguous[:400],
        "exemplos": examples,
        "arquivoBytes": OUT.stat().st_size,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        "jogadores %d, ligados %d, ambíguos %d, arquivo %d bytes"
        % (len(people), linked, len(ambiguous), OUT.stat().st_size)
    )
    for label, info in examples.items():
        print(label, info.get("competicoes"), info.get("clubes"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
