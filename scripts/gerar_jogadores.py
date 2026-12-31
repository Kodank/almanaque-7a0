#!/usr/bin/env python3
"""Gera o índice de identidade dos jogadores entre competições.

Lê a Copa e as competições de clube já gravadas no repositório.
Não acessa o 7a0.

Compara os identificadores, não só o nome exibido. Primeiros nomes
diferentes, anos de nascimento diferentes e grupos incoerentes impedem
a junção. Nome de uma palavra só precisa de clube ou seleção compatível.
Na dúvida, os jogadores ficam separados.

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

COMP_CODE = {
    "copa": "c",
    "brasileirao": "b",
    "libertadores": "l",
    "champions-league": "h",
    "premier-league": "p",
    "la-liga": "e",
    "bundesliga": "d",
    "liga-argentina": "a",
}
CODE_COMP = {code: comp for comp, code in COMP_CODE.items()}

LEAGUE_COUNTRY = {
    "brasileirao": "BRA",
    "premier-league": "ENG",
    "la-liga": "ESP",
    "bundesliga": "GER",
    "liga-argentina": "ARG",
}

# Clubes de Champions e Libertadores cujo país não sai da liga doméstica.
CLUB_COUNTRY = {
    "barcelona": "ESP", "real-madrid": "ESP", "atletico-madrid": "ESP", "sevilla": "ESP",
    "valencia": "ESP", "athletic-bilbao": "ESP", "villarreal": "ESP",
    "manchester-united": "ENG", "manchester-city": "ENG", "chelsea": "ENG", "liverpool": "ENG",
    "arsenal": "ENG", "tottenham": "ENG",
    "bayern-munich": "GER", "borussia-dortmund": "GER",
    "juventus": "ITA", "inter": "ITA", "milan": "ITA", "napoli": "ITA", "roma": "ITA",
    "paris-saint-germain": "FRA", "monaco": "FRA", "marseille": "FRA", "lyon": "FRA",
    "ajax": "NED", "psv": "NED", "benfica": "POR", "porto": "POR", "sporting": "POR",
    "santos": "BRA", "flamengo": "BRA", "palmeiras": "BRA", "corinthians": "BRA",
    "sao-paulo": "BRA", "gremio": "BRA", "internacional": "BRA", "cruzeiro": "BRA",
    "atletico-mineiro": "BRA", "fluminense": "BRA", "botafogo": "BRA", "vasco-da-gama": "BRA",
    "boca-juniors": "ARG", "river-plate": "ARG", "racing": "ARG", "independiente": "ARG",
    "estudiantes": "ARG", "velez-sarsfield": "ARG",
    "penarol": "URU", "nacional": "URU", "colo-colo": "CHI", "olimpia": "PAR",
}

NICKNAMES = {
    "dani": "daniel",
    "daniel": "daniel",
    "roy": "roderick",
    "roderick": "roderick",
}

STOP_ID = {"footballer", "born", "jr", "junior"}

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
    text = text.lower().replace("æ", "ae").replace("ø", "o").replace(".", " ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(value: str) -> list[str]:
    return [part for part in norm(value).split() if part]


def birth_year(ident: str) -> int | None:
    text = ident.lower()
    found = re.search(r"(?:born-)?((?:19|20)\d{2})", text)
    if not found:
        return None
    year = int(found.group(1))
    if 1910 <= year <= 2012:
        return year
    return None


CLUB_TOKENS: set[str] = set()


def raw_id_parts(ident: str) -> list[str]:
    return [norm(part) for part in ident.lower().replace("_", "-").split("-") if part]


def reversed_ids(a: str, b: str) -> bool:
    left, right = raw_id_parts(a), raw_id_parts(b)
    return left != right and sorted(left) == sorted(right) and left == list(reversed(right))


def id_tokens(ident: str) -> list[str]:
    parts = []
    for part in ident.lower().replace("_", "-").split("-"):
        if not part or part in STOP_ID or part in CLUB_TOKENS:
            continue
        if re.fullmatch(r"(?:19|20)\d{2}", part) or re.fullmatch(r"\d{2}", part):
            continue
        parts.append(norm(part))
    return [part for part in parts if part]


def canon_first(token: str) -> str:
    return NICKNAMES.get(token, token)


def first_names_compatible(a: str, b: str) -> bool:
    if not a or not b:
        return True
    if a == b or canon_first(a) == canon_first(b):
        return True
    if len(a) == 1 and b.startswith(a):
        return True
    if len(b) == 1 and a.startswith(b):
        return True
    return False


def names_compatible(a: str, b: str) -> bool:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    if ta == tb or sorted(ta) == sorted(tb):
        return True
    short, long = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if long[-len(short) :] == short or long[: len(short)] == short:
        return True
    if short[0][:1] == long[0][:1] and (len(short[0]) == 1 or len(long[0]) == 1) and short[1:] == long[1:]:
        return True
    if len(short) == 1 and short[0] in long:
        return True
    return False


def load_json_js(path: Path, pattern: str) -> dict:
    text = path.read_text(encoding="utf-8")
    match = re.search(pattern, text, re.S)
    if not match:
        raise SystemExit(f"não li {path}")
    return json.loads(match.group(1))


def load_all() -> dict:
    data = {"copa": load_json_js(ROOT / "explorer" / "data.js", r"window\.S70\s*=\s*(\{.*\})\s*;?\s*$")}
    for comp in CLUBS:
        data[comp] = load_json_js(
            ROOT / "explorer" / "data" / f"{comp}.js",
            r'window\.S70C\["%s"\]\s*=\s*(\{.*\})\s*;?\s*$' % comp,
        )
    return data


def club_country(comp: str, team: str) -> str | None:
    if comp in LEAGUE_COUNTRY:
        return LEAGUE_COUNTRY[comp]
    return CLUB_COUNTRY.get(team)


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


def shared_club_near(a: dict, b: dict) -> bool:
    if not (a["clubs"] & b["clubs"]):
        return False
    return year_gap(a, b) <= 2


def nation_matches_club(a: dict, b: dict) -> bool:
    nations = a["nations"] | b["nations"]
    countries = a["countries"] | b["countries"]
    if not nations or not countries:
        return False
    return bool(nations & countries) and year_gap(a, b) <= 4


def single_name(rec: dict) -> bool:
    return len(id_tokens(rec["i"])) <= 1


def ids_allow_join(a: dict, b: dict) -> bool:
    ya, yb = birth_year(a["i"]), birth_year(b["i"])
    if ya and yb and ya != yb:
        return False
    if a["i"] != b["i"] and ((ya and not yb) or (yb and not ya)):
        return False
    ta, tb = id_tokens(a["i"]), id_tokens(b["i"])
    if not ta or not tb:
        return False
    if ta == tb or sorted(ta) == sorted(tb):
        return True
    # Um id de uma palavra só não se junta a outro id só pelo sobrenome.
    if len(ta) == 1 or len(tb) == 1:
        return ta == tb
    if not first_names_compatible(ta[0], tb[0]):
        return False
    if sorted(ta) != sorted(tb) and ta[-1] != tb[-1]:
        return False
    # Nome do meio diferente, como García e María, impede a junção.
    mid_a = [part for part in ta[1:-1] if len(part) > 1]
    mid_b = [part for part in tb[1:-1] if len(part) > 1]
    if mid_a and mid_b and set(mid_a) != set(mid_b):
        return False
    return True


def display_names_allow(a: dict, b: dict) -> bool:
    for left in a["names"]:
        for right in b["names"]:
            ta, tb = tokens(left), tokens(right)
            if not ta or not tb:
                continue
            if len(ta) == 1 and len(tb) == 1:
                if ta == tb:
                    return True
                continue
            if len(ta) == 1:
                if ta[0] == tb[-1]:
                    return True
                continue
            if len(tb) == 1:
                if tb[0] == ta[-1]:
                    return True
                continue
            if first_names_compatible(ta[0], tb[0]) and ta[-1] == tb[-1]:
                return True
            if sorted(ta) == sorted(tb):
                return True
    return False


def pair_ok(a: dict, b: dict, same_id: bool) -> bool:
    if a["pos"] and b["pos"] and incompatible_positions(a["pos"], b["pos"]) and not (a["pos"] & b["pos"]):
        return False
    if a["comp"] == b["comp"]:
        if not nickname_pair(a, b):
            return False
        if a["nations"] and b["nations"] and a["nations"] != b["nations"]:
            return False
        if a["clubs"] and b["clubs"] and not (a["clubs"] & b["clubs"]):
            return False
        return year_gap(a, b) <= 2
    if a["nations"] and b["nations"] and a["nations"] == b["nations"] and a["i"] != b["i"]:
        if set(range(a["ymin"], a["ymax"] + 1)) & set(range(b["ymin"], b["ymax"] + 1)):
            return False
    if not ids_allow_join(a, b):
        return False
    if not same_id and not display_names_allow(a, b):
        return False
    if a["nations"] and b["nations"] and a["nations"] != b["nations"]:
        return False
    if a["pos"] and b["pos"] and not (a["pos"] & b["pos"]):
        return False
    inverted = reversed_ids(a["i"], b["i"])
    limit = 14 if same_id or inverted else 6
    if year_gap(a, b) > limit:
        return False
    if same_id or inverted:
        return True
    # Id diferente só entra com clube igual na mesma época, ou seleção compatível.
    if a["nations"] or b["nations"]:
        return nation_matches_club(a, b)
    return shared_club_near(a, b)


def nickname_pair(a: dict, b: dict) -> bool:
    for left in a["names"]:
        for right in b["names"]:
            ta, tb = tokens(left), tokens(right)
            if not ta or not tb:
                continue
            if ta == tb and (a["i"] == b["i"] or reversed_ids(a["i"], b["i"])):
                return True
            short, long = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
            if short[0][:1] == long[0][:1] and len(short[0]) <= 2 and len(long[0]) > 2 and short[-1] == long[-1]:
                return True
            if ta != tb and canon_first(short[0]) == canon_first(long[0]) and short[-1] == long[-1] and len(short) == len(long):
                return True
    return False


ATTACK = {"MEI", "PD", "PE", "CA"}


def incompatible_positions(a: set[str], b: set[str]) -> bool:
    if not a or not b:
        return False
    if ("GOL" in a) != ("GOL" in b) and (("GOL" in a and "GOL" not in b) or ("GOL" in b and "GOL" not in a)):
        if ("GOL" in a and not (b & {"GOL"})) or ("GOL" in b and not (a & {"GOL"})):
            return True
    a_zag = "ZAG" in a and not (a & ATTACK)
    b_zag = "ZAG" in b and not (b & ATTACK)
    a_mei = "MEI" in a and "ZAG" not in a
    b_mei = "MEI" in b and "ZAG" not in b
    return (a_zag and b_mei) or (b_zag and a_mei)


def split_appearances(rows: list[dict]) -> list[list[dict]]:
    clusters: list[dict] = []
    for player in sorted(rows, key=lambda item: item["y"]):
        pos = set(player.get("p") or [])
        placed = None
        for cluster in clusters:
            if not incompatible_positions(pos, cluster["pos"]):
                placed = cluster
                break
        if placed is None:
            clusters.append({"pos": set(pos), "rows": [player]})
        else:
            placed["rows"].append(player)
            placed["pos"].update(pos)
    return [cluster["rows"] for cluster in clusters] or [rows]


def group_ok(members: list[dict]) -> bool:
    positions = set()
    for rec in members:
        if positions and incompatible_positions(positions, rec["pos"]) and not (positions & rec["pos"]):
            return False
        positions |= rec["pos"]
    births = {birth_year(rec["i"]) for rec in members if birth_year(rec["i"])}
    if len(births) > 1:
        return False
    nations = set()
    for rec in members:
        nations |= rec["nations"]
    if len(nations) > 1:
        return False
    signatures = []
    for rec in members:
        parts = id_tokens(rec["i"])
        if len(parts) < 2:
            continue
        signature = tuple(sorted(canon_first(part) if index == 0 else part for index, part in enumerate(parts)))
        # ordem invertida, como laudrup-michael, conta como o mesmo nome
        reversed_signature = tuple(sorted(parts))
        if any(signature == old or reversed_signature == old for old in signatures):
            continue
        if any(first_names_compatible(parts[0], other[0]) and parts[-1] == other[-1] for other in signatures):
            continue
        signatures.append(tuple(parts))
    if len(signatures) > 1:
        return False
    by_comp: dict[str, list[dict]] = defaultdict(list)
    for rec in members:
        by_comp[rec["comp"]].append(rec)
    for comp_members in by_comp.values():
        for i, left in enumerate(comp_members):
            for right in comp_members[i + 1 :]:
                if left["i"] == right["i"]:
                    continue
                if reversed_ids(left["i"], right["i"]):
                    continue
                if not nickname_pair(left, right):
                    return False
    seen = {}
    for rec in members:
        for season, clubs in rec["season_clubs"].items():
            key = (rec["comp"], season)
            if key in seen and seen[key] != clubs and len(clubs | seen[key]) > 1:
                return False
            seen[key] = seen.get(key, set()) | clubs
    return True


def main() -> int:
    data = load_all()
    for src in data.values():
        for team in src["teams"]:
            for part in str(team["c"]).split("-"):
                if len(part) >= 4:
                    CLUB_TOKENS.add(norm(part))
    records: dict[str, dict] = {}
    appearances: dict[str, list] = defaultdict(list)
    raw: dict[str, list] = defaultdict(list)

    for comp, src in data.items():
        for player in src["players"]:
            raw[comp + "|" + player["i"]].append(player)

    split_ids = set()
    for base, rows in raw.items():
        clusters = split_appearances(rows)
        if len(clusters) > 1:
            split_ids.add(base)
        for cluster in clusters:
            ymin = min(player["y"] for player in cluster)
            key = base if len(clusters) == 1 else base + "@" + str(ymin)
            comp, ident = base.split("|", 1)
            for player in cluster:
                season = str(player["y"]) if comp == "copa" else str(player.get("s") or player["y"])
                appearances[key].append(player)
                rec = records.get(key)
                if not rec:
                    rec = {
                        "key": key,
                        "comp": comp,
                        "i": ident,
                        "pub": ident if len(clusters) == 1 else ident + "@" + str(ymin),
                        "names": set(),
                        "ymin": player["y"],
                        "ymax": player["y"],
                        "pos": set(),
                        "clubs": set(),
                        "nations": set(),
                        "countries": set(),
                        "season_clubs": defaultdict(set),
                    }
                    records[key] = rec
                rec["names"].add(player["n"])
                rec["ymin"] = min(rec["ymin"], player["y"])
                rec["ymax"] = max(rec["ymax"], player["y"])
                rec["pos"].update(player.get("p") or [])
                if comp == "copa":
                    rec["nations"].add(player["t"])
                else:
                    rec["clubs"].add(player["t"])
                    country = club_country(comp, player["t"])
                    if country:
                        rec["countries"].add(country)
                    rec["season_clubs"][season].add(player["t"])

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
        for i, left in enumerate(keys):
            for right in keys[i + 1 :]:
                if pair_ok(records[left], records[right], same_id=True):
                    union.union(left, right)
                else:
                    ambiguous.append({
                        "motivo": "mesmo identificador sem evidência suficiente",
                        "id": ident,
                        "lados": [left, right],
                    })

    # Candidatos de ids diferentes. Candidatos que já são a mesma pessoa contam como um.
    by_token: dict[str, list[str]] = defaultdict(list)
    for key, rec in records.items():
        marks = set(id_tokens(rec["i"]))
        for name in rec["names"]:
            marks.update(tokens(name))
        for mark in marks:
            by_token[mark].append(key)

    checked = set()
    for key, rec in records.items():
        marks = set(id_tokens(rec["i"]))
        for name in rec["names"]:
            marks.update(tokens(name))
        candidate_keys = set()
        for mark in marks:
            candidate_keys.update(by_token.get(mark, []))
        groups: dict[str, list[str]] = defaultdict(list)
        for other in candidate_keys:
            if other == key:
                continue
            if records[other]["comp"] == rec["comp"] and not nickname_pair(rec, records[other]):
                continue
            if union.find(other) == union.find(key):
                continue
            if not pair_ok(rec, records[other], same_id=False):
                continue
            # Sobrenome sozinho não escolhe um nome mais longo se também existe o id curto.
            if len(id_tokens(rec["i"])) == 1 and len(id_tokens(records[other]["i"])) > 1:
                short = id_tokens(rec["i"])[0]
                rival = False
                for rival_key in candidate_keys:
                    if rival_key == other:
                        continue
                    if id_tokens(records[rival_key]["i"]) == [short] and pair_ok(rec, records[rival_key], same_id=records[rival_key]["i"] == rec["i"]):
                        rival = True
                        break
                if rival:
                    continue
            groups[union.find(other)].append(other)
        if not groups:
            continue
        stamp = (union.find(key), tuple(sorted(groups)))
        if stamp in checked:
            continue
        checked.add(stamp)
        if len(groups) == 1:
            other = next(iter(groups.values()))[0]
            # o grupo inteiro precisa continuar coerente
            members = [records[item] for item in records if union.find(item) in {union.find(key), union.find(other)}]
            if group_ok(members):
                union.union(key, other)
            else:
                ambiguous.append({"motivo": "grupo ficaria incoerente", "chave": key, "outro": other})
        else:
            ambiguous.append({
                "motivo": "mais de um candidato",
                "chave": key,
                "candidatos": sorted(groups),
            })

    grouped: dict[str, list[str]] = defaultdict(list)
    for key in records:
        grouped[union.find(key)].append(key)

    # Se o grupo final ficou incoerente, desfaz as junções entre ids diferentes.
    for root, keys in list(grouped.items()):
        members = [records[key] for key in keys]
        if group_ok(members):
            continue
        for key in keys:
            union.parent[key] = key
        by_same: dict[str, list[str]] = defaultdict(list)
        for key in keys:
            by_same[records[key]["i"]].append(key)
        for same_keys in by_same.values():
            base = same_keys[0]
            for other in same_keys[1:]:
                if pair_ok(records[base], records[other], same_id=True) and group_ok([records[base], records[other]]):
                    union.union(base, other)
        ambiguous.append({"motivo": "grupo incoerente separado de novo", "chaves": keys})

    grouped = defaultdict(list)
    for key in records:
        grouped[union.find(key)].append(key)

    groups_out = []
    linked = 0
    for keys in grouped.values():
        comps = {records[key]["comp"] for key in keys}
        if len(keys) < 2 or len(comps) < 2:
            continue
        linked += 1
        names = set()
        for key in keys:
            names.update(records[key]["names"])
        display = sorted(names, key=lambda name: (-len(name), name))[0]
        short_keys = []
        for key in sorted(keys):
            comp = key.split("|", 1)[0]
            short_keys.append(COMP_CODE[comp] + ":" + records[key]["pub"])
        groups_out.append([display, *short_keys])

    OUT.write_text(
        "window.S70J=" + json.dumps(groups_out, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )

    examples = {}
    for label, ident in EXAMPLES.items():
        hit = None
        for group in groups_out:
            if any(item.split(":", 1)[1].split("@", 1)[0] == ident for item in group[1:]):
                hit = group
                break
        if not hit:
            examples[label] = {"ok": False}
            continue
        examples[label] = {"ok": True, "nome": hit[0], "chaves": hit[1:]}

    report = {
        "jogadoresLigados": linked,
        "chavesLigadas": sum(len(group) - 1 for group in groups_out),
        "ambiguos": len(ambiguous),
        "casosAmbiguos": ambiguous[:300],
        "exemplos": examples,
        "arquivoBytes": OUT.stat().st_size,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ligados %d, chaves %d, ambíguos %d, arquivo %d bytes" % (linked, sum(len(group) - 1 for group in groups_out), len(ambiguous), OUT.stat().st_size))
    for label, info in examples.items():
        print(label, info)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
