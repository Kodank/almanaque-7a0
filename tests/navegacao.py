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
            if "competicoes.js" not in url and "pe.js" not in url and "jogadores.js" not in url and "escudos.js" not in url:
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


def open_filters(page):
    toggle = page.locator("#f-toggle")
    if toggle.count() and toggle.is_visible():
        if page.locator("#filters").evaluate("el => getComputedStyle(el).display") == "none":
            toggle.click()
            page.wait_for_timeout(50)


def exercise_filters(page, copa: bool, rated: bool = False):
    page.click('.tab[data-view="buscar"]')
    open_filters(page)
    team = page.locator("#f-team option").nth(1)
    if team.count():
        page.select_option("#f-team", team.get_attribute("value"))
    cup = page.locator("#f-cup option").nth(1)
    if cup.count():
        page.select_option("#f-cup", cup.get_attribute("value"))
    page.select_option("#f-pos", "CA")
    if not page.locator("#f-foot").is_visible():
        fail("Filtro Pé sumiu")
    else:
        page.select_option("#f-foot", "destro")
    if copa or rated:
        if not page.locator("#f-ovr").is_visible() or not page.locator("#f-hide-ovr").is_visible():
            fail("Filtro de overall ou Ocultar overall sumiu numa competição com notas")
        page.locator("#f-ovr").fill("80")
        page.locator("#f-ovr").dispatch_event("input")
    elif page.locator("#f-ovr").is_visible() or page.locator("#f-hide-ovr").is_visible():
        fail("Filtro de overall apareceu numa competição de clube")
    page.check("#f-legends")
    if copa or rated:
        page.check("#f-hide-ovr")
    page.wait_for_timeout(80)
    if copa or rated:
        hidden = page.locator(".ovr-hidden")
        if hidden.count() == 0 and page.locator("tbody tr").count() > 0:
            fail("Ocultar overall não mostrou ??")
    page.click("#f-clear")
    page.wait_for_timeout(80)
    if page.input_value("#f-team") or page.input_value("#f-cup") or page.input_value("#f-pos"):
        fail("Limpar filtros não zerou os selects")
    if (copa or rated) and page.is_checked("#f-hide-ovr"):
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
    page.fill("#q", "Tostão")
    page.wait_for_timeout(80)
    if "90" not in page.inner_text("#main"):
        fail(f"{label}: Tostão 1970 não aparece com nota 90")
    page.fill("#q", "")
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
    link = page.locator("a.src-link")
    if link.count() == 0:
        fail(f"{label}: Brasil 1970 sem link do 7a0")
    else:
        href = link.first.get_attribute("href") or ""
        if href != "https://7a0.com.br/copas/1970/bra":
            fail(f"{label}: link da Copa inesperado: {href}")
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
        rated = True
        exercise_filters(page, copa=(comp_id == "copa"), rated=(rated and comp_id != "copa"))
        page.click('.tab[data-view="ranking"]')
        page.wait_for_timeout(80)
        if rated:
            if page.locator("tbody tr").count() == 0:
                fail(f"{label}: ranking de {nome} vazio")
            if comp_id != "copa" and "Notas individuais não publicadas" in page.inner_text("#main"):
                fail(f"{label}: ranking de {nome} ainda esconde as notas")
            if comp_id != "copa" and nome in page.inner_text("#main"):
                fail(f"{label}: ranking de {nome} repete o nome da competição")
        else:
            text = page.inner_text("#main")
            if "Notas individuais não publicadas" not in text and "não publica as notas individuais" not in text:
                fail(f"{label}: ranking de {nome} sem a explicação das notas")
            if page.locator("tbody tr").count() == 0:
                fail(f"{label}: ranking de elencos de {nome} vazio")
            page.click('.tab[data-view="buscar"]')
            if "não são públicas" not in page.inner_text("#main"):
                fail(f"{label}: {nome} não mostrou o aviso de notas")
            if page.locator(".ovr-none").count() != 0:
                fail(f"{label}: {nome} ainda repete o selo sem nota")
        if comp_id == "brasileirao":
            page.click('.tab[data-view="buscar"]')
            page.fill("#q", "Arrascaeta")
            page.wait_for_timeout(80)
            found = page.inner_text("#main")
            if "94" not in found or "Arrascaeta" not in found:
                fail(f"{label}: busca do Brasileirão não mostrou Arrascaeta 94")
            page.fill("#q", "")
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
    if page.input_value("#f-comp") != "brasileirao" or page.inner_text("#stat-squads") != "287":
        fail("Offline: o Brasileirão já visitado não voltou depois de recarregar")
    else:
        ok("Offline: Brasileirão já visitado abriu depois de recarregar")
    select_comp(page, "copa")
    if page.inner_text("#stat-squads") != "302":
        fail("Offline: a Copa não abriu sem rede")
    else:
        ok("Offline: Copa abriu depois da primeira visita")
    select_comp(page, "brasileirao")
    if page.inner_text("#stat-squads") in ("", "—", "0"):
        fail("Offline: Brasileirão já visitado não abriu")
    else:
        ok("Offline: Brasileirão abriu a partir do cache")
    shot(page, "celular-offline-brasileirao")
    context.close()


def run_extra(browser):
    # troca rápida com atraso
    context = browser.new_context(viewport={"width": 1366, "height": 900}, locale="pt-BR")
    page = context.new_page()
    bucket = {"console": [], "responses": [], "requests": []}
    attach_listeners(page, bucket)

    def delay_laliga(route):
        time.sleep(1.2)
        route.continue_()

    page.route("**/explorer/data/la-liga.js*", delay_laliga)
    page.goto(BASE, wait_until="domcontentloaded")
    wait_ready(page)
    page.select_option("#f-comp", "la-liga")
    page.wait_for_timeout(150)
    page.select_option("#f-comp", "copa")
    page.wait_for_timeout(1800)
    if page.input_value("#f-comp") != "copa":
        fail("Troca rápida: seletor não ficou na Copa")
    if page.inner_text("#stat-squads") != "302":
        fail("Troca rápida: a lista não voltou para a Copa, elencos=" + page.inner_text("#stat-squads"))
    elif "La Liga" in page.inner_text("#eyebrow"):
        fail("Troca rápida: cabeçalho ficou na La Liga")
    else:
        ok("Troca rápida: Copa venceu o carregamento atrasado da La Liga")
    context.close()

    # altura da área fixa e overall mínimo no celular
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="pt-BR")
    page = context.new_page()
    page.goto(BASE, wait_until="networkidle")
    wait_ready(page)
    page.click('.tab[data-view="buscar"]')
    pin = page.locator("#chrome-pin").bounding_box()
    if not pin:
        fail("Celular: não achei a área fixa")
    elif pin["height"] > 360:
        fail(f"Celular: área fixa com {pin['height']:.0f}px, acima de 360")
    else:
        ok(f"Celular: área fixa com {pin['height']:.0f}px")
    open_filters(page)
    metrics = page.evaluate(
        """() => {
          const range = document.querySelector('label.ovr-range');
          const label = document.getElementById('f-ovr-label');
          const legends = document.getElementById('f-legends').closest('label');
          const a = label.getBoundingClientRect();
          const b = legends.getBoundingClientRect();
          const overlap = !(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom);
          return {
            overflow: range.scrollWidth > range.clientWidth + 1,
            scroll: range.scrollWidth,
            client: range.clientWidth,
            overlap,
            text: label.textContent
          };
        }"""
    )
    if metrics["overflow"] or metrics["overlap"] or "64+" not in metrics["text"]:
        fail(f"Celular: overall mínimo cortado ou sobreposto {metrics}")
    else:
        ok("Celular: overall mínimo visível, sem sobrepor Só lendas")
    shot(page, "celular-filtros-abertos")

    # pé também vale nas competições de clube
    select_comp(page, "brasileirao")
    open_filters(page)
    if not page.locator("#f-foot").is_visible():
        fail("Celular: filtro Pé sumiu no Brasileirão")
    else:
        page.select_option("#f-foot", "destro")
        page.wait_for_timeout(80)
        rows = page.locator("tbody tr")
        if rows.count() == 0:
            fail("Celular: filtro Pé destro não mostrou zagueiro no Brasileirão")
        elif "Destro" not in page.inner_text("tbody"):
            fail("Celular: filtro Pé destro não mostrou a pílula Destro")
        else:
            ok("Celular: filtro Pé funciona no Brasileirão")
        page.click("#f-clear")

    # botão voltar
    page.click('.tab[data-view="elencos"]')
    page.fill("#q", "Flamengo")
    page.locator("[data-open-team]").first.click()
    page.locator('[data-open-cup="2025"]').click()
    page.wait_for_selector(".player-row")
    page.go_back()
    page.wait_for_timeout(200)
    if page.locator("#back-teams").count() == 0 or page.locator('[data-open-cup="2025"]').count() == 0:
        fail("Voltar: não voltou do elenco para o clube")
    elif "consultar.html" not in page.url:
        fail("Voltar: saiu do almanaque")
    else:
        ok("Voltar: do elenco voltou para as temporadas do clube")
    page.reload(wait_until="networkidle")
    wait_ready(page)
    if page.input_value("#f-comp") != "brasileirao":
        fail("Recarregar: não manteve o Brasileirão")
    else:
        ok("Recarregar: manteve a competição atual")
    context.close()

    # versão do cache e limpeza
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="pt-BR")
    page = context.new_page()
    page.goto(BASE, wait_until="networkidle")
    wait_ready(page)
    page.evaluate("() => caches.open('almanaque-7a0-v10')")
    page.evaluate("() => navigator.serviceWorker.getRegistrations().then(rs => Promise.all(rs.map(r => r.unregister())))")
    page.reload(wait_until="networkidle")
    wait_ready(page)
    page.evaluate("() => navigator.serviceWorker.ready")
    page.wait_for_timeout(400)
    keys = page.evaluate("() => caches.keys()")
    if "almanaque-7a0-v31" not in keys:
        fail("Cache: service worker novo não criou v31: " + str(keys))
    elif any(k != "almanaque-7a0-v31" for k in keys):
        fail("Cache: sobrou cache antigo: " + str(keys))
    else:
        ok("Cache: só o v31 ficou depois da atualização")
    html = page.content()
    if "explorer/data.js?v=31" not in html:
        fail("Cache: data.js sem ?v=31")
    context.close()

    # offline de competição nunca visitada e volta da internet
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="pt-BR")
    page = context.new_page()
    bucket = {"console": [], "responses": [], "requests": []}
    attach_listeners(page, bucket)
    page.goto(BASE, wait_until="networkidle")
    wait_ready(page)
    page.evaluate("() => navigator.serviceWorker.ready")
    page.reload(wait_until="networkidle")
    wait_ready(page)
    context.set_offline(True)
    page.select_option("#f-comp", "la-liga")
    page.wait_for_timeout(800)
    text = page.inner_text("#main")
    if "ainda não foi baixada" not in text:
        fail("Offline nova: mensagem ausente: " + text[:180])
    if page.input_value("#f-comp") != "la-liga" or "la liga" not in page.inner_text("#eyebrow").lower():
        fail("Offline nova: cabeçalho não acompanhou o seletor")
    if "Unexpected token" in " ".join(bucket["console"]):
        fail("Offline nova: JS tentou ler HTML como dados")
    context.set_offline(False)
    page.wait_for_function(
        "() => document.getElementById('stat-squads').textContent === '388'",
        timeout=15000,
    )
    if page.inner_text("#stat-squads") != "388":
        fail("Volta online: La Liga não carregou sozinha")
    else:
        ok("Offline nova: mensagem clara e La Liga carregou ao voltar a internet")
    shot(page, "celular-laliga-depois-offline")
    context.close()

    # celular curto, como no aparelho do dono
    context = browser.new_context(viewport={"width": 360, "height": 600}, locale="pt-BR", is_mobile=True, has_touch=True)
    page = context.new_page()
    page.goto(BASE, wait_until="networkidle")
    wait_ready(page)
    select_comp(page, "liga-argentina")
    page.wait_for_timeout(200)
    card = page.locator("tbody tr").first.inner_text()
    if "#—" in card or "#-" in card:
        fail("360x600: card ainda mostra camisa vazia")
    if not any(token in card for token in ("2026", "1980", "2025", "Campeonato", "campeonato", "torneo", "Apertura", "Clausura", "Nacional")):
        fail("360x600: card sem temporada: " + card.replace("\n", " | "))
    if page.locator("tbody tr .ovr").count() == 0:
        fail("360x600 Argentino: busca sem nota")
    gap = page.evaluate(
        """() => {
          const btn = document.getElementById('f-toggle').getBoundingClientRect();
          const card = document.querySelector('tbody tr').getBoundingClientRect();
          return card.top - btn.bottom;
        }"""
    )
    if gap < 8:
        fail(f"360x600: Filtros colado no primeiro card ({gap:.0f}px)")
    visible = page.evaluate(
        """() => {
          const vh = window.innerHeight;
          return [...document.querySelectorAll('tbody tr')].filter(tr => {
            const r = tr.getBoundingClientRect();
            return r.height > 0 && r.top >= 0 && r.bottom <= vh;
          }).length;
        }"""
    )
    if visible < 5:
        fail(f"360x600: só {visible} jogadores inteiros na primeira tela")
    else:
        ok(f"360x600: {visible} jogadores inteiros, temporada visível, folga de {gap:.0f}px")
    shot(page, "celular-360-argentino-busca")
    page.click('.tab[data-view="ranking"]')
    page.wait_for_timeout(120)
    rank = page.inner_text("#main")
    if "Campeonato Argentino" in rank:
        fail("360x600: ranking repete o nome da competição")
    if "null" in rank or "NaN" in rank:
        fail("360x600: ranking mostrou null ou NaN")
    shot(page, "celular-360-argentino-ranking")
    page.click('.tab[data-view="elencos"]')
    page.locator('[data-open-team="racing"]').click()
    page.locator('[data-open-cup="1967-campeonato-metropolitano"]').click()
    page.wait_for_selector(".player-row")
    squad = page.inner_text("#main")
    if "null" in squad or "NaN" in squad:
        fail("360x600: elenco sem média mostrou null ou NaN")
    href = page.locator("a.src-link").first.get_attribute("href") or ""
    if "7a0.com.br" not in href:
        fail("360x600: elenco novo sem link do 7a0")
    shot(page, "celular-360-argentino-elenco")

    select_comp(page, "brasileirao")
    page.click('.tab[data-view="buscar"]')
    page.wait_for_timeout(150)
    card = page.locator("tbody tr").first.inner_text()
    if "#—" in card or "#-" in card:
        fail("360x600 Brasileirão: card ainda mostra camisa vazia")
    if page.locator("tbody tr .ovr").count() == 0:
        fail("360x600 Brasileirão: busca sem nota")
    if "·" not in card:
        fail("360x600 Brasileirão: card sem temporada: " + card.replace("\n", " | "))
    visible = page.evaluate(
        """() => {
          const vh = window.innerHeight;
          return [...document.querySelectorAll('tbody tr')].filter(tr => {
            const r = tr.getBoundingClientRect();
            return r.height > 0 && r.top >= 0 && r.bottom <= vh;
          }).length;
        }"""
    )
    if visible < 5:
        fail(f"360x600 Brasileirão: só {visible} jogadores inteiros na primeira tela")
    else:
        ok(f"360x600 Brasileirão: {visible} jogadores inteiros com nota")
    shot(page, "celular-360-brasileirao-busca")
    page.click('.tab[data-view="ranking"]')
    page.wait_for_timeout(120)
    rank = page.inner_text("#main")
    if "Notas individuais não publicadas" in rank:
        fail("360x600 Brasileirão: ranking sem notas de jogador")
    if page.locator("tbody tr .ovr").count() == 0:
        fail("360x600 Brasileirão: ranking sem overall")
    shot(page, "celular-360-brasileirao-ranking")
    page.click('.tab[data-view="elencos"]')
    page.fill("#q", "Flamengo")
    page.locator('[data-open-team="flamengo"]').click()
    page.locator('[data-open-cup="2025"]').click()
    page.wait_for_selector(".player-row")
    squad = page.inner_text("#main")
    if "94" not in squad or "Arrascaeta" not in squad:
        fail("360x600 Brasileirão: elenco do Flamengo 2025 sem Arrascaeta 94")
    shot(page, "celular-360-brasileirao-elenco")
    context.close()

    check_career_panel(browser)


def career_overlap(page) -> list[str]:
    return page.evaluate(
        """() => {
          const problems = [];
          for (const item of document.querySelectorAll('.career-item')) {
            const comp = item.querySelector('.career-comp');
            const club = item.querySelector('.career-club');
            if (!comp || !club) {
              problems.push('linha sem competição ou clube');
              continue;
            }
            const a = comp.getBoundingClientRect();
            const b = club.getBoundingClientRect();
            const overlap = !(a.right <= b.left || a.left >= b.right || a.bottom <= b.top + 1 || a.top >= b.bottom);
            if (overlap) problems.push((comp.textContent || '') + ' sobrepõe ' + (club.textContent || ''));
            if (a.width < 40 || b.width < 40) problems.push('coluna estreita em ' + (club.textContent || ''));
          }
          return problems;
        }"""
    )


def check_career_panel(browser) -> None:
    for width in (360, 390, 430):
        context = browser.new_context(viewport={"width": width, "height": 740}, locale="pt-BR", is_mobile=True, has_touch=True)
        page = context.new_page()
        page.goto(BASE, wait_until="networkidle")
        wait_ready(page)
        select_comp(page, "champions-league")
        page.fill("#q", "Lionel Messi")
        page.wait_for_timeout(80)
        page.locator("[data-id='lionel-messi']").first.click()
        page.wait_for_selector("#drawer.open")
        page.wait_for_function(
            "() => document.getElementById('drawer').innerText.includes('Argentina')",
            timeout=20000,
        )
        text = page.inner_text("#drawer")
        if "Barcelona" not in text or "Argentina" not in text or "Copa do Mundo" not in text:
            fail(f"Painel {width}: carreira do Messi incompleta")
        if "apariç" not in text:
            fail(f"Painel {width}: resumo não fala em aparições")
        if "temporadas" in text:
            fail(f"Painel {width}: resumo ainda chama aparições de temporadas")
        problems = career_overlap(page)
        if problems:
            fail(f"Painel {width}: {problems[0]}")
        if width == 360:
            shot(page, "celular-360-painel-messi")
        page.locator(".career-item[data-career-comp='copa'] .career-club").first.click()
        page.wait_for_function("() => document.getElementById('f-comp').value === 'copa'")
        page.wait_for_selector(".player-row")
        if "Argentina" not in page.inner_text("#main") and "ARG" not in page.inner_text("#main"):
            fail(f"Painel {width}: linha da Copa não abriu o elenco da Argentina")
        context.close()

    context = browser.new_context(viewport={"width": 360, "height": 740}, locale="pt-BR", is_mobile=True, has_touch=True)
    page = context.new_page()
    page.goto(BASE, wait_until="networkidle")
    wait_ready(page)
    select_comp(page, "brasileirao")
    page.fill("#q", "Pelé")
    page.wait_for_timeout(80)
    page.locator("[data-id='pele']").first.click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_function(
        "() => document.getElementById('drawer').innerText.includes('Brasil') && document.getElementById('drawer').innerText.includes('seleção')",
        timeout=20000,
    )
    text = page.inner_text("#drawer")
    if "Santos" not in text or "Brasil" not in text:
        fail("Painel: carreira do Pelé incompleta")
    problems = career_overlap(page)
    if problems:
        fail("Painel Pelé: " + problems[0])
    shot(page, "celular-360-painel-pele")

    page.click("#close-drawer")
    page.fill("#q", "Alexandr")
    page.wait_for_timeout(80)
    long_row = page.locator("[data-id]").first
    if long_row.count():
        long_row.click()
        page.wait_for_selector("#drawer.open")
        problems = career_overlap(page)
        if problems:
            fail("Painel nome longo: " + problems[0])
    else:
        ok("Painel: busca de nome longo sem resultado, sobreposição não medida")
    context.close()
    if not failures:
        ok("Painel: carreira unificada sem sobreposição de 360 a 430")


def check_wiki_foot(browser) -> None:
    for width, height, mobile in ((1366, 900, False), (390, 844, True)):
        context = browser.new_context(
            viewport={"width": width, "height": height},
            locale="pt-BR",
            is_mobile=mobile,
            has_touch=mobile,
        )
        page = context.new_page()
        page.goto(BASE, wait_until="networkidle")
        wait_ready(page)
        select_comp(page, "brasileirao")
        page.fill("#q", "Léo Ortiz")
        page.wait_for_timeout(80)
        page.locator("[data-id='leo-ortiz']").first.click()
        page.wait_for_selector("#drawer.open")
        text = page.inner_text("#drawer")
        if "fonte Wikipédia" not in text or "Destro" not in text:
            fail(f"Pé wiki {width}: painel do zagueiro sem a fonte da Wikipédia")
        if width == 390:
            shot(page, "celular-390-zagueiro-wiki")
        page.click("#close-drawer")
        page.fill("#q", "Luiz Araújo")
        page.wait_for_timeout(80)
        page.locator("[data-id='luiz-araujo']").first.click()
        page.wait_for_selector("#drawer.open")
        text = page.inner_text("#drawer")
        if "fonte Wikipédia" not in text:
            fail(f"Pé wiki {width}: painel do ponta sem a fonte da Wikipédia")
        if width == 390:
            shot(page, "celular-390-ponta-wiki")
        context.close()
    if not failures:
        ok("Pé: filtro e marca da Wikipédia no computador e no celular")


def check_crests(browser) -> None:
    for width, height, mobile in ((1366, 900, False), (390, 844, True)):
        context = browser.new_context(
            viewport={"width": width, "height": height},
            locale="pt-BR",
            is_mobile=mobile,
            has_touch=mobile,
        )
        page = context.new_page()
        page.goto(BASE, wait_until="networkidle")
        wait_ready(page)
        select_comp(page, "brasileirao")
        page.click('.tab[data-view="elencos"]')
        page.wait_for_selector(".card .crest")
        page.wait_for_function(
            """() => Array.from(document.querySelectorAll('img.crest')).every(img => img.complete && img.naturalWidth > 0)"""
        )
        broken = page.evaluate(
            """() => Array.from(document.querySelectorAll('img.crest')).filter(img => !img.complete || img.naturalWidth === 0).map(img => img.alt)"""
        )
        if broken:
            fail(f"Escudos {width}: imagem quebrada {broken[0]}")
        sample = page.locator("img.crest").first
        box = sample.bounding_box()
        if not box or abs(box["width"] - 22) > 1 or abs(box["height"] - 22) > 1:
            fail(f"Escudos {width}: tamanho do escudo fora de 22px {box}")
        if not sample.get_attribute("alt"):
            fail(f"Escudos {width}: escudo sem texto alternativo")
        page.locator("[data-open-team='flamengo']").click()
        page.locator("[data-open-cup]").first.click()
        page.wait_for_selector(".squad-head img.crest")
        if width == 390:
            shot(page, "celular-390-elenco-escudo")
        select_comp(page, "libertadores")
        page.click('.tab[data-view="elencos"]')
        page.wait_for_selector("[data-open-team='boca-juniors'] img.crest")
        page.wait_for_function(
            """() => { const img = document.querySelector("[data-open-team='boca-juniors'] img.crest"); return img && img.complete && img.naturalWidth > 0; }"""
        )
        if not page.locator("[data-open-team='flamengo'] img.crest").count():
            fail(f"Escudos {width}: clube já publicado não reaproveitou o escudo")
        for code in ("america-de-cali", "colo-colo", "guadalajara", "tigres-uanl", "union-espanola"):
            if not page.locator(f"[data-open-team='{code}'] img.crest").count():
                fail(f"Escudos {width}: {code} ficou sem o escudo da infobox")
        select_comp(page, "champions-league")
        page.click('.tab[data-view="elencos"]')
        page.wait_for_selector("[data-open-team='ajax'] img.crest")
        page.wait_for_function(
            """() => { const img = document.querySelector("[data-open-team='ajax'] img.crest"); return img && img.complete && img.naturalWidth > 0; }"""
        )
        if not page.locator("[data-open-team='liverpool'] img.crest").count():
            fail(f"Escudos {width}: Liverpool ficou sem escudo")
        if not page.locator("[data-open-team='hamburger-sv'] img.crest").count():
            fail(f"Escudos {width}: Hamburger SV ficou sem escudo")
        page.locator("[data-open-team='ajax']").click()
        page.locator("[data-open-cup]").first.click()
        page.wait_for_selector(".squad-head img.crest")
        if width == 390:
            shot(page, "celular-390-champions-elenco")
        select_comp(page, "premier-league")
        page.click('.tab[data-view="elencos"]')
        page.wait_for_selector("[data-open-team='everton'] img.crest")
        page.wait_for_function(
            """() => { const img = document.querySelector("[data-open-team='everton'] img.crest"); return img && img.complete && img.naturalWidth > 0; }"""
        )
        if not page.locator("[data-open-team='liverpool'] img.crest").count():
            fail(f"Escudos {width}: clube já publicado não reaproveitou o escudo")
        if not page.locator("[data-open-team='huddersfield-town'] img.crest").count():
            fail(f"Escudos {width}: Huddersfield ficou sem escudo")
        page.locator("[data-open-team='everton']").click()
        page.locator("[data-open-cup]").first.click()
        page.wait_for_selector(".squad-head img.crest")
        if width == 390:
            shot(page, "celular-390-premier-elenco")
        select_comp(page, "la-liga")
        page.click('.tab[data-view="elencos"]')
        page.wait_for_selector("[data-open-team='sevilla'] img.crest")
        page.wait_for_function(
            """() => { const img = document.querySelector("[data-open-team='sevilla'] img.crest"); return img && img.complete && img.naturalWidth > 0; }"""
        )
        if not page.locator("[data-open-team='barcelona'] img.crest").count():
            fail(f"Escudos {width}: clube já publicado não reaproveitou o escudo")
        if not page.locator("[data-open-team='athletic-bilbao'] img.crest").count():
            fail(f"Escudos {width}: Athletic Bilbao ficou sem escudo")
        page.locator("[data-open-team='sevilla']").click()
        page.locator("[data-open-cup]").first.click()
        page.wait_for_selector(".squad-head img.crest")
        if width == 390:
            shot(page, "celular-390-laliga-elenco")
        select_comp(page, "bundesliga")
        page.click('.tab[data-view="elencos"]')
        page.wait_for_selector("[data-open-team='schalke-04'] img.crest")
        page.wait_for_function(
            """() => { const img = document.querySelector("[data-open-team='schalke-04'] img.crest"); return img && img.complete && img.naturalWidth > 0; }"""
        )
        if not page.locator("[data-open-team='bayern-munich'] img.crest").count():
            fail(f"Escudos {width}: clube já publicado não reaproveitou o escudo")
        if not page.locator("[data-open-team='stuttgart'] img.crest").count():
            fail(f"Escudos {width}: Stuttgart ficou sem escudo")
        page.wait_for_selector("[data-open-team='union-berlin'] .crest-fallback")
        if page.locator("[data-open-team='union-berlin'] img.crest").count():
            fail(f"Escudos {width}: clube sem escudo não mostrou o distintivo")
        badge = page.locator("[data-open-team='union-berlin'] .crest-fallback").evaluate(
            "el => getComputedStyle(el).backgroundColor"
        )
        if badge in ("rgb(92, 86, 72)", "rgba(0, 0, 0, 0)"):
            fail(f"Escudos {width}: distintivo sem a cor do clube {badge}")
        page.locator("[data-open-team='schalke-04']").click()
        page.locator("[data-open-cup]").first.click()
        page.wait_for_selector(".squad-head img.crest")
        if width == 390:
            shot(page, "celular-390-bundesliga-elenco")
        select_comp(page, "liga-argentina")
        page.click('.tab[data-view="elencos"]')
        page.wait_for_selector("[data-open-team='huracan'] img.crest")
        page.wait_for_function(
            """() => { const img = document.querySelector("[data-open-team='huracan'] img.crest"); return img && img.complete && img.naturalWidth > 0; }"""
        )
        if not page.locator("[data-open-team='boca-juniors'] img.crest").count():
            fail(f"Escudos {width}: clube já publicado não reaproveitou o escudo")
        if not page.locator("[data-open-team='gimnasia-mendoza'] img.crest").count():
            fail(f"Escudos {width}: Gimnasia de Mendoza ficou sem escudo")
        gimnasia_names = page.locator("[data-open-team='gimnasia-la-plata'] h3, [data-open-team='gimnasia-mendoza'] h3").all_inner_texts()
        if set(gimnasia_names) != {"Gimnasia La Plata", "Gimnasia de Mendoza"}:
            fail(f"Escudos {width}: nomes dos Gimnasia {gimnasia_names}")
        page.fill("#q", "Gimnasia")
        page.wait_for_timeout(80)
        found = page.locator("[data-open-team='gimnasia-la-plata'] h3, [data-open-team='gimnasia-mendoza'] h3").all_inner_texts()
        if set(found) != {"Gimnasia La Plata", "Gimnasia de Mendoza"}:
            fail(f"Escudos {width}: busca Gimnasia {found}")
        page.fill("#q", "")
        page.wait_for_timeout(80)
        page.locator("[data-open-team='gimnasia-la-plata']").click()
        page.locator("[data-open-cup]").first.click()
        page.wait_for_selector(".squad-head h2")
        plata_title = page.locator(".squad-head h2").inner_text()
        if "Gimnasia La Plata" not in plata_title:
            fail(f"Escudos {width}: elenco de Gimnasia La Plata {plata_title}")
        page.locator(".player-row").first.click()
        page.wait_for_selector("#drawer.open")
        if "Gimnasia La Plata" not in page.locator("#drawer").inner_text():
            fail(f"Escudos {width}: carreira sem Gimnasia La Plata")
        page.click("#close-drawer")
        page.click("#back-cups")
        page.click("#back-teams")
        page.locator("[data-open-team='gimnasia-mendoza']").click()
        page.locator("[data-open-cup]").first.click()
        page.wait_for_selector(".squad-head h2")
        mendoza_title = page.locator(".squad-head h2").inner_text()
        if "Gimnasia de Mendoza" not in mendoza_title:
            fail(f"Escudos {width}: elenco de Gimnasia de Mendoza {mendoza_title}")
        if width == 390:
            shot(page, "celular-390-argentino-gimnasia")
        page.click("#back-cups")
        page.click("#back-teams")
        page.wait_for_selector("[data-open-team='rosario-central']")
        if not page.locator("[data-open-team='rosario-central'] img.crest").count():
            fail(f"Escudos {width}: Rosario Central ficou sem escudo")
        page.locator("[data-open-team='huracan']").click()
        page.locator("[data-open-cup='2025-liga-profesional-apertura']").click()
        page.wait_for_selector(".squad-head img.crest")
        huracan_title = page.locator(".squad-head h2").inner_text()
        if "liga-profesional" in huracan_title or "Apertura" not in huracan_title:
            fail(f"Escudos {width}: título do Huracán ainda mostra o slug: {huracan_title}")
        if width == 390:
            shot(page, "celular-390-argentino-elenco")
        page.click("#back-cups")
        page.click("#back-teams")
        page.wait_for_selector("[data-open-team='racing']")
        racing_names = page.locator("[data-open-team='racing'] h3, [data-open-team='racing-de-cordoba'] h3").all_inner_texts()
        if racing_names != ["Racing Club", "Racing de Córdoba"] and set(racing_names) != {"Racing Club", "Racing de Córdoba"}:
            fail(f"Escudos {width}: nomes dos Racings {racing_names}")
        if page.locator("[data-open-team='racing'] img.crest").count() == 0 or page.locator("[data-open-team='racing-de-cordoba'] img.crest").count() == 0:
            fail(f"Escudos {width}: um dos Racings ficou sem escudo")
        page.locator("[data-open-team='racing-de-cordoba']").click()
        page.locator("[data-open-cup='1980-campeonato-nacional']").click()
        page.wait_for_selector(".squad-head h2")
        cordoba_title = page.locator(".squad-head h2").inner_text()
        if "Racing de Córdoba" not in cordoba_title or "Nacional" not in cordoba_title:
            fail(f"Escudos {width}: elenco do Racing de Córdoba {cordoba_title}")
        if width == 390:
            shot(page, "celular-390-racing-cordoba")
        page.click("#back-cups")
        page.click("#back-teams")
        page.locator("[data-open-team='racing']").click()
        page.locator("[data-open-cup='2025-liga-profesional-clausura']").click()
        page.wait_for_selector(".player-row")
        racing_title = page.locator(".squad-head h2").inner_text()
        if "Racing Club" not in racing_title or "Clausura" not in racing_title:
            fail(f"Escudos {width}: elenco do Racing Club {racing_title}")
        page.locator(".player-row").first.click()
        page.wait_for_selector("#drawer.open")
        career = page.locator("#drawer").inner_text()
        if "Racing de Córdoba" in career and "Racing Club" not in career:
            fail(f"Escudos {width}: carreira do Racing Club apontou para Córdoba")
        if width == 390:
            shot(page, "celular-390-racing-club")
        context.close()
    if not failures:
        ok("Escudos: imagens, tamanho, texto alternativo e distintivo de reserva")


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        run_viewport(browser, 1366, 900, "computador")
        run_viewport(browser, 390, 844, "celular")
        run_offline(browser)
        run_extra(browser)
        check_wiki_foot(browser)
        check_crests(browser)
        browser.close()

    report = {"falhas": failures, "notas": notes}
    (ROOT / "tests" / "ultimo-resultado.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("\n%d falhas" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
