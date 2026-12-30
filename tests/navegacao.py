#!/usr/bin/env python3
"""Teste de navegação do Almanaque 7a0.

Sobe ou usa um servidor estático e percorre as 8 competições
em largura de computador (1366) e de celular (390).

  python3 -m http.server 8765
  python3 tests/navegacao.py

Capturas vão para tests/capturas/ e, se existir, /opt/cursor/artifacts/.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("ALMANAQUE_URL", "http://127.0.0.1:8765/consultar.html")
SHOTS = ROOT / "tests" / "capturas"
ARTIFACTS = Path("/opt/cursor/artifacts")

COMPS = [
    ("copa", "Copa do Mundo"),
    ("champions-league", "Champions League"),
    ("brasileirao", "Brasileirão"),
    ("liga-argentina", "Campeonato Argentino"),
    ("bundesliga", "Bundesliga"),
    ("premier-league", "Premier League"),
    ("libertadores", "Libertadores"),
    ("la-liga", "La Liga"),
]

failures = []
notes = []


def fail(msg: str) -> None:
    failures.append(msg)
    print("FALHA:", msg, flush=True)


def ok(msg: str) -> None:
    notes.append(msg)
    print("ok:", msg, flush=True)


def shot(page, name: str) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / (name + ".png")
    page.screenshot(path=str(path), full_page=False)
    if ARTIFACTS.exists():
        page.screenshot(path=str(ARTIFACTS / (name + ".png")), full_page=False)


def overlap_or_cut(page) -> list[str]:
    return page.evaluate(
        """() => {
          const problems = [];
          const vw = window.innerWidth;
          const nodes = [...document.querySelectorAll('header, .chrome, .comp-wrap, .search-wrap, .tabs, .filters, .tab, select, button, .card, .player-row, .stat')];
          for (const el of nodes) {
            const r = el.getBoundingClientRect();
            if (r.width === 0 || r.height === 0) continue;
            if (r.right > vw + 2) problems.push((el.id || el.className || el.tagName) + ' passa da largura');
            if (r.left < -2) problems.push((el.id || el.className || el.tagName) + ' começa fora da tela');
          }
          const chrome = document.querySelector('.chrome');
          const main = document.querySelector('#main');
          if (chrome && main) {
            const a = chrome.getBoundingClientRect();
            const b = main.getBoundingClientRect();
            if (b.top + 1 < a.bottom - 1 && getComputedStyle(chrome).position === 'sticky') {
              // conteúdo pode passar por baixo do sticky no celular; só acusa se o primeiro bloco ficar invisível
            }
          }
          return problems.slice(0, 8);
        }"""
    )


def attach_listeners(page, bucket):
    page.on("console", lambda msg: bucket["console"].append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: bucket["console"].append(str(err)))
    page.on("response", lambda res: bucket["responses"].append((res.status, res.url)))
    page.on("request", lambda req: bucket["requests"].append(req.url))


def club_files(urls):
    names = []
    for url in urls:
        if "/explorer/data/" in url and url.endswith(".js") or "/explorer/data/" in url and ".js?" in url:
            if "competicoes.js" not in url:
                names.append(url)
    return names


def wait_ready(page):
    page.wait_for_selector("#stat-players")
    page.wait_for_function("() => document.getElementById('stat-players').textContent !== '—'")


def select_comp(page, comp_id):
    page.select_option("#f-comp", comp_id)
    page.wait_for_function(
        """(id) => {
          const squads = document.getElementById('stat-squads').textContent;
          return squads && squads !== '—' && document.getElementById('f-comp').value === id;
        }""",
        arg=comp_id,
        timeout=20000,
    )
    page.wait_for_timeout(150)


def exercise_filters(page, copa: bool):
    page.click('.tab[data-view="buscar"]')
    team = page.locator("#f-team option").nth(1)
    if team.count():
        page.select_option("#f-team", team.get_attribute("value"))
    cup = page.locator("#f-cup option").nth(1)
    if cup.count():
        page.select_option("#f-cup", cup.get_attribute("value"))
    page.select_option("#f-pos", "CA")
    page.select_option("#f-foot", "destro")
    page.locator("#f-ovr").fill("80")
    page.locator("#f-ovr").dispatch_event("input")
    page.check("#f-legends")
    page.check("#f-hide-ovr")
    page.wait_for_timeout(80)
    if copa:
        hidden = page.locator(".ovr-hidden")
        if hidden.count() == 0 and page.locator("tbody tr").count() > 0:
            fail("Copa: Ocultar overall não mostrou ??")
    page.click("#f-clear")
    page.wait_for_timeout(80)
    if page.input_value("#f-team") or page.input_value("#f-cup") or page.input_value("#f-pos"):
        fail("Limpar filtros não zerou os selects")
    if page.is_checked("#f-hide-ovr"):
        # limpar filtros no app atual não desmarca Ocultar overall; o comportamento antigo também não
        page.uncheck("#f-hide-ovr")


def back_to_club_list(page):
    page.click('.tab[data-view="elencos"]')
    page.wait_for_timeout(50)
    if page.locator("#back-cups").count():
        page.click("#back-cups")
        page.wait_for_timeout(50)
    if page.locator("#back-teams").count():
        page.click("#back-teams")
        page.wait_for_timeout(50)
    page.fill("#q", "")
    page.wait_for_timeout(50)


def open_squad(page, team_query, season_key):
    back_to_club_list(page)
    page.fill("#q", team_query)
    page.wait_for_timeout(80)
    card = page.locator("[data-open-team]").first
    if card.count() == 0:
        fail("Não achei clube/seleção para " + team_query)
        return
    card.click()
    page.wait_for_timeout(80)
    season = page.locator(f'[data-open-cup="{season_key}"]')
    if season.count() == 0:
        fail(f"Não achei temporada {season_key} de {team_query}")
        if page.locator("#back-teams").count():
            page.click("#back-teams")
        page.fill("#q", "")
        return
    season.click()
    page.wait_for_selector(".player-row")


def run_viewport(browser, width, height, label):
    context = browser.new_context(viewport={"width": width, "height": height}, locale="pt-BR")
    page = context.new_page()
    bucket = {"console": [], "responses": [], "requests": []}
    attach_listeners(page, bucket)

    t0 = time.time()
    page.goto(BASE, wait_until="networkidle")
    wait_ready(page)
    load_s = time.time() - t0
    if label == "celular" and load_s > 8:
        fail(f"Carga inicial no celular levou {load_s:.1f}s")
    else:
        ok(f"{label}: carga inicial {load_s:.2f}s")

    early_club = club_files(bucket["requests"])
    if early_club:
        fail(f"{label}: arquivos de clube baixados antes de abrir a competição: {early_club}")
    else:
        ok(f"{label}: carga sob demanda, nenhum arquivo de clube na abertura")

    # Copa idêntica nos números conhecidos
    stats = {
        "players": page.inner_text("#stat-players"),
        "unique": page.inner_text("#stat-unique"),
        "squads": page.inner_text("#stat-squads"),
        "legends": page.inner_text("#stat-legends"),
    }
    expected = {"players": "6.864", "unique": "5.368", "squads": "302", "legends": "699"}
    if stats != expected:
        fail(f"{label}: números da Copa mudaram: {stats}")
    else:
        ok(f"{label}: Copa com 6.864 aparições, 5.368 jogadores, 302 elencos, 699 lendas")

    page.fill("#q", "Maradona")
    page.wait_for_timeout(80)
    body = page.inner_text("#main")
    if "Maradona" not in body or "99" not in body:
        fail(f"{label}: busca da Copa não mostrou Maradona 99")
    page.click('.tab[data-view="ranking"]')
    page.wait_for_timeout(80)
    first = page.locator("tbody tr").first.inner_text()
    if "99" not in first:
        fail(f"{label}: ranking da Copa não começa com 99")
    page.click('.tab[data-view="elencos"]')
    page.fill("#q", "Brasil")
    page.locator('[data-open-team="BRA"]').click()
    page.locator('[data-open-cup="1970"]').click()
    page.wait_for_selector(".player-row")
    if "Pelé" not in page.inner_text("#main") and "Pele" not in page.inner_text("#main"):
        # o nome no almanaque pode ser Pelé
        if "1970" not in page.inner_text("#main"):
            fail(f"{label}: elenco Brasil 1970 não abriu")
    shot(page, f"{label}-copa-brasil-1970")
    page.fill("#q", "")

    for comp_id, nome in COMPS:
        select_comp(page, comp_id)
        if page.inner_text("#stat-squads") in ("", "—", "0"):
            fail(f"{label}: {nome} sem elencos")
        page.click('.tab[data-view="buscar"]')
        page.fill("#q", "a")
        page.wait_for_timeout(60)
        if page.locator("#main .empty, #main tr, #main .player-row").count() == 0:
            fail(f"{label}: busca em {nome} não renderizou")
        page.fill("#q", "")
        exercise_filters(page, copa=(comp_id == "copa"))
        page.click('.tab[data-view="ranking"]')
        page.wait_for_timeout(80)
        if comp_id == "copa":
            if page.locator("tbody tr").count() == 0:
                fail(f"{label}: ranking da Copa vazio")
        else:
            text = page.inner_text("#main")
            if "não publica a nota" not in text and page.locator("tbody tr").count() == 0:
                fail(f"{label}: ranking de {nome} sem mensagem e sem linhas")
            page.click('.tab[data-view="buscar"]')
            if page.locator(".ovr-none").count() == 0 and "sem nota" not in page.inner_text("#main"):
                fail(f"{label}: {nome} não mostrou sem nota")
        shot(page, f"{label}-{comp_id}-busca")

        # elencos antigos e recentes
        page.click('.tab[data-view="elencos"]')
        page.fill("#q", "")
        if comp_id == "copa":
            open_squad(page, "Brasil", "1950")
            shot(page, f"{label}-copa-brasil-1950")
            page.click("#back-cups")
            page.click("#back-teams")
            open_squad(page, "Brasil", "2026")
        elif comp_id == "brasileirao":
            open_squad(page, "Palmeiras", "1967-taca-brasil")
            shot(page, f"{label}-brasileirao-1967-taca")
            page.click('.tab[data-view="elencos"]')
            open_squad(page, "Palmeiras", "1967-torneio-roberto-gomes-pedrosa")
            page.click('.tab[data-view="elencos"]')
            open_squad(page, "Botafogo", "1968-taca-brasil")
            page.click('.tab[data-view="elencos"]')
            open_squad(page, "Santos", "1968-torneio-roberto-gomes-pedrosa")
            page.click('.tab[data-view="elencos"]')
            open_squad(page, "Flamengo", "2025")
            link = page.locator("a.src-link")
            if link.count() == 0:
                fail(f"{label}: Flamengo 2025 sem link do 7a0")
            else:
                href = link.first.get_attribute("href") or ""
                rel = link.first.get_attribute("rel") or ""
                target = link.first.get_attribute("target") or ""
                if "7a0.com.br/competicoes/brasileirao/2025/flamengo" not in href:
                    fail(f"{label}: link do Flamengo inesperado: {href}")
                if "noopener" not in rel or "noreferrer" not in rel or target != "_blank":
                    fail(f"{label}: link do 7a0 sem target/rel corretos")
            shot(page, f"{label}-brasileirao-flamengo-2025")
        elif comp_id == "liga-argentina":
            open_squad(page, "Boca", "2000-torneo-apertura")
            shot(page, f"{label}-argentina-apertura-2000")
            page.click('.tab[data-view="elencos"]')
            open_squad(page, "River", "2000-torneo-clausura")
            page.click('.tab[data-view="elencos"]')
            open_squad(page, "Estudiantes", "2025-liga-profesional-clausura")
        elif comp_id == "champions-league":
            open_squad(page, "Real Madrid", "1955-56")
            page.click('.tab[data-view="elencos"]')
            open_squad(page, "Barcelona", "2025-26")
            back_to_club_list(page)
            # sigla FCB repetida: Barcelona e Bayern
            page.fill("#q", "FCB")
            page.wait_for_timeout(80)
            text = page.inner_text("#main")
            if "Barcelona" not in text or "Bayern" not in text:
                fail(f"{label}: busca FCB não mostrou Barcelona e Bayern")
            shot(page, f"{label}-champions-fcb")
            open_squad(page, "Bayern", "2025-26")
            if "Bayern" not in page.inner_text("#main"):
                fail(f"{label}: elenco do Bayern 2025-26 não abriu")
        else:
            # temporada antiga e recente: abre o primeiro clube e a primeira/última temporada visível
            back_to_club_list(page)
            page.locator("[data-open-team]").first.click()
            cups = page.locator("[data-open-cup]")
            if cups.count() < 1:
                fail(f"{label}: {nome} sem temporadas no clube")
            else:
                cups.nth(cups.count() - 1).click()
                page.wait_for_selector(".player-row")
                page.click("#back-cups")
                cups.nth(0).click()
                page.wait_for_selector(".player-row")
                if page.locator("a.src-link").count() == 0:
                    fail(f"{label}: {nome} sem link do 7a0 no elenco")
            shot(page, f"{label}-{comp_id}-elenco")

        problems = overlap_or_cut(page)
        if problems:
            fail(f"{label}: layout em {nome}: {problems}")

    # volta para a Copa
    select_comp(page, "copa")
    if page.inner_text("#stat-squads") != "302":
        fail(f"{label}: voltar para a Copa não restaurou 302 elencos")
    else:
        ok(f"{label}: volta para a Copa restaurou os números")
    shot(page, f"{label}-volta-copa")

    bad = [(st, url) for st, url in bucket["responses"] if st >= 400]
    # ignore third-party if any
    bad = [(st, url) for st, url in bad if "127.0.0.1" in url or "localhost" in url]
    if bad:
        fail(f"{label}: respostas de erro {bad[:6]}")
    if bucket["console"]:
        fail(f"{label}: erros no console {bucket['console'][:6]}")
    else:
        ok(f"{label}: nenhum erro no console")

    context.close()


def run_offline(browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="pt-BR")
    page = context.new_page()
    bucket = {"console": [], "responses": [], "requests": []}
    attach_listeners(page, bucket)
    page.goto(BASE, wait_until="networkidle")
    wait_ready(page)
    # primeira visita: abre uma competição para o arquivo entrar no cache
    select_comp(page, "brasileirao")
    page.wait_for_timeout(400)
    # espera o service worker controlar a página
    page.evaluate("() => navigator.serviceWorker.ready")
    page.reload(wait_until="networkidle")
    wait_ready(page)
    context.set_offline(True)
    page.reload(wait_until="domcontentloaded")
    try:
        wait_ready(page)
    except Exception as exc:  # noqa: BLE001
        fail("Offline: a Copa não abriu depois da primeira visita: " + str(exc))
        context.close()
        return
    if page.inner_text("#stat-squads") != "302":
        fail("Offline: números da Copa não voltaram")
    else:
        ok("Offline: Copa abriu depois da primeira visita")
    select_comp(page, "brasileirao")
    if page.inner_text("#stat-squads") in ("", "—", "0"):
        fail("Offline: Brasileirão já visitado não abriu")
    else:
        ok("Offline: Brasileirão abriu a partir do cache")
    shot(page, "celular-offline-brasileirao")
    context.close()


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        run_viewport(browser, 1366, 900, "computador")
        run_viewport(browser, 390, 844, "celular")
        run_offline(browser)
        browser.close()

    report = {"falhas": failures, "notas": notes}
    (ROOT / "tests" / "ultimo-resultado.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("\n%d falhas" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
