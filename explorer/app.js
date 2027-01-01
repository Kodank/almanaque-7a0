(function () {
  var POS = {
    GOL: "Goleiro",
    ZAG: "Zagueiro",
    LD: "Lateral-direito",
    LE: "Lateral-esquerdo",
    VOL: "Volante",
    MC: "Meio-campista",
    MD: "Meia-direita",
    ME: "Meia-esquerda",
    MEI: "Meia-atacante",
    PD: "Ponta-direita",
    PE: "Ponta-esquerda",
    CA: "Centroavante"
  };
  var LINES = [
    { id: "gol", title: "Goleiros", codes: ["GOL"] },
    { id: "def", title: "Defesa", codes: ["ZAG", "LD", "LE"] },
    { id: "mid", title: "Meio-campo", codes: ["VOL", "MC", "MD", "ME", "MEI"] },
    { id: "att", title: "Ataque", codes: ["PD", "PE", "CA"] }
  ];
  var FLAGS = {
    ALG: "🇩🇿", ARG: "🇦🇷", AUS: "🇦🇺", AUT: "🇦🇹", BEL: "🇧🇪", BRA: "🇧🇷",
    BUL: "🇧🇬", CAN: "🇨🇦", CHI: "🇨🇱", CIV: "🇨🇮", CMR: "🇨🇲", COL: "🇨🇴",
    CPV: "🇨🇻", CRC: "🇨🇷", CRO: "🇭🇷", CZE: "🇨🇿", DEN: "🇩🇰", ECU: "🇪🇨",
    EGY: "🇪🇬", ENG: "🏴󠁧󠁢󠁥󠁮󠁧󠁿", ESP: "🇪🇸", FRA: "🇫🇷", GER: "🇩🇪", GHA: "🇬🇭",
    GRE: "🇬🇷", HUN: "🇭🇺", IRL: "🇮🇪", ITA: "🇮🇹", JPN: "🇯🇵", KOR: "🇰🇷",
    MAR: "🇲🇦", MEX: "🇲🇽", NED: "🇳🇱", NGA: "🇳🇬", NIR: "🇬🇧", NOR: "🇳🇴",
    PAR: "🇵🇾", PER: "🇵🇪", POL: "🇵🇱", POR: "🇵🇹", ROU: "🇷🇴", RSA: "🇿🇦",
    RUS: "🇷🇺", SCO: "🏴󠁧󠁢󠁳󠁣󠁴󠁿", SEN: "🇸🇳", SRB: "🇷🇸", SUI: "🇨🇭", SWE: "🇸🇪",
    TCH: "🇨🇿", TUR: "🇹🇷", UKR: "🇺🇦", URS: "🇷🇺", URU: "🇺🇾", USA: "🇺🇸",
    WAL: "🏴󠁧󠁢󠁷󠁬󠁳󠁿", YUG: "🇷🇸"
  };
  var COMP_FALLBACK = [
    { id: "champions-league", nome: "Champions League" },
    { id: "brasileirao", nome: "Brasileirão" },
    { id: "liga-argentina", nome: "Campeonato Argentino" },
    { id: "bundesliga", nome: "Bundesliga" },
    { id: "premier-league", nome: "Premier League" },
    { id: "libertadores", nome: "Libertadores" },
    { id: "la-liga", nome: "La Liga" }
  ];

  var copa = window.S70;
  if (!copa) {
    document.body.innerHTML = "<p style='padding:40px'>Não achei explorer/data.js. Rode <code>python scripts/export_explorer.py</code>.</p>";
    return;
  }

  var data = copa;
  var teamsByCode = {};
  var seasonsById = {};
  var byPlayer = {};
  var loaded = { copa: copa };

  var state = {
    comp: "copa",
    view: "buscar",
    q: "",
    team: "",
    cup: "",
    pos: "",
    minOvr: 64,
    legends: false,
    hideOvr: false,
    foot: "",
    limit: 80,
    teamBrowse: "",
    cupBrowse: null
  };

  var $ = function (id) { return document.getElementById(id); };

  function isCopa() { return state.comp === "copa"; }
  function hasNote(p) { return typeof p.o === "number"; }
  function hasRatings() {
    return !!(data && data.players && data.players.some(hasNote));
  }
  function showsOvr() { return isCopa() || hasRatings(); }
  function seasonKey(p) { return isCopa() ? String(p.y) : String(p.s); }
  function seasonLabel(p) {
    if (isCopa()) return String(p.y);
    var season = seasonsById[p.s];
    return (season && (season.nome || season.id)) || p.s || String(p.y);
  }
  function seasonShortLabel(id) {
    id = String(id || "");
    if (/^\d{4}(-\d{2})?$/.test(id)) return id;
    var match = id.match(/^(\d{4}(?:-\d{2})?)-(.+)$/);
    if (!match) return id;
    var year = match[1];
    var rest = match[2];
    var words = {
      "primera-division": "",
      "primera-division-copa-de-honor": "Copa de Honor",
      "campeonato-metropolitano": "Metropolitano",
      "campeonato-nacional": "Nacional",
      "torneo-apertura": "Apertura",
      "torneo-clausura": "Clausura",
      "torneo-inicial": "Inicial",
      "torneo-final": "Final",
      "liga-profesional-apertura": "Apertura",
      "liga-profesional-clausura": "Clausura",
      "liga-profesional-tabla-anual": "Tabla anual",
      "taca-brasil": "Taça Brasil",
      "torneio-roberto-gomes-pedrosa": "Roberto Gomes Pedrosa",
      "first-division": "First Division"
    };
    if (!(rest in words)) return year + " " + rest.replace(/-/g, " ");
    return words[rest] ? year + " " + words[rest] : year;
  }
  function competitions() {
    var list = window.S70_COMPS && window.S70_COMPS.length ? window.S70_COMPS : COMP_FALLBACK;
    return list;
  }

  function indexData(src) {
    data = src;
    teamsByCode = {};
    seasonsById = {};
    byPlayer = {};
    data.teams.forEach(function (t) { teamsByCode[t.c] = t; });
    (data.seasons || []).forEach(function (s) { seasonsById[s.id] = s; });
    data.players.forEach(function (p) {
      if (!byPlayer[p.i]) byPlayer[p.i] = [];
      byPlayer[p.i].push(p);
    });
  }

  function norm(s) {
    return String(s || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  }
  function teamName(code) {
    return (teamsByCode[code] && teamsByCode[code].pt) || code;
  }
  function flag(code) {
    if (!isCopa()) return "";
    return FLAGS[code] || "🏳️";
  }
  function teamMark(code) {
    if (isCopa()) return flag(code) + " ";
    return crestMark(code);
  }
  function contrastInk(hex) {
    var raw = String(hex || "").replace("#", "");
    if (raw.length !== 6) return "#FFFFFF";
    var r = parseInt(raw.slice(0, 2), 16);
    var g = parseInt(raw.slice(2, 4), 16);
    var b = parseInt(raw.slice(4, 6), 16);
    return (r * 299 + g * 587 + b * 114) / 1000 > 160 ? "#1A1A1A" : "#FFFFFF";
  }
  function crestMark(code, name) {
    var team = teamsByCode[code] || {};
    var label = name || team.pt || code;
    var sigla = team.sigla || String(code || "").slice(0, 3).toUpperCase();
    if (window.S70E && window.S70E[code]) {
      return "<img class='crest' src='explorer/escudos/" + esc(code) + ".webp?v=31' width='22' height='22' alt='" + esc(label) + "' loading='lazy'>";
    }
    var colors = (window.S70K && window.S70K[code]) || ["#5C5648"];
    var bg = colors[0] || "#5C5648";
    var fg = contrastInk(bg);
    return "<span class='crest crest-fallback' title='" + esc(label) + "' style='background:" + esc(bg) + ";color:" + fg + "'>" + esc(sigla) + "</span>";
  }
  function careerMark(row) {
    if (row.c === "copa") return "<span class='crest-flag' aria-hidden='true'>" + (FLAGS[row.t] || "🏳️") + "</span>";
    return crestMark(row.t, row.tn);
  }
  function posName(code) { return POS[code] || code || "—"; }
  function footLabel(f) {
    if (f === "destro") return "Destro";
    if (f === "canhoto") return "Canhoto";
    if (f === "ambos") return "Ambos";
    return "";
  }
  function footPill(f, wiki) {
    var lab = footLabel(f);
    if (!lab) return "";
    return "<span class='foot-pill foot-" + esc(f) + (wiki ? " foot-wiki" : "") + "'>" + lab + (wiki ? "<span class='foot-src' title='Fonte Wikipédia'>wiki</span>" : "") + "</span>";
  }
  function footEntry(p) {
    if (p.f) return { f: p.f, wiki: false };
    var hit = window.S70P && window.S70P[state.comp + "|" + p.i + "|" + p.y + "|" + p.t];
    if (!hit) return null;
    return { f: hit[0], wiki: hit[1] === "wiki", url: hit[3] || "", lang: hit[2] || "" };
  }
  function footOf(p) {
    var entry = footEntry(p);
    return entry ? entry.f : "";
  }
  function ovrClass(n) {
    if (n >= 97) return "ovr ovr-99";
    if (n >= 93) return "ovr ovr-96";
    if (n >= 88) return "ovr ovr-92";
    if (n >= 80) return "ovr ovr-87";
    return "ovr ovr-low";
  }
  function ovrBadge(n) {
    if (state.hideOvr) return "<span class='ovr ovr-hidden'>??</span>";
    if (typeof n !== "number") return "";
    return "<span class='" + ovrClass(n) + "'>" + n + "</span>";
  }
  function ovrText(n) {
    if (state.hideOvr) return "??";
    if (typeof n !== "number") return "sem nota";
    return String(n);
  }
  function avgBadge(n) {
    if (typeof n !== "number") return "<span class='ovr ovr-low'>—</span>";
    return ovrBadge(Math.round(n));
  }
  function fmtAvg(n) {
    if (typeof n !== "number") return "";
    return n.toFixed(1).replace(".", ",");
  }
  function esc(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function sourceLink(url, label) {
    if (!url) return "";
    return "<a class='src-link' href='" + esc(url) + "' target='_blank' rel='noopener noreferrer'>" +
      esc(label || "Ver no 7a0") + "</a>";
  }

  function fillCompetitionSelect() {
    var sel = $("f-comp");
    var current = sel.value || "copa";
    sel.innerHTML = "";
    sel.appendChild(new Option("Copa do Mundo", "copa"));
    competitions().forEach(function (c) {
      sel.appendChild(new Option(c.nome, c.id));
    });
    sel.value = current;
  }

  function fillFilters() {
    var teamSel = $("f-team");
    var cupSel = $("f-cup");
    var posSel = $("f-pos");
    teamSel.innerHTML = "";
    cupSel.innerHTML = "";
    teamSel.appendChild(new Option(isCopa() ? "Todas as seleções" : "Clubes", ""));
    cupSel.appendChild(new Option(isCopa() ? "Todas as Copas" : "Temporadas", ""));

    data.teams.forEach(function (t) {
      var label = t.sigla && !isCopa() ? t.sigla + " · " + t.pt : t.pt;
      teamSel.appendChild(new Option(label, t.c));
    });

    if (isCopa()) {
      var cups = [];
      data.players.forEach(function (p) {
        if (cups.indexOf(p.y) === -1) cups.push(p.y);
      });
      cups.sort(function (a, b) { return a - b; });
      cups.forEach(function (y) { cupSel.appendChild(new Option(String(y), String(y))); });
    } else {
      var seasons = (data.seasons || []).slice().sort(function (a, b) {
        return b.y - a.y || String(b.id).localeCompare(String(a.id));
      });
      seasons.forEach(function (s) {
        cupSel.appendChild(new Option(s.nome || s.id, s.id));
      });
    }

    if (!posSel.options.length || posSel.options.length === 1) {
      Object.keys(POS).forEach(function (code) {
        posSel.appendChild(new Option(POS[code], code));
      });
    }

    teamSel.value = state.team;
    cupSel.value = state.cup;
    $("f-foot").hidden = false;
    $("f-ovr").closest("label").hidden = !showsOvr();
    $("f-hide-ovr").closest("label").hidden = !showsOvr();
    if (!showsOvr()) {
      state.minOvr = 64;
      state.hideOvr = false;
    }
    updateStats();
    updateChrome();
  }

  function updateStats() {
    $("stat-players").textContent = data.players.length.toLocaleString("pt-BR");
    $("stat-unique").textContent = Object.keys(byPlayer).length.toLocaleString("pt-BR");
    $("stat-squads").textContent = data.squads.length.toLocaleString("pt-BR");
    $("stat-legends").textContent = data.players.filter(function (p) { return p.l; }).length.toLocaleString("pt-BR");
  }

  function updateChrome() {
    document.body.classList.toggle("comp-clube", !isCopa());
    document.body.classList.toggle("comp-sem-nota", !isCopa() && !hasRatings());
    if (isCopa()) {
      $("eyebrow").textContent = "7a0 · 1950–2026";
      $("brand-copy").textContent = "Busque um jogador, abra o elenco de uma seleção ou veja o ranking de overalls. Clique em qualquer nome para ver todas as Copas dele.";
      $("q").placeholder = "Jogador, seleção ou Copa…";
    } else {
      var years = (data.seasons || []).map(function (s) { return s.y; });
      var minY = years.length ? Math.min.apply(null, years) : "";
      var maxY = years.length ? Math.max.apply(null, years) : "";
      $("eyebrow").textContent = "7a0 · " + (data.nome || "Competição") + (minY ? " · " + minY + "–" + maxY : "");
      $("brand-copy").textContent = hasRatings()
        ? "Busque um jogador, abra o elenco de um clube ou veja o ranking de overalls. Clique em qualquer nome para ver as temporadas dele."
        : "Busque um jogador, abra o elenco de um clube ou veja o ranking. As páginas públicas desta competição não trazem a nota de cada jogador.";
      $("q").placeholder = "Jogador, clube ou temporada…";
    }
  }

  function matches(p) {
    if (state.team && p.t !== state.team) return false;
    if (state.cup) {
      if (isCopa()) {
        if (p.y !== Number(state.cup)) return false;
      } else if (p.s !== state.cup) {
        return false;
      }
    }
    if (state.pos && p.p.indexOf(state.pos) === -1) return false;
    if (state.minOvr > 64) {
      if (!hasNote(p) || p.o < state.minOvr) return false;
    } else if (hasNote(p) && p.o < state.minOvr) {
      return false;
    }
    if (state.legends && !p.l) return false;
    if (state.foot && footOf(p) !== state.foot) return false;
    if (state.q) {
      var q = norm(state.q);
      var blob = norm(
        p.n + " " + p.i + " " + teamName(p.t) + " " + p.t + " " +
        (teamsByCode[p.t] && teamsByCode[p.t].sigla ? teamsByCode[p.t].sigla + " " : "") +
        seasonLabel(p) + " " + seasonKey(p) + " " + p.y + " " + footLabel(p.f)
      );
      if (blob.indexOf(q) === -1) return false;
    }
    return true;
  }

  function filtered() {
    return data.players.filter(matches);
  }

  function renderTabs() {
    document.querySelectorAll(".tab").forEach(function (btn) {
      btn.classList.toggle("active", btn.getAttribute("data-view") === state.view);
    });
  }

  function rowAttrs(p) {
    return " data-id='" + esc(p.i) + "' data-y='" + p.y + "' data-t='" + esc(p.t) +
      "' data-s='" + esc(seasonKey(p)) + "'";
  }

  function shirtLabel(p) {
    return p.k ? "#" + p.k : "";
  }

  var POS_ORDER = ["GOL", "LD", "ZAG", "LE", "VOL", "MC", "MD", "ME", "MEI", "PD", "PE", "CA"];

  function sortClubRows(rows) {
    var avg = {};
    data.squads.forEach(function (s) { avg[s.t + "|" + s.s] = s.avg || 0; });
    return rows.slice().sort(function (a, b) {
      if (b.y !== a.y) return b.y - a.y;
      var avgDiff = (avg[b.t + "|" + b.s] || 0) - (avg[a.t + "|" + a.s] || 0);
      if (avgDiff) return avgDiff;
      if (a.t !== b.t) return teamName(a.t).localeCompare(teamName(b.t), "pt");
      var posDiff = POS_ORDER.indexOf(a.p[0]) - POS_ORDER.indexOf(b.p[0]);
      if (posDiff) return posDiff;
      return a.n.localeCompare(b.n, "pt");
    });
  }

  function seasonShort(p) {
    return isCopa() ? String(p.y) : seasonShortLabel(p.s || p.y);
  }

  function renderBuscar() {
    var rows = filtered();
    if (!isCopa() && !hasRatings()) rows = sortClubRows(rows);
    else if (!isCopa()) rows = rows.slice().sort(function (a, b) {
      var ao = hasNote(a) ? a.o : -1;
      var bo = hasNote(b) ? b.o : -1;
      return bo - ao || a.n.localeCompare(b.n, "pt");
    });
    var shown = rows.slice(0, state.limit);
    $("count").textContent = rows.length.toLocaleString("pt-BR") + " resultados";
    if (!shown.length) {
      $("main").innerHTML = "<div class='empty'>Nenhum jogador com esses filtros.</div>";
      return;
    }
    var teamHead = isCopa() ? "Seleção" : "Clube";
    var cupHead = isCopa() ? "Copa" : "Temporada";
    var clubRated = !isCopa() && hasRatings();
    var html = "";
    if (!isCopa() && !hasRatings()) {
      html += "<p class='note-hint'>As notas individuais desta competição não são públicas.</p>";
    }
    html += "<div class='table-wrap'><table class='tbl tbl-search" +
      (isCopa() ? "" : (clubRated ? " tbl-club-ovr" : " tbl-club")) + "'><thead><tr>" +
      (showsOvr() ? "<th>OVR</th>" : "") + "<th>Jogador</th><th>Posição</th><th>" + teamHead + "</th><th class='hide-sm'>" + cupHead + "</th><th></th>" +
      "</tr></thead><tbody>";
    shown.forEach(function (p) {
      html += "<tr" + rowAttrs(p) + ">" +
        (showsOvr() ? "<td>" + ovrBadge(p.o) + "</td>" : "") +
        "<td><div class='name'>" + esc(p.n) + "</div>" +
        (isCopa()
          ? (shirtLabel(p) ? "<div class='meta'>" + shirtLabel(p) + "</div>" : "")
          : "<div class='meta club-line'>" + esc(posName(p.p[0])) + " · " + teamMark(p.t) + esc(teamName(p.t)) + " · " + esc(seasonShort(p)) + footPill(footOf(p), !!(footEntry(p) && footEntry(p).wiki)) + "</div>") +
        "</td>" +
        "<td><span class='pos-pill'>" + esc(posName(p.p[0])) + "</span>" + footPill(footOf(p), !!(footEntry(p) && footEntry(p).wiki)) + "</td>" +
        "<td>" + teamMark(p.t) + esc(teamName(p.t)) + "</td>" +
        "<td class='hide-sm num'>" + esc(seasonLabel(p)) + "</td>" +
        "<td>" + (p.l ? "<span class='star' title='Lenda'>★</span>" : "") + "</td>" +
        "</tr>";
    });
    html += "</tbody></table></div>";
    if (rows.length > shown.length) {
      html += "<button class='more' id='more'>Mostrar mais (" +
        (rows.length - shown.length).toLocaleString("pt-BR") + " restantes)</button>";
    }
    $("main").innerHTML = html;
  }

  function renderRanking() {
    if (!isCopa() && !hasRatings()) {
      var squads = data.squads.slice().filter(function (s) {
        if (state.team && s.t !== state.team) return false;
        if (state.cup && s.s !== state.cup) return false;
        if (state.q) {
          var q = norm(state.q);
          var season = seasonsById[s.s];
          var blob = norm(teamName(s.t) + " " + s.t + " " + ((teamsByCode[s.t] && teamsByCode[s.t].sigla) || "") + " " + s.s + " " + ((season && season.nome) || ""));
          if (blob.indexOf(q) === -1) return false;
        }
        return true;
      }).sort(function (a, b) {
        var aa = typeof a.avg === "number" ? a.avg : -1;
        var bb = typeof b.avg === "number" ? b.avg : -1;
        return bb - aa || teamName(a.t).localeCompare(teamName(b.t));
      });
      var shownSquads = squads.slice(0, state.limit);
      $("count").textContent = shownSquads.length + " de " + squads.length.toLocaleString("pt-BR") + " elencos";
      var clubHtml = "<p class='note-hint'>Notas individuais não publicadas. Elencos pela média do time.</p>";
      if (!shownSquads.length) {
        $("main").innerHTML = clubHtml;
        return;
      }
      clubHtml += "<div class='table-wrap'><table class='tbl tbl-squad-rank'><thead><tr>" +
        "<th>#</th><th>Média</th><th>Elenco</th><th>Temporada</th></tr></thead><tbody>";
      shownSquads.forEach(function (s, i) {
        var season = seasonsById[s.s];
        clubHtml += "<tr data-open-team='" + esc(s.t) + "' data-open-cup='" + esc(s.s) + "'>" +
          "<td class='num meta'>" + (i + 1) + "</td>" +
          "<td>" + avgBadge(s.avg) + "</td>" +
          "<td><div class='name'>" + esc(teamName(s.t)) + "</div><div class='meta'>" +
          esc(seasonShortLabel(s.s)) +
          (s.col ? " · " + esc(s.col) : "") +
          (s.destaque ? " · " + esc(s.destaque) : "") +
          (typeof s.mx === "number" ? " · " + s.mx : "") +
          (typeof s.avg === "number" ? " · média " + fmtAvg(s.avg) : "") +
          "</div></td>" +
          "<td class='hide-sm'>" + esc(seasonShortLabel(s.s)) + "</td>" +
          "</tr>";
      });
      clubHtml += "</tbody></table></div>";
      if (squads.length > shownSquads.length) clubHtml += "<button class='more' id='more'>Mostrar mais</button>";
      $("main").innerHTML = clubHtml;
      return;
    }
    var rows = filtered().filter(hasNote).slice();
    rows.sort(function (a, b) { return b.o - a.o || a.n.localeCompare(b.n); });
    state.view = "ranking";
    var shown = rows.slice(0, state.limit);
    $("count").textContent = "Top " + shown.length + " de " + rows.length.toLocaleString("pt-BR");
    var html = "<div class='table-wrap'><table class='tbl tbl-rank'><thead><tr>" +
      "<th>#</th><th>OVR</th><th>Jogador</th><th>" + (isCopa() ? "Seleção / Copa" : "Clube / temporada") + "</th><th></th></tr></thead><tbody>";
    shown.forEach(function (p, i) {
      html += "<tr" + rowAttrs(p) + ">" +
        "<td class='num meta'>" + (i + 1) + "</td>" +
        "<td>" + ovrBadge(p.o) + "</td>" +
        "<td><div class='name'>" + esc(p.n) + "</div><div class='meta" + (isCopa() ? "" : " club-line") + "'>" + esc(posName(p.p[0])) +
        (isCopa()
          ? (footOf(p) ? " · " + footLabel(footOf(p)) : "")
          : " · " + teamMark(p.t) + esc(teamName(p.t)) + " · " + esc(seasonShort(p))) +
        "</div></td>" +
        "<td>" + teamMark(p.t) + esc(teamName(p.t)) + " · " + esc(isCopa() ? seasonLabel(p) : seasonShort(p)) + "</td>" +
        "<td>" + (p.l ? "<span class='star'>★</span>" : "") + "</td></tr>";
    });
    html += "</tbody></table></div>";
    if (rows.length > shown.length) {
      html += "<button class='more' id='more'>Mostrar mais</button>";
    }
    $("main").innerHTML = html;
  }

  function squadMeta(code, season) {
    for (var i = 0; i < data.squads.length; i++) {
      var s = data.squads[i];
      if (s.t !== code) continue;
      if (isCopa() ? s.y === season : s.s === season) return s;
    }
    return null;
  }

  function squadPlayers(code, season) {
    return data.players.filter(function (p) {
      if (p.t !== code) return false;
      return isCopa() ? p.y === season : p.s === season;
    });
  }

  function renderElencos() {
    $("count").textContent = "";
    if (!state.teamBrowse) {
      var q = norm(state.q);
      var html = "<div class='grid'>";
      data.teams.forEach(function (t) {
        var cups = data.squads.filter(function (s) { return s.t === t.c; });
        var blob = t.pt + " " + t.c + " " + (t.sigla || "");
        if (q && norm(blob).indexOf(q) === -1) return;
        var unit = isCopa()
          ? cups.length + " Copa" + (cups.length === 1 ? "" : "s")
          : cups.length + " temporada" + (cups.length === 1 ? "" : "s");
        html += "<button class='card' data-open-team='" + esc(t.c) + "'>" +
          "<div class='flag'>" + (isCopa() ? flag(t.c) : crestMark(t.c, t.pt)) + "</div>" +
          "<h3>" + esc(t.pt) + "</h3>" +
          "<div class='sub'>" + unit + "</div></button>";
      });
      html += "</div>";
      $("main").innerHTML = html;
      return;
    }

    if (!state.cupBrowse) {
      var cups = data.squads.filter(function (s) { return s.t === state.teamBrowse; })
        .sort(function (a, b) {
          if (b.y !== a.y) return b.y - a.y;
          return String(b.s || b.y).localeCompare(String(a.s || a.y));
        });
      var backLabel = isCopa() ? "← Todas as seleções" : "← Todos os clubes";
      var pickLabel = isCopa() ? "Escolha a Copa para ver o elenco" : "Escolha a temporada para ver o elenco";
      var html = "<button class='back' id='back-teams'>" + backLabel + "</button>" +
        "<div class='squad-head'><div><h2>" + teamMark(state.teamBrowse) +
        esc(teamName(state.teamBrowse)) + "</h2><p class='meta'>" + pickLabel + "</p></div></div>" +
        "<div class='grid'>";
      cups.forEach(function (s) {
        var key = isCopa() ? String(s.y) : s.s;
        var title = isCopa() ? String(s.y) : ((seasonsById[s.s] && seasonsById[s.s].nome) || s.s);
        html += "<button class='card' data-open-cup='" + esc(key) + "'>" +
          "<div class='cup-row'><h3>" + esc(title) + "</h3>" + avgBadge(s.avg) + "</div>" +
          "<div class='sub'>" + s.n + " jogadores · " + s.lg + " lenda" + (s.lg === 1 ? "" : "s") +
          (state.hideOvr || typeof s.mx !== "number" ? "" : " · destaque " + s.mx) +
          (s.col ? " · " + s.col : "") + "</div></button>";
      });
      html += "</div>";
      $("main").innerHTML = html;
      return;
    }

    var season = state.cupBrowse;
    var squad = squadPlayers(state.teamBrowse, isCopa() ? Number(season) : season);
    if (showsOvr()) squad = squad.slice().sort(function (a, b) {
      var ao = hasNote(a) ? a.o : -1;
      var bo = hasNote(b) ? b.o : -1;
      return bo - ao || a.n.localeCompare(b.n, "pt");
    });
    var meta = squadMeta(state.teamBrowse, isCopa() ? Number(season) : season);
    var titleSeason = isCopa() ? season : seasonShortLabel(season);
    var html = "<button class='back' id='back-cups'>← " + esc(teamName(state.teamBrowse)) + "</button>" +
      "<div class='squad-head'><div><h2>" + teamMark(state.teamBrowse) +
      esc(teamName(state.teamBrowse)) + " " + esc(String(titleSeason)) + "</h2>" +
      "<p class='meta'>" + squad.length + " jogadores" +
      (meta ? (state.hideOvr || typeof meta.avg !== "number" ? " · " + meta.lg + " lendas" : " · média " + fmtAvg(meta.avg) + " · " + meta.lg + " lendas") : "") +
      (meta && meta.col ? " · " + esc(meta.col) : "") +
      "</p>" +
      (meta && meta.destaque && !state.hideOvr
        ? "<p class='meta'>Destaque: " + esc(meta.destaque) +
          (typeof meta.mx === "number" ? " · " + meta.mx : "") + "</p>"
        : "") +
      (isCopa()
        ? "<a class='squad-ext src-link' href='https://7a0.com.br/copas/" + season + "/" + String(state.teamBrowse).toLowerCase() +
          "' target='_blank' rel='noopener noreferrer'>Ver elenco no 7a0</a>"
        : (meta ? sourceLink(meta.url, "Ver elenco no 7a0") : "")) +
      "</div></div>";

    LINES.forEach(function (line) {
      var group = squad.filter(function (p) { return line.codes.indexOf(p.p[0]) !== -1; });
      if (!group.length) return;
      html += "<section class='line'><h3>" + line.title + "</h3>";
      group.forEach(function (p) {
        html += "<div class='player-row" + (showsOvr() ? "" : " no-ovr") + "'" + rowAttrs(p) + ">" +
          (showsOvr() ? ovrBadge(p.o) : "") +
          "<span class='meta'>" + (shirtLabel(p) || "") + "</span>" +
          "<div><div class='name'>" + esc(p.n) + (p.l ? " <span class='star'>★</span>" : "") +
          "</div><div class='meta'>" + p.p.map(posName).join(" · ") + "</div></div>" +
          "<span>" +
          "<span class='pos-pill'>" + esc(posName(p.p[0])) + "</span>" +
          footPill(footOf(p), !!(footEntry(p) && footEntry(p).wiki)) +
          "</span></div>";
      });
      html += "</section>";
    });
    $("main").innerHTML = html;
  }

  var careerSeq = 0;
  var pendingSquad = null;

  function compTitle(id) {
    if (id === "copa") return "Copa do Mundo";
    return compName(id);
  }

  function sourceOf(comp) {
    return comp === "copa" ? copa : loaded[comp];
  }

  function teamNameIn(src, code) {
    var teams = (src && src.teams) || [];
    for (var i = 0; i < teams.length; i++) {
      if (teams[i].c === code) return teams[i].pt || code;
    }
    return code;
  }

  function squadUrl(src, comp, team, season) {
    if (comp === "copa") return "https://7a0.com.br/copas/" + season + "/" + String(team).toLowerCase();
    var squads = (src && src.squads) || [];
    for (var i = 0; i < squads.length; i++) {
      if (squads[i].t === team && String(squads[i].s) === String(season)) return squads[i].url || "";
    }
    return "";
  }

  function localCareer(id, year) {
    var rows = byPlayer[id] || [];
    if (year) {
      var opened = rows.filter(function (p) { return String(p.y) === String(year); })[0];
      if (opened) {
        rows = rows.filter(function (p) {
          var a = opened.p || [];
          var b = p.p || [];
          var golA = a.indexOf("GOL") !== -1;
          var golB = b.indexOf("GOL") !== -1;
          if (golA !== golB) return false;
          var zagA = a.indexOf("ZAG") !== -1 && a.indexOf("MEI") === -1;
          var meiB = b.indexOf("MEI") !== -1 && b.indexOf("ZAG") === -1;
          var zagB = b.indexOf("ZAG") !== -1 && b.indexOf("MEI") === -1;
          var meiA = a.indexOf("MEI") !== -1 && a.indexOf("ZAG") === -1;
          if ((zagA && meiB) || (zagB && meiA)) return false;
          return true;
        });
      }
    }
    return rows.map(function (p) {
      return {
        c: state.comp,
        cn: compTitle(state.comp),
        i: p.i,
        n: p.n,
        t: p.t,
        tn: teamName(p.t),
        s: seasonKey(p),
        y: p.y,
        p: p.p,
        k: p.k,
        o: p.o,
        l: p.l,
        f: p.f,
        u: squadUrl(data, state.comp, p.t, seasonKey(p))
      };
    });
  }

  var COMP_FROM_CODE = { c: "copa", b: "brasileirao", l: "libertadores", h: "champions-league", p: "premier-league", e: "la-liga", d: "bundesliga", a: "liga-argentina" };
  var COMP_TO_CODE = { copa: "c", brasileirao: "b", libertadores: "l", "champions-league": "h", "premier-league": "p", "la-liga": "e", bundesliga: "d", "liga-argentina": "a" };
  var playerIndex = null;

  function indexGroups() {
    if (playerIndex) return playerIndex;
    playerIndex = {};
    (window.S70J || []).forEach(function (group) {
      for (var i = 1; i < group.length; i++) playerIndex[group[i]] = group;
    });
    return playerIndex;
  }

  function linkedCareer(id, year) {
    if (!window.S70J) return null;
    var code = COMP_TO_CODE[state.comp];
    var person = indexGroups()[code + ":" + id];
    if (!person && year) {
      var prefix = code + ":" + id + "@";
      var best = "";
      Object.keys(indexGroups()).forEach(function (key) {
        if (key.indexOf(prefix) !== 0) return;
        var start = Number(key.slice(prefix.length));
        if (start <= Number(year) && (!best || start > Number(best.slice(prefix.length)))) best = key;
      });
      person = best && indexGroups()[best];
    }
    if (!person) return null;
    var rows = [];
    var missing = [];
    for (var n = 1; n < person.length; n++) {
      var key = person[n];
      var cut = key.indexOf(":");
      var comp = COMP_FROM_CODE[key.slice(0, cut)];
      var pid = key.slice(cut + 1);
      var src = sourceOf(comp);
      if (!src) {
        missing.push(comp);
        continue;
      }
      src.players.forEach(function (p) {
        if (p.i !== pid) return;
        var season = comp === "copa" ? String(p.y) : String(p.s || p.y);
        rows.push({
          c: comp,
          cn: compTitle(comp),
          i: p.i,
          n: p.n,
          t: p.t,
          tn: teamNameIn(src, p.t),
          s: season,
          y: p.y,
          p: p.p,
          k: p.k,
          o: p.o,
          l: p.l,
          f: p.f,
          u: squadUrl(src, comp, p.t, season)
        });
      });
    }
    return { nome: person[0], rows: rows, missing: missing };
  }

  function footNote(career) {
    var wiki = null;
    career.forEach(function (p) {
      if (wiki) return;
      var hit = window.S70P && window.S70P[p.c + "|" + p.i + "|" + p.y + "|" + p.t];
      if (hit && hit[1] === "wiki") wiki = hit;
    });
    if (!wiki) return "";
    var label = footLabel(wiki[0]);
    var link = wiki[3] ? " <a class='src-link' href='" + esc(wiki[3]) + "' target='_blank' rel='noopener noreferrer'>Wikipédia</a>" : "";
    return "<p class='meta'>Pé: " + esc(label) + " · fonte Wikipédia" + link + "</p>";
  }

  function renderCareer(id, career, title, missing) {
    career = career.slice().sort(function (a, b) {
      if (a.y !== b.y) return a.y - b.y;
      return String(a.c + a.s).localeCompare(String(b.c + b.s));
    });
    if (!career.length) return;
    var rated = career.filter(function (p) { return typeof p.o === "number"; });
    var best = rated.length
      ? rated.reduce(function (a, b) { return a.o >= b.o ? a : b; })
      : career[career.length - 1];
    var clubs = {};
    var nations = {};
    career.forEach(function (p) {
      if (p.c === "copa") nations[p.tn] = true;
      else clubs[p.tn] = true;
    });
    var clubCount = Object.keys(clubs).length;
    var nationCount = Object.keys(nations).length;
    $("drawer").innerHTML =
      "<button class='close' id='close-drawer'>Fechar</button>" +
      "<div class='eyebrow'>" + esc(best.tn) + "</div>" +
      "<h2>" + esc(title || best.n) + (career.some(function (p) { return p.l; }) ? " <span class='star'>★</span>" : "") + "</h2>" +
      "<p class='meta'>Melhor nota: <b>" + ovrText(best.o) + "</b> em " + esc(best.cn) + " " + esc(best.c === "copa" ? best.s : seasonShortLabel(best.s)) +
      " · " + career.length + " apariç" + (career.length === 1 ? "ão" : "ões") +
      " · " + clubCount + " clube" + (clubCount === 1 ? "" : "s") +
      (nationCount ? " · " + nationCount + " seleção" + (nationCount === 1 ? "" : "ões") : "") +
      "</p>" +
      footNote(career) +
      (missing && missing.length ? "<p class='meta'>Algumas competições ainda não carregaram.</p>" : "") +
      "<div class='career'>" +
      career.map(function (p) {
        return "<div class='career-item' data-career-comp='" + esc(p.c) + "' data-career-team='" + esc(p.t) +
          "' data-career-season='" + esc(p.s) + "'>" +
          "<div><span class='career-comp'>" + esc(p.cn) + " · " + esc(p.c === "copa" ? p.s : seasonShortLabel(p.s)) + "</span>" +
          "<span class='career-club'>" + careerMark(p) + esc(p.tn) + "</span>" +
          "<div class='meta'>" + p.p.map(posName).join(" · ") +
          (p.k ? " · #" + p.k : "") + "</div>" +
          (p.u ? sourceLink(p.u, "Ver elenco no 7a0") : "") +
          "</div>" +
          "<div class='career-side'>" + ovrBadge(p.o) +
          (p.l ? " <span class='star'>★</span>" : "") + "</div></div>";
      }).join("") + "</div>";
    $("drawer").classList.add("open");
    $("drawer-bg").classList.add("open");
  }

  function loadScript(src, done) {
    var script = document.createElement("script");
    script.src = src;
    script.onload = function () { done(true); };
    script.onerror = function () { done(false); };
    document.head.appendChild(script);
  }

  function ensureCompetitionData(comp, done) {
    if (comp === "copa" || loaded[comp]) {
      done(true);
      return;
    }
    loadScript("explorer/data/" + comp + ".js?v=31", function (ok) {
      if (ok && window.S70C && window.S70C[comp]) {
        loaded[comp] = window.S70C[comp];
        done(true);
      } else done(false);
    });
  }

  function expandCareer(id, seq) {
    function finish() {
      if (seq !== careerSeq) return;
      var linked = linkedCareer(id, state.openYear);
      if (!linked) return;
      var missing = [];
      var pending = linked.missing.slice();
      function next() {
        if (seq !== careerSeq) return;
        if (!pending.length) {
          var again = linkedCareer(id, state.openYear);
          if (again) renderCareer(id, again.rows, again.nome, missing);
          return;
        }
        var comp = pending.shift();
        ensureCompetitionData(comp, function (ok) {
          if (!ok) missing.push(comp);
          next();
        });
      }
      next();
    }
    if (window.S70J) {
      finish();
      return;
    }
    playerIndex = null;
    loadScript("explorer/data/jogadores.js?v=31", function () { finish(); });
  }

  function openPlayer(id, year) {
    state.openYear = year || "";
    var career = localCareer(id, year);
    if (!career.length) return;
    var seq = ++careerSeq;
    renderCareer(id, career, career[0].n, []);
    expandCareer(id, seq);
  }

  function openCareerSquad(comp, team, season) {
    closePlayer();
    pendingSquad = { comp: comp, team: team, season: season };
    if (state.comp === comp && (comp === "copa" || loaded[comp])) {
      applyPendingSquad();
      return;
    }
    loadCompetition(comp, true);
  }

  function applyPendingSquad() {
    if (!pendingSquad || pendingSquad.comp !== state.comp) return;
    state.view = "elencos";
    state.teamBrowse = pendingSquad.team;
    state.cupBrowse = pendingSquad.comp === "copa" ? Number(pendingSquad.season) : pendingSquad.season;
    state.q = "";
    pendingSquad = null;
    render();
  }

  function closePlayer() {
    $("drawer").classList.remove("open");
    $("drawer-bg").classList.remove("open");
  }

  function clearFilters() {
    state.q = "";
    state.team = "";
    state.cup = "";
    state.pos = "";
    state.foot = "";
    state.minOvr = 64;
    state.legends = false;
    state.limit = 80;
    $("q").value = "";
    $("f-team").value = "";
    $("f-cup").value = "";
    $("f-pos").value = "";
    $("f-foot").value = "";
    $("f-ovr").value = "64";
    $("f-ovr-label").textContent = "64+";
    $("f-legends").checked = false;
    render();
  }

  var loadSeq = 0;
  var pendingComp = "";
  var applyingHash = false;

  function compName(id) {
    if (id === "copa") return "Copa do Mundo";
    var list = competitions();
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === id) return list[i].nome;
    }
    return id;
  }

  function showCompetitionShell(id) {
    $("f-comp").value = id;
    document.body.classList.toggle("comp-clube", id !== "copa");
    document.body.classList.toggle("comp-sem-nota", id !== "copa");
    if (id === "copa") {
      $("eyebrow").textContent = "7a0 · 1950–2026";
      $("q").placeholder = "Jogador, seleção ou Copa…";
    } else {
      $("eyebrow").textContent = "7a0 · " + compName(id);
      $("q").placeholder = "Jogador, clube ou temporada…";
    }
  }

  function hashFromState() {
    var parts = ["c=" + encodeURIComponent(state.comp), "v=" + encodeURIComponent(state.view)];
    if (state.view === "elencos" && state.teamBrowse) parts.push("t=" + encodeURIComponent(state.teamBrowse));
    if (state.view === "elencos" && state.cupBrowse != null && state.cupBrowse !== "") {
      parts.push("s=" + encodeURIComponent(String(state.cupBrowse)));
    }
    return "#" + parts.join("&");
  }

  function readHash() {
    var raw = (location.hash || "").replace(/^#/, "");
    var out = { c: "copa", v: "buscar", t: "", s: "" };
    if (!raw) return out;
    raw.split("&").forEach(function (pair) {
      var bits = pair.split("=");
      var key = decodeURIComponent(bits[0] || "");
      var val = decodeURIComponent(bits.slice(1).join("=") || "");
      if (key === "c" || key === "v" || key === "t" || key === "s") out[key] = val;
    });
    if (["buscar", "elencos", "ranking"].indexOf(out.v) === -1) out.v = "buscar";
    return out;
  }

  var lastNav = "";
  function syncHistory(push) {
    if (applyingHash) return;
    var next = hashFromState();
    var nav = [state.comp, state.view, state.teamBrowse || "", state.cupBrowse == null ? "" : String(state.cupBrowse)].join("|");
    if (location.hash === next) {
      lastNav = nav;
      return;
    }
    if (push && lastNav && nav !== lastNav) history.pushState(null, "", next);
    else history.replaceState(null, "", next);
    lastNav = nav;
  }

  function render() {
    renderTabs();
    var mobile = window.matchMedia("(max-width: 720px)").matches;
    var filters = $("filters");
    var toggle = $("f-toggle");
    if (state.view === "elencos") {
      filters.style.display = "none";
      filters.classList.remove("open");
      if (toggle) toggle.hidden = true;
    } else {
      if (toggle) toggle.hidden = false;
      if (mobile) filters.style.display = filters.classList.contains("open") ? "flex" : "none";
      else filters.style.display = "flex";
    }
    if (state.view === "buscar") renderBuscar();
    else if (state.view === "ranking") renderRanking();
    else renderElencos();
    syncHistory(true);
  }

  function applyCompetition(id, keepBrowse) {
    state.comp = id;
    pendingComp = "";
    if (!keepBrowse) {
      state.team = "";
      state.cup = "";
      state.teamBrowse = "";
      state.cupBrowse = null;
    }
    state.limit = 80;
    indexData(loaded[id]);
    $("f-comp").value = id;
    fillFilters();
    if (pendingSquad && pendingSquad.comp === id) applyPendingSquad();
    else render();
  }

  function failCompetition(id, seq) {
    if (seq !== loadSeq) return;
    pendingComp = id;
    showCompetitionShell(id);
    var offline = !navigator.onLine;
    $("main").innerHTML = "<div class='empty'>" +
      (offline
        ? "Essa competição ainda não foi baixada; conecte-se à internet."
        : "Não consegui baixar essa competição. Tente de novo.") +
      "</div>";
  }

  function loadCompetition(id, keepBrowse) {
    var seq = ++loadSeq;
    showCompetitionShell(id);
    if (id === "copa") {
      applyCompetition("copa", keepBrowse);
      return;
    }
    if (loaded[id]) {
      applyCompetition(id, keepBrowse);
      return;
    }
    $("main").innerHTML = "<div class='empty'>Carregando competição…</div>";
    var script = document.createElement("script");
    script.src = "explorer/data/" + id + ".js?v=31";
    script.onload = function () {
      if (seq !== loadSeq) return;
      if (!window.S70C || !window.S70C[id]) {
        failCompetition(id, seq);
        return;
      }
      loaded[id] = window.S70C[id];
      applyCompetition(id, keepBrowse);
    };
    script.onerror = function () {
      failCompetition(id, seq);
    };
    document.body.appendChild(script);
  }

  function applyHash() {
    var h = readHash();
    applyingHash = true;
    state.view = h.v;
    var finish = function () {
      state.teamBrowse = h.v === "elencos" ? h.t : "";
      if (h.v === "elencos" && h.s) state.cupBrowse = h.c === "copa" ? Number(h.s) : h.s;
      else state.cupBrowse = null;
      applyingHash = false;
      render();
      history.replaceState(null, "", hashFromState());
    };
    if (h.c === state.comp && loaded[h.c]) {
      finish();
      return;
    }
    applyingHash = false;
    loadCompetition(h.c || "copa", true);
    var wait = function () {
      if (pendingComp) return;
      if (state.comp !== (h.c || "copa")) {
        setTimeout(wait, 40);
        return;
      }
      applyingHash = true;
      state.view = h.v;
      finish();
    };
    setTimeout(wait, 40);
  }

  function bind() {
    document.addEventListener("click", function (e) {
      if (!e.target.closest("#f-clear")) return;
      e.preventDefault();
      e.stopPropagation();
      clearFilters();
    }, true);
    $("q").addEventListener("input", function (e) {
      state.q = e.target.value;
      state.limit = 80;
      render();
    });
    $("f-comp").addEventListener("change", function (e) {
      loadCompetition(e.target.value);
    });
    $("f-toggle").addEventListener("click", function () {
      var open = !$("filters").classList.contains("open");
      $("filters").classList.toggle("open", open);
      $("f-toggle").setAttribute("aria-expanded", open ? "true" : "false");
      $("f-toggle").textContent = open ? "Ocultar filtros" : "Filtros";
      render();
    });
    window.addEventListener("popstate", function () {
      applyHash();
    });
    window.addEventListener("online", function () {
      if (pendingComp) loadCompetition(pendingComp);
    });
    $("f-team").addEventListener("change", function (e) { state.team = e.target.value; state.limit = 80; render(); });
    $("f-cup").addEventListener("change", function (e) { state.cup = e.target.value; state.limit = 80; render(); });
    $("f-pos").addEventListener("change", function (e) { state.pos = e.target.value; state.limit = 80; render(); });
    $("f-foot").addEventListener("change", function (e) { state.foot = e.target.value; state.limit = 80; render(); });
    $("f-ovr").addEventListener("input", function (e) {
      state.minOvr = Number(e.target.value);
      $("f-ovr-label").textContent = state.minOvr + "+";
      state.limit = 80;
      render();
    });
    $("f-legends").addEventListener("change", function (e) {
      state.legends = e.target.checked;
      state.limit = 80;
      render();
    });
    $("f-hide-ovr").addEventListener("change", function (e) {
      state.hideOvr = e.target.checked;
      render();
    });
    document.querySelectorAll(".tab").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.view = btn.getAttribute("data-view");
        state.limit = 80;
        if (state.view !== "elencos") {
          state.teamBrowse = "";
          state.cupBrowse = null;
        }
        render();
      });
    });
    $("main").addEventListener("click", function (e) {
      if (e.target.closest("a.src-link")) return;
      var more = e.target.closest("#more");
      if (more) { state.limit += 80; render(); return; }
      var backT = e.target.closest("#back-teams");
      if (backT) { state.teamBrowse = ""; state.cupBrowse = null; render(); return; }
      var backC = e.target.closest("#back-cups");
      if (backC) { state.cupBrowse = null; render(); return; }
      var squadJump = e.target.closest("tr[data-open-team][data-open-cup]");
      if (squadJump) {
        state.view = "elencos";
        state.teamBrowse = squadJump.getAttribute("data-open-team");
        var jumpSeason = squadJump.getAttribute("data-open-cup");
        state.cupBrowse = isCopa() ? Number(jumpSeason) : jumpSeason;
        render();
        return;
      }
      var team = e.target.closest("[data-open-team]");
      if (team) { state.teamBrowse = team.getAttribute("data-open-team"); state.cupBrowse = null; render(); return; }
      var cup = e.target.closest("[data-open-cup]");
      if (cup) {
        var raw = cup.getAttribute("data-open-cup");
        state.cupBrowse = isCopa() ? Number(raw) : raw;
        render();
        return;
      }
      var row = e.target.closest("[data-id]");
      if (row) openPlayer(row.getAttribute("data-id"), row.getAttribute("data-y"));
    });
    $("drawer-bg").addEventListener("click", closePlayer);
    $("drawer").addEventListener("click", function (e) {
      if (e.target.id === "close-drawer") closePlayer();
      if (e.target.closest("a.src-link")) return;
      var career = e.target.closest("[data-career-comp]");
      if (career) {
        openCareerSquad(
          career.getAttribute("data-career-comp"),
          career.getAttribute("data-career-team"),
          career.getAttribute("data-career-season")
        );
      }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closePlayer();
      if (e.key === "/" && document.activeElement.tagName !== "INPUT") {
        e.preventDefault();
        $("q").focus();
      }
    });
  }

  indexData(copa);
  fillCompetitionSelect();
  fillFilters();
  bind();
  if (location.hash) applyHash();
  else {
    render();
    history.replaceState(null, "", hashFromState());
  }
})();
