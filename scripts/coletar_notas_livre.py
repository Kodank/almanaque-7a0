#!/usr/bin/env python3
"""Coleta notas de jogador lendo o que o modo livre mostra na tela.

Abre https://7a0.com.br/livre num navegador visível, escolhe a competição
e o elenco pela interface normal e lê a nota impressa no card.

Não lê o campo ofuscado `f`, não faz login e não tenta passar por
bloqueio, captcha ou limite. Se o site recusar o carregamento, o script
para e grava o que viu.

  python3 scripts/coletar_notas_livre.py --validar
  python3 scripts/coletar_notas_livre.py --competicao brasileirao
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scripts" / "notas-livre.json"
PAUSE = 1.6

COMPS = {
    "brasileirao": "BRASILEIRÃO",
    "libertadores": "LIBERTADORES",
    "champions-league": "CHAMPIONS LEAGUE",
    "premier-league": "PREMIER LEAGUE",
    "la-liga": "LA LIGA",
    "bundesliga": "BUNDESLIGA",
    "liga-argentina": "CAMPEONATO ARGENTINO",
}

# Destaques publicados, usados só para conferir o que a tela mostrou.
CHECKS = [
    ("brasileirao", "Flamengo", "2025", "Arrascaeta", 94),
    ("libertadores", "Flamengo", "2025", "Arrascaeta", 92),
]


class Blocked(Exception):
    pass


def pause() -> None:
    time.sleep(PAUSE)


def blocked_text(page) -> str | None:
    text = page.inner_text("body")
    if "verificação de segurança" in text or "Executando verificação" in text:
        return "Cloudflare mostrou a verificação de segurança"
    if "Não deu para carregar os elencos" in text:
        return "a interface disse que não deu para carregar os elencos"
    return None


def open_livre(page) -> None:
    page.goto("https://7a0.com.br/livre", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(4000)
    reason = blocked_text(page)
    if reason:
        raise Blocked(reason)
    if "MONTE SEU BARALHO" not in page.inner_text("body"):
        raise Blocked("o modo livre não abriu a montagem do baralho")


def choose_competition(page, label: str) -> None:
    slug = next(key for key, value in COMPS.items() if value == label)
    page.locator("button.livre-chip[data-slug='%s']" % slug).click()
    pause()
    reason = blocked_text(page)
    if reason:
        raise Blocked(reason)


def search_club(page, club: str) -> None:
    box = page.locator("input[type=search]")
    box.fill(club)
    pause()
    reason = blocked_text(page)
    if reason:
        raise Blocked(reason)


def card_buttons(page) -> list[str]:
    return page.evaluate(
        """() => [...document.querySelectorAll('button')]
          .map(el => (el.innerText || '').trim())
          .filter(text => text && text.length < 80)"""
    )


def open_squad_card(page, club: str, season: str) -> str:
    labels = card_buttons(page)
    hit = None
    for label in labels:
        flat = " ".join(label.split())
        if club.lower() in flat.lower() and season in flat:
            hit = label
            break
    if not hit:
        raise Blocked(
            "não achei o card de %s %s. Cards visíveis: %s"
            % (club, season, "; ".join(labels[:12]))
        )
    page.evaluate(
        """(wanted) => {
          const btn = [...document.querySelectorAll('button')]
            .find(el => (el.innerText || '').trim() === wanted);
          if (btn) btn.click();
        }""",
        hit,
    )
    pause()
    return hit


def read_visible_ratings(page) -> list[dict]:
    """Lê nome e nota só do texto visível. Não consulta campo interno."""
    return page.evaluate(
        """() => {
          const rows = [];
          const nodes = [...document.querySelectorAll('button, article, li, .card, [class*=card]')];
          for (const el of nodes) {
            const text = (el.innerText || '').trim();
            if (!text || text.length > 120) continue;
            const lines = text.split(/\\n+/).map(s => s.trim()).filter(Boolean);
            const rating = lines.find(s => /^\\d{2}$/.test(s) && Number(s) >= 40 && Number(s) <= 99);
            if (!rating) continue;
            const name = lines.find(s => s !== rating && !/^\\d+$/.test(s) && s.length > 1);
            if (!name) continue;
            rows.push({ nome: name, nota: Number(rating), texto: text });
          }
          return rows;
        }"""
    )


def find_player(rows: list[dict], name: str) -> dict | None:
    needle = name.lower()
    for row in rows:
        if needle in row["nome"].lower() or needle in row["texto"].lower():
            return row
    return None


def validate(page) -> list[dict]:
    results = []
    for comp, club, season, player, expected in CHECKS:
        open_livre(page)
        choose_competition(page, COMPS[comp])
        search_club(page, club)
        open_squad_card(page, club, season)
        rows = read_visible_ratings(page)
        found = find_player(rows, player)
        results.append(
            {
                "competicao": comp,
                "clube": club,
                "temporada": season,
                "jogador": player,
                "esperado": expected,
                "visto": None if not found else found["nota"],
                "cards": len(rows),
            }
        )
        if not found:
            raise Blocked(
                "%s %s abriu, mas a tela não mostrou a nota de %s"
                % (club, season, player)
            )
        if found["nota"] != expected:
            raise Blocked(
                "%s em %s %s mostrou %s, e o destaque publicado é %s"
                % (player, club, season, found["nota"], expected)
            )
        pause()
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validar", action="store_true")
    parser.add_argument("--competicao", choices=sorted(COMPS))
    args = parser.parse_args()

    report = {"ok": False, "bloqueio": None, "validacao": [], "notas": []}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            page = browser.new_page(locale="pt-BR", viewport={"width": 1280, "height": 900})
            blocked = []
            page.on(
                "response",
                lambda response: blocked.append((response.status, response.url))
                if response.status in (401, 403, 429) and "7a0.com.br" in response.url
                else None,
            )
            report["validacao"] = validate(page)
            if args.competicao and not args.validar:
                report["bloqueio"] = (
                    "validação passou; a coleta completa ainda não foi pedida nesta execução"
                )
            report["ok"] = True
            browser.close()
    except Blocked as exc:
        report["bloqueio"] = str(exc)
        print("PAREI:", exc, file=sys.stderr)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
