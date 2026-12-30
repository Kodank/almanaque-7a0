#!/usr/bin/env python3
"""Importa notas lidas na tela para uma competição de clubes.

O CSV usa as colunas clube,temporada,jogador,camisa,posicao,nota,id.
O id segue <prefixo>_<torneio>_<temporada>_<slug>, por exemplo
b_taca-brasil_1966_fluminense ou c_european-cup_1985-86_anderlecht.
O clube casa pelo slug do id, não pelo nome. Quando o mesmo ano tem
mais de um torneio, o torneio do id escolhe a temporada certa.

A posição em inglês serve só para desempate. Nome e posição do
almanaque não mudam. Nota que não casar com um jogador fica de fora.

  python3 scripts/importar_notas.py --competicao brasileirao --csv scripts/notas/brasileirao.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

POS = {
    "GK": "GOL",
    "RB": "LD",
    "CB": "ZAG",
    "LB": "LE",
    "DM": "VOL",
    "CM": "MC",
    "AM": "MEI",
    "LM": "ME",
    "RM": "MD",
    "LW": "PE",
    "RW": "PD",
    "ST": "CA",
}


def norm(value: str) -> str:
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.lower().replace("-", " ").replace(".", " ")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(value: str) -> list[str]:
    return norm(value).split()


def primary_pos(code: str) -> str:
    first = (code or "").split("/")[0].split("+")[0].strip()
    return POS.get(first, first)


def load_competition(comp_id: str) -> tuple[Path, dict]:
    path = ROOT / "explorer" / "data" / f"{comp_id}.js"
    text = path.read_text(encoding="utf-8")
    match = re.search(r"window\.S70C\[\"%s\"\]\s*=\s*(\{.*\})\s*;?\s*$" % re.escape(comp_id), text, re.S)
    if not match:
        raise SystemExit(f"não li os dados de {comp_id}")
    return path, json.loads(match.group(1))


def season_for(data: dict, torneio: str, ano: str, temporada: str) -> str | None:
    seasons = data["seasons"]
    ids = [season["id"] for season in seasons]

    def unique(candidates: list[str]) -> str | None:
        found = []
        for item in candidates:
            if item not in found:
                found.append(item)
        if len(found) == 1:
            return found[0]
        return None

    for candidate in (temporada, ano):
        if candidate and candidate in ids:
            return candidate

    prefixed = []
    for candidate in (temporada, ano):
        if not candidate:
            continue
        prefixed.extend(
            season_id
            for season_id in ids
            if season_id == candidate or season_id.startswith(candidate + "-")
        )
    if torneio:
        narrowed = [season_id for season_id in prefixed if season_id.endswith("-" + torneio) or season_id == torneio]
        chosen = unique(narrowed)
        if chosen:
            return chosen
        narrowed = [season_id for season_id in prefixed if torneio in season_id]
        chosen = unique(narrowed)
        if chosen:
            return chosen
    chosen = unique(prefixed)
    if chosen:
        return chosen

    year = ""
    for candidate in (ano, temporada):
        if candidate and candidate[:4].isdigit():
            year = candidate[:4]
            break
    same_year = [
        season["id"]
        for season in seasons
        if str(season["y"]) == year or season["id"] == year or season["id"].startswith(year + "-")
    ]
    if torneio:
        exact = [season_id for season_id in same_year if season_id == year + "-" + torneio]
        chosen = unique(exact)
        if chosen:
            return chosen
        suffix = [season_id for season_id in same_year if season_id.endswith("-" + torneio)]
        chosen = unique(suffix)
        if chosen:
            return chosen
    return unique(same_year)


def parse_row(row: dict, data: dict) -> tuple[str, str] | None:
    ident = (row.get("id") or "").strip()
    parts = ident.split("_")
    if len(parts) >= 4 and parts[0] and parts[-1] and parts[-2]:
        slug = parts[-1]
        ano = parts[-2]
        torneio = "-".join(parts[1:-2])
        season = season_for(data, torneio, ano, row.get("temporada") or "")
        if season and slug:
            return slug, season
    return None


def initial_name(csv_name: str, repo_name: str) -> bool:
    csv_tokens = tokens(csv_name)
    repo_tokens = tokens(repo_name)
    if len(csv_tokens) < 2 or len(repo_tokens) < 2:
        return False
    if len(csv_tokens[0]) != 1 or not repo_tokens[0].startswith(csv_tokens[0]):
        return False
    tail = csv_tokens[1:]
    return repo_tokens[-len(tail) :] == tail


def abbreviated(csv_name: str, repo_name: str) -> bool:
    a, b = tokens(csv_name), tokens(repo_name)
    if not a or not b:
        return False
    if initial_name(csv_name, repo_name) or initial_name(repo_name, csv_name):
        return True
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    index = 0
    for token in long:
        if index < len(short) and (token == short[index] or token.startswith(short[index])):
            index += 1
    return index == len(short)


def pick(candidates: list[int], row: dict, pool: list[dict]) -> list[int]:
    if len(candidates) <= 1:
        return candidates
    shirt = (row.get("camisa") or "").strip()
    if shirt:
        by_shirt = [i for i in candidates if str(pool[i].get("k") or "") == shirt]
        if len(by_shirt) == 1:
            return by_shirt
        if by_shirt:
            candidates = by_shirt
    pos = primary_pos(row.get("posicao") or "")
    if pos:
        by_pos = [i for i in candidates if pos in pool[i].get("p", [])]
        if len(by_pos) == 1:
            return by_pos
    return candidates


def match_squad(rows: list[dict], pool: list[dict]) -> tuple[dict[int, int], list[dict]]:
    """Devolve índice do jogador do repo -> nota, e as linhas que não casaram."""
    used: set[int] = set()
    assigned: dict[int, int] = {}
    pending = list(rows)
    problems: list[dict] = []

    def take(row: dict, index: int) -> None:
        used.add(index)
        assigned[index] = int(row["nota"])

    leftover = []
    for row in pending:
        exact = [i for i, player in enumerate(pool) if i not in used and norm(player["n"]) == norm(row["jogador"])]
        chosen = pick(exact, row, pool)
        if len(chosen) == 1:
            take(row, chosen[0])
        else:
            leftover.append(row)
    pending = leftover

    leftover = []
    for row in pending:
        cands = [
            i
            for i, player in enumerate(pool)
            if i not in used and abbreviated(row["jogador"], player["n"])
        ]
        chosen = pick(cands, row, pool)
        if len(chosen) == 1:
            take(row, chosen[0])
        elif len(chosen) > 1:
            problems.append(
                {
                    "jogador": row["jogador"],
                    "motivo": "mais de um nome parecido",
                    "candidatos": [pool[i]["n"] for i in chosen],
                }
            )
        else:
            leftover.append(row)
    pending = leftover

    # Último recurso: sobrou um nome de cada lado e eles são compatíveis.
    free_repo = [i for i in range(len(pool)) if i not in used]
    if len(pending) == 1 and len(free_repo) == 1 and abbreviated(pending[0]["jogador"], pool[free_repo[0]]["n"]):
        take(pending[0], free_repo[0])
        pending = []

    for row in pending:
        problems.append({"jogador": row["jogador"], "motivo": "sem jogador correspondente", "candidatos": []})
    return assigned, problems


def round1(value: float) -> float:
    return math.floor(value * 10 + 0.5) / 10


def names_close(published: str, csv_name: str) -> bool:
    a, b = norm(published), norm(csv_name)
    if not a or not b:
        return False
    return a == b or a in b or b in a or abbreviated(published, csv_name) or abbreviated(csv_name, published)


def check_squad(squad: dict, rows: list[dict]) -> dict:
    notes = [int(row["nota"]) for row in rows]
    csv_max = max(notes)
    csv_avg = sum(notes) / len(notes)
    top = [row["jogador"] for row in rows if int(row["nota"]) == csv_max]
    issues = []
    if isinstance(squad.get("mx"), (int, float)) and squad["mx"] != csv_max:
        issues.append({"campo": "mx", "publicado": squad["mx"], "csv": csv_max, "maiores": top})
    destaque = squad.get("destaque") or ""
    if destaque:
        hits = [row for row in rows if names_close(destaque, row["jogador"])]
        if not hits:
            issues.append({"campo": "destaque", "publicado": destaque, "csv": None, "motivo": "nome não encontrado no elenco"})
        elif isinstance(squad.get("mx"), (int, float)) and squad["mx"] not in {int(row["nota"]) for row in hits}:
            issues.append(
                {
                    "campo": "destaque",
                    "publicado": destaque,
                    "notaPublicada": squad.get("mx"),
                    "notaCsv": [int(row["nota"]) for row in hits],
                }
            )
        elif csv_max not in {int(row["nota"]) for row in hits} and not isinstance(squad.get("mx"), (int, float)):
            issues.append({"campo": "destaque", "publicado": destaque, "csvMax": csv_max, "maiores": top})
    if isinstance(squad.get("avg"), (int, float)) and abs(squad["avg"] - round1(csv_avg)) > 0.001:
        issues.append(
            {
                "campo": "avg",
                "publicado": squad["avg"],
                "csv": round1(csv_avg),
                "media": round(csv_avg, 3),
            }
        )
    return {
        "clube": squad["t"],
        "temporada": squad["s"],
        "jogadores": len(rows),
        "mxCsv": csv_max,
        "avgCsv": round1(csv_avg),
        "divergencias": issues,
    }


def write_competition(path: Path, comp_id: str, data: dict) -> None:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(
        'window.S70C=window.S70C||{};window.S70C["%s"]=%s;\n' % (comp_id, payload),
        encoding="utf-8",
    )


def update_index(comp_id: str, rated: bool) -> None:
    path = ROOT / "explorer" / "data" / "competicoes.js"
    text = path.read_text(encoding="utf-8")
    match = re.search(r"window\.S70_COMPS\s*=\s*(\[.*\])\s*;?\s*$", text, re.S)
    if not match:
        raise SystemExit("não li explorer/data/competicoes.js")
    items = json.loads(match.group(1))
    for item in items:
        if item.get("id") == comp_id:
            item["notasIndividuais"] = rated
    path.write_text(
        "window.S70_COMPS=" + json.dumps(items, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--competicao", required=True)
    parser.add_argument("--csv", required=True)
    parser.add_argument("--sem-gravar", action="store_true")
    args = parser.parse_args()

    path, data = load_competition(args.competicao)
    rows = list(csv.DictReader(Path(args.csv).open(encoding="utf-8")))
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    skipped = []
    for row in rows:
        parsed = parse_row(row, data)
        if not parsed:
            skipped.append(row)
            continue
        grouped[parsed].append(row)

    players_by_squad: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for player in data["players"]:
        players_by_squad[(player["t"], player["s"])].append(player)

    problems = []
    matched = 0
    for key, squad_rows in grouped.items():
        pool = players_by_squad.get(key)
        if pool is None:
            problems.append({"elenco": key, "motivo": "elenco ausente no almanaque"})
            continue
        assigned, squad_problems = match_squad(squad_rows, pool)
        for item in squad_problems:
            item["elenco"] = "%s %s" % key
            problems.append(item)
        for index, note in assigned.items():
            pool[index]["o"] = note
            matched += 1

    checks = []
    squads = {(squad["t"], squad["s"]): squad for squad in data["squads"]}
    for key, squad_rows in grouped.items():
        squad = squads.get(key)
        if squad:
            checks.append(check_squad(squad, squad_rows))

    divergences = [item for item in checks if item["divergencias"]]
    rated_players = sum(1 for player in data["players"] if isinstance(player.get("o"), int))
    rated_squads = len({(player["t"], player["s"]) for player in data["players"] if isinstance(player.get("o"), int)})
    report = {
        "competicao": args.competicao,
        "linhasCsv": len(rows),
        "elencosCsv": len(grouped),
        "notasCasadas": matched,
        "jogadoresComNota": rated_players,
        "elencosComNota": rated_squads,
        "linhasSemElenco": len(skipped),
        "problemas": problems,
        "elencosComDivergencia": len(divergences),
        "divergencias": divergences,
    }
    report_path = ROOT / "scripts" / "notas" / f"{args.competicao}-conferencia.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    missing_squad = [item for item in problems if item.get("motivo") == "elenco ausente no almanaque"]
    if skipped or missing_squad:
        print(json.dumps({k: report[k] for k in ("notasCasadas", "linhasCsv", "problemas", "linhasSemElenco")}, ensure_ascii=False, indent=2))
        raise SystemExit("a importação parou: há linha sem elenco no almanaque")
    if problems:
        print("notas sem jogador único:", len(problems))
        for item in problems:
            print(" ", item.get("elenco"), item.get("jogador"), item.get("motivo"), item.get("candidatos"))

    data["notasIndividuais"] = rated_players > 0
    if not args.sem_gravar:
        write_competition(path, args.competicao, data)
        update_index(args.competicao, True)
    print(
        "notas %d, elencos %d, divergências em %d elencos, relatório %s"
        % (rated_players, rated_squads, len(divergences), report_path)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
