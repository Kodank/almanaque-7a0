#!/usr/bin/env python3
"""Aplica o pé preferido sem alterar o f que veio do 7a0.

Copia o pé da Copa para as outras aparições do mesmo jogador, usando só
ligações do índice de identidade. Depois aplica scripts/pe-preferido.csv,
que guarda o que veio da Wikipédia.

  python3 scripts/aplicar_pe.py
"""
from __future__ import annotations

import csv
import importlib.util
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "explorer" / "data" / "pe.js"
CSV_PATH = ROOT / "scripts" / "pe-preferido.csv"
INDEX = ROOT / "explorer" / "data" / "jogadores.js"

COMPS = [
    "copa",
    "brasileirao",
    "libertadores",
    "champions-league",
    "premier-league",
    "la-liga",
    "bundesliga",
    "liga-argentina",
]
CODE = {
    "copa": "c",
    "brasileirao": "b",
    "libertadores": "l",
    "champions-league": "h",
    "premier-league": "p",
    "la-liga": "e",
    "bundesliga": "d",
    "liga-argentina": "a",
}
TARGET = {"ZAG", "PD", "PE"}


def load_json_js(path: Path, pattern: str) -> dict:
    text = path.read_text(encoding="utf-8")
    match = re.search(pattern, text, re.S)
    if not match:
        raise SystemExit(f"não li {path}")
    return json.loads(match.group(1))


def load_all() -> dict:
    data = {"copa": load_json_js(ROOT / "explorer" / "data.js", r"window\.S70\s*=\s*(\{.*\})\s*;?\s*$")}
    for comp in COMPS[1:]:
        data[comp] = load_json_js(
            ROOT / "explorer" / "data" / f"{comp}.js",
            r'window\.S70C\["%s"\]\s*=\s*(\{.*\})\s*;?\s*$' % comp,
        )
    return data


def is_target(player: dict) -> bool:
    return bool(set(player.get("p") or []) & TARGET)


def split_module():
    spec = importlib.util.spec_from_file_location("gerar_jogadores", ROOT / "scripts" / "gerar_jogadores.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_groups() -> list[list[str]]:
    text = INDEX.read_text(encoding="utf-8")
    return json.loads(text[len("window.S70J=") : -2])


def appearance_key(comp: str, player: dict) -> str:
    return "|".join([comp, player["i"], str(player["y"]), player["t"]])


def main() -> int:
    data = load_all()
    groups = load_groups()

    # Cada chave publicada aponta para as aparições daquele id.
    # Ids partidos levam o ano inicial, como oscar@1978.
    by_pub: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    splitter = split_module()
    split_years: dict[tuple[str, str], list[int]] = defaultdict(list)
    by_comp_id: dict[tuple[str, str], list] = defaultdict(list)
    appearances = []
    for comp, src in data.items():
        for player in src["players"]:
            appearances.append((comp, player))
            by_comp_id[(comp, player["i"])].append(player)
    for (comp, ident), rows in by_comp_id.items():
        clusters = splitter.split_appearances(rows)
        if len(clusters) > 1:
            split_years[(CODE[comp], ident)] = sorted(min(player["y"] for player in cluster) for cluster in clusters)

    def pub_for(comp: str, player: dict) -> str:
        code = CODE[comp]
        ident = player["i"]
        years = split_years.get((code, ident), [])
        if not years:
            return code + ":" + ident
        chosen = years[0]
        for year in years:
            if player["y"] >= year:
                chosen = year
        return f"{code}:{ident}@{chosen}"

    group_of: dict[str, list[str]] = {}
    for group in groups:
        for item in group[1:]:
            group_of[item] = group[1:]

    # Pé da Copa por grupo de identidade.
    copa_foot: dict[str, str] = {}
    conflict = set()
    for comp, player in appearances:
        if comp != "copa" or not player.get("f"):
            continue
        pub = pub_for(comp, player)
        members = group_of.get(pub, [pub])
        root = members[0]
        prev = copa_foot.get(root)
        if prev and prev != player["f"]:
            conflict.add(root)
        else:
            copa_foot[root] = player["f"]

    overlay: dict[str, list] = {}
    copied = 0
    for comp, player in appearances:
        if player.get("f") or not is_target(player):
            continue
        pub = pub_for(comp, player)
        members = group_of.get(pub)
        if not members:
            continue
        root = members[0]
        if root in conflict or root not in copa_foot:
            continue
        overlay[appearance_key(comp, player)] = [copa_foot[root], "base"]
        copied += 1

    wiki_rows = 0
    if CSV_PATH.exists():
        with CSV_PATH.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                foot = (row.get("pe") or "").strip()
                if foot not in {"destro", "canhoto", "ambos"}:
                    continue
                keys = [item for item in (row.get("chaves") or "").split(";") if item]
                for key in keys:
                    if key in overlay:
                        continue
                    # Não cobre aparição que já tem f do 7a0. A chave só existe
                    # para aparições sem f, conferidas abaixo.
                    overlay[key] = [foot, "wiki", row.get("lingua") or "", row.get("url") or ""]
                    wiki_rows += 1

    # Remove qualquer chave que corresponda a aparição com f original.
    original = set()
    for comp, player in appearances:
        if player.get("f"):
            original.add(appearance_key(comp, player))
    for key in list(overlay):
        if key in original:
            del overlay[key]

    OUT.write_text(
        "window.S70P=" + json.dumps(overlay, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"copiados da Copa: {copied}")
    print(f"aplicados da Wikipédia: {wiki_rows}")
    print(f"arquivo: {OUT.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
