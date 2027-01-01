#!/usr/bin/env python3
"""Regressão do índice de identidade dos jogadores."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "explorer" / "data" / "jogadores.js"


def load_index() -> dict[str, list[str]]:
    text = INDEX.read_text(encoding="utf-8")
    groups = json.loads(text[len("window.S70J=") : -2])
    by_key = {}
    for group in groups:
        for key in group[1:]:
            by_key[key] = group[1:]
    return by_key


def same(by_key: dict[str, list[str]], left: str, right: str) -> bool:
    group = by_key.get(left) or []
    return right in group


def main() -> int:
    by_key = load_index()
    failures = []

    separados = [
        ("a:raul-alfredo-maradona", "c:diego-maradona"),
        ("b:celso-vieira", "c:patrick-vieira"),
        ("c:trevor-sinclair", "p:scott-sinclair"),
        ("p:marcos-alonso-1990", "b:junior-alonso"),
        ("e:oscar-de-marcos", "b:marcos-martins"),
        ("l:tomas-martinez", "l:roman-martinez"),
        ("l:tomas-martinez", "l:osvaldo-martinez"),
        ("l:tomas-martinez", "b:martinez-1980"),
        ("a:raul-martinez", "c:eulogio-martinez"),
        ("c:atilio-lopez", "a:alfredo-lopez"),
        ("a:roque-caballero", "c:luis-caballero"),
        ("c:orlando-de-la-torre", "l:humboldt-de-la-torre"),
        ("a:geronimo-jorge-parra", "c:jose-parra"),
        ("b:fabinho-1970", "b:fabinho-1976"),
        ("b:fabinho-1970", "b:fabinho-1980"),
        ("b:fabinho-1976", "b:fabinho-1980"),
        ("b:renan-1985", "b:renan-1990"),
        ("b:michel-1990-03", "b:michel-footballer-born-2003"),
        ("e:carlos-munoz-1961", "l:carlos-munoz-1964"),
        ("b:alex", "b:alex-1999"),
        ("b:alex", "b:alex-cruzeiro-2014"),
        ("b:alex-1999", "b:alex-cruzeiro-2014"),
        ("b:sergio-vitoria-1998", "b:julio-sergio"),
        ("b:sergio-1970", "b:julio-sergio"),
        ("h:sergio", "b:paulo-sergio-atletico-mineiro-1991"),
        ("e:enzo-fernandez-1995", "c:enzo-fernandez"),
        ("b:careca", "b:careca-1964"),
        ("c:danilo", "c:danilo-volante"),
        ("c:ederson", "c:ederson-jose"),
        ("c:gary-stevens", "c:gary-stevens-tottenham"),
        ("b:miranda", "b:paulo-miranda-gremio-2018"),
        ("c:oscar@2014", "b:oscar"),
        ("c:oscar@2014", "c:oscar@1978"),
        ("c:julio-cesar@2006", "b:julio-cesar"),
        ("c:julio-cesar@2006", "c:julio-cesar@1986"),
        ("c:julio-cesar@2006", "d:julio-cesar"),
    ]
    juntos = [
        ("h:lionel-messi", "c:lionel-messi"),
        ("h:lionel-messi", "e:lionel-messi"),
        ("p:cristiano-ronaldo", "c:cristiano-ronaldo"),
        ("p:cristiano-ronaldo", "e:cristiano-ronaldo"),
        ("p:cristiano-ronaldo", "h:cristiano-ronaldo"),
        ("b:giorgian-de-arrascaeta", "c:giorgian-de-arrascaeta"),
        ("b:pele", "c:pele"),
        ("a:alfredo-di-stefano", "e:alfredo-di-stefano"),
        ("b:neymar", "c:neymar"),
        ("b:neymar", "h:neymar"),
        ("c:daniel-alves", "c:dani-alves"),
        ("c:elkjaer-preben", "d:elkjaer-preben"),
        ("c:karlheinz-forster", "d:karlheinz-forster"),
        ("c:giovani-dos-santos", "h:giovani-dos-santos"),
        ("c:alan-ball", "p:alan-ball"),
        ("c:laudrup-michael", "e:michael-laudrup"),
        ("c:oscar@1978", "b:oscar"),
        ("c:julio-cesar@1986", "b:julio-cesar"),
        ("c:julio-cesar@1986", "d:julio-cesar"),
    ]

    for left, right in separados:
        if same(by_key, left, right):
            failures.append(f"juntos indevidamente: {left} e {right}")
    for left, right in juntos:
        if not same(by_key, left, right):
            failures.append(f"deveriam estar juntos: {left} e {right}")

    oscar = by_key.get("b:oscar") or []
    if "c:oscar@1978" not in oscar or "c:oscar@2014" in oscar or "c:oscar" in oscar:
        failures.append("Oscar zagueiro ficou misturado com o meia Oscar")
    julio = by_key.get("b:julio-cesar") or []
    if "c:julio-cesar@1986" not in julio or "c:julio-cesar@2006" in julio or "c:julio-cesar" in julio:
        failures.append("Júlio César zagueiro ficou misturado com o goleiro")

    # Racing Club e Racing de Córdoba são clubes diferentes.
    if "a:luis-amuchastegui" not in by_key or "a:roberto-perfumo" not in by_key:
        failures.append("índice sem os jogadores dos dois Racings")
    elif same(by_key, "a:luis-amuchastegui", "a:roberto-perfumo"):
        failures.append("jogador do Racing de Córdoba misturado com o Racing Club")
    if not same(by_key, "l:roberto-perfumo", "a:roberto-perfumo"):
        failures.append("Roberto Perfumo do Racing Club ficou separado entre Libertadores e Argentino")
    if not same(by_key, "l:luis-amuchastegui", "a:luis-amuchastegui"):
        failures.append("Luis Amuchástegui do Racing de Córdoba ficou separado da Libertadores")

    size = INDEX.stat().st_size
    if size > 1_500_000:
        failures.append(f"índice grande demais: {size} bytes")

    for msg in failures:
        print("FALHA:", msg)
    if failures:
        print(len(failures), "falhas")
        return 1
    print("ok: casos separados e juntos conferidos")
    print("ok: índice com", size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
